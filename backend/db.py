"""
db.py — PostgreSQL engine options and startup connection retry.

Import `init_db(app)` and call it once during app initialisation.
"""

import logging
import time

from flask import Flask
from models import db

logger = logging.getLogger(__name__)

_MAX_RETRIES = 10
_RETRY_DELAY = 3   # seconds


def init_db(app: Flask) -> None:
    """
    Initialise SQLAlchemy with the Flask app and ensure the database is
    reachable before the server starts accepting requests.

    Retries up to _MAX_RETRIES times with _RETRY_DELAY-second pauses.
    Raises RuntimeError if the database is still unreachable after all retries.
    """
    db.init_app(app)

    with app.app_context():
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                # Lightweight connectivity test
                db.session.execute(db.text("SELECT 1"))
                db.session.remove()
                logger.info("Database connection established on attempt %d.", attempt)

                # Create tables for any model that doesn't have one yet
                db.create_all()
                logger.info("Database schema synchronised.")
                return

            except Exception as exc:
                logger.warning(
                    "DB connection attempt %d/%d failed: %s",
                    attempt,
                    _MAX_RETRIES,
                    exc,
                )
                if attempt < _MAX_RETRIES:
                    time.sleep(_RETRY_DELAY)
                else:
                    raise RuntimeError(
                        f"Could not connect to the database after {_MAX_RETRIES} attempts."
                    ) from exc
