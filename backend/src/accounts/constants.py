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
# A password saved while the keyboard was on another layout (e.g. Hebrew) cannot be typed
# on the English layout later, which locks the user out.
PASSWORD_ASCII_ONLY_MESSAGE = (
    "Use English letters, numbers and symbols only. Check that your keyboard is set to English."
)
EMAIL_MAX_LENGTH = 254
FULL_NAME_MAX_LENGTH = 100
