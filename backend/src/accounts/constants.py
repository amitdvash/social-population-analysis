from datetime import timedelta
from enum import StrEnum


class Role(StrEnum):
    """Platform role: an admin sees and manages everything."""

    ADMIN = "admin"
    USER = "user"


SESSION_COOKIE_NAME = "session"
# Cookie sent only to the API, never to the frontend's own paths.
SESSION_COOKIE_PATH = "/api"
SESSION_LIFETIME = timedelta(hours=12)
JWT_ALGORITHM = "HS256"

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128
EMAIL_MAX_LENGTH = 254
FULL_NAME_MAX_LENGTH = 100
