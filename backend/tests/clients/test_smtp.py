import smtplib
import socket
import ssl
import threading
from collections.abc import Iterator
from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest

from src.clients import smtp
from src.config import settings


def a_message() -> EmailMessage:
    message = EmailMessage()
    message["To"] = "researcher@lab.example"
    message.set_content("hello")
    return message


def fake_smtp_class(monkeypatch: pytest.MonkeyPatch, name: str) -> MagicMock:
    smtp_class = MagicMock()
    connection = smtp_class.return_value
    connection.__enter__.return_value = connection
    monkeypatch.setattr(smtp.smtplib, name, smtp_class)
    return smtp_class


@pytest.fixture(autouse=True)
def smtp_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "smtp_host", "smtp.example")
    monkeypatch.setattr(settings, "smtp_user", "sender@example.com")


def assert_verifies_the_certificate(context: ssl.SSLContext) -> None:
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname


def test_port_587_starts_tls_with_a_verified_context_before_logging_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "smtp_port", 587)
    smtp_class = fake_smtp_class(monkeypatch, "SMTP")
    message = a_message()

    smtp.send_email(message)

    connection = smtp_class.return_value
    assert [call[0] for call in connection.method_calls] == ["starttls", "login", "send_message"]
    assert_verifies_the_certificate(connection.starttls.call_args.kwargs["context"])
    connection.send_message.assert_called_once_with(message)


def test_port_465_connects_over_tls_with_a_verified_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "smtp_port", 465)
    plain_class = fake_smtp_class(monkeypatch, "SMTP")
    tls_class = fake_smtp_class(monkeypatch, "SMTP_SSL")

    smtp.send_email(a_message())

    plain_class.assert_not_called()
    assert_verifies_the_certificate(tls_class.call_args.kwargs["context"])
    tls_class.return_value.starttls.assert_not_called()
    tls_class.return_value.send_message.assert_called_once()


@pytest.fixture
def server_without_starttls() -> Iterator[tuple[int, list[str]]]:
    """A local SMTP server that offers no STARTTLS; yields its port and the commands it got."""
    listener = socket.create_server(("127.0.0.1", 0))
    commands: list[str] = []

    def serve() -> None:
        connection, _ = listener.accept()
        with connection, connection.makefile("rwb") as stream:
            stream.write(b"220 fake ESMTP\r\n")
            stream.flush()
            for line in stream:
                command = line.decode().strip()
                commands.append(command)
                stream.write(b"221 bye\r\n" if command == "QUIT" else b"250 fake\r\n")
                stream.flush()
                if command == "QUIT":
                    return

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield listener.getsockname()[1], commands
    thread.join(timeout=5)
    listener.close()


def test_a_server_without_starttls_gets_nothing_in_plain_text(
    monkeypatch: pytest.MonkeyPatch, server_without_starttls: tuple[int, list[str]]
) -> None:
    port, commands = server_without_starttls
    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
    monkeypatch.setattr(settings, "smtp_port", port)

    with pytest.raises(smtplib.SMTPNotSupportedError):
        smtp.send_email(a_message())

    assert [command.split()[0] for command in commands] == ["ehlo", "QUIT"]
