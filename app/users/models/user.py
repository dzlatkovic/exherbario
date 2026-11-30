"""
This module contains the User model, which represents
a user in the database.
"""

from collections.abc import Iterable

from sqlalchemy import Column, DateTime, String, Boolean, UniqueConstraint
from app.db import Base, new_id

# What each role may do (docs/roles.md):
#   researcher: own studies, imports and deposition drafts; submits drafts for review.
#   curator:    vouchers, photographs, storage, field locations, taxonomy; releases vouchers and photographs.
#   reviewer:   "Senior researcher": sees every study, reviews and publishes depositions (their own too),
#               releases studies and runs. Implies researcher.
#   admin:      accounts and roles only; gives no scientific rights by itself.
ROLES = ("researcher", "curator", "reviewer", "admin")
ROLE_LABELS = {"researcher": "Researcher", "curator": "Curator", "reviewer": "Senior researcher",
               "admin": "Administrator"}
IMPLIED = {"reviewer": ("researcher",)}


def normalize_roles(roles: Iterable[str]) -> tuple[str, ...]:
    """Known roles in a fixed order; raises ValueError for an unknown role or an empty list."""
    given = set(roles)
    unknown = given.difference(ROLES)
    if unknown:
        raise ValueError(f"Unknown role: {', '.join(sorted(unknown))}.")
    if not given:
        raise ValueError("Give the account at least one role.")
    return tuple(role for role in ROLES if role in given)


class User(Base):
    """The User model represents a user in the database."""
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("orcid", name="uq_users_orcid"),)
    user_id = Column(String(50), primary_key=True, default=new_id, autoincrement=False)
    name = Column(String(50))
    surname = Column(String(50))
    email = Column(String(100), unique=True)
    password = Column(String(200))
    is_active = Column(Boolean)
    # Comma-separated granted roles, in ROLES order. Read through `roles` and `has_role`.
    granted_roles = Column("roles", String(100), nullable=False, default="researcher", server_default="researcher")
    # Set only after ORCID authenticates the person and they confirm the link; never typed in.
    orcid = Column(String(19))
    orcid_name = Column(String(200))
    orcid_linked_at = Column(DateTime)

    def __init__(self, name: str, surname: str, email: str, password: str,
                 is_active: bool = True, roles: Iterable[str] = ("researcher",)):
        """Initialize a new User instance
        :param name: The name of the user
        :param surname: The surname of the user
        :param email: The email address of the user
        :param password: The password of the user
        :param is_active: Indicates if the user is active. Defaults to True
        :param roles: Granted roles (see ROLES). Defaults to researcher
        """
        self.name = name
        self.surname = surname
        self.email = email
        self.password = password
        self.is_active = is_active
        self.roles = roles

    @property
    def granted(self) -> tuple[str, ...]:
        """The roles as granted, without implied ones (what the accounts page shows and edits)."""
        stored = (self.granted_roles or "").split(",")
        return tuple(role for role in ROLES if role in stored)

    @property
    def roles(self) -> tuple[str, ...]:
        """Granted roles plus those they imply."""
        effective = set(self.granted)
        for role in self.granted:
            effective.update(IMPLIED.get(role, ()))
        return tuple(role for role in ROLES if role in effective)

    @roles.setter
    def roles(self, roles: Iterable[str]):
        self.granted_roles = ",".join(normalize_roles(roles))

    def has_role(self, *roles: str) -> bool:
        """True when the account holds any of the given roles."""
        return any(role in self.roles for role in roles)
