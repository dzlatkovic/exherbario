"""This module provides services for managing user-related functionality."""


import hashlib
from hmac import compare_digest
from secrets import token_bytes
from app.users.repository.user_repository import UserRepository
from app.db.database import SessionLocal, lock_for_update
from app.users.exceptions import UserInvalidPassword, UserDoesNotExist
from app.users.models import User, normalize_roles

LAST_ADMINISTRATOR = "At least one active administrator must remain."


def _change_accounts(user_id: str, change):
    """Apply ``change(db, user)`` to one account under a write lock on every account, then commit unless it
    removed the last active administrator. The check runs after the change, inside the lock, so two
    administrators changing each other at the same moment cannot both pass it."""
    def administrators(accounts):
        return [account for account in accounts if account.is_active and account.has_role("admin")]

    with SessionLocal() as db:
        accounts = lock_for_update(db, db.query(User)).all()
        had_administrator = bool(administrators(accounts))
        user = next((account for account in accounts if account.user_id == user_id), None)
        if user is None:
            db.rollback()
            raise UserDoesNotExist(message="User does not exist.", code=404)
        result = change(db, user)
        db.flush()
        if had_administrator and not administrators(db.query(User).all()):
            db.rollback()
            raise ValueError(LAST_ADMINISTRATOR)
        db.commit()
        if result is not None:
            db.refresh(result)
        return result


PASSWORD_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2-sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2-sha256$"):
        try:
            _, iterations, salt, expected = stored.split("$")
            digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt),
                                         int(iterations))
            return compare_digest(digest, bytes.fromhex(expected))
        except (ValueError, OverflowError):
            return False
    return compare_digest(hashlib.sha256(password.encode()).hexdigest(), stored)


class UserServices:
    """
    This class provides services for managing user-related functionality.
    """
    @staticmethod
    def create_user(name: str, surname: str, email, password: str, roles=("researcher",)):
        """
        Create a new user with the given name, surname, email, and password
        :param name: The first name of the user
        :type name: str
        :param surname: The last name of the user
        :type surname: str
        :param email: The email address of the user
        :type email: str
        :param password: The password of the user
        :type password: str
        :return: The newly created user
        :rtype: User
        """
        with SessionLocal() as db:
            try:
                user_repository = UserRepository(db)
                hashed_password = hash_password(password)
                return user_repository.create_user(name, surname, email, hashed_password, roles)
            except Exception as error:
                raise error

    @staticmethod
    def create_super_user(name, surname, email, password):
        """
        Create an account with every role (used for the first administrator)
        :param name: The first name of the superuser
        :type name: str
        :param surname: The last name of the superuser
        :type surname: str
        :param email: The email address of the superuser
        :type email: str
        :param password: The password of the superuser
        :type password: str
        :return: The newly created superuser
        :rtype: SuperUser
        """
        with SessionLocal() as db:
            try:
                user_repository = UserRepository(db)
                hashed_password = hash_password(password)
                return user_repository.create_super_user(name, surname, email, hashed_password)
            except Exception as error:
                raise error

    @staticmethod
    def get_user_by_id(user_id: str):
        """
        Get the user with the given ID
        :param user_id: The ID of the user
        :type user_id: str
        :return: The user with the given ID, or None if the user does not exist
        :rtype: User or None
        """
        with SessionLocal() as db:
            user_repository = UserRepository(db)
            return user_repository.get_user_by_id(user_id)

    @staticmethod
    def get_all_users():
        """
        Get a list of all users
        :return: A list of all users
        :rtype: List[User]
        """
        with SessionLocal() as db:
            user_repository = UserRepository(db)
            return user_repository.get_all_users()

    @staticmethod
    def delete_user_by_id(user_id: str):
        """
        Delete the user with the given ID
        :param user_id: The ID of the user
        :type user_id: str
        :return: True if the user was deleted, False if the user does not exist
        :rtype: bool
        """
        def delete(db, user):
            db.delete(user)
        _change_accounts(user_id, delete)
        return True

    @staticmethod
    def update_user_is_active(user_id: str, is_active: bool):
        """
        Update the is_active attribute of the user with the given ID
        :param user_id: The ID of the user
        :type user_id: str
        :param is_active: The new value of the is_active attribute
        :type is_active: bool
        :return: True if the user was updated, False if the user does not exist
        :rtype: bool
        """
        def set_active(_db, user):
            user.is_active = is_active
            return user
        return _change_accounts(user_id, set_active)

    @staticmethod
    def update_user_roles(user_id: str, roles, actor_id: str):
        """Replace a user's granted roles. Refuses to leave the site without an active administrator, and an
        administrator cannot remove their own administrator role.
        :raises UserDoesNotExist: no such user
        :raises ValueError: unknown or empty roles, or the change would lock everyone out of account management
        """
        roles = normalize_roles(roles)

        def set_roles(_db, user):
            if user_id == actor_id and "admin" in user.granted and "admin" not in roles:
                raise ValueError("You can't remove your own administrator role. Ask another administrator.")
            user.roles = roles
            return user
        return _change_accounts(user_id, set_roles)

    @staticmethod
    def login_user(email: str, password: str):
        """Authenticate a user with the given email and password
        :param email: The email address of the user
        :type email: str
        :param password: The password of the user
        :type password: str
        :return: The authenticated user
        :rtype: User
        """
        with SessionLocal() as db:
            try:
                user_repository = UserRepository(db)
                user = user_repository.read_user_by_email(email)
                if not user:
                    raise UserDoesNotExist(message="User does not exist.", code=400)
                if not user.is_active or not verify_password(password, user.password):
                    raise UserInvalidPassword(message="Invalid password for user", code=401)
                if not user.password.startswith("pbkdf2-sha256$"):
                    user.password = hash_password(password)
                    db.commit()
                    db.refresh(user)
                return user
            except Exception as error:
                raise error
