"""
cache.py — Redis Cluster client singleton + cache helpers.

Supports both full Redis Cluster (6-node, sharded) and single-node Redis
(detected automatically by REDIS_CLUSTER_NODES count).
"""

import json
import logging
import os
from typing import Any, Optional

logger = logging.getLogger(__name__)

_redis_client = None   # module-level singleton


def _parse_nodes(nodes_str: str) -> list[dict]:
    """Parse 'host:port,host:port,...' into list of dicts."""
    nodes = []
    for entry in nodes_str.split(","):
        entry = entry.strip()
        if not entry:
            continue
        host, port = entry.rsplit(":", 1)
        nodes.append({"host": host, "port": int(port)})
    return nodes


def get_redis_client():
    """
    Return a Redis / RedisCluster client singleton.

    - If REDIS_CLUSTER_NODES has >1 node → RedisCluster
    - Otherwise → standard Redis (useful for local dev with a single node)
    """
    global _redis_client
    if _redis_client is not None:
        return _redis_client

    nodes_str = os.getenv(
        "REDIS_CLUSTER_NODES",
        "localhost:7000,localhost:7001,localhost:7002,"
        "localhost:7003,localhost:7004,localhost:7005",
    )
    password = os.getenv("REDIS_PASSWORD", "") or None
    ssl = os.getenv("REDIS_SSL", "0") == "1"
    nodes = _parse_nodes(nodes_str)

    try:
        if len(nodes) > 1:
            from redis.cluster import RedisCluster, ClusterNode

            startup_nodes = [ClusterNode(n["host"], n["port"]) for n in nodes]
            _redis_client = RedisCluster(
                startup_nodes=startup_nodes,
                decode_responses=True,
                password=password,
                ssl=ssl,
                skip_full_coverage_check=True,
                socket_connect_timeout=5,
                socket_timeout=5,
            )
            logger.info("Redis Cluster client initialised (%d bootstrap nodes)", len(nodes))
        else:
            import redis as _redis

            _redis_client = _redis.Redis(
                host=nodes[0]["host"],
                port=nodes[0]["port"],
                password=password,
                ssl=ssl,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
            )
            logger.info(
                "Redis standalone client initialised (%s:%d)",
                nodes[0]["host"],
                nodes[0]["port"],
            )
    except Exception as exc:
        logger.error("Failed to initialise Redis client: %s", exc)
        _redis_client = None

    return _redis_client


# ─── Cache helpers ────────────────────────────────────────────────────────────

def cache_get(key: str) -> Optional[Any]:
    """Retrieve a JSON-decoded value from Redis.  Returns None on miss/error."""
    client = get_redis_client()
    if client is None:
        return None
    try:
        raw = client.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception as exc:
        logger.warning("cache_get(%s) error: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl: int = 300) -> bool:
    """JSON-encode *value* and store it in Redis with *ttl* seconds TTL."""
    client = get_redis_client()
    if client is None:
        return False
    try:
        client.setex(key, ttl, json.dumps(value, default=str))
        return True
    except Exception as exc:
        logger.warning("cache_set(%s) error: %s", key, exc)
        return False


def cache_delete(key: str) -> bool:
    """Remove a single key from the cache."""
    client = get_redis_client()
    if client is None:
        return False
    try:
        client.delete(key)
        return True
    except Exception as exc:
        logger.warning("cache_delete(%s) error: %s", key, exc)
        return False


def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching *pattern* (glob-style).  Returns deleted count."""
    client = get_redis_client()
    if client is None:
        return 0
    try:
        # scan_iter works on both Cluster and standalone
        keys = list(client.scan_iter(pattern))
        if keys:
            client.delete(*keys)
        return len(keys)
    except Exception as exc:
        logger.warning("cache_delete_pattern(%s) error: %s", pattern, exc)
        return 0


# ─── JWT Blacklist helpers ────────────────────────────────────────────────────

_BLACKLIST_PREFIX = "jwt:blacklist:"


def blacklist_token(jti: str, expires_in: int) -> bool:
    """Add a JWT id (jti) to the blacklist with the token's remaining TTL."""
    client = get_redis_client()
    if client is None:
        return False
    try:
        client.setex(f"{_BLACKLIST_PREFIX}{jti}", int(expires_in), "1")
        return True
    except Exception as exc:
        logger.warning("blacklist_token error: %s", exc)
        return False


def is_token_blacklisted(jti: str) -> bool:
    """Return True if the jti is in the blacklist."""
    client = get_redis_client()
    if client is None:
        return False
    try:
        return bool(client.exists(f"{_BLACKLIST_PREFIX}{jti}"))
    except Exception as exc:
        logger.warning("is_token_blacklisted error: %s", exc)
        return False
