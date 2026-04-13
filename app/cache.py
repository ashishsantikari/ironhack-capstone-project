"""Caching layer with Redis support and in-memory fallback."""

from __future__ import annotations

import json
import os
from typing import Any, Callable

from app.core import AppConfig, LOGGER


_shared_cache: "CacheClient | None" = None


class CacheClient:
    """Caching client with Redis backend and in-memory fallback."""

    _shared_memory_cache: dict[str, tuple[Any, float]] = {}

    def __init__(self, config: AppConfig, use_shared: bool = True) -> None:
        global _shared_cache

        self.config = config
        self._redis: Any | None = None
        if use_shared and _shared_cache is not None:
            self._redis = _shared_cache._redis
            self._memory_cache = _shared_cache._memory_cache
            return
        self._memory_cache = {}
        self._memory_ttl = 3600
        self._init_redis()

        if use_shared:
            _shared_cache = self

    def _init_redis(self) -> None:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        if redis_url.startswith("memory://"):
            LOGGER.info("Using in-memory cache (memory://)")
            return
        try:
            import redis
        except ModuleNotFoundError:
            LOGGER.warning("Redis not installed, using in-memory cache fallback")
            return

        try:
            self._redis = redis.from_url(redis_url, decode_responses=True)
            self._redis.ping()
            LOGGER.info(f"Connected to Redis at {redis_url}")
        except Exception as exc:
            LOGGER.warning(f"Redis connection failed ({exc}), using in-memory fallback")
            self._redis = None

    def get(self, key: str) -> Any | None:
        if self._redis is not None:
            try:
                value = self._redis.get(key)
                if value is not None:
                    return json.loads(value)
            except Exception as exc:
                LOGGER.warning(f"Redis get failed: {exc}")

        if key in self._memory_cache:
            value, expiry = self._memory_cache[key]
            if expiry > 0:
                import time

                if time.time() < expiry:
                    return value
                del self._memory_cache[key]
        return None

    def set(self, key: str, value: Any, ttl: int = 3600) -> None:
        serialized = json.dumps(value)
        if self._redis is not None:
            try:
                self._redis.setex(key, ttl, serialized)
                return
            except Exception as exc:
                LOGGER.warning(f"Redis set failed: {exc}")

        import time

        expiry = time.time() + ttl if ttl > 0 else 0
        self._memory_cache[key] = (value, expiry)

    def delete(self, key: str) -> None:
        if self._redis is not None:
            try:
                self._redis.delete(key)
            except Exception:
                pass
        self._memory_cache.pop(key, None)

    def clear(self) -> None:
        if self._redis is not None:
            try:
                self._redis.flushdb()
            except Exception:
                pass
        self._memory_cache.clear()


def cached(cache: CacheClient, ttl: int = 3600) -> Callable:
    """Decorator for caching function results."""

    def decorator(fn: Callable) -> Callable:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            cache_key_parts = [fn.__name__]
            for arg in args:
                if isinstance(arg, (str, int, float)):
                    cache_key_parts.append(str(arg))
            for k, v in sorted(kwargs.items()):
                cache_key_parts.append(f"{k}={v}")
            cache_key = ":".join(cache_key_parts)

            cached_value = cache.get(cache_key)
            if cached_value is not None:
                LOGGER.debug(f"Cache hit: {cache_key}")
                return cached_value

            result = fn(*args, **kwargs)
            cache.set(cache_key, result, ttl)
            LOGGER.debug(f"Cache miss: {cache_key}")
            return result

        return wrapper

    return decorator
