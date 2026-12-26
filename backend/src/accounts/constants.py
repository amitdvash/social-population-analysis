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
RESET_LINK_LIFETIME = timedelta(hours=1)
# Its key in features.constants.FEATURES.
PASSWORD_RESET_FEATURE = "password_reset_email"
# secrets.token_urlsafe(32) is 43 characters; anything much longer is not a token.
RESET_TOKEN_MAX_LENGTH = 100
EMAIL_MAX_LENGTH = 254
FULL_NAME_MAX_LENGTH = 100

LLM_PROVIDER_MAX_LENGTH = 50
# Longer than any provider's key; a longer value is something else pasted by mistake.
LLM_KEY_MAX_LENGTH = 512
# The mask shows the last characters only of a key at least this long, so at most a quarter
# of a key is ever shown.
LLM_KEY_MIN_LENGTH_TO_SHOW_END = 16
LLM_KEY_SHOWN_CHARACTERS = 4

APP_NAME = "Population Analysis"
RESET_EMAIL_SUBJECT = f"איפוס סיסמה ב-{APP_NAME} / Reset your password"
RESET_EMAIL_BODY = """שלום {full_name},

קיבלנו בקשה לאפס את הסיסמה שלך ב-{app_name}.
לבחירת סיסמה חדשה, יש לפתוח את הקישור:

{link}

הקישור תקף לשעה אחת ולשימוש אחד. אם לא ביקשת לאפס את הסיסמה,
אפשר להתעלם מהמייל הזה, והסיסמה לא תשתנה.

To reset your {app_name} password, open the link above within 1 hour.
If you didn't ask for this, ignore this email.
"""
