# Full → Core Profile Migration Guide

The KiCad MCP server has two profiles:

- **core** (`KICAD_MCP_PROFILE=core`): 51 capability tools, 8 resources,
  4 prompts. Use this for new work.
- **full** (`KICAD_MCP_PROFILE=full` or unset, legacy): 139 tools retained for
  compatibility. It receives no new tools.

The full profile exposes the same service/adapters layer and cache as the core
profile; legacy tool names are compatibility wrappers.

## Tool mapping

| Full profile | Core profile |
|---|---|
| `get_board_info` | `board_describe` |
| `get_board_footprint_info`, `get_pad_info`, `get_footprint_bbox` | `board_footprint` |
| `list_tracks` | `board_tracks` |
| `read_schematic`, `list_components` | `sch_describe` |
| `trace_net`, `trace_schematic_pin` | `board_net` |
| `list_nets`, `export_netlist` | `board_describe` / `kicad://netlist/{path}` |
| `run_drc`, `mechanical_check`, `check_*`, `board_edge_clearance`, `find_duplicate_tracks`, `find_isolated_islands` | `board_validate` |
| `run_erc`, `validate_routing` | `sch_validate` |
| `explain_unconnected`, `find_near_miss`, `suggest_stitching_vias` | `routing_diagnose` |
| `list_backups`, `restore_backup` | `backup_manage` |
| `ipc_board_info`, `ipc_list_nets`, `ipc_list_items`, `ipc_get_selection`, `ipc_items_at_point` | `board_live` (read-only) |
| `pcb_batch`, `add_tracks`, `add_via`, `set_track_width`, `widen_net`, `refill_zones`, `place_footprint`, `edit_begin`, `edit_commit` | `board_edit` |
| `sch_batch`, `sch_add_*`, `sch_set_*`, `sch_delete_item` | `sch_edit` |
| `export_gerbers`, `export_drill`, `export_bom`, `export_cpl`, `export_pos`, `export_step`, `export_pdf`, `manufacturing_profile` | `manufacturing_build` |
| `verify_cpl`, `verify_manufacturing_output` | `manufacturing_verify` |
| `autoroute`, `import_ses` | `autoroute_run` |
| `check_autorouter` | `system_info` |
| `export_dsn` | `autoroute_plan` |
| `search_parts`, `search_digikey`, `search_icmart`, `search_lcsc` | `parts_search` |
| `bom_validate_mpn`, `bom_enrich`, `check_orderable_bom`, `check_orderable_pcb_bom` | `parts_bom` |
| — (core-only SQLite parts library) | `parts_db` |
| `doctor`, `get_kicad_version` | `system_info` |
| `pcb_revision` / `sch_revision` | `board_describe` / `sch_describe` (revision field) |
| `render_pcb` | `render_pcb` |

Full-only tools (no core equivalent): live IPC writes (`ipc_open_board`,
`ipc_batch`, `ipc_add_track`, `ipc_add_via`, `ipc_delete_items`, `ipc_save`,
`ipc_refill_zones`, `ipc_set_active_layer`, `ipc_get_schematic`), project
creation/listing, library search, vendor product detail/purchase lists, and
LCSC field application. Use the full profile for these.

## Recommended workflow

1. `system_info` — profile, tool count, Freerouting/JDK, cache/metrics.
2. Read resources (`kicad://project/{path}`, `kicad://board/{path}`,
   `kicad://schematic/{path}`) for large data.
3. Use `board_describe` / `board_footprint` / `board_net` / `board_tracks` for
   targeted queries.
4. Use `board_validate` / `sch_validate` / `drc_fix_plan` for checks.
5. Use `board_edit` / `sch_edit` with `dry_run=True` and `expected_revision`.
6. Use `manufacturing_release` for a build+verify+zip release.
7. Use `review_run(report_dir=...)` for a combined review with artifacts.

## Deprecation policy

- The full profile is frozen at 139 tools; new tools go to core only.
- Duplicate/legacy names remain until a major-version removal.
- The `kicad://capabilities` resource (full profile) returns this mapping.
- `scripts/validate_skills.py` validates skills against both profiles.
