import smtplib
import ssl
from email.message import EmailMessage

from src.config import settings

IMPLICIT_TLS_PORT = 465
# Without a limit, an unreachable mail server holds the background task for the OS TCP
# timeout.
TIMEOUT_SECONDS = 15


def send_email(message: EmailMessage) -> None:
    """Send a message through the configured SMTP server, over TLS only.

    Port 465 opens the connection in TLS; any other port must offer STARTTLS. The
    certificate and host name are verified, and nothing is sent in plain text.

    Raises:
        smtplib.SMTPNotSupportedError: the server does not offer STARTTLS.
        smtplib.SMTPException, OSError: the connection, TLS, login or send failed.
    """
    context = ssl.create_default_context()
    if settings.smtp_port == IMPLICIT_TLS_PORT:
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS, context=context
        ) as smtp:
            _log_in_and_send(smtp, message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS) as smtp:
            # Raises when the server does not offer STARTTLS, instead of going on in plain text.
            smtp.starttls(context=context)
            _log_in_and_send(smtp, message)


def _log_in_and_send(smtp: smtplib.SMTP, message: EmailMessage) -> None:
    smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
    smtp.send_message(message)
