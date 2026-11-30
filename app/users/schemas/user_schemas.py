"""
This module defines Pydantic schemas for working with user data.
Includes schemas for representing a user, creating a new user, and
logging in a user.
"""


from pydantic import BaseModel, ConfigDict
from pydantic import UUID4, EmailStr


class UserSchema(BaseModel):
    """Pydantic schema representing a user."""
    user_id: UUID4
    name: str
    surname: str
    email: str
    is_active: bool
    roles: list[str]
    granted: list[str]
    orcid: str | None = None

    model_config = ConfigDict(from_attributes=True)


class UserSchemaIn(BaseModel):
    """Pydantic schema for creating a new user."""
    name: str
    surname: str
    email: EmailStr
    password: str
    roles: list[str] = ["researcher"]

    model_config = ConfigDict(from_attributes=True)


class UserRoles(BaseModel):
    """The complete list of roles to grant: researcher, curator, reviewer, admin."""
    roles: list[str]

    model_config = ConfigDict(extra="forbid")


class UserSchemaLogin(BaseModel):
    """Pydantic schema for logging in a user."""
    email: EmailStr
    password: str

    model_config = ConfigDict(from_attributes=True)
