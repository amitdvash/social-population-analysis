import logging


def configure_logging() -> None:
    """Send the app's INFO logs (logins, password changes, admin creation) to stderr.

    Uvicorn configures only its own loggers, and the CLI none at all, so without this
    those lines would be dropped.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
