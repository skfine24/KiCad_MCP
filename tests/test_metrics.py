"""Tests for the JSONL metrics adapter."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kicad_mcp.adapters import metrics  # noqa: E402


def test_metrics_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(metrics, "_LOG", tmp_path / "metrics.jsonl")
    metrics.record("cache", kind="board", hit=True, key="a")
    metrics.record("cache", kind="board", hit=False, key="b")

    @metrics.track("demo_tool")
    def demo_tool():
        return 1

    assert demo_tool() == 1
    summary = metrics.summary()
    assert summary["cache_hits"] == 1
    assert summary["cache_misses"] == 1
    assert summary["cache_hit_rate"] == 0.5
    assert summary["tools"]["demo_tool"]["count"] == 1
    assert summary["slowest_tools"][0]["name"] == "demo_tool"
