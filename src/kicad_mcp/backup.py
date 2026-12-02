"""Backup discovery and safe restore for KiCad design files.

Addresses the backup UX finding from the EN4 routing session: after repeated
edits multiple ``.bak`` files accumulate and identifying the latest valid
backup is slow.  ``list_backups`` ranks them with context, ``restore_backup``
verifies parenthesis balance before restoring.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from datetime import datetime
from pathlib import Path

from . import paths, sexpr


_OP_TOKENS = {
    "pre_edit": "edit",
    "pre_autoroute": "autoroute",
    "pre_batch": "batch",
    "pre_1mm": "width-change",
    "pre_1mm2": "width-change",
    "pre_mechfix": "mechanical-fix",
    "pre_fetfix": "fet-fix",
    "pre_shuntfix": "shunt-fix",
    "pre_diodefix": "diode-fix",
    "bak_motor_rewrite": "motor-rewrite",
    "bak_tps61023": "tps61023-add",
    "bak_r30_gnd": "r30-gnd",
    "bak_r30_labels": "r30-labels",
    "bak_u1_nc": "u1-nc",
}


def _backup_kind(name: str) -> str:
    for token, label in _OP_TOKENS.items():
        if token in name:
            return label
    return "unknown"


def list_backups(file_path: str | Path) -> dict:
    """List all backups for a KiCad design file, newest first.

    Each entry carries its size, sha256, parenthesis-balance status and the
    inferred operation context, so the caller can pick a restore point
    without guessing.
    """
    target = Path(file_path)
    if not target.is_file():
        raise FileNotFoundError(f"file not found: {target}")
    parent = target.parent
    stem = target.name

    candidates = []
    for candidate in parent.iterdir():
        if not candidate.is_file():
            continue
        name = candidate.name
        if not name.startswith(stem.split(".")[0]):
            continue
        if ".bak" not in name and ".pre_" not in name and name.startswith(stem.rsplit(".", 1)[0]):
            if name == stem:
                continue
        else:
            pass
        # match: stem + (.bak | .pre_xxx | .bak_xxx | ...) + optional suffix
        if not re.search(r"\.(bak|pre_|pre\b)", name):
            continue
        if not name.startswith(stem.rsplit(".", 1)[0]):
            continue

        stat = candidate.stat()
        balance = sexpr.check_balance(candidate)
        candidates.append({
            "file": str(candidate),
            "name": name,
            "size_bytes": stat.st_size,
            "mtime": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
            "mtime_ns": stat.st_mtime_ns,
            "sha256": hashlib.sha256(candidate.read_bytes()).hexdigest()[:16],
            "parens_balanced": balance == (0, 0),
            "balance": {"final_depth": balance[0], "min_depth": balance[1]},
            "operation": _backup_kind(name),
        })

    candidates.sort(key=lambda c: c["mtime_ns"], reverse=True)
    valid = [c for c in candidates if c["parens_balanced"]]
    return {
        "file": str(target),
        "backup_count": len(candidates),
        "backups": candidates,
        "latest_valid": valid[0]["file"] if valid else None,
        "note": (
            "restore_backup validates balance before restoring; the current "
            "file itself is not listed"
            if candidates else
            "no backups found"
        ),
    }


def restore_backup(
    file_path: str | Path,
    backup_path: str | Path | None = None,
    backup_current: bool = True,
) -> dict:
    """Restore a design file from a backup.

    The backup's parenthesis balance is verified first; the current file is
    backed up (default) before the restore overwrites it.  Refuses to restore
    a corrupt backup.
    """
    target = Path(file_path)
    if not target.is_file():
        raise FileNotFoundError(f"file not found: {target}")

    if backup_path is None:
        listing = list_backups(target)
        if not listing.get("latest_valid"):
            raise ValueError("no valid backup found to restore")
        source = Path(listing["latest_valid"])
    else:
        source = Path(backup_path)
        if not source.is_file():
            raise FileNotFoundError(f"backup not found: {source}")

    depth, min_depth = sexpr.check_balance(source)
    if depth != 0 or min_depth < 0:
        raise ValueError(
            f"backup is corrupt (unbalanced parentheses: final {depth}, min {min_depth}): "
            f"{source} — pick another backup via list_backups"
        )

    preserved = None
    if backup_current and target.exists():
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        preserved = str(target.parent / f"{target.name}.pre_restore_{stamp}")
        shutil.copy2(target, preserved)

    shutil.copy2(source, target)

    restored_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    return {
        "restored_from": str(source),
        "restored_to": str(target),
        "sha256": restored_sha,
        "current_preserved_as": preserved,
        "balance_check": "passed",
    }
