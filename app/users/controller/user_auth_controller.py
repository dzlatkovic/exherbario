"""Bearer authentication backed by the current user record.

Browsers may authenticate with the session cookie instead; unsafe requests then need the CSRF header.
"""

from fastapi import HTTPException, Request
from fastapi.security import HTTPBearer
from starlette.concurrency import run_in_threadpool

from app.users.models import ROLES, User
from app.users.services import UserServices, decodeJWT
from app.users.session import SAFE_METHODS, SESSION_COOKIE, csrf_valid


class JWTBearer(HTTPBearer):
    """Signed-in account; with roles given, the account must hold at least one of them."""

    def __init__(self, *roles: str, auto_error: bool = True):
        super().__init__(auto_error=auto_error)
        unknown = set(roles).difference(ROLES)
        if unknown:
            raise ValueError(f"Unknown role: {', '.join(sorted(unknown))}")
        self.roles = roles

    def make_not_authenticated_error(self) -> HTTPException:
        # HERBAR answers 403 for every authentication failure, including a missing token.
        return HTTPException(status_code=403, detail="Not authenticated")

    async def __call__(self, request: Request) -> User:
        if request.headers.get("Authorization") or not request.cookies.get(SESSION_COOKIE):
            credentials = await super().__call__(request)
            token = credentials.credentials if credentials else None
        else:
            token = request.cookies[SESSION_COOKIE]
            if request.method not in SAFE_METHODS and not csrf_valid(request):
                raise HTTPException(status_code=403, detail="Missing or invalid CSRF token. Reload the page.")
        payload = decodeJWT(token) if token else None
        if not payload or not isinstance(payload.get("user_id"), str):
            raise HTTPException(status_code=403, detail="Invalid or expired token.")

        user = await run_in_threadpool(UserServices.get_user_by_id, payload["user_id"])
        if not user or not user.is_active:
            raise HTTPException(status_code=403, detail="Account is unavailable.")
        # Roles come from the account on every request, so a change takes effect at once.
        if self.roles and not user.has_role(*self.roles):
            raise HTTPException(status_code=403, detail="Account lacks the required role.")
        return user
