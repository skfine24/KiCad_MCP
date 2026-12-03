"""Run the pcbnew-based board checks in a single process/board load."""

from __future__ import annotations

import time
from pathlib import Path

from .. import paths, pcb_edit
from . import metrics

_BUNDLE_SCRIPT = r"""
import contextlib, io, json, os, sys, tempfile
import pcbnew

p = json.load(open(sys.argv[1], encoding="utf-8"))
sys.path.insert(0, p["src_path"])
from kicad_mcp import pcb_edit, mechanical

board = pcbnew.LoadBoard(p["pcb"])
pcbnew.LoadBoard = lambda path: board


def run_script(name, script, params):
    fd, path = tempfile.mkstemp(suffix=".json", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(params, handle)
        sys.argv = ["bundle", path]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            exec(compile(script, name, "exec"), {"__name__": "__main__"})
        lines = [line for line in buf.getvalue().strip().splitlines() if line.strip()]
        for line in reversed(lines):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
        return {"error": "no_json", "stdout": buf.getvalue()[-1000:]}
    except Exception as exc:
        return {"error": "{}: {}".format(type(exc).__name__, exc)}
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


checks = {
    "islands": run_script(
        "islands",
        pcb_edit._ISLANDS_SCRIPT,
        {"pcb": p["pcb"], "net": p.get("gnd_net", "GND")},
    ),
    "duplicates": run_script(
        "duplicates",
        pcb_edit._DUPLICATE_TRACKS_SCRIPT,
        {"pcb": p["pcb"], "net": None, "max_gap_mm": 1.0, "min_overlap_mm": 2.0},
    ),
    "mechanical": run_script(
        "mechanical",
        mechanical._MECHANICAL_SCRIPT,
        {
            "pcb": p["pcb"],
            "min_edge_clearance_mm": p.get("min_edge_clearance_mm", 0.5),
        },
    ),
    "silk": run_script(
        "silk",
        mechanical._SILK_SCRIPT,
        {
            "pcb": p["pcb"],
            "min_gap_mm": p.get("silk_min_gap_mm", 0.0),
            "include_text": True,
        },
    ),
}
print(json.dumps({"ok": all("error" not in value for value in checks.values()), "checks": checks}))
"""


def run_bundle(
    pcb_path: str | Path,
    min_edge_clearance_mm: float = 0.5,
    gnd_net: str = "GND",
    silk_min_gap_mm: float = 0.0,
    timeout: float = 600.0,
) -> dict:
    """Run islands, duplicates, mechanical and silk checks in one board load."""
    started = time.perf_counter()
    pcb = paths.normalize_path(pcb_path)
    params = {
        "src_path": str(Path(__file__).resolve().parents[2]),
        "min_edge_clearance_mm": float(min_edge_clearance_mm),
        "gnd_net": str(gnd_net),
        "silk_min_gap_mm": float(silk_min_gap_mm),
    }
    result = pcb_edit._run_on_pcb(
        _BUNDLE_SCRIPT,
        pcb,
        params,
        timeout=timeout,
        write_back=False,
    )
    metrics.record(
        "bundle",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ok=bool(result.get("ok")),
    )
    if not result.get("ok"):
        return {"ok": False, "error": result.get("result") or result}
    data = result.get("result") or {}
    return {
        "ok": bool(data.get("ok")),
        "checks": data.get("checks") or {},
    }
