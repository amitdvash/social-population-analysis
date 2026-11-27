from pydantic import BaseModel, ConfigDict


class SessionClaims(BaseModel):
    """What a valid session token says about its user."""

    model_config = ConfigDict(frozen=True)

    user_id: int
    token_version: int
