"""Manufacturing profile export and checksum manifest."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import board_parser, cpl, kicad_cli, paths, pcb_edit

_GERBER_EXTENSIONS = {
    "F.Cu": (".gtl",),
    "B.Cu": (".gbl",),
    "F.SilkS": (".gto",),
    "B.SilkS": (".gbo",),
    "F.Mask": (".gts",),
    "B.Mask": (".gbs",),
    "F.Paste": (".gtp",),
    "B.Paste": (".gbp",),
    "Edge.Cuts": (".gm1",),
}
for _i in range(1, 31):
    _GERBER_EXTENSIONS[f"In{_i}.Cu"] = (f".g{_i}",)


def default_layers(pcb: Path) -> list[str]:
    """Standard manufacturing layers including every copper layer of the board.

    The generic profile used to export only F.Cu/B.Cu, silently omitting the
    inner layers of a 4-layer board.  The copper count is read from the board so
    In1..In(n-2) are always included.
    """
    try:
        info = board_parser.read_board(pcb)
        copper = int(info.get("copper_layers") or 2)
    except Exception:
        copper = 2
    layers = ["F.Cu"]
    for index in range(1, max(1, copper - 1)):
        layers.append(f"In{index}.Cu")
    layers.append("B.Cu")
    layers.extend(
        ["F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "F.Paste", "B.Paste", "Edge.Cuts"]
    )
    return layers


def _collect_files(root: Path, exclude: set[str] | None = None) -> list[dict]:
    exclude = exclude or set()
    rows = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        if relative in exclude:
            continue
        # Backups are editor artefacts, not manufacturing deliverables.
        if relative.endswith(".bak") or ".bak." in relative:
            continue
        rows.append(
            {
                "path": relative,
                "size": path.stat().st_size,
                "sha256": paths.sha256_file(path),
            }
        )
    return rows


def _gerber_check(root: Path, layers: list[str]) -> dict:
    files = [path.name.lower() for path in root.rglob("*") if path.is_file()]
    present = {}
    missing = []
    for layer in layers:
        extensions = _GERBER_EXTENSIONS.get(layer)
        if not extensions:
            continue
        found = any(name.endswith(extensions) for name in files)
        present[layer] = found
        if not found:
            missing.append(layer)
    drill = [name for name in files if name.endswith(".drl")]
    return {
        "layers": present,
        "missing_layers": missing,
        "drill_files": drill,
        "drill_present": bool(drill),
    }


def _write_manifest(
    out_dir: Path,
    profile: str,
    layers: list[str],
    pcb: Path,
    sch: Path | None,
    exports: dict,
    variant: str | None = None,
) -> dict:
    files = _collect_files(out_dir, exclude={"manifest.json"})
    checks = _gerber_check(out_dir, layers)
    manifest = {
        "schema": "kicad-mcp-manufacturing-manifest/v1",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "profile": profile,
        "variant": variant,
        "kicad_cli": kicad_cli._version(),
        "layers": layers,
        "source": {
            "pcb": str(pcb),
            "pcb_revision": paths.file_revision(pcb),
            "schematic": str(sch) if sch else None,
            "schematic_revision": paths.file_revision(sch) if sch else None,
        },
        "files": files,
        "checks": checks,
        "exports": {
            key: {
                "returncode": value.get("returncode"),
                "output": value.get("output") or value.get("output_dir"),
                "stderr": value.get("stderr"),
                "ok": value.get("ok"),
                "ready": value.get("ready"),
            }
            for key, value in exports.items()
            if isinstance(value, dict)
        },
        "cpl": {
            "output": exports.get("cpl", {}).get("output"),
            "ready": exports.get("cpl", {}).get("ready"),
            "errors": exports.get("cpl", {}).get("errors", []),
            "warnings": exports.get("cpl", {}).get("warnings", []),
        },
    }
    manifest_path = out_dir / "manifest.json"
    paths.atomic_write_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False))
    return {
        "manifest_path": str(manifest_path),
        "manifest": manifest,
        "checks": checks,
        "files": files,
    }


def manufacturing_profile(
    pcb_path: str | Path,
    schematic_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    profile: str = "generic",
    layers: list[str] | None = None,
    include_step: bool = True,
    include_pdf: bool = True,
    include_bom: bool = True,
    include_cpl: bool = True,
    refill_first: bool = False,
    variant: str | None = None,
    include_ipc2581: bool = False,
    include_odb: bool = False,
    include_ipcd356: bool = False,
    include_svg: bool = False,
    include_dxf: bool = False,
) -> dict:
    pcb = paths.normalize_path(pcb_path)
    if not pcb.is_file():
        raise FileNotFoundError(f"pcb not found: {pcb}")
    sch = None
    if schematic_path:
        sch = paths.normalize_path(schematic_path)
        if not sch.is_file():
            raise FileNotFoundError(f"schematic not found: {sch}")
    else:
        candidate = pcb.with_suffix(".kicad_sch")
        if candidate.is_file():
            sch = candidate

    out_dir = paths.normalize_path(output_dir) if output_dir else pcb.parent / "manufacturing"
    out_dir.mkdir(parents=True, exist_ok=True)
    layers = layers or default_layers(pcb)
    layer_text = ",".join(layers)
    stem = pcb.stem
    exports = {}

    if refill_first:
        exports["refill"] = pcb_edit.refill_zones(pcb, backup=True)

    exports["gerbers"] = kicad_cli.export_gerbers(
        pcb,
        out_dir / "gerbers",
        layers=layer_text,
        profile="standard",
        variant=variant,
    )
    exports["drill"] = kicad_cli.export_drill(
        pcb,
        out_dir / "gerbers",
        separate_th=True,
        generate_report=True,
        report_path=out_dir / "drill-report.txt",
    )
    exports["pos"] = kicad_cli.export_pos(
        pcb, out_dir / f"{stem}-pos.csv", variant=variant
    )
    bom_path = out_dir / f"{stem}-bom.csv"
    if include_bom and sch is not None:
        exports["bom"] = kicad_cli.export_bom(
            sch,
            bom_path,
            exclude_power=True,
            exclude_dnp=True,
            variant=variant,
        )
    if include_cpl:
        exports["cpl"] = cpl.export_cpl(
            pcb,
            out_dir / f"{stem}-cpl.csv",
            bom_path=bom_path if include_bom and sch is not None else None,
            schematic_path=sch,
            rotation_map_path=cpl.default_rotation_map(pcb),
        )
    if include_step:
        exports["step"] = kicad_cli.export_step(
            pcb, out_dir / f"{stem}.step", variant=variant
        )
    if include_pdf:
        exports["pcb_pdf"] = kicad_cli.export_pdf(
            pcb,
            out_dir / f"{stem}-pcb.pdf",
            layers=layer_text,
            variant=variant,
        )
        if sch is not None:
            exports["sch_pdf"] = kicad_cli.export_pdf(sch, out_dir / f"{stem}-sch.pdf")
    if include_ipc2581:
        exports["ipc2581"] = kicad_cli.export_ipc2581(
            pcb, out_dir / f"{stem}-ipc2581.xml", variant=variant
        )
    if include_odb:
        exports["odb"] = kicad_cli.export_odb(
            pcb, out_dir / f"{stem}-odb.zip", variant=variant
        )
    if include_ipcd356:
        exports["ipcd356"] = kicad_cli.export_ipcd356(
            pcb, out_dir / f"{stem}-ipcd356.d356"
        )
    if include_svg:
        exports["svg"] = kicad_cli.export_svg(
            pcb, out_dir / "svg", layers=layer_text, variant=variant
        )
    if include_dxf:
        exports["dxf"] = kicad_cli.export_dxf(
            pcb, out_dir / "dxf", layers=layer_text, variant=variant
        )

    manifest = _write_manifest(
        out_dir, profile, layers, pcb, sch, exports, variant=variant
    )
    return {
        "ok": True,
        "output_dir": str(out_dir),
        "manifest_path": manifest["manifest_path"],
        "manifest": manifest["manifest"],
        "checks": manifest["checks"],
        "files": manifest["files"],
        "exports": exports,
        "variant": variant,
    }


def verify_manufacturing_output(
    output_dir: str | Path,
    manifest_path: str | Path | None = None,
) -> dict:
    root = paths.normalize_path(output_dir)
    manifest_file = (
        paths.normalize_path(manifest_path)
        if manifest_path
        else root / "manifest.json"
    )
    if not manifest_file.is_file():
        raise FileNotFoundError(f"manifest not found: {manifest_file}")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    missing = []
    mismatched = []
    checked = 0
    for row in manifest.get("files", []):
        relative = row.get("path")
        if not relative:
            continue
        target = root / relative
        checked += 1
        if not target.is_file():
            missing.append(relative)
            continue
        actual = paths.sha256_file(target)
        if actual != row.get("sha256"):
            mismatched.append({"path": relative, "expected": row.get("sha256"), "actual": actual})
    listed = {row.get("path") for row in manifest.get("files", [])}
    listed.add(manifest_file.relative_to(root).as_posix())
    extra = [
        row["path"]
        for row in _collect_files(root)
        if row["path"] not in listed
    ]
    return {
        "ok": not missing and not mismatched,
        "manifest": str(manifest_file),
        "output_dir": str(root),
        "checked": checked,
        "missing": missing,
        "mismatched": mismatched,
        "extra": extra,
        "checks": manifest.get("checks"),
    }
