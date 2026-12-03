"""Structured metrics for cache and tool timings."""

from __future__ import annotations

import functools
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

_LOG = Path(tempfile.gettempdir()) / "kicad-mcp" / "metrics.jsonl"


def record(event: str, **fields) -> None:
    """Append one JSONL metric entry (best effort)."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    try:
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        with _LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def track(name: str):
    """Decorator that records a tool/service duration."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            started = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                record(
                    "tool",
                    tool=name,
                    duration_ms=round((time.perf_counter() - started) * 1000, 2),
                )

        return wrapper

    return decorator


def summary(limit: int = 500) -> dict:
    """Return a compact summary of the most recent metric entries."""
    if not _LOG.is_file():
        return {"log": str(_LOG), "entries": 0, "cache_hits": 0, "cache_misses": 0}
    try:
        lines = _LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return {"log": str(_LOG), "entries": 0, "cache_hits": 0, "cache_misses": 0}
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    cache_hits = sum(
        1 for entry in entries if entry.get("event") == "cache" and entry.get("hit")
    )
    cache_misses = sum(
        1 for entry in entries if entry.get("event") == "cache" and not entry.get("hit")
    )
    tool_times: dict[str, list[float]] = {}
    service_times: dict[str, list[float]] = {}
    for entry in entries:
        if entry.get("event") == "tool" and entry.get("tool"):
            tool_times.setdefault(entry["tool"], []).append(
                float(entry.get("duration_ms") or 0)
            )
        if entry.get("event") == "service" and entry.get("service"):
            service_times.setdefault(entry["service"], []).append(
                float(entry.get("duration_ms") or 0)
            )
    tools = {
        name: {
            "count": len(values),
            "avg_ms": round(sum(values) / len(values), 2) if values else 0,
            "max_ms": round(max(values), 2) if values else 0,
        }
        for name, values in tool_times.items()
    }
    services = {
        name: {
            "count": len(values),
            "avg_ms": round(sum(values) / len(values), 2) if values else 0,
            "max_ms": round(max(values), 2) if values else 0,
        }
        for name, values in service_times.items()
    }
    cache_total = cache_hits + cache_misses
    slowest_tools = sorted(
        (
            {"name": name, **stats}
            for name, stats in tools.items()
        ),
        key=lambda item: item["avg_ms"],
        reverse=True,
    )[:5]
    slowest_services = sorted(
        (
            {"name": name, **stats}
            for name, stats in services.items()
        ),
        key=lambda item: item["avg_ms"],
        reverse=True,
    )[:5]
    return {
        "log": str(_LOG),
        "entries": len(entries),
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "cache_hit_rate": round(cache_hits / cache_total, 3) if cache_total else 0,
        "tools": tools,
        "services": services,
        "slowest_tools": slowest_tools,
        "slowest_services": slowest_services,
    }
