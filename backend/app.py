import logging
import os

from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager, get_jwt
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from config import Config
from cache import get_redis_client, is_token_blacklisted
from db import init_db
from routes import register_routes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ─── App factory ─────────────────────────────────────────────────────────────

def create_app(config_object=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)

    # CORS — allow all origins (tighten in production via env var CORS_ORIGINS)
    cors_origins = os.getenv("CORS_ORIGINS", "*")
    CORS(app, resources={r"/*": {"origins": cors_origins}})

    # ── JWT ──────────────────────────────────────────────────────────────────
    jwt = JWTManager(app)

    @jwt.token_in_blocklist_loader
    def check_if_token_revoked(_jwt_header, jwt_payload: dict) -> bool:
        """Block any JWT whose jti appears in the Redis blacklist."""
        jti = jwt_payload.get("jti", "")
        return is_token_blacklisted(jti)

    @jwt.revoked_token_loader
    def revoked_token_response(_jwt_header, _jwt_payload):
        return jsonify({"error": "Token has been revoked. Please log in again."}), 401

    # ── Rate Limiter (Redis-backed) ───────────────────────────────────────────
    limiter = Limiter(
        key_func=get_remote_address,
        app=app,
        storage_uri=app.config["RATELIMIT_STORAGE_URI"],
        default_limits=[app.config["RATELIMIT_DEFAULT"]],
        headers_enabled=True,
    )
    # Make limiter accessible from blueprints
    app.extensions["limiter"] = limiter

    # ── Database (PostgreSQL + retry) ────────────────────────────────────────
    init_db(app)

    # ── Routes ───────────────────────────────────────────────────────────────
    register_routes(app)

    # ── Health / readiness endpoints ─────────────────────────────────────────
    @app.route("/health")
    def health():
        """Kubernetes liveness probe."""
        return jsonify({"status": "ok"}), 200

    @app.route("/ready")
    def ready():
        """Kubernetes readiness probe — checks DB and Redis."""
        checks: dict = {}
        all_ok = True

        # DB check
        try:
            from models import db as _db
            _db.session.execute(_db.text("SELECT 1"))
            _db.session.remove()
            checks["database"] = "ok"
        except Exception as exc:
            checks["database"] = f"error: {exc}"
            all_ok = False

        # Redis check
        try:
            redis = get_redis_client()
            if redis is not None:
                redis.ping()
                checks["redis"] = "ok"
            else:
                checks["redis"] = "unavailable"
        except Exception as exc:
            checks["redis"] = f"error: {exc}"

        status_code = 200 if all_ok else 503
        return jsonify({"status": "ready" if all_ok else "degraded", "checks": checks}), status_code

    @app.route("/")
    def home():
        return jsonify({"app": "Ishanya Connect API", "status": "running"}), 200

    return app


# ─── Entrypoint ──────────────────────────────────────────────────────────────

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=Config.DEBUG)
