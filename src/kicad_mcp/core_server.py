"""Core MCP profile: a compact, capability-oriented tool surface.

The full legacy tool set stays available in :mod:`kicad_mcp.server`.  Select
this profile with ``KICAD_MCP_PROFILE=core``.  The core profile exposes one
query/edit/validate/build tool per domain plus MCP resources for large data and
prompts for the standard workflows.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.resources import ResourceSecurity

from . import __version__
from . import (
    autoroute,
    backup,
    forward_sync,
    geometry,
    ipc,
    kicad_cli,
    legacy,
    length_audit as length_audit_lib,
    paths,
    pcb_edit,
    routing_diag,
    sch_edit as sch_edit_lib,
)
from .adapters.cache import DEFAULT_CACHE
from .adapters import metrics
from .services import autoroute as autoroute_service
from .services import audit as audit_service
from .services import board as board_service
from .services import design_rules as design_rules_service
from .services import library_sync as library_sync_service
from .services import manufacturing as manufacturing_service
from .services import parts as parts_service
from .services import project as project_service
from .services import review as review_service
from .services import schematic as schematic_service
from .services import stackup as stackup_service
from .services import thermal as thermal_service
from .services import validation as validation_service
from .services import diff as diff_service
from .services import power as power_service

READ_ONLY = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
WRITE = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": False,
}
READ_ONLY_NET = {**READ_ONLY, "openWorldHint": True}
PARTS_DB = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": True,
}

CORE_TOOL_COUNT = len(legacy.CORE_TOOLS)
_CACHE = DEFAULT_CACHE

mcp = FastMCP(
    "kicad",
    instructions=(
        "KiCad MCP core profile: compact board/schematic inspection, validation, "
        "editing, manufacturing release and Freerouting autorouting.\n"
        "Use resources for large data: kicad://project/{path}, kicad://board/{path}, "
        "kicad://schematic/{path}, kicad://netlist/{path}, kicad://drc/{path}, "
        "kicad://erc/{path}, kicad://manufacturing/{dir}.\n"
        "Use tools for actions: board_describe / board_footprint / board_net, "
        "board_validate, sch_describe / sch_component / sch_validate, board_edit / "
        "sch_edit (batch, dry-run, expected_revision, backup), manufacturing_build / "
        "manufacturing_verify, autoroute_plan / autoroute_run / autoroute_compare, "
        "and review_run for a combined review.\n"
        "WIRING RULES: wire T-junctions do not auto-connect (endpoint-to-endpoint "
        "only); same-net crossings do not connect; label anchors must coincide with "
        "a wire endpoint; run sch_validate after wiring.\n"
        "Coordinates: schematic mm with Y down, PCB mm with Y up, footprint rotation "
        "CCW degrees.\n"
        "Reviews are read-only first; present findings and a minimal change plan, "
        "wait for approval, then edit with dry_run=True and expected_revision, one "
        "logical change at a time, re-running the affected checks.\n"
        "autoroute requires confirm=True. Freerouting 2.6.0 and Temurin 25.0.5.1+2+ "
        "are required; run system_info to verify."
    ),
)


mcp.add_middleware(metrics.ToolMetricsMiddleware())


def _resolve(path: str | Path) -> Path:
    return paths.normalize_path(path)


def _require_confirm(confirm: bool, action: str) -> None:
    safe = os.environ.get("KICAD_MCP_SAFE_MODE", "").strip().lower()
    if safe in ("1", "true", "yes") and not confirm:
        raise RuntimeError(f"{action} requires confirm=True in safe mode")


@mcp.tool(annotations=READ_ONLY)
def system_info() -> dict:
    """Return core profile version, tool count, KiCad CLI and autorouter readiness."""
    return {
        "ok": True,
        "profile": "core",
        "version": __version__,
        "tool_count": CORE_TOOL_COUNT,
        "kicad_cli": kicad_cli._version(),
        "autorouter": autoroute.check_autorouter(),
        "cache": _CACHE.stats(),
        "metrics": metrics.summary(),
    }


@mcp.tool(annotations=READ_ONLY)
def system_capabilities() -> dict:
    """List the core tools, resources and workflow prompts."""
    return {
        "ok": True,
        "profile": "core",
        "tools": list(legacy.CORE_TOOLS),
        "resources": [
            "kicad://project/{path}",
            "kicad://board/{path}",
            "kicad://schematic/{path}",
            "kicad://netlist/{path}",
            "kicad://stackup/{path}",
            "kicad://drc/{path}",
            "kicad://erc/{path}",
            "kicad://manufacturing/{dir}",
        ],
        "prompts": [
            "review_board",
            "release_board",
            "autoroute_board",
            "fix_drc",
        ],
        "board_edit_ops": pcb_edit.PCB_EDIT_OPS,
    }


@mcp.tool(annotations=READ_ONLY)
def project_describe(
    pcb_path: str,
    schematic_path: str | None = None,
) -> dict:
    """Describe the PCB and its schematic: revisions, counts, layers and stackup."""
    pcb = _resolve(pcb_path)
    sch = _resolve(schematic_path) if schematic_path else pcb.with_suffix(".kicad_sch")
    return project_service.describe(pcb, sch)


@mcp.tool(annotations=READ_ONLY)
def board_describe(
    pcb_path: str,
    include_footprints: bool = False,
    include_unconnected: bool = True,
    footprint_limit: int = 50,
) -> dict:
    """Describe a board: layers, stackup, netclasses, counts and unconnected pads."""
    return board_service.describe(
        _resolve(pcb_path),
        include_footprints=include_footprints,
        include_unconnected=include_unconnected,
        footprint_limit=footprint_limit,
    )


@mcp.tool(annotations=READ_ONLY)
def board_footprint(pcb_path: str, ref: str) -> dict:
    """Return one placed footprint: pads, nets, fields, bbox and 3D models."""
    return board_service.footprint(_resolve(pcb_path), ref)


@mcp.tool(annotations=READ_ONLY)
def board_net(
    pcb_path: str,
    net: str,
    schematic_path: str | None = None,
    track_limit: int = 200,
) -> dict:
    """Return net connectivity: schematic nodes plus track/via geometry summary."""
    return board_service.net(
        _resolve(pcb_path),
        net,
        schematic_path=schematic_path,
        track_limit=track_limit,
    )


@mcp.tool(annotations=READ_ONLY)
def board_tracks(
    pcb_path: str,
    net: str | None = None,
    layer: str | None = None,
    bbox: list[float] | None = None,
    limit: int = 500,
    offset: int = 0,
) -> dict:
    """List tracks/vias with net, layer or bbox filters and pagination."""
    return board_service.tracks(
        _resolve(pcb_path),
        net=net,
        layer=layer,
        bbox=bbox,
        limit=limit,
        offset=offset,
    )


@mcp.tool(annotations=WRITE)
def render_pcb(
    pcb_path: str,
    output_png: str | None = None,
    width: int = 1280,
    height: int = 720,
    side: str = "top",
    quality: str = "basic",
    background: str | None = None,
    zoom: float | None = None,
    pivot: str | None = None,
    preset: str | None = None,
    pan: str | None = None,
    rotate: str | None = None,
    variant: str | None = None,
    perspective: bool = False,
    floor: bool = False,
    use_board_stackup_colors: bool = False,
    light_top: str | None = None,
    light_bottom: str | None = None,
    light_side: str | None = None,
    light_camera: str | None = None,
    light_side_elevation: float | None = None,
    define_vars: dict[str, str] | None = None,
) -> dict:
    """Render a PCB to PNG via kicad-cli (3D view).

    ``side`` is top/bottom/left/right/front/back. ``pivot`` is the board-centre
    offset in centimetres (``X,Y,Z``) and ``zoom`` scales the camera for close-ups.
    ``pan``/``rotate`` use ``X,Y,Z``; ``perspective``/``floor``/
    ``use_board_stackup_colors`` toggle render modes; ``light_*`` accept
    ``R,G,B`` or a single 0-1 value; ``variant`` renders a design variant.
    """
    return kicad_cli.render_pcb(
        _resolve(pcb_path),
        output_png,
        width,
        height,
        side=side,
        quality=quality,
        background=background,
        zoom=zoom,
        pivot=pivot,
        preset=preset,
        pan=pan,
        rotate=rotate,
        variant=variant,
        perspective=perspective,
        floor=floor,
        use_board_stackup_colors=use_board_stackup_colors,
        light_top=light_top,
        light_bottom=light_bottom,
        light_side=light_side,
        light_camera=light_camera,
        light_side_elevation=light_side_elevation,
        define_vars=define_vars,
    )


@mcp.tool(annotations=WRITE)
def render_schematic(
    schematic_path: str,
    output_path: str | None = None,
    format: str = "svg",
    variant: str | None = None,
    black_and_white: bool = False,
    exclude_drawing_sheet: bool = False,
    theme: str | None = None,
    pages: str | None = None,
    draw_hop_over: bool = False,
) -> dict:
    """Export a schematic to SVG, PDF, DXF or PostScript via kicad-cli.

    SVG/DXF/PS write one file per sheet into an output directory; PDF writes
    one file. ``variant`` selects a design variant, ``pages`` is a comma list
    such as ``"1,3"`` for multi-sheet schematics.
    """
    return kicad_cli.export_schematic_figure(
        _resolve(schematic_path),
        output_path=_resolve(output_path) if output_path else None,
        format=format,
        variant=variant,
        black_and_white=black_and_white,
        exclude_drawing_sheet=exclude_drawing_sheet,
        theme=theme,
        pages=pages,
        draw_hop_over=draw_hop_over,
    )


@mcp.tool(annotations=WRITE)
def import_board(
    input_path: str,
    output_path: str | None = None,
    format: str = "auto",
    report_format: str = "none",
    report_file: str | None = None,
) -> dict:
    """Import a non-KiCad board to ``.kicad_pcb`` (Altium, Eagle, PADS, ...).

    ``format`` is auto, pads, altium, eagle, cadstar, fabmaster, pcad or
    solidworks. The input file is never overwritten; the default output is the
    input path with a ``.kicad_pcb`` suffix. Review the imported board with
    ``board_validate`` before editing.
    """
    return kicad_cli.import_pcb(
        _resolve(input_path),
        output_path=_resolve(output_path) if output_path else None,
        format=format,
        report_format=report_format,
        report_file=_resolve(report_file) if report_file else None,
    )


@mcp.tool(annotations=WRITE)
def upgrade_kicad_file(
    input_path: str,
    kind: str | None = None,
    output_path: str | None = None,
    force: bool = False,
    in_place: bool = False,
    confirm: bool = False,
) -> dict:
    """Upgrade or convert a KiCad file/library to the current format.

    ``kind`` is inferred from the path when omitted: pcb (``.kicad_pcb``), sch
    (``.kicad_sch``), fp (``.kicad_mod``/``.pretty``) or sym (``.kicad_sym``).
    Board/schematic upgrades write an upgraded copy to ``output_path`` (or use
    ``in_place=True`` with a backup and confirm). Footprint/symbol upgrades
    accept legacy and non-KiCad formats (Altium, Eagle, EasyEDA, ...) and
    always require ``output_path``.
    """
    if in_place:
        _require_confirm(confirm, "upgrade_kicad_file")
    return kicad_cli.upgrade_file(
        _resolve(input_path),
        kind=kind,
        output_path=_resolve(output_path) if output_path else None,
        force=force,
        in_place=in_place,
    )


@mcp.tool(annotations=WRITE)
def run_jobset(
    project_file: str,
    job_file: str | None = None,
    output: str | None = None,
    stop_on_error: bool = False,
) -> dict:
    """Run a KiCad jobset (``.kicad_jobset``) against a project file.

    ``output`` selects one destination by description or ID; omit it to run
    every destination. Output files are written by KiCad according to the
    jobset definition.
    """
    return kicad_cli.run_jobset(
        _resolve(project_file),
        job_file=_resolve(job_file) if job_file else None,
        output=output,
        stop_on_error=stop_on_error,
    )


@mcp.tool(annotations=WRITE)
def board_edit(
    pcb_path: str,
    operations: list[dict],
    dry_run: bool = False,
    backup: bool = True,
    expected_revision: str | None = None,
    refill: bool = False,
    verify: bool = False,
    schematic_path: str | None = None,
) -> dict:
    """Apply PCB operations in one transaction (dry-run, revision guard, backup).

    With ``verify=True`` a compact board_validate summary is returned in
    ``post_validation`` after commit; ``refill=True`` refills copper zones
    after the edit. Supported operation ``kind`` values (full descriptions in
    ``system_capabilities()["board_edit_ops"]``): add_tracks, add_arc_track,
    add_via (through/blind/buried/micro, optional backdrill), delete_tracks,
    trim_track, set_track, set_track_width, widen_net, clear_routing,
    set_via_size, resize_via_uuid, set_pad_net, set_pad_properties (size,
    shape, drill, mask/paste margins, post_machining), set_pads_zone_connection,
    place_footprint, replace_footprint, replace_footprints, delete_footprint,
    move_footprint, move_footprints, snap_footprints_to_grid,
    set_footprint_value, set_footprint_fields, set_footprint_fields_style,
    move_footprint_silk, set_ref_visible, set_footprint_attributes,
    set_footprint_lib_id, place_fiducial, add_mounting_hole, set_board_outline,
    add_graphic, add_board_text (alias add_text), update_text, move_board_text,
    delete_board_text (alias delete_text), set_zone_connection, add_zone,
    set_zone_priority, edit_zone_polygon, delete_zone, delete_zone_uuid,
    remove_islands, add_keepout, add_keepout_circle, refill,
    predict_width_impact, replicate_channel.
    """
    return pcb_edit.pcb_batch(
        _resolve(pcb_path),
        operations,
        dry_run=dry_run,
        backup=backup,
        expected_revision=expected_revision,
        refill=refill,
        verify=verify,
        schematic_path=_resolve(schematic_path) if schematic_path else None,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("board_validate")
def board_validate(
    pcb_path: str,
    schematic_path: str | None = None,
    include_items: bool = False,
    min_edge_clearance_mm: float | None = None,
    gnd_net: str = "GND",
    drc_severities: str = "project",
    edge_clearance_ignore_refs: list[str] | None = None,
    project_path: str | None = None,
    baseline_drc_report: str | None = None,
) -> dict:
    """Run DRC, mechanical, silk, GND-island, sliver, keepout and duplicate checks.

    ``drc_severities="project"`` (default) honours the project's own exclusions;
    ``"all"`` adds the suppressed items and reports a much larger count.
    ``edge_clearance_ignore_refs`` lists footprints whose edge overhang is
    intended (connectors/switches are classified automatically). ``project_path``
    can point to a .kicad_pro (or its folder) when the board is a copy without
    its sidecar; missing project rules are reported in ``summary.warnings``.
    ``baseline_drc_report`` compares DRC violations with a previous report JSON.
    """
    return validation_service.board_validate(
        _resolve(pcb_path),
        _resolve(schematic_path) if schematic_path else None,
        include_items=include_items,
        min_edge_clearance_mm=min_edge_clearance_mm,
        gnd_net=gnd_net,
        drc_severities=drc_severities,
        edge_clearance_ignore_refs=edge_clearance_ignore_refs,
        project_path=project_path,
        baseline_drc_report=baseline_drc_report,
    )


@mcp.tool(annotations=READ_ONLY)
def board_stats(pcb_path: str) -> dict:
    """Per-layer copper usage, width histogram, via sizes, zones and counts.

    Fills the gap where ``board_describe`` returned null for track/via/zone
    counts and there was no way to see how much copper each layer carries.
    """
    return audit_service.board_stats(_resolve(pcb_path))


@mcp.tool(annotations=READ_ONLY)
def net_width_audit(pcb_path: str, tolerance_mm: float = 0.01) -> dict:
    """List segments thinner than their net class width.

    Clearance-only DRC does not report a 0.1 mm neck on a 1.0 mm power net, so a
    router that necks down to the global minimum can ship an electrically
    unsafe board. This check finds those segments with coordinates.
    """
    return audit_service.net_width_audit(_resolve(pcb_path), tolerance_mm=tolerance_mm)


@mcp.tool(annotations=READ_ONLY)
def netlist_compare(schematic_path: str, pcb_path: str) -> dict:
    """Compare schematic netlist nodes against the pads placed on the board.

    Normalises the ``/`` prefix and ignores ``unconnected-(...)`` pseudo nets so
    only real net mismatches are reported.
    """
    return audit_service.netlist_compare(
        _resolve(schematic_path),
        _resolve(pcb_path),
    )


@mcp.tool(annotations=WRITE)
def autoroute_export_dsn(pcb_path: str, dsn_path: str | None = None) -> dict:
    """Export a Specctra DSN without running the router.

    Use this when the DSN must be inspected or edited first (for example to mark
    an inner layer as ``(type power)`` so the router keeps it as a plane).
    """
    pcb = _resolve(pcb_path)
    target = _resolve(dsn_path) if dsn_path else pcb.with_suffix(".dsn")
    return pcb_edit.export_dsn(pcb, target)


@mcp.tool(annotations=WRITE)
def autoroute_import_ses(
    pcb_path: str,
    ses_path: str,
    refill: bool = True,
    backup: bool = True,
    confirm: bool = False,
) -> dict:
    """Import a Specctra SES produced elsewhere, then optionally refill zones.

    Pairs with ``autoroute_export_dsn`` so an externally routed or hand-edited
    result can be brought back without re-running Freerouting.
    """
    _require_confirm(confirm, "autoroute_import_ses")
    pcb = _resolve(pcb_path)
    ses = _resolve(ses_path)
    imported = pcb_edit.import_ses(pcb, ses, backup=backup)
    result = {"ok": bool(imported.get("ok", True)), "import": imported}
    if refill:
        try:
            result["refill"] = pcb_edit.refill_zones(pcb, backup=backup)
        except Exception as exc:  # noqa: BLE001 - surfaced to the caller
            result["refill"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    return result


@mcp.tool(annotations=READ_ONLY)
def find_free_area(
    pcb_path: str,
    width_mm: float,
    height_mm: float,
    layer: str = "F.Cu",
    clearance_mm: float = 0.2,
    edge_clearance_mm: float | None = None,
    step_mm: float = 0.5,
    x_range: list[float] | None = None,
    y_range: list[float] | None = None,
    limit: int = 20,
) -> dict:
    """Find rectangular free areas on one layer (pads, tracks, vias, courtyards, keepouts)."""
    return geometry.find_free_area(
        _resolve(pcb_path),
        width_mm=width_mm,
        height_mm=height_mm,
        layer=layer,
        clearance_mm=clearance_mm,
        edge_clearance_mm=edge_clearance_mm,
        step_mm=step_mm,
        x_range=x_range,
        y_range=y_range,
        limit=limit,
    )


@mcp.tool(annotations=READ_ONLY)
def find_via(
    pcb_path: str,
    net: str,
    x_range: list[float],
    y_range: list[float],
    diameter_mm: float = 0.6,
    drill_mm: float = 0.3,
    clearance_mm: float = 0.2,
    hole_clearance_mm: float = 0.2,
    edge_clearance_mm: float | None = None,
    step_mm: float = 0.5,
    near_mm: list[float] | None = None,
    limit: int = 20,
    same_net_clearance_mm: float = 0.0,
) -> dict:
    """Find legal through-via positions for a net inside a region.

    Honours per-layer clearance to other nets, hole-to-hole spacing, board-edge
    and keepout rules. Same-net copper is ignored (so via-in-pad positions are
    returned); set ``same_net_clearance_mm`` to also keep clear of the net's own
    pads and vias.
    """
    return geometry.find_via(
        _resolve(pcb_path),
        net=net,
        x_range=x_range,
        y_range=y_range,
        diameter_mm=diameter_mm,
        drill_mm=drill_mm,
        clearance_mm=clearance_mm,
        hole_clearance_mm=hole_clearance_mm,
        edge_clearance_mm=edge_clearance_mm,
        step_mm=step_mm,
        near_mm=near_mm,
        limit=limit,
        same_net_clearance_mm=same_net_clearance_mm,
    )


@mcp.tool(annotations=READ_ONLY)
def find_route(
    pcb_path: str,
    net: str,
    layer: str,
    start_mm: list[float],
    end_mm: list[float],
    width_mm: float = 0.15,
    clearance_mm: float = 0.2,
    edge_clearance_mm: float | None = None,
    grid_mm: float = 0.5,
    margin_mm: float = 5.0,
    max_nodes: int = 20000,
) -> dict:
    """Find a legal single-layer track path between two points."""
    return geometry.find_route(
        _resolve(pcb_path),
        net=net,
        layer=layer,
        start_mm=start_mm,
        end_mm=end_mm,
        width_mm=width_mm,
        clearance_mm=clearance_mm,
        edge_clearance_mm=edge_clearance_mm,
        grid_mm=grid_mm,
        margin_mm=margin_mm,
        max_nodes=max_nodes,
    )


@mcp.tool(annotations=READ_ONLY)
def sch_describe(schematic_path: str, include_components: bool = True) -> dict:
    """Describe a schematic: title, stats, components and label counts."""
    return schematic_service.describe(
        _resolve(schematic_path), include_components=include_components
    )


@mcp.tool(annotations=READ_ONLY)
def sch_component(schematic_path: str, ref: str) -> dict:
    """Return one schematic component with its placed pin sheet positions."""
    return schematic_service.component(_resolve(schematic_path), ref)


@mcp.tool(annotations=WRITE)
def sch_edit(
    schematic_path: str,
    operations: list[dict],
    dry_run: bool = False,
    backup: bool = True,
    expected_revision: str | None = None,
) -> dict:
    """Apply schematic operations in one transaction (dry-run, revision guard)."""
    return sch_edit_lib.sch_batch(
        _resolve(schematic_path),
        operations,
        dry_run=dry_run,
        backup=backup,
        expected_revision=expected_revision,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("sch_validate")
def sch_validate(schematic_path: str, include_items: bool = False) -> dict:
    """Run ERC and schematic connectivity checks."""
    return schematic_service.validate(
        _resolve(schematic_path), include_items=include_items
    )


@mcp.tool(annotations=WRITE)
@metrics.track("manufacturing_build")
def manufacturing_build(
    pcb_path: str,
    schematic_path: str | None = None,
    output_dir: str | None = None,
    profile: str = "generic",
    include_step: bool = True,
    include_pdf: bool = True,
    include_bom: bool = True,
    include_cpl: bool = True,
    refill_first: bool = False,
    verify_after_build: bool = False,
    variant: str | None = None,
    include_ipc2581: bool = False,
    include_odb: bool = False,
    include_ipcd356: bool = False,
    include_svg: bool = False,
    include_dxf: bool = False,
    confirm: bool = False,
) -> dict:
    """Build a coherent manufacturing package and a zip of the output directory.

    Set ``verify_after_build`` to run the manifest/CPL verification in the same
    call instead of a second round trip. ``variant`` passes ``--variant`` to
    kicad-cli for variant-aware outputs. Optional outputs: ``include_ipc2581``,
    ``include_odb``, ``include_ipcd356``, ``include_svg`` and ``include_dxf``.
    """
    _require_confirm(confirm, "manufacturing_build")
    return manufacturing_service.build(
        _resolve(pcb_path),
        schematic_path=_resolve(schematic_path) if schematic_path else None,
        output_dir=_resolve(output_dir) if output_dir else None,
        profile=profile,
        include_step=include_step,
        include_pdf=include_pdf,
        include_bom=include_bom,
        include_cpl=include_cpl,
        refill_first=refill_first,
        verify_after_build=verify_after_build,
        variant=variant,
        include_ipc2581=include_ipc2581,
        include_odb=include_odb,
        include_ipcd356=include_ipcd356,
        include_svg=include_svg,
        include_dxf=include_dxf,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("manufacturing_verify")
def manufacturing_verify(
    pcb_path: str,
    output_dir: str,
    schematic_path: str | None = None,
    manifest_path: str | None = None,
    cpl_path: str | None = None,
    bom_path: str | None = None,
    fabricator: str = "jlcpcb",
) -> dict:
    """Verify a manufacturing package against its manifest, CPL/BOM and DFM rules.

    Returns a ``dfm`` block with fabricator-specific via drill/pad issues (for
    example JLCPCB 0.20/0.40 mm requiring a paid 4-Wire Kelvin Test), matching
    via UUIDs and the recommended diameter. ``fabricator`` defaults to
    ``"jlcpcb"``; unsupported names are reported with ``supported=false``.
    """
    return manufacturing_service.verify(
        _resolve(pcb_path),
        _resolve(output_dir),
        schematic_path=_resolve(schematic_path) if schematic_path else None,
        manifest_path=_resolve(manifest_path) if manifest_path else None,
        cpl_path=_resolve(cpl_path) if cpl_path else None,
        bom_path=_resolve(bom_path) if bom_path else None,
        fabricator=fabricator,
    )


@mcp.tool(annotations=WRITE)
@metrics.track("manufacturing_repack")
def manufacturing_repack(
    pcb_path: str,
    output_dir: str,
    manifest_path: str | None = None,
    confirm: bool = False,
) -> dict:
    """Refresh manifest hashes and the manufacturing zip after manual edits."""
    _require_confirm(confirm, "manufacturing_repack")
    return manufacturing_service.repack(
        _resolve(pcb_path),
        _resolve(output_dir),
        manifest_path=_resolve(manifest_path) if manifest_path else None,
    )


@mcp.tool(annotations=WRITE)
@metrics.track("manufacturing_release")
def manufacturing_release(
    pcb_path: str,
    schematic_path: str | None = None,
    output_dir: str | None = None,
    profile: str = "generic",
    include_step: bool = True,
    include_pdf: bool = True,
    include_bom: bool = True,
    include_cpl: bool = True,
    refill_first: bool = False,
    cpl_path: str | None = None,
    bom_path: str | None = None,
    fabricator: str = "jlcpcb",
    variant: str | None = None,
    include_ipc2581: bool = False,
    include_odb: bool = False,
    include_ipcd356: bool = False,
    include_svg: bool = False,
    include_dxf: bool = False,
    confirm: bool = False,
) -> dict:
    """Build and verify a manufacturing release package in one call."""
    _require_confirm(confirm, "manufacturing_release")
    return manufacturing_service.release(
        _resolve(pcb_path),
        schematic_path=_resolve(schematic_path) if schematic_path else None,
        output_dir=_resolve(output_dir) if output_dir else None,
        profile=profile,
        include_step=include_step,
        include_pdf=include_pdf,
        include_bom=include_bom,
        include_cpl=include_cpl,
        refill_first=refill_first,
        cpl_path=_resolve(cpl_path) if cpl_path else None,
        bom_path=_resolve(bom_path) if bom_path else None,
        fabricator=fabricator,
        variant=variant,
        include_ipc2581=include_ipc2581,
        include_odb=include_odb,
        include_ipcd356=include_ipcd356,
        include_svg=include_svg,
        include_dxf=include_dxf,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("autoroute_plan")
def autoroute_plan(
    pcb_path: str,
    passes: int = 100,
    use_project_rules: bool = True,
    ignore_net_classes: list[str] | None = None,
    priority_net_classes: list[str] | None = None,
    via_costs: int | None = None,
    plane_nets: list[str] | None = None,
    optimizer_patience: str | None = "balanced",
    layer_roles: dict[str, str] | None = None,
) -> dict:
    """Export a DSN and return the Freerouting inputs/settings without running.

    ``layer_roles`` (for example ``{"In1.Cu": "power"}``) marks layers as planes
    in the exported DSN so the router does not route signals through them.
    """
    return autoroute_service.plan(
        _resolve(pcb_path),
        passes=passes,
        use_project_rules=use_project_rules,
        ignore_net_classes=ignore_net_classes,
        priority_net_classes=priority_net_classes,
        via_costs=via_costs,
        plane_nets=plane_nets,
        optimizer_patience=optimizer_patience,
        layer_roles=layer_roles,
    )


@mcp.tool(annotations=WRITE)
@metrics.track("autoroute_run")
def autoroute_run(
    pcb_path: str,
    passes: int = 100,
    timeout_seconds: float = 600.0,
    use_project_rules: bool = True,
    ignore_net_classes: list[str] | None = None,
    priority_net_classes: list[str] | None = None,
    via_costs: int | None = None,
    plane_via_costs: int | None = None,
    plane_nets: list[str] | None = None,
    optimizer_enabled: bool = True,
    optimizer_patience: str | None = "balanced",
    optimizer_max_passes: int | None = None,
    optimizer_improvement_threshold: float | None = None,
    optimizer_via_nudge: bool = False,
    plane_as_priority: bool = False,
    plane_share_gap_um: int | None = None,
    stagnation_pass_limit: int | None = None,
    max_threads: int | None = None,
    seed: int | None = None,
    refill: bool = True,
    backup: bool = True,
    layer_roles: dict[str, str] | None = None,
    confirm: bool = False,
) -> dict:
    """Run Freerouting 2.6.0 with project rules and import/refill the result.

    ``layer_roles`` marks layers as planes in the exported DSN (see
    ``autoroute_plan``). A route that never converges raises a timeout error with
    the router's last output instead of a bare command dump.
    """
    _require_confirm(confirm, "autoroute_run")
    return autoroute_service.run(
        _resolve(pcb_path),
        passes=passes,
        timeout_seconds=timeout_seconds,
        backup=backup,
        use_project_rules=use_project_rules,
        ignore_net_classes=ignore_net_classes,
        priority_net_classes=priority_net_classes,
        via_costs=via_costs,
        plane_via_costs=plane_via_costs,
        plane_nets=plane_nets,
        optimizer_enabled=optimizer_enabled,
        optimizer_patience=optimizer_patience,
        optimizer_max_passes=optimizer_max_passes,
        optimizer_improvement_threshold=optimizer_improvement_threshold,
        optimizer_via_nudge=optimizer_via_nudge,
        plane_as_priority=plane_as_priority,
        plane_share_gap_um=plane_share_gap_um,
        stagnation_pass_limit=stagnation_pass_limit,
        max_threads=max_threads,
        seed=seed,
        refill=refill,
        layer_roles=layer_roles,
    )


@mcp.tool(annotations=READ_ONLY)
def autoroute_compare(result_json_paths: list[str]) -> dict:
    """Compare Freerouting result JSON manifests (score, vias, length, incomplete)."""
    return autoroute_service.compare(result_json_paths)


@mcp.tool(annotations=READ_ONLY)
@metrics.track("review_run")
def review_run(
    pcb_path: str,
    schematic_path: str | None = None,
    manufacturing_dir: str | None = None,
    include_items: bool = False,
    report_dir: str | None = None,
    fabricator: str = "jlcpcb",
) -> dict:
    """Run a combined board/schematic/manufacturing/DFM review and return a status."""
    pcb = _resolve(pcb_path)
    sch = _resolve(schematic_path) if schematic_path else pcb.with_suffix(".kicad_sch")
    return review_service.run(
        pcb,
        sch,
        manufacturing_dir=manufacturing_dir,
        include_items=include_items,
        report_dir=report_dir,
        fabricator=fabricator,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("project_diff")
def project_diff(
    old_pcb_path: str,
    new_pcb_path: str,
    old_schematic_path: str | None = None,
    new_schematic_path: str | None = None,
) -> dict:
    """Compare two PCB revisions and optional schematic netlists."""
    return diff_service.diff_projects(
        _resolve(old_pcb_path),
        _resolve(new_pcb_path),
        _resolve(old_schematic_path) if old_schematic_path else None,
        _resolve(new_schematic_path) if new_schematic_path else None,
    )


@mcp.tool(annotations=READ_ONLY_NET)
def parts_search(
    query: str = "",
    site: str = "digikey",
    limit: int = 10,
    code: str | None = None,
    retries: int = 1,
    package: str | None = None,
    category: str | None = None,
    resistance: float | str | None = None,
    capacitance: float | str | None = None,
    inductance: float | str | None = None,
    tolerance_pct: float | str | None = None,
    power_w: float | str | None = None,
    voltage_v: float | str | None = None,
    current_a: float | str | None = None,
    mpn: str | None = None,
    basic_only: bool = False,
    prefer_basic: bool = True,
) -> dict:
    """Search DigiKey Korea, IC Mart or LCSC (site='all' queries every site).

    ``code`` performs an exact LCSC product lookup (for example ``C138714``).
    Each result carries ``status``: ``ok``, ``no_results`` or ``error``; a
    backend failure is never reported as an empty search. Optional parametric
    filters (``package``, ``category``, ``resistance``, ``capacitance``,
    ``inductance``, ``tolerance_pct``, ``power_w``, ``voltage_v``,
    ``current_a``, ``mpn``) are verified against candidate descriptions so
    unrelated parts are excluded. ``basic_only`` filters LCSC results to
    JLCPCB Basic parts stored in the local SQLite parts DB; ``prefer_basic``
    puts Basic parts first. Populate the DB with
    ``parts_db(action="sync_basic")`` first; otherwise a
    ``basic_filter_unavailable`` warning is returned.
    """
    return parts_service.search(
        query,
        site=site,
        limit=limit,
        code=code,
        retries=retries,
        package=package,
        category=category,
        resistance=resistance,
        capacitance=capacitance,
        inductance=inductance,
        tolerance_pct=tolerance_pct,
        power_w=power_w,
        voltage_v=voltage_v,
        current_a=current_a,
        mpn=mpn,
        basic_only=basic_only,
        prefer_basic=prefer_basic,
    )


@mcp.tool(annotations=PARTS_DB)
def parts_db(
    action: str = "status",
    path: str = "",
    project: str | None = None,
    lcsc_code: str | None = None,
    codes: list[str] | None = None,
    refs: str = "",
    value: str = "",
    footprint: str = "",
    qty: int = 1,
    query: str = "",
    db_path: str | None = None,
    package: str | None = None,
    category: str | None = None,
    resistance: float | str | None = None,
    capacitance: float | str | None = None,
    inductance: float | str | None = None,
    tolerance_pct: float | str | None = None,
    power_w: float | str | None = None,
    voltage_v: float | str | None = None,
    current_a: float | str | None = None,
    mpn: str | None = None,
    basic_only: bool = False,
    in_stock: bool = False,
    min_stock: int = 0,
    used_only: bool = False,
    limit: int = 20,
    refresh: bool = False,
) -> dict:
    """Persistent SQLite parts library for JLCPCB/LCSC and project usage.

    Actions:
    - ``status``: database path, counts (Basic/Extended/Unknown), usage and
      last sync timestamps.
    - ``sync_basic``: fetch all active JLCPCB Basic parts and upsert them
      (network, ~351 parts).
    - ``import_bom``: import a BOM CSV (``path``) and record per-project usage;
      accepts Refs/Designator, LCSC Part/LCSC Part #/Supplier Part, Value,
      Footprint, Qty columns. ``refresh=True`` also fetches current JLCPCB and
      LCSC metadata for every unique code.
    - ``record``: record one part use (``lcsc_code``, ``project``, refs/value/
      footprint/qty); ``refresh=True`` fetches current metadata.
    - ``refresh``: refresh one code (``lcsc_code``) or a list (``codes``) from
      JLCPCB and LCSC; missing LCSC retail listings do not erase JLCPCB data.
    - ``search``: offline search with the same parametric filters as
      ``parts_search`` plus ``basic_only``, ``in_stock``, ``min_stock``,
      ``used_only`` and ``project``; results are ranked Basic first, then
      stock and usage.
    - ``get``: one part with price tiers, parameters and usage history.

    The default database is ``data/parts.sqlite3`` in a source checkout or
    the platform user data directory for installed packages; override with
    ``KICAD_MCP_PARTS_DB`` or ``db_path``.
    """
    return parts_service.database(
        action=action,
        path=path,
        project=project,
        lcsc_code=lcsc_code,
        codes=codes,
        refs=refs,
        value=value,
        footprint=footprint,
        qty=qty,
        query=query,
        db_path=db_path,
        package=package,
        category=category,
        resistance=resistance,
        capacitance=capacitance,
        inductance=inductance,
        tolerance_pct=tolerance_pct,
        power_w=power_w,
        voltage_v=voltage_v,
        current_a=current_a,
        mpn=mpn,
        basic_only=basic_only,
        in_stock=in_stock,
        min_stock=min_stock,
        used_only=used_only,
        limit=limit,
        refresh=refresh,
    )


@mcp.tool(annotations=READ_ONLY)
def parts_bom(
    action: str = "validate",
    path: str = "",
    output_path: str | None = None,
    limit: int = 100,
    verify_details: bool = False,
) -> dict:
    """Validate/enrich/check orderability of a BOM.

    ``validate`` reads a BOM CSV; ``enrich`` and ``orderability`` take a
    schematic path and return an enriched BOM or LCSC sourcing report.
    ``jlc`` writes the JLCPCB upload format (Comment/Designator/Footprint/LCSC)
    with designator ranges expanded. ``verify_details=True`` additionally
    checks the selected passive parts against the LCSC product detail
    parameters (slower; cached per code).
    """
    return parts_service.bom(
        action=action,
        path=path,
        output_path=output_path,
        limit=limit,
        verify_details=verify_details,
    )


@mcp.tool(annotations=READ_ONLY)
@metrics.track("power_analyze")
def power_analyze(
    pcb_path: str,
    requirements: list[dict],
    default_copper_oz: float = 1.0,
    default_temp_rise_c: float = 10.0,
    include_zones: bool = True,
    via_plating_um: float = 25.0,
) -> dict:
    """IPC-2221 width/voltage-drop check for power nets.

    Each requirement is ``{net, current_a, copper_oz?, temp_rise_c?,
    max_drop_mv?, external?}``.  With ``include_zones`` the zone pour's
    ``min_thickness`` is used as the width bottleneck and via-barrel ampacity
    is reported.
    """
    return power_service.analyze_power(
        _resolve(pcb_path),
        requirements,
        default_copper_oz=default_copper_oz,
        default_temp_rise_c=default_temp_rise_c,
        include_zones=include_zones,
        via_plating_um=via_plating_um,
    )


@mcp.tool(annotations=READ_ONLY)
def stackup_analyze(
    pcb_path: str,
    targets: list[dict] | None = None,
    default_er: float = 4.5,
    tolerance_pct: float = 10.0,
) -> dict:
    """Estimate microstrip/stripline impedance from the board stackup.

    Each target is ``{net, layer, target_ohm, width_mm?, gap_mm?,
    differential?, tolerance_pct?}``.  Without ``width_mm`` the actual track
    widths on the net/layer are measured.
    """
    return stackup_service.analyze_stackup(
        _resolve(pcb_path),
        targets=targets,
        default_er=default_er,
        tolerance_pct=tolerance_pct,
    )


@mcp.tool(annotations=READ_ONLY)
def thermal_via_analyze(
    pcb_path: str,
    ref: str,
    pad: str | None = None,
    target_theta_c_per_w: float | None = None,
    plating_um: float = 25.0,
    search_margin_mm: float = 0.5,
) -> dict:
    """Inspect vias in/near a footprint pad and estimate the thermal path.

    ``pad`` defaults to the largest pad on the footprint.  The estimate is
    plated-barrel conduction only (no spreading/dielectric/convection).
    """
    return thermal_service.analyze_thermal_via(
        _resolve(pcb_path),
        ref=ref,
        pad=pad,
        target_theta_c_per_w=target_theta_c_per_w,
        plating_um=plating_um,
        search_margin_mm=search_margin_mm,
    )


@mcp.tool(annotations=READ_ONLY)
def library_sync(
    pcb_path: str,
    refs: list[str] | None = None,
    check_pads: bool = True,
    check_attr: bool = True,
    check_models: bool = True,
    include_details: bool = False,
) -> dict:
    """Compare board footprints with their library definitions.

    Checks pad count/numbers/types/shapes/sizes/layers, SMD/through-hole
    flags and 3D model references.  Board-level overrides are ignored.
    """
    return library_sync_service.library_sync(
        _resolve(pcb_path),
        refs=refs,
        check_pads=check_pads,
        check_attr=check_attr,
        check_models=check_models,
        include_details=include_details,
    )


@mcp.tool(annotations=READ_ONLY)
def drc_fix_plan(
    pcb_path: str,
    schematic_path: str | None = None,
) -> dict:
    """Group DRC/mechanical/silk/island findings and suggest the next tool."""
    return validation_service.drc_fix_plan(
        _resolve(pcb_path),
        _resolve(schematic_path) if schematic_path else None,
    )


@mcp.tool(annotations=READ_ONLY)
def routing_diagnose(
    action: str = "explain_unconnected",
    pcb_path: str = "",
    schematic_path: str = "",
    ref: str = "",
    pad: str = "",
    net: str = "GND",
    x: float = 0.0,
    y: float = 0.0,
    radius_mm: float = 0.5,
    min_gap_mm: float = 0.01,
    max_alternatives: int = 5,
) -> dict:
    """Diagnose wiring and copper connectivity problems.

    Actions:
    - ``explain_unconnected`` (default): for ``pcb_path`` pad ``ref``/``pad``,
      return the nearest same-net copper, obstacles and a connection hint.
    - ``find_near_miss``: for ``schematic_path`` report wire/label endpoints
      near ``x``/``y`` that almost connect within ``radius_mm``.
    - ``suggest_stitching_vias``: list isolated ``net`` islands on ``pcb_path``
      with stitching guidance.
    """
    name = str(action or "").strip().lower()
    if name == "explain_unconnected":
        if not pcb_path or not ref or not pad:
            raise ValueError("explain_unconnected requires pcb_path, ref and pad")
        result = routing_diag.explain_unconnected(
            _resolve(pcb_path), ref, str(pad), max_alternatives=max_alternatives
        )
    elif name == "find_near_miss":
        if not schematic_path:
            raise ValueError("find_near_miss requires schematic_path")
        result = routing_diag.find_near_miss(
            _resolve(schematic_path), x, y, radius_mm, min_gap_mm
        )
    elif name == "suggest_stitching_vias":
        if not pcb_path:
            raise ValueError("suggest_stitching_vias requires pcb_path")
        result = routing_diag.suggest_stitching_vias(
            _resolve(pcb_path), net=net, max_suggestions=max_alternatives
        )
    else:
        raise ValueError(
            "unknown action: {} (use explain_unconnected, find_near_miss or "
            "suggest_stitching_vias)".format(action)
        )
    return {"ok": True, "action": name, "result": result}


@mcp.tool(annotations=WRITE)
def backup_manage(
    action: str = "list",
    file_path: str = "",
    backup_path: str | None = None,
    confirm: bool = False,
    expected_revision: str | None = None,
) -> dict:
    """List design-file backups or restore one after validation.

    Actions: ``list`` ranks backups newest first with size, SHA-256 prefix,
    parenthesis balance and inferred operation; ``restore`` verifies the backup
    balance, preserves the current file as ``.pre_restore_*`` and restores the
    explicit ``backup_path`` or the latest valid backup.
    """
    if not file_path:
        raise ValueError("file_path is required")
    target = _resolve(file_path)
    name = str(action or "").strip().lower()
    if name == "list":
        return {"ok": True, "action": "list", **backup.list_backups(target)}
    if name == "restore":
        _require_confirm(confirm, "backup_manage")
        if expected_revision and not paths.revision_matches(target, expected_revision):
            raise RuntimeError(
                "revision mismatch: file changed since it was read "
                f"(expected {expected_revision})"
            )
        restored = backup.restore_backup(
            target,
            backup_path=_resolve(backup_path) if backup_path else None,
        )
        return {"ok": True, "action": "restore", **restored}
    raise ValueError("unknown action: {} (use list or restore)".format(action))


@mcp.tool(annotations=READ_ONLY)
def length_audit(
    pcb_path: str,
    nets: list[str] | None = None,
    targets: dict | None = None,
    diff_pairs: bool = True,
    parse_custom_rules: bool = True,
    include_arcs: bool = True,
    limit: int = 100,
) -> dict:
    """Audit routed net lengths, differential-pair skew and length targets.

    Sums straight segments and arcs per net; via barrel length is estimated
    from the stackup (centre-to-centre of the via's outer copper layers).
    Differential pairs are detected from ``+``/``-`` or ``P``/``N`` suffixes.
    ``targets`` maps a net or pair base to a target mm value or
    ``{target_mm, tolerance_mm, min_mm, max_mm}``. Simple ``length``
    constraints in the project ``.kicad_dru`` (single net or single netclass
    conditions) are also evaluated; compound conditions are reported as not
    applied. Read-only.
    """
    return length_audit_lib.analyze(
        _resolve(pcb_path),
        nets=nets,
        targets=targets,
        diff_pairs=diff_pairs,
        parse_custom_rules=parse_custom_rules,
        include_arcs=include_arcs,
        limit=limit,
    )


@mcp.tool(annotations=WRITE)
def design_rules(
    pcb_path: str,
    action: str = "describe",
    netclass: str | None = None,
    fields: dict | None = None,
    patterns: list[dict] | None = None,
    assignments: dict | None = None,
    rules: dict | None = None,
    severities: dict | None = None,
    custom_rules: str | None = None,
    custom_rules_mode: str = "replace",
    dry_run: bool = False,
    backup: bool = True,
    expected_revision: str | None = None,
) -> dict:
    """Read or update project design rules (``.kicad_pro`` / ``.kicad_dru``).

    Actions:
    - ``describe``: board constraints, netclasses, netclass patterns and
      explicit assignments, DRC severities and custom-rule text.
    - ``set_netclass``: create/update ``netclass`` with ``fields`` (clearance,
      track_width, via_diameter, via_drill, diff_pair_width, diff_pair_gap,
      diff_pair_via_gap, microvia_diameter, microvia_drill, priority,
      tuning_profile, bus_width, wire_width, line_style).
    - ``assign_nets``: ``patterns=[{netclass, pattern}]`` and/or explicit
      ``assignments={net: netclass}`` (empty or ``Default`` removes the entry).
    - ``set_constraints``: ``rules`` such as min_clearance, min_track_width,
      min_via_diameter, min_via_annular_width, min_through_hole_diameter,
      min_hole_clearance, min_hole_to_hole, min_copper_edge_clearance,
      min_silk_clearance, min_text_height, min_text_thickness, max_error,
      allow_blind_buried_vias, allow_microvias, use_height_for_length_calcs.
    - ``set_severities``: ``severities={rule_type: error|warning|ignore}``.
    - ``set_custom_rules``: replace or append (``custom_rules_mode``) the
      ``.kicad_dru`` text after a parenthesis-balance check.

    ``expected_revision`` checks the ``.kicad_pro`` revision (``describe``
    returns it). Writes honour ``dry_run``, ``backup`` and file locking.
    """
    if str(action or "").strip().lower() == "describe":
        return design_rules_service.describe(_resolve(pcb_path))
    return design_rules_service.update(
        _resolve(pcb_path),
        action,
        netclass=netclass,
        fields=fields,
        patterns=patterns,
        assignments=assignments,
        rules=rules,
        severities=severities,
        custom_rules=custom_rules,
        custom_rules_mode=custom_rules_mode,
        dry_run=dry_run,
        backup=backup,
        expected_revision=expected_revision,
    )


@mcp.tool(annotations=WRITE)
def footprint_sync(
    pcb_path: str,
    action: str = "compare",
    refs: list[str] | None = None,
    dry_run: bool = True,
    backup: bool = True,
    expected_revision: str | None = None,
    confirm: bool = False,
) -> dict:
    """Compare board footprints with the library or update them from the library.

    ``action="compare"`` runs the read-only structural comparison (pads, type
    flags, 3D model refs). ``action="update"`` replaces every out-of-sync
    resolved footprint with its library definition in one transaction, keeping
    position, orientation, layer, value and pad nets. ``dry_run=True`` (default)
    only reports the planned replacements; set ``dry_run=False`` to apply.
    """
    name = str(action or "").strip().lower()
    pcb = _resolve(pcb_path)
    if name == "compare":
        return library_sync_service.library_sync(pcb, refs=refs)
    if name == "update":
        if not dry_run:
            _require_confirm(confirm, "footprint_sync")
        return library_sync_service.update_from_library(
            pcb,
            refs=refs,
            dry_run=dry_run,
            backup=backup,
            expected_revision=expected_revision,
        )
    raise ValueError("unknown action: {} (use compare or update)".format(action))


@mcp.tool(annotations=WRITE)
def sync_from_schematic(
    pcb_path: str,
    schematic_path: str | None = None,
    dry_run: bool = True,
    place_missing: bool = True,
    update_values: bool = False,
    spacing_mm: float = 10.0,
    backup: bool = True,
    expected_revision: str | None = None,
    confirm: bool = False,
) -> dict:
    """Forward-annotate board footprints and pad nets from the schematic netlist.

    Plans: footprints missing on the board are placed in a temporary grid above
    the board (``place_missing``), changed pad nets are reassigned, and value
    differences are updated only with ``update_values=True``. Extra board
    footprints are reported, never deleted. ``dry_run=True`` (default) returns
    the plan and operations without writing; ``dry_run=False`` applies it in
    one transaction and re-plans to report remaining differences.
    """
    pcb = _resolve(pcb_path)
    sch = _resolve(schematic_path) if schematic_path else None
    if not dry_run:
        _require_confirm(confirm, "sync_from_schematic")
    return forward_sync.sync(
        pcb,
        sch,
        dry_run=dry_run,
        place_missing=place_missing,
        update_values=update_values,
        backup=backup,
        expected_revision=expected_revision,
        spacing_mm=spacing_mm,
    )


@mcp.tool(annotations=WRITE)
def replicate_layout(
    pcb_path: str,
    mappings: dict[str, str],
    net_map: dict[str, str] | None = None,
    margin_mm: float = 2.0,
    source_bbox: list[float] | None = None,
    move_footprints: bool = True,
    copy_tracks: bool = True,
    copy_vias: bool = True,
    dry_run: bool = True,
    backup: bool = True,
    expected_revision: str | None = None,
    confirm: bool = False,
) -> dict:
    """Replicate a routed channel layout onto matching target footprints.

    ``mappings`` maps source reference designators to target references
    (for example ``{"U1": "U2", "R1": "R11"}``). All target footprints must sit
    at one consistent translation from their sources. Net mapping is derived
    from matching pad numbers (and can be extended by ``net_map``). Tracks and
    vias on remapped source-channel nets are copied wherever they are; tracks
    and vias on shared nets (for example GND) are copied only inside the source
    footprint bounding box (+``margin_mm``) or an explicit
    ``source_bbox=[x0,y0,x1,y1]``. Arc tracks and zones are not copied.
    ``dry_run=True`` (default) reports the plan.
    """
    if not dry_run:
        _require_confirm(confirm, "replicate_layout")
    op = {
        "kind": "replicate_channel",
        "mappings": mappings,
        "net_map": net_map or {},
        "margin_mm": margin_mm,
        "move_footprints": move_footprints,
        "copy_tracks": copy_tracks,
        "copy_vias": copy_vias,
    }
    if source_bbox is not None:
        op["source_bbox"] = source_bbox
    return pcb_edit.pcb_batch(
        _resolve(pcb_path),
        [op],
        dry_run=dry_run,
        backup=backup,
        expected_revision=expected_revision,
    )


@mcp.tool(annotations=READ_ONLY)
def board_live(
    action: str = "info",
    x_mm: float = 0.0,
    y_mm: float = 0.0,
    tolerance_mm: float = 0.0,
    kind: str = "tracks",
    net: str | None = None,
    layer: str | None = None,
    netclass_filter: str | None = None,
    timeout_seconds: float = 3.0,
) -> dict:
    """Read live state from the open KiCad PCB editor via IPC (read-only).

    Requires KiCad GUI with the API server enabled and a PCB document open.
    Actions: ``info`` (project/title/layers/counts), ``status`` (connection),
    ``selection`` (current selection), ``items_at_point`` (tracks/vias/pads at
    ``x_mm``/``y_mm``), ``nets`` (optional ``netclass_filter``) and
    ``list_items`` (``kind``, optional ``net``/``layer``).
    """
    name = str(action or "").strip().lower()
    if name == "info":
        return ipc.board_info(timeout_seconds)
    if name == "status":
        return ipc.get_status(timeout_seconds)
    if name == "selection":
        return ipc.get_selection(timeout_seconds)
    if name == "items_at_point":
        return ipc.items_at_point(
            x_mm, y_mm, tolerance_mm=tolerance_mm, timeout_seconds=timeout_seconds
        )
    if name == "nets":
        return ipc.list_nets(timeout_seconds, netclass_filter=netclass_filter)
    if name == "list_items":
        return ipc.list_items(
            kind, net=net, layer=layer, timeout_seconds=timeout_seconds
        )
    raise ValueError(
        "unknown action: {} (use info, status, selection, items_at_point, "
        "nets or list_items)".format(action)
    )


@mcp.resource(
    "kicad://project/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def project_resource(path: str) -> str:
    """Project summary (PCB + schematic revisions and counts)."""
    return json.dumps(project_describe(path), ensure_ascii=False)


@mcp.resource(
    "kicad://board/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def board_resource(path: str) -> str:
    """Board summary, stackup, netclasses and unconnected-pad classification."""
    return json.dumps(board_describe(path), ensure_ascii=False)


@mcp.resource(
    "kicad://schematic/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def schematic_resource(path: str) -> str:
    """Schematic summary and component list."""
    return json.dumps(sch_describe(path), ensure_ascii=False)


@mcp.resource(
    "kicad://netlist/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def netlist_resource(path: str) -> str:
    """Fresh KiCad netlist for the given schematic."""
    sch = _resolve(path)
    return json.dumps(_netlist_for(sch)["data"], ensure_ascii=False)


@mcp.resource(
    "kicad://stackup/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def stackup_resource(path: str) -> str:
    """Board stackup and netclasses."""
    board = _cached_board(_resolve(path))
    return json.dumps(
        {"stackup": board.get("stackup"), "netclasses": board.get("netclasses")},
        ensure_ascii=False,
    )


@mcp.resource(
    "kicad://drc/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def drc_resource(path: str) -> str:
    """DRC summary for the given PCB."""
    return json.dumps(
        kicad_cli.run_drc(_resolve(path), include_items=False),
        ensure_ascii=False,
    )


@mcp.resource(
    "kicad://erc/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def erc_resource(path: str) -> str:
    """ERC summary for the given schematic."""
    return json.dumps(
        kicad_cli.run_erc(_resolve(path), include_items=False),
        ensure_ascii=False,
    )


@mcp.resource(
    "kicad://manufacturing/{path*}",
    security=ResourceSecurity(exempt_params={"path"}),
)
def manufacturing_resource(path: str) -> str:
    """Manufacturing manifest JSON for the given output directory."""
    manifest = _resolve(path) / "manifest.json"
    if not manifest.is_file():
        raise FileNotFoundError(f"manifest not found: {manifest}")
    return manifest.read_text(encoding="utf-8")


@mcp.prompt
def review_board(pcb_path: str, schematic_path: str = "") -> str:
    """Review a board with the full 9-stage PCB engineering workflow."""
    return (
        "Review the board and schematic read-only first.\n"
        f"1. Read kicad://project/{pcb_path} and kicad://board/{pcb_path}.\n"
        f"2. Read kicad://schematic/{schematic_path or pcb_path}.\n"
        "3. Run review_run with include_items=true.\n"
        "4. Report findings by severity (CRITICAL/HIGH/MEDIUM/LOW) with FACT/"
        "ASSUMPTION/UNKNOWN evidence, impact and a minimal change plan.\n"
        "5. Do not edit until the user approves the exact changes."
    )


@mcp.prompt
def release_board(pcb_path: str, schematic_path: str = "", output_dir: str = "") -> str:
    """Build and verify a manufacturing release package."""
    return (
        "Build a coherent release package, then verify it.\n"
        f"1. manufacturing_build(pcb_path='{pcb_path}', "
        f"schematic_path='{schematic_path}', output_dir='{output_dir}', confirm=true).\n"
        "2. manufacturing_verify against the new manifest.\n"
        "3. review_run with manufacturing_dir.\n"
        "4. Report PASS/FAIL, stale or mismatched files and hashes."
    )


@mcp.prompt
def autoroute_board(pcb_path: str) -> str:
    """Plan, run and validate a Freerouting pass."""
    return (
        "Autoroute safely.\n"
        f"1. autoroute_plan(pcb_path='{pcb_path}').\n"
        "2. Check system_info for Freerouting 2.6.0 / Temurin 25.0.5.1+2+.\n"
        "3. autoroute_run(..., confirm=true) with project rules and refill.\n"
        "4. Check routing_summary (incomplete=0, clearance=0).\n"
        "5. board_validate and run_drc-equivalent checks before exporting."
    )


@mcp.prompt
def fix_drc(pcb_path: str) -> str:
    """Group DRC findings and propose a minimal fix plan."""
    return (
        f"Run board_validate(pcb_path='{pcb_path}', include_items=true).\n"
        "Group violations by type; for each group propose the smallest fix "
        "(move, widen, refill, remove island/sliver, clip silk) with the exact "
        "tool and parameters. Do not edit until approved."
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
