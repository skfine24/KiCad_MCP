"""Manufacturing release services."""

from __future__ import annotations

import json
import time
import zipfile
from datetime import datetime
from pathlib import Path

from .. import cpl, manufacturing, paths
from ..adapters import metrics


def build(
    pcb_path: str | Path,
    schematic_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    profile: str = "generic",
    include_step: bool = True,
    include_pdf: bool = True,
    include_bom: bool = True,
    include_cpl: bool = True,
    refill_first: bool = False,
) -> dict:
    started = time.perf_counter()
    pcb = paths.normalize_path(pcb_path)
    result = manufacturing.manufacturing_profile(
        pcb,
        schematic_path=paths.normalize_path(schematic_path) if schematic_path else None,
        output_dir=paths.normalize_path(output_dir) if output_dir else None,
        profile=profile,
        include_step=include_step,
        include_pdf=include_pdf,
        include_bom=include_bom,
        include_cpl=include_cpl,
        refill_first=refill_first,
    )
    out = Path(result["output_dir"])
    zip_path = out / f"{pcb.stem}-manufacturing.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in out.rglob("*"):
            if not file.is_file() or file == zip_path:
                continue
            if file.name.endswith(".bak") or ".bak." in file.name:
                continue
            archive.write(file, file.relative_to(out))
    result["zip"] = str(zip_path)
    metrics.record(
        "service",
        service="manufacturing_build",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ok=bool(result.get("ok")),
    )
    return result


def verify(
    pcb_path: str | Path,
    output_dir: str | Path,
    schematic_path: str | Path | None = None,
    manifest_path: str | Path | None = None,
    cpl_path: str | Path | None = None,
    bom_path: str | Path | None = None,
) -> dict:
    pcb = paths.normalize_path(pcb_path)
    mfg = manufacturing.verify_manufacturing_output(
        paths.normalize_path(output_dir),
        paths.normalize_path(manifest_path) if manifest_path else None,
    )
    cpl_result = None
    if cpl_path and bom_path:
        cpl_result = cpl.verify_cpl(
            pcb,
            paths.normalize_path(cpl_path),
            paths.normalize_path(bom_path),
            paths.normalize_path(schematic_path) if schematic_path else None,
            rotation_map_path=cpl.default_rotation_map(pcb),
        )
    ok = bool(mfg.get("ok")) and (cpl_result is None or bool(cpl_result.get("ok")))
    return {"ok": ok, "manufacturing": mfg, "cpl": cpl_result}


def repack(
    pcb_path: str | Path,
    output_dir: str | Path,
    manifest_path: str | Path | None = None,
) -> dict:
    """Refresh manifest hashes and the manufacturing zip after manual edits.

    Use this after correcting a CPL rotation or replacing a BOM by hand so the
    manifest no longer reports stale hashes and the zip contains the corrected
    files.  Backup files (``*.bak``) are excluded from both.
    """
    pcb = paths.normalize_path(pcb_path)
    out = paths.normalize_path(output_dir)
    manifest_file = (
        paths.normalize_path(manifest_path)
        if manifest_path
        else out / "manifest.json"
    )
    if not manifest_file.is_file():
        raise FileNotFoundError(f"manifest not found: {manifest_file}")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    files = [
        entry
        for entry in manufacturing._collect_files(
            out, exclude={"manifest.json"}
        )
        if not entry["path"].endswith("-manufacturing.zip")
    ]
    manifest["files"] = files
    manifest["generated_at"] = datetime.now().isoformat(timespec="seconds")
    manifest["checks"] = manufacturing._gerber_check(
        out, manifest.get("layers") or []
    )
    paths.atomic_write_text(
        manifest_file, json.dumps(manifest, indent=2, ensure_ascii=False)
    )
    zip_path = out / f"{pcb.stem}-manufacturing.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in out.rglob("*"):
            if not file.is_file() or file == zip_path:
                continue
            if file.name.endswith(".bak") or ".bak." in file.name:
                continue
            archive.write(file, file.relative_to(out))
    return {
        "ok": True,
        "manifest_path": str(manifest_file),
        "zip": str(zip_path),
        "files": files,
    }


def release(
    pcb_path: str | Path,
    schematic_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    profile: str = "generic",
    include_step: bool = True,
    include_pdf: bool = True,
    include_bom: bool = True,
    include_cpl: bool = True,
    refill_first: bool = False,
    cpl_path: str | Path | None = None,
    bom_path: str | Path | None = None,
) -> dict:
    started = time.perf_counter()
    build_result = build(
        pcb_path,
        schematic_path=schematic_path,
        output_dir=output_dir,
        profile=profile,
        include_step=include_step,
        include_pdf=include_pdf,
        include_bom=include_bom,
        include_cpl=include_cpl,
        refill_first=refill_first,
    )
    verify_result = verify(
        pcb_path,
        build_result["output_dir"],
        schematic_path=schematic_path,
        manifest_path=build_result.get("manifest_path"),
        cpl_path=cpl_path,
        bom_path=bom_path,
    )
    ok = bool(build_result.get("ok")) and bool(verify_result.get("ok"))
    metrics.record(
        "service",
        service="manufacturing_release",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ok=ok,
    )
    return {
        "ok": ok,
        "build": build_result,
        "verify": verify_result,
    }
