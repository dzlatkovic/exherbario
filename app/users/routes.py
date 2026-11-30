"""This module defines the routes for user operations."""


from fastapi import APIRouter, Depends, HTTPException
from app.users.controller import UserController
from app.users.models import ROLE_LABELS
from app.users.schemas import UserRoles, UserSchema, UserSchemaIn, UserSchemaLogin
from app.users.controller.user_auth_controller import JWTBearer


user_router = APIRouter(tags=["Users"], prefix="/api/users")
administrator = JWTBearer("admin")


@user_router.post("/add-new-user", response_model=UserSchema,
                  dependencies=[Depends(administrator)])
def create_user(user: UserSchemaIn):
    """
    Creates a new account with the given roles (default: researcher)
    :param user: UserSchemaIn object
    :return: UserSchema object
    """
    return UserController.create_user(user.name, user.surname, user.email, user.password, user.roles)


@user_router.post("/add-new-super-user", response_model=UserSchema,
                  dependencies=[Depends(administrator)])
def create_super_user(user: UserSchemaIn):
    """
    Creates an account with every role
    :param user: UserSchemaIn object
    :return: UserSchema object
    """
    return UserController.create_super_user(user.name, user.surname, user.email, user.password)


@user_router.post("/login")
def login_user(user: UserSchemaLogin):
    """
    Logs in a user
    :param user: UserSchemaLogin object
    :return: JWT token
    """
    return UserController.login_user(user.email, user.password)


@user_router.get("/id", dependencies=[Depends(administrator)], response_model=UserSchema)
def get_user_by_id(user_id: str):
    """
    Gets a user by ID
    :param user_id: ID of the user
    :return: UserSchema object
    """
    return UserController.get_user_by_id(user_id)


@user_router.get("/get-all-users", dependencies=[Depends(administrator)], response_model=list[UserSchema])
def get_all_users():
    """
    Gets all users
    :return: List of UserSchema objects
    """
    return UserController.get_all_users()


def not_yourself(user_id: str, actor):
    if user_id == actor.user_id:
        raise HTTPException(409, "You can't delete or deactivate your own account.")


@user_router.delete("/delete-user")
def delete_user_by_id(user_id: str, actor=Depends(administrator)):
    """
    Deletes a user by ID
    :param user_id: ID of the user
    :return: Success message
    """
    not_yourself(user_id, actor)
    return UserController.delete_user_by_id(user_id)


@user_router.put("/update/is_active", response_model=UserSchema)
def update_user(user_id: str, is_active: bool, actor=Depends(administrator)):
    """
    Updates a user's is_active status
    :param user_id: ID of the user
    :param is_active: New value of is_active
    :return: UserSchema object
    """
    if not is_active:
        not_yourself(user_id, actor)
    return UserController.update_user_is_active(user_id, is_active)


@user_router.put("/{user_id}/roles", response_model=UserSchema)
def update_roles(user_id: str, data: UserRoles, actor=Depends(administrator)):
    """Replace an account's roles. Senior researcher (reviewer) includes researcher. An administrator cannot
    remove their own administrator role, and at least one active administrator must remain."""
    return UserController.update_user_roles(user_id, data.roles, actor.user_id)


@user_router.get("/me")
def current_user(user=Depends(JWTBearer())):
    """The signed-in account, from the bearer token or the browser session."""
    return {"id": user.user_id, "name": user.name, "surname": user.surname, "email": user.email,
            "roles": list(user.roles), "role_labels": [ROLE_LABELS[role] for role in user.granted]}
