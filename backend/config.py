import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # ─── Core ────────────────────────────────────────────────────────────────
    SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    # ─── Database (PostgreSQL) ────────────────────────────────────────────────
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql://ishanya:ishanya_pass@localhost:5432/ishanya_db",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
        "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", "30")),
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "1800")),
        "pool_pre_ping": True,          # drop stale connections automatically
        "connect_args": {
            "connect_timeout": 10,
        },
    }

    # ─── JWT ──────────────────────────────────────────────────────────────────
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "change-jwt-secret")
    JWT_ACCESS_TOKEN_EXPIRES = int(os.getenv("JWT_EXPIRES_SECONDS", "86400"))   # 24 h
    JWT_BLACKLIST_ENABLED = True
    JWT_BLACKLIST_TOKEN_CHECKS = ["access", "refresh"]

    # ─── Redis Cluster ────────────────────────────────────────────────────────
    # Comma-separated list of "host:port" entries (one per cluster node)
    REDIS_CLUSTER_NODES = os.getenv(
        "REDIS_CLUSTER_NODES",
        "localhost:7000,localhost:7001,localhost:7002,localhost:7003,localhost:7004,localhost:7005",
    )
    REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", "")
    REDIS_SSL = os.getenv("REDIS_SSL", "0") == "1"

    # ─── Flask-Caching (backed by Redis) ─────────────────────────────────────
    CACHE_TYPE = "RedisCluster"
    CACHE_REDIS_CLUSTER_NODES = [
        {"host": node.split(":")[0], "port": int(node.split(":")[1])}
        for node in os.getenv(
            "REDIS_CLUSTER_NODES",
            "localhost:7000,localhost:7001,localhost:7002",
        ).split(",")
    ]
    CACHE_DEFAULT_TIMEOUT = int(os.getenv("CACHE_DEFAULT_TIMEOUT", "300"))   # 5 min
    CACHE_KEY_PREFIX = "ishanya:"

    # ─── Flask-Limiter ────────────────────────────────────────────────────────
    RATELIMIT_STORAGE_URI = os.getenv(
        "RATELIMIT_STORAGE_URI",
        "redis://localhost:7000",
    )
    RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "200 per minute")
    RATELIMIT_HEADERS_ENABLED = True

    # ─── Gemini AI ────────────────────────────────────────────────────────────
    GENAI_API_KEY = os.getenv("GENAI_API_KEY", "")

    # ─── File uploads ─────────────────────────────────────────────────────────
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "/app/uploads")
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024   # 16 MB
