from pydantic import BaseModel, ConfigDict, Field

from src.accounts.constants import EMAIL_MAX_LENGTH, PASSWORD_MAX_LENGTH, Role


class LoginIn(BaseModel):
    # No email format check: any wrong input gets the same generic 401 as a wrong password.
    email: str = Field(max_length=EMAIL_MAX_LENGTH)
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=PASSWORD_MAX_LENGTH)
    # Length rules are checked by the service, which returns 400 with the reason.
    new_password: str


class ProfileOut(BaseModel):
    """The logged-in user's own profile."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    must_change_password: bool
