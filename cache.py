import time

TTL_SECONDS = 60
_cache: dict[str, tuple[float, object]] = {}


def get(key: str):
    item = _cache.get(key)
    if item is None:
        return None
    timestamp, data = item
    if time.time() - timestamp >= TTL_SECONDS:
        _cache.pop(key, None)
        return None
    return data


def set(key: str, data):
    _cache[key] = (time.time(), data)


def invalidate(key: str):
    _cache.pop(key, None)


def clear_all():
    _cache.clear()
