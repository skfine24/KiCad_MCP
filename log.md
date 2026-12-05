# 2026-12-05: v0.9.12 release

## Summary

- Bumped `kicad_mcp.__version__` from `0.9.11` to `0.9.12`.
- README release notes cover the 0.9.12 changes: schematic/PCB edit fixes,
  geometry search, zone-aware power analysis, stackup impedance, thermal-via
  analysis, library sync, manufacturing repack and CPL normalization.
- Core profile is 33 tools, 8 resources and 4 prompts; the full 139-tool
  legacy profile is unchanged.
- Install examples now pin `@v0.9.12`.

## Files Changed

- `src/kicad_mcp/__init__.py`
- `README.md`
- `log.md`

## Validation

- `scripts/check_release.py`: `OK: version 0.9.12, 139 tools`.
- Full test suite: `123 passed, 2 skipped`.
- `scripts/package_release.py` built:
  - `dist/kicad_mcp-0.9.12-py3-none-any.whl`
    SHA-256 `ff9afac153208c529c832bf6dc58a87335cb9f78829193485f3442a75acb21bc`
  - `dist/kicad_mcp-0.9.12.tar.gz`
    SHA-256 `9f4d0afb89959d174f7693493cfb745aa1cc000271a122e732be33b1e4b3c20a`
  - `dist/SHA256SUMS.txt`
- EN6 PCB/schematic SHAs are unchanged; all new analysis tools are read-only.

## Release

- Tag `v0.9.12` pushed to origin; GitHub release published at
  https://github.com/skfine24/KiCad_MCP/releases/tag/v0.9.12 with the wheel,
  sdist and `SHA256SUMS.txt`.

---

# 2026-12-05: Core-profile reliability + design-iteration improvements

## Summary

- Fixed `sch_edit` `_at_xy` NameError in `delete_no_connect`/`delete_label`;
  labels can now be deleted by UUID or text+near.
- Added `set_symbol_attribute` and `set_label_type` operations;
  `add_symbol` accepts `in_bom`, `on_board`, `exclude_from_sim` and `dnp`.
- Fixed `board_tracks` layer filtering (`LSET.Contains` expects a
  `PCB_LAYER_ID`, not a plain integer).
- `board_validate` now returns `drc_error_items` (error items even when
  `include_items=false`), `parity_classification` (benign net-prefix/NC/
  metadata/mechanical), and reads the project's
  `min_copper_edge_clearance` (EN6: 0.3 mm instead of 0.5 mm).
- `board_edit`: `place_footprint` resolves `lib_id` through the project
  `fp-lib-table`, returns pad positions/nets; `move_footprint` returns pads;
  `add_tracks`/`add_via` support `create_net`.
- Manufacturing: project-level `rotation_overrides.json` is applied by
  build/verify (EN6 USB-C J1=0); `.bak` files are excluded from manifest/zip;
  new `manufacturing_repack` refreshes manifest hashes and zip after manual
  CPL/BOM edits.
- CPL polarity audit normalizes leading `/` in net names (Q6/Q7/Q9/Q10
  false positives).
- GND island/via metrics are marked approximate with notes.
- Added read-only geometry search tools: `find_free_area` (rectangular
  placement candidates), `find_via` (legal through-via positions) and
  `find_route` (single-layer A* track path), with all-layer clearance,
  hole-clearance and keepout checks.
- P2 analysis: `power_analyze` is zone-aware (zone filled area, equivalent
  width, bbox min dimension, min thickness) and estimates via-barrel
  ampacity; zone nets skip the track-only drop check.
- Added `stackup_analyze`: IPC-2141 microstrip/stripline impedance per copper
  layer, width tables, target checks and suggested widths (single-ended and
  edge-coupled differential).
- Added `thermal_via_analyze`: finds same-net vias in/near a footprint pad,
  estimates plated-barrel thermal resistance, recommends via count for a
  target C/W.
- Added `library_sync`: compares board footprints with their library
  definitions (pad count/numbers/types/shapes/sizes/layers, SMD/THT flags),
  mirrors pad layers for bottom-side footprints, resolves project nicknames
  through `fp-lib-table`, and reports model/lib-id metadata as warnings.
- Fixed `board_parser._netclasses` to read UTF-8 BOM `.kicad_pro` files
  (EN6 netclasses were silently empty).

## Files Changed

- `src/kicad_mcp/sch_edit.py`
- `src/kicad_mcp/pcb_edit.py`
- `src/kicad_mcp/services/validation.py`
- `src/kicad_mcp/services/manufacturing.py`
- `src/kicad_mcp/manufacturing.py`
- `src/kicad_mcp/cpl.py`
- `src/kicad_mcp/core_server.py`
- `src/kicad_mcp/server.py`
- `src/kicad_mcp/geometry.py` (new)
- `src/kicad_mcp/services/power.py`
- `src/kicad_mcp/services/stackup.py` (new)
- `src/kicad_mcp/services/thermal.py` (new)
- `src/kicad_mcp/services/library_sync.py` (new)
- `src/kicad_mcp/board_parser.py`
- `src/kicad_mcp/library.py`
- `src/kicad_mcp/legacy.py`
- `tests/test_core_profile.py`
- `tests/test_core_contract.py`
- `README.md`
- `kicad/EN6/rotation_overrides.json` (project)
- `log.md`

## Reason

The EN6 ESC_5V/FET_CTRL re-spin exposed manual text edits, layer-filter
failures, false-positive parity/polarity reports, and repeated manufacturing
CPL corrections. These fixes remove the manual workarounds and make design
iterations deterministic.

## Validation

- `py_compile` on all changed modules.
- Full test suite: `123 passed, 2 skipped` (basetemp override for a Windows
  temp permission issue).
- Manual checks: layer filter returns F.Cu 548 / B.Cu 367 / In1.Cu 197
  tracks; project edge clearance 0.3 mm; rotation override loads;
  `repack` excludes `.bak` and updates manifest/zip; `place_footprint`
  resolves `Drone:R_0402_1005Metric` and returns pads; `add_tracks
  create_net` works; `sch_edit` set_symbol_attribute/set_label_type/
  delete_label/delete_no_connect works on a temp schematic.
- Geometry checks on EN6: `find_free_area` returned 743 candidates on B.Cu
  (top 22.25, 30.25, score 2.167); `find_via` returned 214 GND candidates
  (top 38.0, 16.0, score 2.028); `find_route` returned a clean `no_path`
  result on a dense area without hanging.
- P2 checks on EN6:
  - `power_analyze` VBAT_RAW 5 A: zone equivalent width 9.82 mm passes, but
    the single 0.3 mm via barrel (0.84 A) is flagged; GND 5 A passes with
    33.1 mm equivalent width and 30 vias (18.2 A parallel estimate).
  - `stackup_analyze` USB_DP/USB_DM F.Cu 0.15 mm, gap 0.15 mm: 121.4 ohm
    vs 90 ohm target; suggested width 0.315 mm.
  - `thermal_via_analyze` U1 pad 63: one GND via, 146.98 C/W, target 40 C/W
    needs 4 vias.
  - `library_sync`: 151/151 structurally in sync; 4 bare lib-id warnings
    (H1-H4 resolved to `Drone:MountingHole_2.2mm`) and 13 3D-model filename
    warnings.
- Core tool count is now 33; `system_capabilities` lists the same 33 tools.

## Remaining

- Field-solver-grade impedance, blind/buried via thermal modeling and strict
  model-filename sync are follow-ups, not current-scope requirements.

---

# 2026-12-03: EN4 floating-copper cleanup + edge-clearance review

## Summary

- Removed three floating zone-fill islands from EN4:
  - zone 0 `F.Cu` polygon 5 (0.555 mm²)
  - zone 0 `F.Cu` polygon 3 (0.042 mm²)
  - zone 2 `B.Cu` polygon 2 (0.176 mm²)
- GND isolated groups: 3 -> 0; copper slivers: 2 -> 1; DRC warnings: 2 -> 1;
  unconnected: 0.
- The remaining sliver is `F.Cu` zone 0 island 3 (0.11 mm²), connected to
  `U12.4`. It is not isolated, so it was left to avoid disconnecting `U12.4`.
- Edge clearance: the 29 items are 8 `M1`-`M4` pads (0.35 mm), 23 copper
  traces/vias (minimum 0.315 mm on `VBAT_RAW`) and 14 courtyards. JLCPCB's
  standard copper-to-edge minimum is 0.3 mm, so the copper items are accepted;
  no board change.
- Manufacturing release rebuilt and verified: all Gerber layers and drill
  files present, BOM 133 refs, CPL 126 SMD refs, 7 THT refs intentionally
  excluded from the CPL, `verify ok: true`, `cpl.ok: true`, `errors: []`.
- Board SHA-256: `dcb3b612...` ->
  `8289c0094f024d5d41b866e2bc23946419f7b1f179fc32e3970131a5d9f06b49`.
- `tests/fixtures/en4_summary.json` updated.

## Files Changed

- `tests/fixtures/en4_summary.json`
- `log.md`
- EN4 board in the shared project folder (outside Git) and its pre-edit backup.

## Reason

Remove floating copper islands that caused GND-isolated and copper-sliver
warnings, and document the edge-clearance review against the fab's copper-to-edge
limit.

## Validation

- `board_validate`: DRC 0 errors / 1 warning / 0 unconnected; GND isolated
  groups 0; copper slivers 1; silk over pad 0; edge-clearance violations 29;
  keepout violations 0; collinear overlap pairs 0.
- `review_run`: CONDITIONAL.
- `manufacturing_release` / `manufacturing_verify`: `ok: true`,
  `cpl.ok: true`, `errors: []`.
- `pytest tests`: **122 passed**.
- `check_release.py`, `validate_skills.py`, `ci_check.py`: PASS.

# 2026-12-03: Manufacturing verification fix + EN4 release check

## Summary

- `src/kicad_mcp/cpl.py`: BOM reference ranges such as `C27-C30` are expanded
  before BOM/CPL comparison; THT designators excluded from the CPL are ignored
  when `include_tht=False`.
- `tests/test_cpl.py`: added range-expansion and THT-exclusion tests.
- EN4 manufacturing release built and verified in a temporary output directory:
  BOM 133 refs, CPL 126 SMD refs; 7 THT refs (J5-J7, M1-M4) are intentionally
  absent from the CPL.
- Gerbers include F.Cu/In1.Cu/In2.Cu/B.Cu plus mask/paste/silk/edge; PTH and
  NPTH drill files are present.
- Verification: `ok: true`, `cpl.ok: true`, `errors: []`; remaining warnings are
  missing vendor rotation corrections.
- Remaining board findings: 2 copper slivers, 3 tiny isolated GND islands,
  29 edge-clearance violations, 60 ERC off-grid endpoints, 2 pin-to-pin and
  7 footprints without a 3D model.

## Files Changed

- `src/kicad_mcp/cpl.py`
- `tests/test_cpl.py`
- `log.md`

## Reason

Remove false BOM/CPL missing-designator errors caused by grouped BOM ranges and
THT exclusion, and confirm the EN4 manufacturing package is complete.

## Validation

- `manufacturing_service.verify`: `ok: true`, `cpl.ok: true`, `errors: []`.
- `pytest tests`: **122 passed**.
- `check_release.py`, `validate_skills.py`, `ci_check.py`: PASS.

# 2026-12-03: EN4 ERC grid alignment + ERC cache context fix

## Summary

- Moved 33 off-grid symbols on EN4 to the 50 mil connection grid and moved
  109 connected wire endpoints with them.
- ERC: 0 errors / 0 unconnected; `endpoint_off_grid` 94 -> 60;
  `pin_to_pin` remains 2.
- The remaining 60 off-grid items are wire endpoints not attached to the moved
  symbol pins. A full endpoint snap eliminated them but introduced a
  `multiple_net_names` error, so it was not applied.
- `services/schematic.py`: ERC and netlist cache keys now include the schematic
  path, `.kicad_pro`, `sym-lib-table` and `fp-lib-table` revisions. This avoids
  reusing an ERC result from a same-SHA copy with a different library context
  (the copy previously reported 15 `footprint_link_issues` and 9
  `lib_symbol_issues`).
- `tests/test_erc_cache.py` (new) covers the cache context key.

## Files Changed

- `src/kicad_mcp/services/schematic.py`
- `tests/test_erc_cache.py` (new)
- `log.md`
- EN4 schematic in the shared project folder (outside Git) and its pre-edit
  backup.

## Reason

Reduce the off-grid ERC warnings with a connectivity-preserving symbol/wire
move, and make ERC caching context-aware so staged copies cannot poison the
cache with false library-link warnings.

## Validation

- Direct `kicad_cli.run_erc` on EN4: 0 errors / 62 warnings
  (60 `endpoint_off_grid`, 2 `pin_to_pin`), 0 unconnected.
- `schematic_service.validate` after the cache fix: same 62 warnings, no
  `footprint_link_issues` or `lib_symbol_issues`.
- `pytest tests`: **119 passed**.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `scripts/ci_check.py`: CI checks passed.

## Follow-up trial (not applied)

- The remaining 60 `endpoint_off_grid` items are wire endpoints: 39 are free,
  19 coincide with symbol pins, 1 with a label/junction, and 1 wire was not
  found by UUID.
- A two-stage trial (include power symbols, then snap free wire-endpoint groups)
  reduced `endpoint_off_grid` to 8 but introduced 3 errors
  (`label_dangling`/`multiple_net_names`) and 3 `pin_to_pin` warnings; rejected.
- The two `pin_to_pin` warnings are `#FLG3` (`power:PWR_FLAG` on GND) connected
  to U4 `SDO/AD0` and U5 `SDO`. These look like intentional I2C address straps,
  so no schematic change was made.

# 2026-12-03: EN4 silk-over-pad cleanup via project-local footprints

## Summary

- Trimmed 11 `B.SilkS` segments on Q3/Q4/Q5/D3/D4/D6 so they clear the
  mounting pads M1-M4.
- Created six unique project-local footprints in `libs/Drone.pretty`:
  `SOT-23-3_EN4_Q3`, `SOT-23-3_EN4_Q4`, `SOT-23-3_EN4_Q5`,
  `D_SOD-123F_EN4_D3`, `D_SOD-123F_EN4_D4`, `D_SOD-123F_EN4_D6`.
- Updated the six board footprints' library IDs to `Drone:<unique>` so KiCad
  DRC does not report `lib_footprint_mismatch`.
- Silk over pad: 8 -> 0. DRC remains 0 errors / 2 warnings / 0 unconnected.
- Board SHA-256: `c095f8ab...` ->
  `dcb3b6125dc262e39f49465986359a154715758cbd330cda8e79e7f404c2e134`.
- `tests/fixtures/en4_summary.json` updated.

## Files Changed

- `tests/fixtures/en4_summary.json`
- `log.md`
- EN4 board in the shared project folder (outside Git) and its pre-edit backup.
- `libs/Drone.pretty` (six new project-local footprints).

## Reason

Remove silk over the mounting pads without adding library-mismatch warnings by
keeping the modified footprints in the existing project-local library.

## Validation

- `board_validate`: DRC 0 errors / 2 warnings / 0 unconnected; silk over pad 0;
  GND isolated groups 3; copper slivers 2; edge-clearance violations 29;
  keepout violations 0; collinear overlap pairs 0.
- `review_run`: CONDITIONAL.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `scripts/ci_check.py`: CI checks passed.

# 2026-12-03: EN4 GND stitching vias (isolated groups 6 -> 3)

## Summary

- Added two GND stitching vias:
  - `(35.8, 1.3)` mm, 0.6/0.3 mm: connects the In1.Cu and B.Cu zone-1
    islands to the main GND plane.
  - `(3.8, 39.3)` mm, 0.6/0.3 mm: connects the In2.Cu zone-4 island to the
    main GND plane.
- GND isolated groups: 6 -> 3; GND island count remains 39.
- DRC: 0 errors / 2 warnings / 0 unconnected (unchanged).
- Vias: 148 -> 150; tracks_total: 1229 -> 1231; board SHA-256:
  `3f437240...` -> `c095f8ab7a11b84cec4375080354d24331fbb716148d7b22ab2ea8073e2eeeef`.
- The remaining 3 isolated groups are tiny F.Cu/B.Cu islands (0.55, 0.18,
  0.04 mm²), matching the 2 copper slivers.
- `tests/fixtures/en4_summary.json` updated.

## Files Changed

- `tests/fixtures/en4_summary.json`
- `log.md`
- EN4 board in the shared project folder (outside Git) and its pre-edit backup.

## Reason

Connect floating GND fills to the main GND plane without changing zone
settings or refilling. Both candidate points were verified to be inside GND
fills on all four copper layers with at least 1.0 mm clearance to non-GND
items.

## Validation

- `board_validate`: DRC 0 errors / 2 warnings / 0 unconnected; GND isolated
  groups 3; copper slivers 2; silk over pad 8; edge-clearance violations 29;
  keepout violations 0; collinear overlap pairs 0.
- `review_run`: CONDITIONAL.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `scripts/ci_check.py`: CI checks passed.

# 2026-12-03: EN4 board cleanup (redundant +3V3 segment removed)

## Summary

- Removed redundant collinear `B.Cu` `+3V3` segment
  `711937e0-a72e-4597-832f-048f2bef6f07`. The segment was fully covered by
  `718b6fbc-7eb9-484c-83af-46deed816db0`, so connectivity is unchanged.
- Board backup created next to the EN4 board before the edit.
- Board SHA-256: `f0ed149f...` -> `3f43724043418c49722900ee571c60bbb7ad495ea6c9ada0b6e5f3453f72247c`.
- Tracks: 1082 -> 1081; tracks_total: 1230 -> 1229; collinear overlap pairs:
  1 -> 0.
- `tests/fixtures/en4_summary.json` updated to the new SHA, track counts and
  overlap count.

## Files Changed

- `tests/fixtures/en4_summary.json`
- `log.md`
- EN4 board in the shared project folder (outside Git) and its timestamped
  pre-edit backup.

## Reason

Remove a redundant overlapping track segment found by duplicate-track
analysis. Zone island-removal trials were evaluated on copies but rejected:
`area` removal increased DRC warnings and `always` removal did not reduce the
six isolated GND groups, so no zone settings were changed.

## Validation

- `board_validate`: DRC 0 errors / 2 warnings / 0 unconnected; GND isolated
  groups 6; copper slivers 2; silk over pad 8; edge-clearance violations 29;
  keepout violations 0; collinear overlap pairs 0.
- `review_run`: CONDITIONAL.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `scripts/ci_check.py`: CI checks passed.
- No schematic changes.

# 2026-12-03: README version history split

## Summary

- Moved every "What's new" section before v0.9.11 (v0.9.10 through v0.8.0)
  and the version table from `README.md` to `docs/VERSION_HISTORY.md`.
- `README.md` now keeps only the v0.9.11 changes and links to the history
  document under "Older releases".
- `docs/VERSION_HISTORY.md` (new): full release notes before v0.9.11 plus the
  complete version table.

## Files Changed

- `README.md`
- `docs/VERSION_HISTORY.md` (new)
- `log.md`

## Reason

Keep the README focused on the current release while preserving the full
release history in a dedicated document.

## Validation

- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set.
- `scripts/ci_check.py`: CI checks passed.

# 2026-12-03: Merge lcsc-search (v0.9.11) into main

## Summary

- Merged `lcsc-search` into `main`, resolving conflicts in `README.md` and
  `docs/SKILLS.md`.
- `README.md`: v0.9.11 is now the current release; the temporary
  "main remains at v0.9.8" note was removed. The v0.9.7 CPL THT detection
  section is preserved.
- `docs/SKILLS.md`: validation table combines the v0.9.11 results
  (139 full + 26 core tools, 118 tests) with the installer checks from `main`;
  the notes preserve the v0.9.7 CPL THT fix and core/full profile policy.
- `log.md`: auto-merged; the v0.9.7 CPL THT entry and the v0.9.11 P1-P5 entries
  are both retained.

## Files Changed

- `README.md`
- `docs/SKILLS.md`
- `log.md`

## Reason

Publish the v0.9.11 release on the GitHub default branch (`main`) while
preserving the CPL THT detection fix that existed only on `main`.

## Validation

- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set; **116 passed,
  2 skipped** without it.
- `scripts/ci_check.py`: CI checks passed.
- `scripts/ci_kicad_check.py`: integration `19/19`, core contract + EN4 golden
  `8 passed`.

# 2026-12-03: KiCad MCP v0.9.11 P5 (release-candidate validation, trim fix, artifact cleanup)

## Summary

- `src/kicad_mcp/pcb_edit.py`: `trim_track` now flattens the single-operation
  result into both `result` and the top level, so callers that expect
  `trimmed`/`uuid`/`moved_end` no longer raise `KeyError`. The batch response
  keeps the full `operations` list for compatibility.
- `tests/test_edit_safety.py`: asserts both `result["trimmed"]` and the
  flattened top-level `trimmed` are true.
- `tests/test_en4_golden.py`: the EN4 board directory now comes from
  `KICAD_EN4_DIR`; the golden tests skip when it is unset, so no machine-local
  path is committed. `README.md` documents the variable.
- Manual KiCad CI (`scripts/ci_kicad_check.py`): integration suite now passes
  **19/19** (previously 18/19 due to `delete_trim` `KeyError: 'trimmed'`),
  followed by core-contract and EN4-golden tests (8 passed).
- `dist/`/`build/` cleanup: removed stale build output and attempted removal of
  the old `kicad_mcp-0.9.6` wheel; `package_release.py` regenerated the 0.9.11
  wheel/sdist and `SHA256SUMS.txt`.

## Files Changed

- `src/kicad_mcp/pcb_edit.py`
- `tests/test_edit_safety.py`
- `tests/test_en4_golden.py`
- `README.md`
- `log.md`
- `dist/` (regenerated artifacts)

## Reason

P5 of the approved roadmap: validate the release candidate against real KiCad,
fix any regression found by that validation, and clean stale artifacts.

## Root Cause

`trim_track` delegated to `pcb_batch`, which returns operation details only
under `result.operations[0].result`. The integration test expected the
trim-specific fields (`trimmed`, `uuid`, `moved_end`, ...) at the top level, so
the batch wrapper produced `KeyError: 'trimmed'`.

## Validation

- `scripts/ci_kicad_check.py`: `19/19 passed`, core contract + EN4 golden
  `8 passed`.
- `pytest tests`: **118 passed** with `KICAD_EN4_DIR` set; **116 passed,
  2 skipped** without it.
- `scripts/ci_check.py`: CI checks passed.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `package_release.py`: 0.9.11 wheel/sdist built, version verified,
  `SHA256SUMS.txt` written.
- Committed as `7fdbde1`, tagged `v0.9.11`, and pushed to `origin/lcsc-search`.

# 2026-12-03: KiCad MCP v0.9.11 P4 (migration map, packaging, KiCad CI)

## Summary

- `src/kicad_mcp/legacy.py` (new): `CORE_TOOLS` (26) and
  `LEGACY_TOOL_MAP` mapping full-profile tools to core equivalents, plus
  `core_equivalent()`.
- `src/kicad_mcp/server.py`: `kicad://capabilities` resource returns the full
  profile count, core profile name, core tools and legacy map;
  `get_board_footprint_info`/`get_pad_info` now call `services.board`.
- `docs/MIGRATION.md` (new): full→core tool mapping, recommended workflow,
  deprecation policy.
- `scripts/package_release.py` (new): builds wheel/sdist with `build`, verifies
  the wheel version against `__version__`, writes `dist/SHA256SUMS.txt`.
- `pyproject.toml`: added `build>=1.2` to dev dependencies.
- `.github/workflows/ci.yml`: added package build/verify step.
- `scripts/ci_kicad_check.py` (new) + `.github/workflows/kicad-ci.yml` (manual):
  installs KiCad and runs integration, core-contract and EN4-golden checks.
- `tests/test_legacy_map.py` (new): core-tool registry match, map key/value
  validation and lookup.

## Files Changed

- `src/kicad_mcp/legacy.py` (new)
- `src/kicad_mcp/server.py`
- `docs/MIGRATION.md` (new)
- `scripts/package_release.py` (new)
- `scripts/ci_kicad_check.py` (new)
- `.github/workflows/ci.yml`
- `.github/workflows/kicad-ci.yml` (new)
- `pyproject.toml`
- `tests/test_legacy_map.py` (new)
- `README.md`
- `log.md`

## Reason

P4 of the approved roadmap: complete the full→core migration story, add
release packaging verification, and expand CI to a KiCad-capable manual job.

## Validation

- `pytest tests`: **118 passed**.
- `scripts/ci_check.py`: CI checks passed.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- `tests/test_legacy_map.py`: 4 passed; core registry matches `CORE_TOOLS`,
  map keys are full tools and values are core tools or `None`.
- `package_release.py` is exercised in CI after `pip install -e ".[dev]"`.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP v0.9.11 P3 (cleanup, profile policy, CI, metrics expansion)

## Summary

- `src/kicad_mcp/core_server.py`: removed 14 legacy helper functions
  (`_revision`, `_sidecar_revision`, `_kicad_version`, `_cached_*`,
  `_board_summary`, `_unconnected_report`, `_netlist_for`, `_board_validate`,
  `_sch_validate`, `_review_markdown`, `_fix_suggestion`) and unused imports;
  core tools now call the service layer only.
- `src/kicad_mcp/adapters/metrics.py`: added cache hit rate and slowest
  tools/services to `summary()`; heavy core tools are wrapped with `@track`
  (`board_validate`, `sch_validate`, `manufacturing_build/verify/release`,
  `autoroute_plan/run`, `power_analyze`, `project_diff`, `review_run`).
- Profile policy documented in `README.md`: core is the default (26 tools); the
  full 139-tool profile is legacy and receives no new tools.
- `scripts/ci_check.py` (new) + `.github/workflows/ci.yml` (new): CI runs
  compile, release metadata, skill validation, encoding and metrics tests on a
  Windows runner without requiring KiCad.
- `tests/test_metrics.py` (new): metrics hit rate, tool timing and slowest list.

## Files Changed

- `src/kicad_mcp/core_server.py`
- `src/kicad_mcp/adapters/metrics.py`
- `scripts/ci_check.py` (new)
- `.github/workflows/ci.yml` (new)
- `tests/test_metrics.py` (new)
- `README.md`
- `log.md`

## Reason

P3 of the approved roadmap: remove dead code, formalize the core/full profile
policy, add CI/release checks, and make metrics actionable (hit rate, slowest
operations).

## Validation

- `pytest tests`: **114 passed**.
- `scripts/ci_check.py`: CI checks passed (compile, `check_release`,
  `validate_skills`, 8 metadata/encoding/metrics tests).
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- Live core: 26 tools / 8 resources / 4 prompts; `system_info.metrics` now
  includes `cache_hit_rate` and `slowest_tools`/`slowest_services`.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP v0.9.11 P2 (service layer + contract tests + metrics)

## Summary

- `src/kicad_mcp/domain/models.py` (new): `Revision`, `BoardSummary`,
  `PowerRequirement`, `PowerResult`, `ReviewReport`.
- `src/kicad_mcp/services/` (new/extended):
  - `board.py`: cached board summary, unconnected classification, footprint,
    net, tracks.
  - `schematic.py`: netlist cache, ERC cache, describe, component, validate.
  - `validation.py`: DRC cache, bundled board validation, ERC/connectivity,
    DRC fix plan.
  - `manufacturing.py`: build, verify, release (build+verify+zip).
  - `review.py`: combined review and JSON/Markdown report artifacts.
  - `parts.py`: unified vendor search and BOM actions.
  - `autoroute.py`: plan, run, compare.
  - `project.py`: project description.
- `src/kicad_mcp/core_server.py`: core tools are now thin wrappers over the
  service layer; shared `DEFAULT_CACHE`; `system_info` reports `metrics`.
- `src/kicad_mcp/adapters/metrics.py` (new): JSONL metrics for cache hit/miss,
  pcbnew bundle and service timings; `system_info.metrics` returns counts and
  avg/max times for tools and services.
- `tests/test_core_contract.py` (new): core response schema contracts.
- `tests/fixtures/en4_summary.json` + `tests/test_en4_golden.py` (new): EN4
  board summary and validation golden values (skipped when the board is not
  available).
- `README.md`: P2 notes, 26-tool core surface, 113 tests, legacy full-profile
  note; `src/kicad_mcp/server.py` instructions mark the full profile as legacy.

## Files Changed

- `src/kicad_mcp/domain/models.py` (new)
- `src/kicad_mcp/domain/__init__.py` (new)
- `src/kicad_mcp/services/board.py`, `schematic.py`, `validation.py`,
  `manufacturing.py`, `review.py`, `parts.py`, `autoroute.py`, `project.py`
- `src/kicad_mcp/adapters/metrics.py` (new)
- `src/kicad_mcp/adapters/cache.py`, `pcbnew_bundle.py`
- `src/kicad_mcp/core_server.py`
- `src/kicad_mcp/server.py`
- `tests/test_core_contract.py` (new)
- `tests/fixtures/en4_summary.json` (new)
- `tests/test_en4_golden.py` (new)
- `README.md`
- `log.md`

## Reason

P2 of the approved roadmap: separate domain/services/adapters, add schema and
EN4 regression contracts, add observability, and formalize the core/full
profile split.

## Validation

- `pytest tests`: **113 passed**.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- EN4 service smoke:
  - `board_describe` -> SHA `f0ed149f…`, 138 footprints, 51 unconnected.
  - `board_validate` -> 2.6 s, DRC 0/2, 6 isolated GND groups.
  - `sch_validate` -> ERC 0/96.
  - `manufacturing_verify` on the temp release -> ok, 0 missing/mismatched.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP v0.9.11 P1 (pcbnew bundle + manufacturing release + review reports)

## Summary

- `src/kicad_mcp/adapters/pcbnew_bundle.py` (new): runs the islands, duplicate
  track, mechanical and silk checks in **one pcbnew process/board load** by
  caching the loaded board and executing the existing check scripts against it.
  `board_validate` now uses the bundle and derives copper slivers from the
  cached DRC result instead of running DRC a second time. Measured on EN4:
  ~20 s -> ~2.6-2.9 s after the DRC cache is warm.
- `src/kicad_mcp/core_server.py`:
  - `board_validate` uses `pcbnew_bundle.run_bundle`; returns the same
    mechanical/silk/island/duplicate shapes plus summaries.
  - `manufacturing_release`: build + verify + zip + manifest consistency in one
    call (PASS/FAIL with build and verification details).
  - `review_run(report_dir=...)`: writes JSON and Markdown report artifacts
    with status and board/schematic/manufacturing summaries.
  - Core surface is now 26 tools / 8 resources / 4 prompts.
- `tests/test_core_profile.py`: manufacturing release and review report tests
  (17 core tests; full suite 105).
- `README.md`, `docs/SKILLS.md`, installed `kicad` skill updated.

## Files Changed

- `src/kicad_mcp/adapters/pcbnew_bundle.py` (new)
- `src/kicad_mcp/core_server.py`
- `tests/test_core_profile.py`
- `README.md`
- `docs/SKILLS.md`
- `~/.config/opencode/skills/kicad/SKILL.md` (outside Git)
- `log.md`

## Reason

P1 of the approved core-profile roadmap: reduce repeated pcbnew loads, make the
manufacturing release a single verified operation, and produce a durable review
report artifact.

## Validation

- pcbnew bundle on EN4: islands/duplicates/mechanical/silk all OK in ~2.3 s.
- `board_validate` on EN4: ~2.6-2.9 s with a warm DRC cache (previously ~20 s).
- `pytest tests`: **105 passed**.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `validate_skills.py`: `OK: 6 skills, 139 full tools + 26 core tools`.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP v0.9.11 P0 (core skill migration + cache correctness)

## Summary

- Migrated the six repository skills, the installed `kicad` skill and
  `docs/SKILLS.md` to core-profile tool names (`board_describe`,
  `board_footprint`, `board_net`, `board_tracks`, `board_validate`,
  `sch_describe`, `sch_component`, `sch_validate`, `board_edit`, `sch_edit`,
  `manufacturing_build`, `manufacturing_verify`, `parts_bom`, `autoroute_run`,
  etc.).
- `scripts/validate_skills.py` now validates skill references against the union
  of the full 139-tool server and the core 25-tool server, while still checking
  the full tool count (139).
- Added core tools `board_tracks` (net/layer/bbox + pagination) and
  `render_pcb`; core surface is now 25 tools / 8 resources / 4 prompts.
- Cache correctness:
  - DRC cache key now includes `.kicad_pro` SHA, `.kicad_dru` SHA,
    kicad-cli version, schematic revision and parameters.
  - ERC and netlist cache keys include the kicad-cli version.
- Ran `install_skills.ps1 -Mode Update -Force`: 6 skills updated, 6/6 verified,
  `kicad` untouched.

## Files Changed

- `skills/*/SKILL.md` (6)
- `~/.config/opencode/skills/kicad/SKILL.md` (outside Git)
- `docs/SKILLS.md`
- `scripts/validate_skills.py`
- `src/kicad_mcp/core_server.py`
- `tests/test_core_profile.py`
- `README.md`
- `log.md`

## Reason

P0 of the approved core-profile roadmap: make skill workflows work against the
live core profile and prevent stale DRC/ERC cache results after project-rule or
KiCad-version changes.

## Validation

- `validate_skills.py`: `OK: 6 skills, 139 full tools + 25 core tools`.
- `check_release.py`: `OK: version 0.9.11, 139 tools`.
- `pytest tests`: **103 passed**.
- Installer: 6 updated, 6/6 verified, `kicad` untouched.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP server v0.9.11 (core profile Phase 2)

## Summary

- `src/kicad_mcp/adapters/cache.py` (new): `RevisionCache` — JSON cache keyed by
  kind, file SHA-256 and parameters, with stats/clear. Board, netlist, DRC and
  ERC results are cached; a revision change invalidates the key.
- `src/kicad_mcp/services/diff.py` (new): `diff_projects` compares two PCB
  revisions (stats, geometry, netclasses, nets, footprints) and optional
  schematic netlists.
- `src/kicad_mcp/services/power.py` (new): IPC-2221 `required_width_mm` and
  `analyze_power` for width/voltage-drop checks. Copper weight comes from the
  stackup when present, otherwise reported as an assumption.
- `src/kicad_mcp/core_server.py`:
  - Added `project_diff`, `parts_search`, `parts_bom`, `power_analyze`,
    `drc_fix_plan` (23 tools total).
  - Added `kicad://stackup/{path}` resource (8 templates).
  - `board_describe`/`project_describe`/`board_net`/`board_validate`/
    `sch_validate` use the revision cache.
  - `system_info` reports cache stats; `system_capabilities` lists 23 tools.
- `src/kicad_mcp/__init__.py`: version 0.9.10 -> 0.9.11.
- `tests/test_core_profile.py`: project diff, power analysis, revision cache,
  BOM validation tests (14 tests; full suite 102).
- `README.md`: v0.9.11 notes, core profile table, version history, test count.

## Files Changed

- `src/kicad_mcp/adapters/cache.py` (new)
- `src/kicad_mcp/adapters/__init__.py` (new)
- `src/kicad_mcp/services/diff.py` (new)
- `src/kicad_mcp/services/power.py` (new)
- `src/kicad_mcp/services/__init__.py` (new)
- `src/kicad_mcp/core_server.py`
- `src/kicad_mcp/__init__.py`
- `tests/test_core_profile.py`
- `README.md`
- `log.md`

## Reason

The user approved Phase 2 of the ideal architecture: add revision caching,
project diff, parts/BOM access, power analysis and a DRC fix plan, and begin
separating services/adapters from the MCP tool layer.

## Root Cause / Analysis

- Repeated `board_validate`/`sch_validate` runs reloaded the board and re-ran
  DRC/ERC even when the file revision had not changed.
- There was no structured way to compare revisions, search parts from the core
  profile, or translate DRC findings into a fix plan.
- Power capacity could not be evaluated without stackup/current data; the new
  tool makes the assumption explicit instead of guessing.

## Validation

- `pytest tests`: **102 passed** (14 core-profile tests).
- `scripts/check_release.py`: `OK: version 0.9.11, 139 tools`.
- `scripts/validate_skills.py`: OK.
- EN4 power analysis (1 oz assumption, 10 C rise):
  - VBAT 4 A: min width 0.540 mm vs required 2.033 mm -> **FAIL**;
    estimated drop 762.6 mV.
  - +3V3 0.5 A: min 0.225 mm vs 0.116 mm -> PASS.
  - VBUS 0.5 A: min 0.15 mm vs 0.116 mm -> PASS.
  - M1B 1 A: min 0.5 mm vs 0.300 mm -> PASS.
- EN4 `drc_fix_plan`: copper sliver 2, silk-over-pad 8, isolated GND 6,
  duplicate track 1, edge clearance 29, with suggested next tools.
- Core registry: 23 tools, 8 resource templates, 4 prompts.
- Not committed or pushed to Git.

# 2026-12-03: KiCad MCP server v0.9.10 (core capability profile)

## Summary

- `src/kicad_mcp/core_server.py` (new): compact 18-tool MCP profile.
  - System: `system_info`, `system_capabilities`
  - Project: `project_describe`
  - Board: `board_describe`, `board_footprint`, `board_net`, `board_edit`,
    `board_validate`
  - Schematic: `sch_describe`, `sch_component`, `sch_edit`, `sch_validate`
  - Manufacturing: `manufacturing_build`, `manufacturing_verify`
  - Autoroute: `autoroute_plan`, `autoroute_run`, `autoroute_compare`
  - Review: `review_run`
  - Resources: project/board/schematic/netlist/DRC/ERC/manufacturing manifest
  - Prompts: `review_board`, `release_board`, `autoroute_board`, `fix_drc`
- `src/kicad_mcp/__main__.py`: selects `core_server` when
  `KICAD_MCP_PROFILE=core`; the full 139-tool `server` remains the default.
- `src/kicad_mcp/board_parser.py`: footprint `position_mm` now returns floats
  instead of strings (fixes the 138-string schema issue in `get_board_info`).
- `src/kicad_mcp/__init__.py`: version 0.9.9 -> 0.9.10.
- `tests/test_core_profile.py` (new): registry counts, float positions,
  project/board/footprint/schematic descriptions, net summary, autoroute
  compare, manufacturing verify, autoroute plan, edit dry-runs.
- `README.md`: v0.9.10 notes, core-profile usage, version history, test count.

## Files Changed

- `src/kicad_mcp/core_server.py` (new)
- `src/kicad_mcp/__main__.py`
- `src/kicad_mcp/board_parser.py`
- `src/kicad_mcp/__init__.py`
- `tests/test_core_profile.py` (new)
- `README.md`
- `log.md`

## Reason

The user approved the ideal architecture: a compact capability-oriented MCP
surface with resources and workflow prompts instead of a flat 139-tool list.
The core profile reduces agent tool-selection ambiguity and response size while
preserving the full legacy profile for compatibility.

## Root Cause

- The previous surface was 139 flat tools with overlapping queries
  (`get_board_info`, `get_board_footprint_info`, `get_pad_info`,
  `get_footprint_bbox`) and no workflow tools.
- `get_board_info` returned footprint positions as strings for all 138
  footprints, forcing callers to coerce types.
- Validation and manufacturing workflows required many separate calls and
  manual composition.

## Validation

- Core smoke tests on EN4:
  - `board_describe` footprint `position_mm` -> floats (`[1.0, 7.5]`).
  - `project_describe` -> PCB/SCH SHA `f0ed149f...` / `5e22ae45...`.
  - `board_footprint("J7")` -> pads 1 +5V, 2 GND, 3 CAM_TX, 4 CAM_RX.
  - `sch_describe` -> 139 components, 293 wires, 389 labels.
  - `board_validate` -> DRC 0 errors / 2 warnings / 0 unconnected, 6 isolated
    GND groups, 2 copper slivers, 8 silk-over-pad.
  - `sch_validate` -> ERC 0 errors / 96 warnings, connectivity unconnected 0.
  - `autoroute_plan` -> DSN + `.kicad_pcb` + `.kicad_pro` design inputs.
  - `manufacturing_verify` -> correctly reports the stale manifest/zip state.
- `pytest tests`: **98 passed**.
- `scripts/check_release.py`: `OK: version 0.9.10, 139 tools`.
- `scripts/validate_skills.py`: OK (139 tools).
- Core profile registry: 18 tools, 7 resource templates, 4 prompts.
- Not committed or pushed to Git.

# 2026-12-02: KiCad MCP server v0.9.9 (Git-based Freerouting 2.6.0 install)

## Summary

- `scripts/install_freerouting_from_git.ps1` (new): clones tag `v2.6.0` from
  `https://github.com/freerouting/freerouting`, builds the executable JAR with
  the Gradle wrapper (`executableJar`), and installs it to
  `%USERPROFILE%\.kicad-mcp\freerouting\freerouting-2.6.0.jar` with an
  `install.json` record (tag, commit, repository, SHA-256, Java home/version,
  build time). Auto-detects JDK 25+; no Gradle install required (wrapper).
- `src/kicad_mcp/autoroute.py`:
  - `find_freerouting_jar()` now prefers the MCP-managed Git install
    (`~/.kicad-mcp/freerouting/freerouting-*.jar`), then the official KiCad
    plugin, then the legacy `~/.kicad-mcp/freerouting.jar`.
  - `install_metadata()` reads `install.json` (UTF-8 with/without BOM).
  - `check_autorouter()` reports `install_source` (`git`, `managed`,
    `kicad-plugin`, `override`), the Git metadata, and `jvm_safety_args`.
  - `autoroute()` passes `-XX:-UseBASE64Intrinsics` to the JVM, mitigating the
    OpenJDK Base64 intrinsics advisory (CVE-2026-114938), and returns
    `jar_install` / `jvm_safety_args`.
  - `INSTALL_GUIDE` now points at the Git installer first.
- `src/kicad_mcp/server.py`: `check_autorouter` / `autoroute` docstrings updated
  for the managed Git install, `install_source`, and the JVM safety flag.
- `src/kicad_mcp/__init__.py`: version 0.9.8 -> 0.9.9.
- `tests/test_autoroute.py`: managed-JAR discovery, `install.json` metadata, and
  the new JVM flag in the command (2 new tests; 10 total).
- `README.md`: v0.9.9 release notes, install prerequisites, version history,
  unit-test count (87).
- Installed OpenCode skill `~/.config/opencode/skills/kicad/SKILL.md`: Freerouting
  section now documents the Git installer and `install_source` values.

## Files Changed

- `scripts/install_freerouting_from_git.ps1` (new)
- `src/kicad_mcp/autoroute.py`
- `src/kicad_mcp/server.py`
- `src/kicad_mcp/__init__.py`
- `tests/test_autoroute.py`
- `README.md`
- `log.md`
- `~/.config/opencode/skills/kicad/SKILL.md` (outside the Git repository)

## Reason

The user requested Freerouting 2.6.0 applied to KiCad_MCP, preferably installed
from the official Git repository, and approved version 0.9.9 without registering
it in Git yet. The previous detection only used the KiCad PCM plugin JAR or a
manually downloaded file, so a reproducible source build and managed install
path were added.

## Root Cause

- Freerouting was not managed by the MCP: the JAR had to be downloaded or
  installed through the KiCad plugin, and there was no record of its source
  revision.
- The local PATH `java` is Java 8; the MCP already searched Program Files for
  Java 25+, but the install script needed the same auto-detection.
- The installed JDK (Temurin 25.0.2) predates the patched 25.0.5.1+2 runtime
  referenced by CVE-2026-114938; the JVM flag provides a local mitigation.

## Validation

- Built from Git tag `v2.6.0`, commit
  `aa7d6c0a0dc8b2e861fe20a501839ac5a6a79519`, Gradle 9.9.2, Temurin 25.0.2.
- Installed JAR: `%USERPROFILE%\.kicad-mcp\freerouting\freerouting-2.6.0.jar`,
  66,225,927 bytes, SHA-256
  `d6794ff8d4981514efad59fdd7699efb2ef37cd840d575e221cf3adbc4c08386`.
- `check_autorouter`: `ok: true`, `jar_version: 2.6.0`,
  `install_source: git`, `java_major: 25`, install metadata includes tag,
  commit, SHA-256.
- `java -XX:-UseBASE64Intrinsics -jar freerouting-2.6.0.jar -help` reports
  `Freerouting v2.6.0 (build-date: 2026-12-02)`.
- `pytest tests`: **87 passed** (10 autoroute tests).
- `scripts/check_release.py`: `OK: version 0.9.9, 139 tools`.
- `scripts/validate_skills.py`: OK (139 tools).
- Not committed or pushed to Git, per the user's instruction.

# 2026-12-02: Freerouting tuning + managed Temurin 25.0.5.1+2

## Summary

- Installed Eclipse Temurin JDK `25.0.5.1+2` under
  `%USERPROFILE%\.kicad-mcp\jdk\jdk-25.0.5.1+2` from the Adoptium API zip
  (SHA-256 `849d380ab0a64d9098e7d3a2de28beb73841c3b255c8284f019ccd8748c5eb5b`).
- `src/kicad_mcp/autoroute.py`:
  - `_java_candidates()` now includes managed JDKs under
    `~/.kicad-mcp/jdk/*/bin/java.exe` and `<repo>/tools/jdk*/bin/java.exe`.
  - `find_java()` ranks candidates by full version, so Temurin 25.0.5.1+2 wins
    over older JDK 25 installs.
  - `check_autorouter()` reports `java_version` and `java_security_ok`
    (minimum `25.0.5.1`); `JAVA_SECURITY_NOTE` documents CVE-2026-114938.
  - `autoroute()`:
    - `use_project_rules=True` passes `-de DSN+.kicad_pcb+.kicad_pro`
      (+`.kicad_dru` when present), so Freerouting honours zone
      clearances/min thickness, copper-to-edge/hole clearances, minimum track
      width and KiCad custom rules.
    - Uses the canonical `--router.autorouter.max_passes` instead of the
      deprecated `-mp`.
    - Adds `--gui.enabled=false`, `-l en`,
      `--usage_and_diagnostic_data.disable_analytics=true`,
      `--router.result_json=<ses>.result.json`.
    - Adds tuning options: `ignore_net_classes`, `priority_net_classes`,
      `plane_as_priority`/`plane_share_gap_um`, `via_costs`/`plane_via_costs`/
      `plane_nets`, `optimizer_enabled`/`patience`/`max_passes`/
      `improvement_threshold`/`via_nudge_enabled`, `stagnation_pass_limit`,
      `max_threads`, `item_order_seed`.
    - Returns `routing_result` (full manifest), `routing_summary` (final state,
      score, incomplete connections, clearance violations, traces/vias/length),
      `design_inputs`, optimizer settings and `command`.
    - `refill=True` refills copper zones after the SES import.
- `src/kicad_mcp/server.py`: `autoroute` tool exposes the new tuning parameters
  and documents the project-aware workflow.
- `tests/test_autoroute.py`: project-input/refill assertions, tuning-option test
  (11 tests total).
- `README.md`: v0.9.9 notes, install prerequisites, version history, test count.
- `~/.config/opencode/skills/kicad/SKILL.md`: managed JDK, project-aware
  autoroute and tuning guidance.

## Files Changed

- `scripts/install_freerouting_from_git.ps1` (managed JDK discovery)
- `src/kicad_mcp/autoroute.py`
- `src/kicad_mcp/server.py`
- `tests/test_autoroute.py`
- `README.md`
- `log.md`
- `~/.config/opencode/skills/kicad/SKILL.md` (outside the Git repository)

## Reason

The user requested Temurin 25.0.5.1+2 or newer and a better way to use
Freerouting. The JDK update removes the unpatched-runtime risk, and the
autoroute changes use Freerouting 2.6 features that were previously ignored:
KiCad project/board inputs, canonical CLI settings, optimizer tuning and the
result manifest.

## Root Cause / Analysis

- KiCad's DSN export carries only net-class clearances. Zone clearances and
  minimum thickness, copper-to-edge/hole clearance, minimum track width and
  `.kicad_dru` custom rules are lost unless Freerouting also receives the
  `.kicad_pcb` / `.kicad_pro` / `.kicad_dru` files. Freerouting 2.6 supports
  these inputs via `-de` (documented in `docs/command_line_arguments.md`).
- The MCP used the deprecated `-mp` shorthand; the canonical setting is
  `--router.autorouter.max_passes`.
- Freerouting's optimizer defaults are useful, but `patience` and
  `improvement_threshold` control quality vs runtime; `priority_net_classes`
  and `plane_as_priority` improve critical-net and plane-pad routing.
- `--router.result_json` exposes score, incomplete connections and clearance
  violations, which the MCP previously could not report.
- A zone refill is required after SES import before DRC.

## Validation

- Temurin `25.0.5.1+2` installed; `java -version` reports `25.0.5.1`.
- Freerouting 2.6.0 rebuilt from tag `v2.6.0` (commit `aa7d6c0a`) with the new
  JDK: JAR SHA-256 `ec769e17955d5103112ce9ebc11f58fb48a703ef0affeb56b0ce01e8e2b2a137`,
  `install.json` java_home `...\.kicad-mcp\jdk\jdk-25.0.5.1+2`.
- `check_autorouter`: `ok: true`, `jar_version: 2.6.0`, `install_source: git`,
  `java_version: 25.0.5.1`, `java_security_ok: true`.
- End-to-end smoke test on a demo board copy:
  - `design_inputs` = DSN + `.kicad_pcb` + `.kicad_pro`.
  - optimizer `balanced`, `--router.result_json` written.
  - `refill` returned `zone_count: 1`.
  - SES import: 391 tracks / 6 vias; routing summary incomplete connections 0,
    clearance violations 0, score 1000.
- `pytest tests`: **88 passed**.
- `scripts/check_release.py`: `OK: version 0.9.9, 139 tools`.
- `scripts/validate_skills.py`: OK (139 tools).
- Not committed or pushed to Git, per the user's instruction.

# 2026-12-02: KiCad MCP server v0.9.8 (edit-safety hardening after EN4 CAM J7 work)

## Summary

- `src/kicad_mcp/pcb_edit.py`:
  - `add_tracks` / `add_via` batch ops now use `find_net_strict` (never create a
    net) and verify `GetNetname()` after insertion; a mismatch removes the item
    and fails the batch (`net_not_found` / `net_mismatch`). Legacy standalone
    `_ADD_TRACKS_SCRIPT` / `_ADD_VIA_SCRIPT` also verify the resolved name.
  - `trim_track` adds `keep_mm` (name the endpoint that must stay), rejects
    `from_mm` farther than 0.25 mm from an endpoint (`from_not_on_track`) and
    refuses to collapse a track; new `set_track` sets both endpoints.
  - `move_footprint` accepts `layer` and flips F.Cu <-> B.Cu like
    `move_footprints`.
  - Board text: `move_board_text` / `delete_board_text` ops and wrappers.
  - `set_zone_connection` validates the mode (`full/thermal/none/tht_thermal/
    inherited`); `add_zone` validates `pad_connection` and `island_removal`.
  - `pcb_batch` failures return top-level `error` + `failed_operations`.
  - `edit_begin` uses `paths.stage_local` (copies `.kicad_pro`); staging cleanup
    removes the staged `.kicad_pro`.
  - Footprint `layer` in board queries uses `pcbnew.LayerName()` (KiCad 10
    `FOOTPRINT.GetLayerName()` returns `top_layer`/`bottom_layer`).
  - `board_footprint_info` returns `models` with `expanded` and `exists`.
- `src/kicad_mcp/paths.py`: `stage_local` also copies `fp-lib-table` /
  `sym-lib-table` into the staging directory.
- `src/kicad_mcp/kicad_cli.py`: `export_gerbers(profile="standard")` builds the
  layer list from the board's declared copper layers (adds In1..InN);
  `export_gerbers` / `export_drill` return `stale_files`; Gerber export returns a
  SHA-256 `manifest`; `export_drill` validates `map_format`
  (`pdf/gerberx2/ps/dxf/svg`) and defaults to `pdf`.
- `src/kicad_mcp/mechanical.py`: `_expand_model` accepts `project_dir` and
  expands `${KIPRJMOD}`; `check_3d_models` passes the PCB directory.
- `src/kicad_mcp/sch_edit.py`: `sch_batch` ops `move_wire_endpoint` and
  `set_wire` (UUID-based, rejects missing wires and collapsed wires).
- `src/kicad_mcp/sch_parser.py`: `diff_netlists` (added/removed/changed nets and
  nodes).
- `src/kicad_mcp/server.py`: new tools `move_board_text`, `delete_board_text`,
  `set_track`, `move_wire_endpoint`, `set_wire`, `trace_schematic_pin`,
  `netlist_diff`; `move_footprint` gained `layer`; `trim_track` gained `keep_mm`,
  `dry_run`, `expected_revision`; `edit_begin`/`edit_commit` docs clarified.
- `src/kicad_mcp/__init__.py`: version stays 0.9.8 (final release).
- `scripts/validate_skills.py`: tool count 132 -> 139.
- `tests/test_edit_safety.py` (new): 20 tests for the above.
- `README.md`: v0.9.8 notes, tool table, "Edit semantics" section.

## Files Changed

- `src/kicad_mcp/pcb_edit.py`
- `src/kicad_mcp/paths.py`
- `src/kicad_mcp/kicad_cli.py`
- `src/kicad_mcp/mechanical.py`
- `src/kicad_mcp/sch_edit.py`
- `src/kicad_mcp/sch_parser.py`
- `src/kicad_mcp/server.py`
- `src/kicad_mcp/__init__.py`
- `scripts/validate_skills.py`
- `tests/test_edit_safety.py`
- `README.md`
- `log.md`

## Reason

The EN4 CAM J7 polarity fix exposed tool defects: `pcb_batch` silently attached
a wrong net (GND tracks became VBAT/SW), `trim_track` moved the wrong endpoint,
`export_gerbers(profile="standard")` omitted In1.Cu/In2.Cu on a 4-layer board,
`edit_begin` staged the PCB without `.kicad_pro` so DRC used built-in rules
(1039 violations), `set_zone_connection("solid")` failed silently, and
`move_footprint` ignored the layer argument. Model-path and board-text gaps
forced raw-file edits. The user asked to fix all identified P0/P1/P2 items.

## Root Cause

- Net lookup used `FindNet`, which returns a net even when the stored name
  differs, and `pcb_batch` used a non-strict `find_net` that could create nets.
- `trim_track` chose the endpoint by nearest `from_mm` without validating that
  `from_mm` was actually an endpoint.
- The Gerber layer profile was a fixed string without inner layers.
- Staging copied only the PCB, not the project file/libraries.
- Zone modes were looked up with `dict[key]` in the batch script, and the
  wrapper passed unknown modes through.
- `move_footprint` did not implement the flip logic already present in
  `move_footprints`.

## Validation

- `python -m py_compile` on all changed modules: OK.
- `.venv\Scripts\python.exe -m pytest tests -q`: **85 passed** (20 new).
- `scripts/check_release.py`: `OK: version 0.9.8, 139 tools`.
- `scripts/validate_skills.py`: passes (139 tools).
- EN4 board (read-only checks):
  - `export_gerbers(profile="standard")` -> In1_Cu.g1 + In2_Cu.g2 emitted,
    returncode 0, 12-file manifest.
  - `get_board_footprint_info("U12")` -> model expanded, `exists=True`.
  - `get_board_footprint_info("J7")` -> `${KIPRJMOD}` model expanded,
    `exists=True`; pads 1 +5V, 2 GND, 3 CAM_TX, 4 CAM_RX.
  - `trace_schematic_pin("J7", n)` -> 1 +5V (6 nodes), 2 GND (132 nodes),
    3 CAM_TX (2 nodes), 4 CAM_RX (2 nodes).
  - `pcb_batch` dry-run: GND track accepted with net GND; bogus net rejected
    with `net_not_found`; `trim_track(keep_mm=...)` kept the named endpoint.
  - EN4 PCB/SCH SHA-256 unchanged
    (`f0ed149f...` / `5e22ae45...`).



## Summary

- `src/kicad_mcp/routing_diag.py` (new): routing connectivity diagnostics —
  `validate_routing` (netlist-vs-schematic connectivity self-check),
  `find_near_miss` (almost-connected endpoint detection with exact gaps),
  `explain_unconnected` (why a pad is unconnected + suggested route start),
  `check_keepout_violations` (rule-area violations with fix guidance),
  `copper_sliver_locations`, `predict_width_impact`, `suggest_stitching_vias`.
- `src/kicad_mcp/backup.py` (new): `list_backups` (ranked with sha256/balance/
  operation context) and `restore_backup` (corruption-checked restore).
- `src/kicad_mcp/sexpr.py`: `check_balance` + `load_file_checked` — corruption
  pre-check with descriptive errors pointing at backups; wired into
  `sch_edit._load` and `board_parser.read_board`.
- `src/kicad_mcp/pcb_edit.py`: batch ops `move_footprints` (bulk placement,
  single transaction), `snap_footprints_to_grid`, `predict_width_impact`
  (in-batch clearance simulation), `resize_via_uuid`, `delete_zone_uuid`,
  `edit_zone_polygon`; wrapper functions `move_footprints` and
  `predict_width_impact`.
- `src/kicad_mcp/sch_edit.py`: batch ops `add_property` (LCSC/MPN fields),
  `delete_no_connect`, `move_label`, `delete_label`, `set_title_block`.
- `src/kicad_mcp/server.py`: 11 new tools registered (132 total):
  validate_routing, find_near_miss, explain_unconnected,
  check_keepout_violations, copper_sliver_locations, predict_width_impact,
  suggest_stitching_vias, move_footprints, snap_to_grid, list_backups,
  restore_backup. `autoroute` now returns a post-import keepout violation
  check. Server `instructions` extended with skill auto-loading, LCSC-first
  sourcing, and the KiCad wiring rules that caused repeated failures
  (T-junctions don't auto-connect, same-net crossings don't connect, label
  anchors must coincide, coordinate systems).
- `src/kicad_mcp/__init__.py`: version bump 0.9.7 -> 0.9.8.
- `scripts/validate_skills.py`: tool count 121 -> 132.
- `README.md`: v0.9.8 release notes.

## Reason

User observed repeated failed work: "반복작업하면서 해결이 안되지만 계속 반복하는
문제". During the EN4 drone FC routing session the agent repeated the same
failed wiring pattern 6+ times (wire T-junctions don't auto-connect), edited
raw files with regex 9 times (1 corruption), and burned ~40 minutes on a
GATE2×VBAT conflict that a keepout/obstacle analyzer would have caught
immediately. Full analysis in `docs/MCP_IMPROVEMENT_REPORT.md` (10 items).
The skill auto-loading and LCSC-first sourcing instructions from the earlier
draft v0.9.8 are merged into this release (v0.9.8 was never published to git).

## Validation

- `python scripts/check_release.py`: OK (version 0.9.8, 132 tools).
- `python scripts/validate_skills.py`: OK (6 skills, 132 registered tools).
- `pytest tests -q`: 65 passed.
- Syntax checks: server.py, pcb_edit.py, sch_edit.py, routing_diag.py,
  backup.py all parse.

---

# 2026-12-01: MCP improvement report (EN4 routing session)

## Summary

- Added `docs/MCP_IMPROVEMENT_REPORT.md`: 10 improvement items from the EN4
  drone FC routing session, prioritized. Top item: missing failure-feedback
  loop (agent repeated the same failed wiring pattern 6+ times because
  mid-wire T-junctions don't connect and no connectivity self-check tool
  existed). Other items: response schema standardization, batch coordinate
  ops (file corruption from raw regex editing), keepout violation detection
  in autoroute, sch/pcb batch op extensions, explain_unconnected debugger,
  set_track_width impact analysis, stitching via suggestions, coordinate
  system documentation, backup/restore UX.

## Reason

User observed: "repeated work that never solved the problem kept being
repeated." Root causes are tool gaps documented with measured session data
(~120 tool calls, 40% retry rate on wiring fixes, 9 raw-file edits with 1
corruption).

## Files Changed

- `docs/MCP_IMPROVEMENT_REPORT.md` (new)
- `log.md`

## Validation

- Report is documentation only; no tool behavior changed.

---

# 2026-12-01: KiCad MCP server draft v0.9.8 (skill auto-loading, pre-release)

*Superseded by the combined v0.9.8 above — this draft was never published to git.*

## Summary

- `src/kicad_mcp/server.py`: `FastMCP("kicad")` now declares server-level
  `instructions` that tell every connecting agent to load the PCB engineering
  skills automatically (`general-pcb-design` first, then the stage-specific
  review skills, `drone-pcb-design` for FC boards), to follow the read-only
  review workflow with dry-run/revision-guard edits, and to prefer LCSC for
  component sourcing and footprints (confirm stock/price with
  `search_lcsc`/`get_lcsc_part`/`check_orderable_pcb_bom`; DigiKey/IC Mart as
  fallback only).
- `src/kicad_mcp/__init__.py`: version bump 0.9.7 -> 0.9.8.
- `README.md`: v0.9.8 release notes.
- No registered tool changed; the registry remains 121 tools.

## Reason

Skills were not applied automatically: each session had to remember to load
them manually. MCP server `instructions` are delivered in the initialize
result, so OpenCode injects them into every session that connects to the
kicad MCP server, making the skill-loading rule automatic.

## Validation

- `python scripts/check_release.py`: OK (version 0.9.8, 121 tools).
- `python scripts/validate_skills.py`: OK (6 skills, 121 registered tools).
- Import check: `mcp.instructions` set and readable from the installed venv
  (editable install, so the running server picks the change up after an MCP
  client restart).
- `pytest tests -q`: 65 passed.

---

# 2026-12-01: KiCad MCP server v0.9.7 (PCB engineering skill suite)

## Summary

- Added six OpenCode skills under `skills/`: `general-pcb-design` (foundational
  standard), `drone-pcb-design`, and the review skills `pcb-schematic-review`,
  `pcb-placement-review`, `pcb-routing-review`, `pcb-manufacturing-review`.
- Added `scripts/install_skills.ps1`: install/update modes, dry-run, `-Force`
  approval, unrelated-skill preservation and post-install verification.
- Added `scripts/validate_skills.py`: frontmatter, skill ID, general-standard
  reference and MCP tool-name validation against the live 121-tool registry.
- Added `docs/SKILLS.md`: architecture, 9-stage workflow, MCP tool mapping,
  installation, invocation, safety and validation report.
- Extended `tests/test_encoding.py` to cover `skills/`, `docs/` and `scripts/`.
- Added `tests/test_skills.py` (3 tests).
- README: v0.9.7 release notes and PCB engineering skills section.
- Included the CPL THT detection fix: explicit `smd` attr wins, `np_thru_hole`
  pads ignored, `*.Cu` required for plated THT; regression tests added.
- Tool registry remains 121 tools; the CPL THT classification behavior is
  improved.

## Files Changed

- `skills/*/SKILL.md` (6 new)
- `scripts/install_skills.ps1` (new)
- `scripts/validate_skills.py` (new)
- `docs/SKILLS.md` (new)
- `tests/test_skills.py` (new)
- `tests/test_encoding.py`
- `src/kicad_mcp/cpl.py`, `tests/test_cpl.py` (CPL THT fix)
- `src/kicad_mcp/__init__.py`
- `README.md`
- `log.md`

## Reason

The PCB engineering rules were previously ad-hoc prompt text. Encoding them as
OpenCode skills makes the review workflow discoverable, repeatable and
auditable, and keeps the read-only/authorization gates explicit.

## Root Cause / Gap

- No repository-managed skill source; skills lived only in the user's global
  OpenCode directory.
- No installer, no frontmatter/tool-name validation and no documentation of the
  9-stage review workflow.
- The encoding guard did not cover `skills/`, `docs/` or `scripts/`.

## Validation

- `python scripts/validate_skills.py`: `OK: 6 skills, 121 registered tools, all
  frontmatter and tool references valid`.
- `python scripts/check_release.py`: `OK: version 0.9.7, 121 tools`.
- `pytest -q --basetemp <writable-temp>`: 65 passed.
- Installer: dry-run, install, re-install, update-without-approval and
  update-with-`-Force` all verified 6/6; the unrelated `kicad` skill was
  preserved.
- 121-tool registry unchanged; the CPL THT fix is covered by regression tests.

# 2026-11-30: Hardcoding cleanup (env vars, constants, single version source)

## Summary

- Replaced hardcoded Java installation paths in `autoroute.py` with
  `JAVA_HOME`, `ProgramFiles`, vendor directories and `jdk-*` globs filtered by
  `MIN_JAVA_MAJOR`.
- Replaced the hardcoded KiCad demo path in `tests/paths.py` with
  `KICAD_DEMO_DIR` or `ProgramFiles/KiCad/*/share/kicad/demos/pic_programmer`
  discovery (newest version first).
- Made `kicad_mcp.__version__` the single version source: `pyproject.toml`
  now uses `dynamic = ["version"]` with `attr = "kicad_mcp.__version__"`.
- Added `scripts/check_release.py` and `tests/test_release.py` to verify the
  README release version and tool count against the package/registry.
- Added LCSC catalog constants `CATALOG_ALUMINUM_ELECTROLYTIC` (1140) and
  `CATALOG_ALUMINUM_POLYMER` (1139); removed the magic numbers from the
  `search_lcsc` docstring.
- Added AGENTS.md rule 19: no hardcoded personal/machine values; use env vars,
  `Path.home()`, placeholders and named constants.

## Files Changed

- `src/kicad_mcp/autoroute.py`
- `src/kicad_mcp/parts/sites/lcsc.py`
- `src/kicad_mcp/server.py` (docstring)
- `tests/paths.py`
- `tests/test_release.py` (new)
- `scripts/check_release.py` (new)
- `pyproject.toml`, `uv.lock`
- `C:\Users\<user>\.config\opencode\AGENTS.md` (local config, rule 19)
- `log.md`

## Reason

The v0.9.6 work exposed hardcoded machine paths (Java installs, KiCad demo)
and duplicated the version string. Future updates should use environment
variables, discovery and named constants so the code works on other machines
and cannot leak local paths.

## Root Cause / Gap

- Java discovery used fixed `Program Files\...\jdk-25*` / `jdk-2[6-9]*`
  patterns instead of `JAVA_HOME` + vendor globs filtered by the minimum
  version.
- `tests/paths.py` hardcoded `Program Files\KiCad\10.0\...`.
- Version `0.9.6` was duplicated in `pyproject.toml` and `__init__.py`.
- LCSC catalog IDs were magic numbers in a docstring.
- No release check verified README version/tool count against the code.

## Validation

- `pytest -q`: 60 passed (57 existing + 3 release checks).
- `scripts/check_release.py`: `OK: version 0.9.6, 121 tools`.
- `uv lock`: updated the editable package to dynamic version; `uv lock --check`
  passed.
- `uv build --wheel`: `kicad_mcp-0.9.6-py3-none-any.whl`; wheel metadata
  `Version: 0.9.6`.
- `autoroute.find_java()` found Java via the `ProgramFiles` vendor glob;
  `check_autorouter` still `ok:true`.
- `tests/paths.py` discovered the demo under `ProgramFiles/KiCad/<version>/...`.
- `ruff check --select E4,E7,E9,F src tests scripts`: only four pre-existing
  `E741` findings in `ipc.py`.

# 2026-11-30: KiCad MCP server v0.9.6 (tooling improvements + autorouter check)

## Summary

Closed the gaps found while building the airgo_gate V6 boards and added a
Freerouting readiness check.  The working tree had an unreleased 0.10.1 bump;
this release renumbers it to **0.9.6** to follow the last git tag `v0.9.5`.

- Autorouter: `check_autorouter` reports the detected JAR version, Java major,
  readiness and manual install steps.  `autoroute` refuses a JAR older than
  2.6.0 and a Java runtime older than 25, returning the install guide.
  A renamed JAR is version-checked from `META-INF/MANIFEST.MF`.
- Manual install skill: `C:\Users\<user>\.config\opencode\skills\kicad\SKILL.md`
  documents the Freerouting 2.6.0 JAR download, manual placement, Temurin 25
  and `check_autorouter` verification.
- LCSC search filters: `search_lcsc` accepts `catalog_ids`, `package`,
  `min_stock` and `basic_only`/`basic_parts`; `get_lcsc_part` and
  `get_lcsc_alternatives` accept `lcsc_id`/`code` aliases, and the
  alternatives tool filters by package and stock.
- Board inspection: `get_board_footprint_info`, `get_pad_info`, `list_tracks`
  and `get_footprint_bbox` read placed footprints, pads, tracks and vias
  without ad-hoc pcbnew scripts.
- Bulk PCB editing: `replace_footprints`, `move_footprint`,
  `set_footprint_attributes`, `set_footprint_lib_id`, `set_via_size`,
  `clear_routing`, `add_board_text`, `widen_net` and `fix_starved_thermals`
  run through `pcb_batch` (one load/save, dry-run, expected revision).
- Schematic: `sch_add_symbol` returns pin sheet positions,
  `sch_get_symbol_pins` reads them for any placed symbol, and `sch_batch`
  applies symbol/wire/label/no-connect/property edits in one save.
- CPL: THT detection now falls back to the pad layer set when the footprint
  `attr` flag is missing; added explicit `D_SMC`/`D_SMA`/`D_SMB` zero-rotation
  entries so polarized diodes are no longer flagged as unknown.
- Net-name handling: pcbnew returns names with a leading sheet-path slash
  (`/+5V_LED`), while the board file and callers use `+5V_LED`.  `find_net`
  and every net filter now try both forms, so `add_tracks`/`widen_net` no
  longer create a duplicate net.
- Diagnostics: `doctor` reports the registered tool count, critical-tool
  presence and the full `check_autorouter` result.
- `get_board_info` adds `tracks_total` (tracks + arcs + vias) to match the
  `import_ses` count.

## Files Changed

- `src/kicad_mcp/autoroute.py`: `MIN_FREEROUTING_VERSION`, `INSTALL_GUIDE`,
  `jar_version` (name + manifest), `check_autorouter`, version guards in
  `autoroute`.
- `src/kicad_mcp/server.py`: `check_autorouter` tool, new PCB/schematic tools,
  LCSC filters and aliases, updated docstrings.
- `src/kicad_mcp/pcb_edit.py`: `_BOARD_QUERY_SCRIPT`, net variant lookup,
  new batch operations and wrappers, slash-tolerant net filters.
- `src/kicad_mcp/sch_edit.py`: `_pin_positions`, `_pinout_from_node`,
  `_embedded_pinout`, `_add_symbol_node`, `sch_get_symbol_pins`, `sch_batch`,
  shared node helpers.  Pins are read from the schematic's embedded
  `lib_symbols` first, so project-local symbols work without a global library.
- `src/kicad_mcp/cpl.py`: pad-based THT fallback, D_SMC/D_SMA/D_SMB rotation
  entries.
- `src/kicad_mcp/board_parser.py`: `tracks_total`.
- `src/kicad_mcp/diagnostics.py`: `mcp_tools` and `freerouting` checks.
- `tests/test_autoroute.py`: JAR version from name/manifest, readiness,
  missing/old JAR, and `autoroute` rejection tests.
- `tests/test_core.py`: board query, tracks_total, bulk PCB dry-run,
  `sch_get_symbol_pins` and `sch_batch` tests.
- `tests/test_cpl.py`: THT detection from pads without an `attr` flag.
- `tests/stdio_test.py`: expected tools include `check_autorouter`.
- `pyproject.toml`, `src/kicad_mcp/__init__.py`: version 0.9.6.
- `README.md`: v0.9.6 section, install tags, 121 tools, autorouter check row.
- `C:\Users\<user>\.config\opencode\skills\kicad\SKILL.md`: new; manual
  Freerouting installation and autoroute workflow.
- `log.md`: this entry.

## Reason

The V6 work needed 13 separate `replace_footprint` calls, manual pcbnew
scripts for footprint attributes/via sizes/board text, repeated fuzzy LCSC
searches, and a manual Freerouting run.  Freerouting 2.6.0 is not bundled and
must be installed manually, so the MCP needs a version/readiness check and
installation guidance instead of failing deep inside the router.

## Root Cause / Gap

- `search_lcsc` did not expose the `catalog_ids` parameter already supported
  by the LCSC adapter, so a `470uF` query returned ceramic capacitors.
- `get_footprint_info` reads library footprints, not placed board footprints.
- `export_cpl` trusted the optional footprint `attr` flag; older footprints
  with through-hole pads but `attr=0` were emitted into the SMT CPL and then
  failed the BOM match.
- `find_net` used `board.FindNet(name)` only; KiCad stores sheet-local nets
  with a leading slash, so `+5V_LED` resolved to `None` and a new net was
  created.
- `autoroute` only discovered the newest JAR and ran it; an older JAR (for
  example 1.9.0) was not rejected, and there was no install guidance.
- New tools require an MCP client restart; `doctor` had no registry check.

## Validation

- `.venv\Scripts\python.exe -m pytest -q`: 57 passed (49 existing + 4 tooling
  + 4 autorouter tests).
- `uvx ruff check --select E4,E7,E9,F src tests`: only four pre-existing
  `E741` findings in `ipc.py`; new code clean.
- `tests/stdio_test.py`: tools/list reports 121 tools; all protocol calls
  passed.
- `doctor`: `ok:true`, `tool_count:121`, critical tools present, Freerouting
  `2.6.0` JAR and Java 25 detected.
- `check_autorouter`: `ok:true`, `version_ok:true`, `jar_version=2.6.0`,
  `java_ok:true`, `java_major=25`, install guide present.
- Sensor V6 schematic: computed pin positions matched 74/74 wire/label/
  no-connect endpoints.
- Project-local symbol (`pic_programmer:DB9`) pin lookup uses the embedded
  `lib_symbols` node; the demo schematic test passes without a global library.
- Main/sensor V6 PCB dry runs: footprint info, bbox, track listing, attribute
  update, move, via resize, clear routing, board text, widen net, thermal fix
  and bulk replace all returned `ok:true`.
- `add_tracks` on a temporary copy with `net="+5V_LED"` returned
  `net="/+5V_LED"` (existing net, no duplicate).
- CPL regression: `export_cpl(origin="lower-left")` produced byte-identical
  files to the existing main (34 rows) and sensor (14 rows) JLCPCB CPLs.

# 2026-11-30: KiCad MCP server v0.10.1 (Freerouting 2.6.0 autoroute)

## Summary

Added an `autoroute` tool that exports a Specctra DSN, runs the Freerouting
2.6.0 executable JAR with a Java 25+ runtime, and imports the SES back into the
board. The JAR is auto-detected from the official KiCad Freerouting plugin
(`Documents/KiCad/<version>/3rdparty/plugins/app_freerouting_kicad-plugin`),
with `FREEROUTING_JAR` / `FREEROUTING_JAVA` overrides.

## Files Changed

- `src/kicad_mcp/autoroute.py`: new; JAR/Java discovery, DSN export, Freerouting
  run, SES import.
- `src/kicad_mcp/server.py`: imports the module as `freerouting` and exposes the
  `autoroute` tool (WRITE; confirm required in safe mode).
- `tests/test_autoroute.py`: new; version sorting, env overrides, command and
  import flow.
- `README.md`, `pyproject.toml`, `src/kicad_mcp/__init__.py`: version 0.10.1.
- `log.md`: this entry.

## Reason

User requested the MCP to use Freerouting 2.6.0 for autorouting; the 1.9.0 JAR
was used manually for the V6 board and produced a weaker route.

## Validation

- `.venv\Scripts\python.exe -m pytest -q`: 49 passed.
- `uvx ruff check --select F401,F811,F841 src tests`: All checks passed.
- `tests/stdio_test.py`: tools/list reports 105 tools; `autoroute` present.

# 2026-11-30: KiCad MCP server v0.10.0 (DeviceMart removal)

## Summary

Removed the DeviceMart adapter and its five tools. www.devicemart.co.kr stopped
accepting TCP connections from this host: DNS resolves to 211.233.64.227, but
port 443 is refused/times out, so search, product lookup, BOM purchasing and the
guest cart could not work.

## Files Changed

- `src/kicad_mcp/parts/sites/devicemart.py`: deleted.
- `src/kicad_mcp/server.py`: removed the DeviceMart session, `search_devicemart`,
  `get_devicemart_product`, the guest-cart tools, the `compare_parts` entry, and
  the `devicemart`/`both` branches in `search_parts`/`get_part`/`bom_purchase_list`.
- `src/kicad_mcp/parts/purchase.py`: removed `_devicemart_options`, the
  `dm_session` parameter and the `devicemart`/`both` site options.
- `src/kicad_mcp/parts/__init__.py`, `parts/sites/__init__.py`: docstrings;
  removed the DeviceMart cart state helper.
- `tests/test_parts.py`, `tests/smoke_live_parts.py`: removed DeviceMart tests
  and smoke calls.
- `README.md`, `pyproject.toml`, `src/kicad_mcp/__init__.py`: version 0.10.0.
- `log.md`: this entry.

## Reason

User requested removal after DeviceMart became unreachable (blocked or
unsearchable). `Test-NetConnection www.devicemart.co.kr:443` returned False;
HTTP requests failed with ECONNREFUSED/ConnectTimeout.

## Validation

- `.venv\Scripts\python.exe -m pytest -q`: 45 passed.
- `uvx ruff check --select F401,F811,F841 src tests`: All checks passed.
- `tests/stdio_test.py`: tools/list reports 104 tools; no DeviceMart tool names.

# 2026-11-23: KiCad MCP server v0.9.2 (multi-layer robustness)

## Summary

Fixed the tool behaviour that blocked a 4-layer 35x35 mm board redesign:
bottom-side footprints were not flipped, inner copper layers were rejected,
project footprint libraries were not resolved, the generic manufacturing
profile omitted inner Gerbers, and staged refills ignored the project rules.
Added footprint deletion, track-width editing and Specctra DSN/SES tools.

## Files Changed

- `src/kicad_mcp/pcb_edit.py`: inner-layer map (In1..In30) in both the
  add-tracks and batch scripts; `place_footprint`/`replace_footprint` flip
  pads/graphics when the target side differs (and skip the flip when a
  bottom-authored library file already loads on B.Cu); new `delete_footprint`
  and `set_track_width` operations; `export_dsn`/`import_ses`; footprint
  resolution receives the board directory.
- `src/kicad_mcp/library.py`: `resolve_footprint(footprint, base_dir)` reads the
  project `fp-lib-table` (`${KIPRJMOD}`), accepts UNC/absolute and board-relative
  `.kicad_mod` paths, and falls back to a file-name search.
- `src/kicad_mcp/paths.py`: `os.replace` retries on WinError 5/32; staging copies
  now carry the sibling `.kicad_pro` so pcbnew uses project netclasses/rules.
- `src/kicad_mcp/manufacturing.py`: `default_layers()` reads the board's copper
  count and includes In1..In(n-2); inner Gerber extensions added to the check.
- `src/kicad_mcp/server.py`: `delete_footprint`, `set_track_width`, `export_dsn`,
  `import_ses` tools; `sch_delete_item` accepts `uuid`/`item_uuid`; `pcb_batch`
  documents all operation parameters.
- `pyproject.toml`, `src/kicad_mcp/__init__.py`: version 0.9.2.
- `README.md`, `log.md`: release notes.

## Reason

User requested all MCP issues found during the drone ESP32-2 Rev D routing work
be fixed and released as v0.9.2.

## Validation

- `uv run --extra dev pytest -q`: 40 passed.
- Manual checks on a copy of the 35x35 mm 4-layer board:
  - standard F.Cu footprint placed on B.Cu -> pads/graphics on B.*; bottom-authored
    library footprint stays on B.Cu; front placement unchanged.
  - `replace_footprint` on a bottom footprint keeps B.Cu and transfers pad nets.
  - `add_tracks` on In2.Cu works; `set_track_width` changes the segment.
  - `delete_footprint` removes the footprint and saves.
  - `export_dsn` contains the project netclasses (Power/Motor/USB/Battery).
  - `manufacturing_profile` default layers include In1/In2 and all 11 layer
    checks pass.
  - `refill_first` on a staged copy keeps all 99 GND pads in one group (263
    items) instead of re-fragmenting the plane.

# 2026-11-17: KiCad MCP server v0.8.1 (maintenance)

## Summary

Bumped the package from 0.8.0 to 0.8.1 so the published tag includes the
cleanup commit (UTF-8 enforcement, dead-code removal, standalone parts server
removed). No functional changes: same 91 tools and 4 resources as v0.8.0.

## Files Changed

- `pyproject.toml`: version 0.8.1.
- `src/kicad_mcp/__init__.py`: `__version__` 0.8.1.
- `README.md`: current release, install snippets and version history updated to
  0.8.1 (the `kicad-python>=0.8.0` dependency pin is unchanged).
- `log.md`: this entry.

## Reason

User requested that the UTF-8/cleanup work be part of the deployed tag rather
than only on `main`.

## Validation

- `pytest -q`: 29 passed (core + parts + UTF-8 guard).
- `ruff check --select F401,F811,F841`: clean.
- UTF-8 scan: all repository text files valid UTF-8, no BOM.
- `tests/stdio_test.py`: 91 tools, protocol checks passed.

# 2026-11-17: v0.8.0 follow-up (UTF-8 enforcement, dead code removal)

## Summary

Enforced UTF-8 (no BOM) for every source, test and documentation file, removed
code left over from the parts-purchase merge and pre-existing unused code, and
deleted the now-redundant standalone `parts-purchase` server.

## Files Changed

- `.editorconfig` (new): `charset = utf-8`, final newline, 4-space Python indent.
- `tests/test_encoding.py` (new): fails if any `src/`/`tests/` file, `README.md`,
  `log.md` or `pyproject.toml` is not valid UTF-8 or has a BOM.
- `src/kicad_mcp/server.py`: dropped the unused `netlist_rev` assignment.
- `src/kicad_mcp/pcb_edit.py`: removed unused `os` and `datetime` imports.
- `src/kicad_mcp/parts/sites/digikey.py`: removed the unused `_clean` helper and
  the now-unused `re` import.
- `tests/test_core.py`: removed an unused `fp` assignment.
- `README.md`: documented the UTF-8 rule and updated the test count (29).
- `DEV_APP/MCP/parts-purchase/`: deleted (code lives in `kicad_mcp.parts` and in
  this repository's history; credentials and cart cookies remain under
  `~/.config/opencode/parts-purchase/`).

## Reason

User requirement: all code must be UTF-8 and unnecessary code must be removed.

## Validation

- `pytest -q`: 29 passed (includes the new encoding guard).
- `ruff check --select F401,F811,F841`: clean.
- UTF-8 scan of all 48 repo text files: valid UTF-8, no BOM.
- `tests/stdio_test.py`: 91 tools, protocol checks passed.

# 2026-11-17: KiCad MCP server v0.8.0 (vendor part search merged in)

## Summary

Merged the standalone `parts-purchase` MCP server into this package as
`kicad_mcp.parts` and exposed 14 new tools on the single `kicad` server:
DigiKey Korea / IC Mart / DeviceMart search, product lookup, price comparison,
BOM purchase lists with availability and KRW totals, a strict DigiKey BOM
check, and DeviceMart guest-cart add/view/remove. The separate `parts` MCP
process is no longer needed.

## Files Changed

- `pyproject.toml`: version 0.8.0; added `requests>=2.31.0` and
  `beautifulsoup4>=4.12.0`.
- `src/kicad_mcp/__init__.py`: `__version__` 0.8.0.
- `src/kicad_mcp/parts/__init__.py` (new): state-dir helper for guest cookies
  (`KICAD_MCP_PARTS_STATE_DIR`, default
  `~/.config/opencode/parts-purchase/state`).
- `src/kicad_mcp/parts/http.py` (new): rate-limited requests session with
  optional cookie persistence.
- `src/kicad_mcp/parts/purchase.py` (new): BOM purchase-list builder (was
  `parts_mcp/bom.py`).
- `src/kicad_mcp/parts/sites/{digikey,icmart,devicemart}.py` (new): vendor
  adapters.
- `src/kicad_mcp/server.py`: `parts` import, `READ_ONLY_NET`/`WRITE_NET`
  annotations, lazily-created vendor sessions, `_safe` helper, and 14 tools
  registered before the resources.
- `tests/test_parts.py` (new): 15 parser/BOM tests ported from parts-purchase.
- `tests/smoke_live_parts.py` (new): live read-only vendor smoke test.
- `README.md`: rewritten for v0.8.0 (installation, part-search setup, full tool
  list, safety, tests, limits, version history).

## Reason

User requested that the part-search/purchase capability live inside the KiCad
MCP rather than in a separate server.

## Root Cause / Gap

`kicad-mcp` 0.7.0 had no vendor access: `bom_enrich` merged a local CSV/JSON
database only. Live search, pricing, stock and carts were implemented in
`DEV_APP/MCP/parts-purchase` (parts-purchase-mcp 0.1.0), a separate process with
its own venv and opencode entry.

## Validation

- `uv run --with pytest pytest -q`: 28 passed (13 core + 15 parts).
- `tests/stdio_test.py`: MCP handshake, `tools/list` = 91 tools, sample calls
  passed.
- `tests/smoke_live_parts.py`: live DigiKey (KRW tiers, product NE555S-13),
  IC Mart and DeviceMart searches passed.
- DeviceMart guest cookies migrated to
  `~/.config/opencode/parts-purchase/state/devicemart_cookies.json`.
- Known issue (pre-existing, environment): editable installs on the non-ASCII
  network share break `site` while reading `__editable__*.pth`
  (`UnicodeDecodeError: 'cp949'`); tests were run from a local ASCII copy. The
  uvx install is unaffected.

## Notes

- `parts-purchase` source and its opencode entry are kept/disabled separately;
  removing the `parts` entry from `opencode.jsonc` avoids duplicate tools.
- Cart writes still require `confirm=True`; no checkout/payment automation.
- DigiKey credentials remain at
  `~/.config/opencode/parts-purchase/digikey.json` (override:
  `PARTS_MCP_DIGIKEY_CREDENTIALS`).

# 2026-11-17: KiCad MCP server v0.7.0 (version bump)

## Summary

Bumped the package and runtime version from 0.6.0 to 0.7.0. No functional code
changes; this release marks the version used for the airgo_gate
DigiKey-orderable BOM workflow.

## Files Changed

- `pyproject.toml`: version 0.7.0.
- `src/kicad_mcp/__init__.py`: `__version__` 0.7.0.
- `README.md`: current release reference 0.7.0.
- `log.md`: this entry.

## Reason

User requested the KiCad MCP server be updated to 0.7.0 and pushed to Git.

## Root Cause / Gap

The package and runtime version were 0.6.0.

## Validation

- `uv run --with pytest pytest -q`: 13 passed.
- Version strings: `pyproject.toml`, `src/kicad_mcp/__init__.py`, `README.md` = 0.7.0.
- NOT verified: new functional behavior (none added); live MCP reload requires an
  opencode restart after the Git tag/config update.

# 2026-11-16: KiCad MCP server v0.6.0 (fresh nets, structured checks, transactional editing)

## Summary

Upgraded the v0.5.2 server to v0.6.0 with the improvements requested from the
airgo_gate session:

- Fresh netlist export by default for `list_nets`/`trace_net`, with `refresh`,
  `expected_revision`, source/netlist mtime and SHA-256 metadata.
- KiCad 10 `get_board_info` net parsing (pad-level `(net "name")`), board
  thickness, stackup, netclasses, unconnected pads and optional schematic-net
  merge.
- Structured, paginated DRC/ERC: deterministic violation IDs, severity/type/net,
  item UUID/position/net, summaries by severity/type/net, report SHA-256.
- Transactional PCB editing: `pcb_batch` (single pcbnew process, dry-run,
  rollback, expected revision, local staging + atomic save), plus
  `set_pad_net`, `set_footprint_value`, `replace_footprint`, `place_footprint`,
  `set_zone_connection`, `add_zone`, `add_keepout`, `set_zone_priority`,
  `remove_islands`, `delete_zone`.
- Schematic text editing: `sch_add_wire`, `sch_add_label`,
  `sch_add_no_connect`, `sch_set_value`, `sch_set_property`, `sch_add_symbol`
  (flattens `extends` symbols and embeds `lib_symbols`), `sch_delete_item`.
- Library search: `search_symbols`, `search_footprints`, `get_pinout`,
  `get_footprint_info`, `list_libraries`.
- Mechanical checks: `mechanical_check`, `check_courtyard`, `check_3d_models`,
  `board_edge_clearance`.
- Manufacturing: `export_step`, `export_pdf`, `manufacturing_profile` (standard
  Gerber layer set, drill report, POS/BOM/STEP/PDF, SHA-256 manifest),
  `verify_manufacturing_output`.
- BOM: PWR_FLAG exclusion, `bom_enrich` (MPN/Manufacturer/Supplier/Stock/
  Alternate + CSV/JSON database merge), `bom_validate_mpn`.
- Safety/protocol: `doctor`, `self_test`, resources `kicad://board`,
  `kicad://schematic`, `kicad://schematic-file/{path*}`, `kicad://project/{path*}`,
  progress reporting, output schemas, `confirm`/`dry_run`, safe mode
  (`KICAD_MCP_SAFE_MODE=1`), atomic writes and project locks.
- Live IPC: `ipc_batch` (begin/push/drop commit = one undo step),
  `ipc_get_schematic`.

## Files Changed

- `src/kicad_mcp/paths.py` (new): path normalization, SHA-256 revisions,
  atomic writes, local staging, collision-safe backups, project locks.
- `src/kicad_mcp/sexpr.py`: quoted-token preservation, serializer, walk/clone/
  remove helpers.
- `src/kicad_mcp/board_parser.py`: KiCad 10 nets, thickness, stackup,
  netclasses, Edge.Cuts arcs, unconnected pads, optional schematic net merge.
- `src/kicad_mcp/kicad_cli.py`: fresh netlist metadata, structured/paginated
  DRC/ERC, BOM filtering, standard Gerber profile, drill report, STEP/PDF,
  revision metadata.
- `src/kicad_mcp/pcb_edit.py`: local staging for every pcbnew run, transactional
  `pcb_batch`, pad/footprint/value/net/zone/keepout operations, GC-safe
  keep-alive for SWIG objects.
- `src/kicad_mcp/ipc.py`: live schematic summary, transactional IPC batch.
- `src/kicad_mcp/sch_edit.py` (new): schematic text editing with backup,
  atomic write and re-parse validation.
- `src/kicad_mcp/library.py` (new): symbol/footprint index, search, pinout,
  footprint info and `extends` flattening.
- `src/kicad_mcp/mechanical.py` (new): courtyard, 3D model and edge-clearance
  checks.
- `src/kicad_mcp/manufacturing.py` (new): manufacturing profile + manifest
  verification.
- `src/kicad_mcp/bom.py` (new): BOM enrichment and MPN validation.
- `src/kicad_mcp/diagnostics.py` (new): doctor + self test.
- `src/kicad_mcp/server.py`: 77 tools, annotations, output schemas, resources,
  progress, confirm/dry-run, revision guards.
- `tests/test_core.py` (new): 13 pytest checks.
- `tests/stdio_test.py`: expected tool set (77 tools).
- `pyproject.toml`, `README.md`, `log.md`: version 0.6.0 and docs.

## Reason

The v0.5.2 server returned stale netlists (`A1.34` unconnected instead of
`BUZZER_DRIVE`, `A1.15` missing `TTP_OUT_3V3`), reported `nets: []` for KiCad 10
boards, truncated large DRC output, and required one-off pcbnew/schematic text
scripts for pad nets, zones, symbols and library placement.

## Root Cause

1. `list_nets`/`trace_net` only exported when the netlist file was missing.
2. `board_parser` assumed the KiCad 7-9 root `(net N "name")` table; KiCad 10
   stores `(net "name")` on pads/tracks/vias/zones.
3. DRC/ERC returned an unbounded list with no summary/filter/page metadata.
4. PCB edits loaded and saved directly on the target path; pcbnew SaveBoard
   crashed on Korean UNC paths (`0xC0000005`) and each operation was a separate
   save.
5. No schematic/library/zone/mechanical/manufacturing/BOM enrichment tools.

## Validation

- `tests/test_core.py`: 13/13 passed (sexpr, board parser, netlist freshness,
  DRC pagination, PCB batch dry-run/edit, pad/zone dry-run, schematic edit +
  netlist export, library search/pinout, mechanical, manufacturing + manifest
  verify, BOM enrich/validate, paths/revision/backup/lock, doctor).
- `tests/integration_test.py`: 19/19 passed.
- `tests/stdio_test.py`: 77 tools; protocol calls passed; resources listed.
- `main_board_v5`: fresh netlist `A1.34=/BUZZER_DRIVE`,
  `A1.15=/TTP_OUT_3V3`; `get_board_info` 29 PCB named nets + 28 unconnected
  pads, `net_count_all=53` with schematic merge, thickness 1.6 mm, netclass
  `Default`.
- `main_board_v5` manufacturing profile: 18 files, all 9 Gerber layers present,
  PTH/NPTH drill files, manifest verified (18/18 SHA-256).
- `main_board_v5` BOM: PWR_FLAG removed; enriched BOM reports missing MPNs.
- DRC parser on the older 344-violation report: 344 violations + 63
  unconnected, severity/type/net summaries and pagination correct.
- Mechanical: courtyard/3D/edge checks run; F1 missing 3D model and 5
  footprints without a model reported.
- SaveBoard staging: batch dry-run leaves the original unchanged; edit creates a
  timestamped backup and returns the new revision.

# 2026-11-16: KiCad_MCP deployment (v0.5.2, GitHub + uvx)

## Summary

Published the project as the public GitHub repository `skfine24/KiCad_MCP`
(tag `v0.5.2`) and made it installable/runnable through `uvx`. opencode now
uses the tagged GitHub source instead of the local virtualenv.

## Files Changed

- `.gitignore`, `LICENSE`, `MANIFEST.in` (new)
- `pyproject.toml`: src layout `package-dir`, README, SPDX MIT license,
  authors, classifiers, project URLs, dependency bounds, `kicad-mcp` entry point
- `README.md`: GitHub/uvx install, opencode config, local dev, tests, live IPC
- `tests/paths.py` (new): copies the KiCad `pic_programmer` demo into a temp dir
- `tests/integration_test.py`, `tests/stdio_test.py`: portable paths and
  `sys.executable`
- `C:\Users\<user>\.config\opencode\opencode.jsonc`: `mcp.kicad.command` ->
  `uvx --from git+https://github.com/skfine24/KiCad_MCP.git@v0.5.2 kicad-mcp`
- `log.md`: this entry

## Reason

The project had no git/packaging metadata and opencode was tied to a local
virtualenv; tests and configuration used machine-specific paths.

## Root Cause

- `pyproject.toml` lacked `package-dir` for the `src/` layout, so a wheel/sdist
  could not be built reliably.
- No `.gitignore`/`LICENSE`; dev artifacts (`.venv`, `boards`, `__pycache__`)
  were in the working tree.
- Tests hardcoded `C:\Users\...\Temp\opencode\kicad-test` and the local venv
  Python.
- opencode `mcp.kicad.command` pointed to the local `.venv` Python.

## Validation

- `uv build` -> `kicad_mcp-0.5.2-py3-none-any.whl` and `.tar.gz`; wheel contains
  only `kicad_mcp/` + `py.typed` + license/metadata; sdist excludes `boards`,
  `.venv`, `__pycache__`.
- Wheel installed in a clean Python 3.12 venv (fastmcp 4.2.0, kicad-python
  0.8.0); `tests/stdio_test.py` -> 38 tools, protocol calls passed.
- `tests/integration_test.py` -> 19/19; `tests/stdio_test.py` -> 38 tools
  (editable install).
- GitHub repo `skfine24/KiCad_MCP` public; tag `v0.5.2`; `uvx` from the tag ->
  38 tools (initialize + tools/list).
- GitHub release `v0.5.2` with `kicad_mcp-0.5.2-py3-none-any.whl` and
  `kicad_mcp-0.5.2.tar.gz` assets.
- opencode config updated; restart required to load the new command.

# 2026-11-16: KiCad MCP server v0.5.2 (`ipc_open_board` launcher)

## Summary

Added `ipc_open_board`: the KiCad IPC API has no open-document command, so this
tool launches `pcbnew.exe` with the PCB path and waits until the board appears
in IPC. If `pcbnew.exe` is already running it does not launch a second editor;
it waits for the requested board or reports that the board must be opened
manually. Server now exposes 38 tools.

## Files Changed

- `src/kicad_mcp/ipc.py`: `_find_pcbnew`, `_pcbnew_running`, `open_board`
- `src/kicad_mcp/server.py`: `ipc_open_board` tool (38 total)
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.5.2
- `tests/stdio_test.py`: expected tool set (38 tools)
- `README.md`: Live IPC tool row

## Reason

User asked whether opencode can open the PCB editor document. The IPC command
set (`GetOpenDocuments`, `SaveDocument`, `RevertDocument`, `RunAction`, ...)
has no open-document request, so a client cannot open a board through IPC. A
PCB editor must be started with the file; `pcbnew.exe <board>` does that and
starts the API server for the new instance.

## Root Cause

1. `kipy`/KiCad IPC only works with documents that are already open; no
   `OpenDocument`/`OpenBoard` command exists in `editor_commands_pb2`.
2. Launching `pcbnew.exe` while another editor is running can replace/duplicate
   the editor, so `open_board` checks `tasklist` and refuses to launch when
   `pcbnew.exe` is already running.

## Validation

- `ipc.open_board(...)` with the board already open -> `already_open:true`, no
  second `pcbnew.exe` process.
- Manual launch (`pcbnew.exe` with the fixed board) -> IPC `connected:true`,
  `open_board=airgo_gate_main.kicad_pcb`.
- Live board: 42 footprints, 674 tracks, 72 vias, 132 pads, 2 zones, 28 nets;
  `XSHUT3_DRIVE` 33 tracks, LO `25e91a86` (61.305,33.605)->(50.75,33.605),
  diagonal `64934534` (54.8,27.1)->(61.305,33.605), MID/ladder UUIDs absent.
- `tests/stdio_test.py`: 38 tools, protocol tests passed.
- `tests/integration_test.py`: 19/19 passed.

# 2026-11-16: KiCad MCP server v0.5.1 (IPC tool import + stdout JSON parse fixes)

## Summary

Fixed two defects found when exercising v0.5.0: `server.py` did not import
`ipc`, so all `ipc_*` tools raised `NameError: name 'ipc' is not defined`; and
`pcb_edit._run_script` parsed only the last stdout line, so SWIG warnings printed
after the JSON made `delete_tracks` report `ok:false` even though the edit had
applied.

## Files Changed

- `src/kicad_mcp/server.py`: import `ipc`
- `src/kicad_mcp/pcb_edit.py`: `_run_script` searches stdout lines for the JSON
  object instead of assuming the last line
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.5.1

## Reason

The v0.5.0 IPC tools were registered but unusable; `delete_tracks` returned a
false failure on the airgo_gate board cleanup.

## Root Cause

1. The new IPC tools reference the module-level `ipc` name, but only
   `_ipc_status_safe()` imported it locally.
2. KiCad's SWIG bindings emit warnings on stdout after the script's JSON line.

## Validation

- `server.ipc_board_info()` -> `airgo_gate_main.kicad_pcb`, counts OK.
- `delete_tracks`/`trim_track` applied; `find_duplicate_tracks` 0 pairs / 0
  dangling; DRC 0 errors/warnings/unconnected.

# 2026-11-16: KiCad MCP server v0.5.0 (live IPC design tools)

## Summary

Fixed IPC status reporting and added live IPC tools for designing against the
open KiCad board: `ipc_board_info`, `ipc_list_nets`, `ipc_list_items`,
`ipc_get_selection`, `ipc_items_at_point`, `ipc_add_track`, `ipc_add_via`,
`ipc_delete_items`, `ipc_save`, `ipc_refill_zones`, `ipc_set_active_layer`.
Server now exposes 37 tools.

## Files Changed

- `src/kicad_mcp/ipc.py`: `get_status` reports transport connected + api_version +
  open_board with a separate `board_error` (`Board.name` instead of the removed
  `get_file_name`); new `board_info`, `list_nets`, `list_items`, `get_selection`,
  `items_at_point`, `add_track`, `add_via`, `delete_items`, `save_board`,
  `refill_zones_live`, `set_active_layer`
- `src/kicad_mcp/server.py`: 11 IPC tools registered (37 total)
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.5.0
- `tests/integration_test.py`: `t_ipc` exercises `board_info`/`list_nets` when a
  live board is open (19 checks)
- `tests/stdio_test.py`: expected tool set (37 tools)
- `README.md`: IPC tool row, status note

## Reason

The KiCad API server was enabled but `get_kicad_version` reported
`connected:false` because kipy 0.8.0's `Board` has no `get_file_name()`; the
file-only MCP also could not inspect or edit the live design.

## Root Cause

1. `ipc.get_status` used `board.get_file_name()`, removed in kipy 0.8.0;
   `Board.name` is the file name.
2. Document commands (`GetOpenDocuments`) require an open PCB editor; the status
   collapsed that into `connected:false`.
3. No live-board tools existed for design inspection/editing.

## Validation

- `tests/integration_test.py`: 19/19 passed; `t_ipc` -> `connected:true`,
  `open_board=airgo_gate_main.kicad_pcb`, `board_info`/`list_nets` OK.
- `tests/stdio_test.py`: 37 tools; `get_kicad_version` reports `connected:true`,
  KiCad 10.0.8 / API 10.0.6, `open_board`.
- Live board: `board_info` (42 footprints, 679 tracks, 72 vias, 132 pads,
  2 zones, 28 nets), SCL tracks 91, `items_at_point` at (47.2575, 10.4275) ->
  track + pad; `add_track`/`add_via` -> 680/73, `delete_items` -> 679/72
  (content restored).

# 2026-11-16: KiCad MCP server v0.4.0 (PCB delete/trim/prune + stronger validation)

## Summary

Added PCB edit tools needed by the redundant-copper cleanup: `delete_tracks`
(batch, tracks and vias by UUID), `trim_track` (move the endpoint nearest to
`from_mm` to `to_mm`), and `prune_dangling` (iterative dangling-track removal,
pad-safe by default). Enhanced `find_duplicate_tracks`: parallel pairs are
classified loop vs series via biconnected components, and single-layer/isolated
vias are reported using `CONNECTIVITY_DATA.IsConnectedOnLayer`. `run_drc` gained
`refill_first` to refill zones before DRC so stale fills do not produce false
clearance errors. Server now exposes 26 tools.

## Files Changed

- `src/kicad_mcp/pcb_edit.py`: `add_tracks`/`add_via` return UUIDs;
  `_DELETE_TRACKS_SCRIPT`, `_TRIM_TRACK_SCRIPT`, `_PRUNE_ONE_SCRIPT`;
  `delete_tracks`, `trim_track`, `prune_dangling`; `find_duplicate_tracks`
  classification + single-layer/isolated vias
- `src/kicad_mcp/server.py`: 3 new tools, `run_drc(refill_first)`, updated docs
  (26 tools)
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.4.0
- `tests/integration_test.py`: `t_delete_trim`; duplicate test asserts
  single-layer/isolated vias and pair classification (19 checks)
- `tests/stdio_test.py`: expected tool set (26 tools)
- `README.md`: tool table, test count

## Reason

The airgo_gate redundant-copper cleanup needed 17 segment + 2 via deletions and 6
endpoint trims; the MCP had no delete/trim tools, so one-off pcbnew scripts were
used. The cleanup also exposed false positives (series jogs flagged as parallel
pairs), single-layer vias only DRC caught, and a stale-zone-fill false clearance
error after trims.

## Root Cause

1. PCB editing was add-only; deletions/trims had no tool.
2. Parallel-pair detection is geometric only; series jogs overlap in projection.
3. Via connectivity on one layer was only checked by DRC.
4. DRC runs against the current fill; a trim can leave the fill stale.

## Validation

- `tests/integration_test.py`: 19/19 passed; delete/trim/prune round-trip on a
  demo copy, duplicate test covers exact/parallel/duplicate-via plus
  single-layer and isolated vias and pair classification.
- `tests/stdio_test.py`: 26 tools over real stdio; `find_duplicate_tracks` call OK.
- airgo_gate main board: `find_duplicate_tracks` -> 679 segments / 72 vias, 0
  duplicates/overlaps/dangling/single-layer/isolated; 1 parallel pair
  (XSHUT3_DRIVE) classified `loop` (left as-is: removal would orphan a branch).
- `run_drc(refill_first=True)` on a board copy: refill OK, 0 errors, 0
  unconnected (3 `lib_footprint_mismatch` warnings only because the copy is
  outside the project library context).

# 2026-11-16: KiCad MCP server v0.3.0 (duplicate/redundant track validation)

## Summary

Added `find_duplicate_tracks`: exact duplicate segments, duplicate vias,
collinear overlapping segments, parallel same-net pairs (perpendicular gap and
projected overlap), zero-length segments and dangling track ends (KiCad
connectivity). Server now exposes 23 tools. Motivated by a redundant SCL loop on
the airgo_gate main board that exact-duplicate and DRC checks missed.

## Files Changed

- `src/kicad_mcp/pcb_edit.py`: `_DUPLICATE_TRACKS_SCRIPT` + `find_duplicate_tracks`
- `src/kicad_mcp/server.py`: tool registered (23 total)
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.3.0
- `tests/integration_test.py`: `t_duplicate_tracks` (18 checks)
- `tests/stdio_test.py`: expected tool set includes `find_duplicate_tracks`
- `README.md`: tool table, test count

## Reason

The airgo_gate main board routed SCL as two parallel F.Cu traces (0.635 mm
apart, 70.485 mm overlap) joined at both ends. The existing checks only looked
for identical endpoints/overlaps; DRC does not flag redundant same-net loops.

## Root Cause

Redundant autorouter loops are geometrically distinct (parallel, not
overlapping) and electrically connected at both ends, so neither DRC
(clearance/unconnected) nor exact-duplicate scans surface them. The new tool
compares parallel same-net segments by perpendicular gap and projected overlap,
and cross-checks dangling ends with KiCad's connectivity engine
(`TestTrackEndpointDangling`).

## Validation

- `tests/integration_test.py`: 18/18 passed; the duplicate test adds identical
  (reversed) segments, a 0.5 mm parallel pair and duplicate vias and asserts all
  are reported.
- `tests/stdio_test.py`: 23 tools over real stdio.
- airgo_gate main board (before fix): SCL pair gap 0.635 mm / overlap 70.485 mm;
  LED_DRIVE (B.Cu), NANO_5V, XSHUT4_DRIVE and XSHUT3_DRIVE (2 pairs) also
  reported; 2 dangling ends on XSHUT1_DRIVE/XSHUT2_DRIVE.
- airgo_gate main board (after SCL fix): SCL pair gone, segment/via counts
  694/74, DRC 0 errors/warnings/unconnected, connectivity 0 unconnected.
- airgo_gate main board (after full redundant-copper cleanup): 679 segments /
  72 vias, 0 duplicates/overlaps/dangling, 1 parallel pair (XSHUT3_DRIVE; later
  classified loop in v0.4.0), DRC 0 errors/warnings/unconnected, connectivity
  0 unconnected.

# 2026-11-16: KiCad MCP server v0.2.0 (PCB editing + connectivity analysis)

## Summary

Added PCB editing and copper-connectivity analysis tools to kicad-mcp, driven by
needs found while repairing the airgo_gate main board (isolated GND fill islands
on J1.2/A1.4 that DRC barely surfaced). Server now exposes 22 tools. Source and
venv moved to `Y:\Dev_APP\pc_app\mcp-cad` (C:\Dev_APP deprecated by user).

## Files Changed

- `src/kicad_mcp/pcb_edit.py` (new): add_tracks, add_via, refill_zones,
  find_isolated_islands, edit_begin, edit_commit; pcbnew scripts run via the
  KiCad bundled python with a params-JSON protocol (one JSON line on stdout)
- `src/kicad_mcp/kicad_cli.py`: `_parse_check_report` now includes violation and
  unconnected items with description, position (mm) and uuid; `export_gerbers` /
  `export_drill` return only newly written files via mtime diff plus
  `files_in_output_dir`; `run_drc` accepts `.bak` backups via a temp
  `.kicad_pcb` copy; `_require_file` accepts `.bak` for PCB tools
- `src/kicad_mcp/server.py`: 6 new tools registered (22 total)
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.2.0
- `tests/integration_test.py`: islands, add_edit_tools, edit_begin_commit tests;
  t_drc asserts items structure; t_drill asserts only .drl files are reported
- `tests/stdio_test.py`: expected tool set extended (22 tools over real stdio)
- `README.md`: tool table, Y:\ paths, test counts
- `.venv/`: copied from C:\Dev_APP and retargeted
  (`__editable__.kicad_mcp-0.1.0.pth` -> `Y:\Dev_APP\pc_app\mcp-cad\src`)

## Reason

During the airgo_gate main-board repair (J1.2/A1.4 GND island defects) the
agent had to hand-write pcbnew scripts for every edit, DRC output lacked
positions, and exports returned stale directory listings. These tools encode
that workflow.

## Root Cause (issues found and fixed during build)

1. `pcbnew.LoadBoard()` returns None for any suffix other than `.kicad_pcb`
   (e.g. `.bak` backups) -> wrappers run such files on a temp `.kicad_pcb`
   copy; edit results are copied back on success.
2. `PCB_TRACK.GetWidth()` without a layer argument asserts on vias and hangs
   the process (wx assert dialog) -> vias use `GetWidth(pcbnew.F_Cu)`.
3. `zone.GetFilledPolysList()` asserts when the zone has no fill entry for the
   requested layer and can hang -> only called for layers the zone is on.
4. Iterating zone layers with `range(GetCopperLayerCount())` yields {0,1} and
   misses `B_Cu` (31) on 2-layer boards -> B.Cu zone islands were never
   enumerated, reporting 9 false isolated groups; iterate
   `[l for l in range(32) if IsCopperLayer(l)]` instead.
5. Fill keeps a clearance slot around tracks, so island contact detection must
   sample track endpoints (pad/via centers), not the centerline.
6. Thermal spokes span the clearance annulus; pads/vias are detected by ring
   samples at `hw*0.99` and `hw+0.1` (inside the 0.2 mm clearance gap, so
   unconnected items never false-hit).

## Validation

- `tests/integration_test.py`: 17/17 passed (KiCad 10.0.6 demo project).
- `tests/stdio_test.py`: MCP handshake + tools/list -> 22 tools, passed.
- Real-data check on airgo_gate main board (UNC path, Korean directory names):
  pre-fix backup -> 3 groups, 2 isolated (J1.2: 3 islands/60.3 mm2,
  A1.4: 2 islands/23.7 mm2) exactly matching the known defects and DRC's
  2 unconnected items; repaired board -> 1 group, 0 isolated, matching DRC
  0 unconnected (24 F.Cu + 11 B.Cu islands all merged).
- DRC items detail verified on the backup (positions in mm + uuid per item).
- `.bak` DRC works via temp copy; edit round-trip (backup file creation,
  add_tracks/add_via/refill_zones on a temp copy) verified in tests.

# 2026-10-21: KiCad MCP server v0.1.0 (Phase 1)

## Summary

Built a from-scratch MCP server for KiCad 10 in `C:\Dev_APP\pc_app\mcp-cad`:
16 tools covering project creation, schematic analysis, netlist connectivity,
ERC/DRC validation, and manufacturing exports (Gerber/drill/BOM/pos/render),
registered in opencode's global config.

## Files Changed

- `pyproject.toml`, `README.md`, `log.md` (new)
- `src/kicad_mcp/__init__.py`, `__main__.py`, `py.typed` (new)
- `src/kicad_mcp/server.py` (new, FastMCP server, 16 tools)
- `src/kicad_mcp/kicad_cli.py` (new, kicad-cli subprocess wrapper)
- `src/kicad_mcp/sexpr.py` (new, minimal S-expression parser)
- `src/kicad_mcp/sch_parser.py` (new, read-only schematic + netlist reader)
- `src/kicad_mcp/board_parser.py` (new, read-only PCB reader)
- `src/kicad_mcp/ipc.py` (new, kipy live connection status)
- `tests/integration_test.py`, `tests/stdio_test.py` (new)
- `C:\Users\<user>\.config\opencode\opencode.jsonc` (added `mcp.kicad` block)

## Reason

User requested (1) a self-built KiCad MCP server and (2) an ESP32-S3 + VL53L0X
IoT board design. Phase 1 delivers the MCP server so Phase 2 design work can
use it (create project, run ERC/DRC, export manufacturing files).

## Root Cause (issues found and fixed during build)

1. `sexpr.parse()` returned the outer wrapper list; readers expected the root
   node -> `load_file()` now returns `tree[0]`.
2. Netlist `net`/`comp` nodes are nested inside `(nets ...)`/`(components ...)`
   sections, not direct root children -> `read_netlist()` now searches within
   the sections.
3. kipy 0.8.0 has no `KiCad.create()`/`KiCad.connect()`; correct entry is
   `KiCadClient(socket_path, name, token, timeout)` + `KiCad.from_client()`.
   Windows default socket: `ipc://%TEMP%\kicad\api.sock`.
4. `kicad-cli api-server` (headless IPC) does not exist in KiCad 10.0.6 stable
   -> live IPC requires the KiCad GUI with API server enabled.
5. KiCad 10 `.kicad_pcb` footprints store reference/value as
   `(property "Reference" ...)` (KiCad 8+), not `(fp_text reference ...)`;
   board_parser checks both for compatibility.

## Validation

- `tests/integration_test.py`: 14/14 passed against KiCad 10.0.6 demo project
  (pic_programmer): version, read_schematic, list_components,
  export_netlist+list_nets (111 nets), run_erc, run_drc, get_board_info,
  export_gerbers, export_drill, export_bom, export_pos, render_pcb,
  create_project, ipc_status.
- `tests/stdio_test.py`: MCP handshake (initialize, tools/list -> 16 tools,
  tools/call get_kicad_version and read_schematic) passed over real stdio.
- opencode config JSON validated with node JSON.parse; server restart required
  for the MCP registration to load (user must restart opencode).
- IPC `get_status` fails gracefully (ConnectionError) when KiCad GUI is not
  running; full IPC round-trip still unverified until KiCad GUI is started
  with API server enabled.

## 2026-11-18 - v0.9.0: LCSC orderable-BOM sourcing workflow

### Summary
- Added `parts/sites/lcsc.py` (LCSC public JSON search/product API).
- Added `sourcing.py`: reads a schematic, groups components, searches LCSC,
  classifies orderable/needs_review/low_stock/not_found/not_orderable, and
  writes LCSC/MPN/Manufacturer/Supplier/Supplier Part/Stock/Datasheet
  properties back to the schematic in one save.
- New tools: `search_lcsc`, `search_lcsc_bom`, `get_lcsc_part`,
  `check_orderable_bom`, `prepare_orderable_bom`, `apply_lcsc_to_schematic`,
  `apply_lcsc_bom_to_schematic`.
- LCSC is also available through `search_parts(site="lcsc")`,
  `get_part(site="lcsc")`, and `compare_parts`.
- Version bumped to 0.9.0.

### Validation
- `uv run --with pytest pytest -q`: 37 passed.
- AIRGO schematic copy + `airgo_jlcpcb_bom.csv`: 61 refs updated; 30/31
  groups orderable, only AP63203WU-7 (`C780769`) has 0 stock.
- Fresh AIRGO schematic (no LCSC properties): 20/31 groups auto-matched
  (48 refs), 10 non-passive generic groups left `needs_review`, 1
  `not_orderable` (AP63203WU-7).
- Passive matching verified: 5.1k -> C27834, 47k -> C2930202,
  330 -> C2933415, 100nF -> C49678, 10uF -> C15850, 22uF -> C602037.

### Files
- `src/kicad_mcp/parts/sites/lcsc.py` (new)
- `src/kicad_mcp/sourcing.py` (new)
- `src/kicad_mcp/sch_edit.py` (`sch_set_properties`)
- `src/kicad_mcp/server.py` (tools)
- `tests/test_sourcing.py` (new)
- `pyproject.toml`, `README.md`

## 2026-11-19 - v0.9.1: PCB-side LCSC sourcing

### Summary
- Added `apply_lcsc_bom_to_pcb` (PCB footprint fields LCSC/MPN/Manufacturer/
  Supplier/Supplier Part/Stock in one pcbnew batch save).
- Added `check_orderable_pcb_bom` (read-only PCB BOM LCSC sourcing report).
- Added `get_lcsc_alternatives` (LCSC alternativePart API).
- Sourcing reports now include MOQ, order quantity, USD subtotal and currency.
- `board_parser` footprints now expose all properties; `pcb_batch` supports
  `set_footprint_fields`.
- Version bumped to 0.9.1.

### Validation
- `uv run --with pytest pytest -q`: 37 passed (before v0.9.1 tests).
- PCB field round-trip verified with KiCad pcbnew (`SetField`/`GetFieldText`).
- LCSC alternatives endpoint verified: C780769 -> C5248536 (AP63203QWU-7,
  stock 0).
- BOM MOQ/subtotal logic added; no network tests in pytest.

### Files
- `src/kicad_mcp/board_parser.py` (properties)
- `src/kicad_mcp/pcb_edit.py` (`set_footprint_fields`)
- `src/kicad_mcp/parts/sites/lcsc.py` (`alternatives`, MOQ)
- `src/kicad_mcp/sourcing.py` (PCB functions)
- `src/kicad_mcp/server.py` (tools)
- `pyproject.toml`, `README.md`
- New footprint fields are hidden by default (`(hide yes)`) so LCSC metadata
  never prints on the silkscreen; `set_footprint_fields` accepts `visible`.
- AIRGO PCB annotation: 61/61 refs updated from `airgo_jlcpcb_bom.csv`
  (backup `airgo_controller.kicad_pcb.20261119_130559_pre_edit.bak`).
- PCB BOM check: 31/32 groups orderable, subtotal USD 29.49; U3
  AP63203WU (C780769) still stock 0. DRC unchanged: 0 errors, 1 pre-existing
  `lib_footprint_mismatch` warning, 0 unconnected.
- Tests: `uv run --with pytest pytest -q` -> 40 passed.

## 2026-11-19 - AIRGO controller: LCSC rework applied

### Summary
- Replaced out-of-stock parts: C8 22uF -> C338078 (TDK C2012X5R1E226MT000E),
  U3 AP63203WU-7 -> C2071868 (AP63200WU-7 adjustable).
- Added FB divider R20 31.6k (C483116) / R21 10k (C17414) on B.Cu; U3 pin 1
  moved to a new /FB net, 3V3 rail rerouted on B.Cu with 4 vias.
- Schematic updated: U3 value, FB label, R20/R21 symbols, Q3 footprint SOT-23.
- PCB values D2-D4/SW1 aligned with schematic (LED, POWER_SW); Q1/Q3 split
  into separate BOM rows by footprint (SOT-23-3 / SOT-23).
- Regenerated Gerbers/drill/ZIP, CPL (PosY negated) and BOM files; added
  `airgo_lcsc_bom_full.csv` with MPN/Manufacturer for field enrichment.

### Validation
- DRC: 0 errors, 1 pre-existing lib_footprint_mismatch warning, 0 unconnected.
- ERC: 0 errors, 1 pre-existing U5/U6 VOUT pin_to_pin warning.
- Schematic sourcing: 33/33 groups orderable, USD 26.38.
- PCB sourcing: 33/33 groups orderable, USD 26.38.
- 63/63 symbols and footprints carry LCSC + MPN + Manufacturer fields.
- BOM/CPL refs match 63/63 (SMT 50/50).

## 2026-11-25 - KiCad MCP server v0.9.4 (silkscreen overlap check)

### Summary
- New read-only tool `check_silk_overlaps(pcb_path, min_gap_mm=0.0, include_text=True)`.
  Reports same-side silkscreen `silk_overlaps` (partial intersections),
  `silk_duplicates` (coincident items, e.g. stacked labels), `silk_close_pairs`
  (gap < min_gap_mm) and `silk_over_pads` (silk crossing a pad), with a summary.
- Covers footprint silk graphics, visible text fields (Reference, Value and
  custom properties such as LCSC/MPN) and board-level silk texts.
- Rectangle silk is decomposed into its four outline edges (a hollow outline is
  not compared as a filled box); text uses the effective stroke shape
  (`GetEffectiveTextShape`) instead of the padded text box.
- Same-footprint graphics are skipped (outline meets its notch at corners);
  same-footprint text-text pairs are still checked, so stacked property labels
  are caught. Footprint outlines around their own pads are skipped.
- Fixed the 3D-model Y-axis convention in `check_component_overlaps`: KiCad 3D
  models are Y-up, so the model Y is negated before mapping to board
  coordinates. Asymmetric bodies (Molex connectors) were shifted ~1 mm.
- `find_net` now creates a missing net on the board instead of raising
  `net_not_found`, so tracks/vias can be added for a net that is not yet
  present in the `.kicad_pcb`.

### Files Changed
- `src/kicad_mcp/mechanical.py`: `_SILK_SCRIPT`, `check_silk_overlaps`, Y-flip fix.
- `src/kicad_mcp/server.py`: registered `check_silk_overlaps`.
- `src/kicad_mcp/pcb_edit.py`: `find_net` creates missing nets.
- `src/kicad_mcp/__init__.py`, `pyproject.toml`: version 0.9.4.
- `README.md`: v0.9.3/v0.9.4 sections, mechanical tool list, full tool table
  (107 tools), install tags, test counts, version history.

### Validation
- `check_silk_overlaps` on the drone ESP32-2 board: 405 silk items,
  0 overlaps, 0 duplicates, 69 close pairs (min_gap 0.5 mm), 1 silk-over-pad.
- `check_component_overlaps` on the same board still reports 0 body overlaps.
- `python -m py_compile` clean; MCP call path exercised through
  `mechanical.check_silk_overlaps` with the project venv.
- `pytest -q`: 40 passed. MCP `tools/list`: 107 tools, `check_silk_overlaps`
  present. README documents all 107 tool names.

## 2026-11-27 - KiCad MCP server v0.9.5 (CPL generation + verification)

### Summary
- New `export_cpl` tool: writes a JLCPCB CPL with the bottom-side mirror,
  the Fabrication Toolkit / JLC-KiCad-Tools rotation database, per-footprint
  `FT Rotation Offset` / `Rotation Offset` / `RotOffset` overrides and
  `FT Position Offset` / `Position Offset` / `PosOffset` offsets.  Supports
  the aux/drill origin (Y-up, Gerber-aligned) and the lower-left origin.
- New `verify_cpl` tool: checks an existing CPL (ours or a supplier's corrected
  file) against the PCB, BOM and schematic.  Checks designator coverage,
  duplicates, mid X/Y tolerance, rotation tolerance (bottom mirror + vendor
  correction), layer, BOM/CPL match, and pin-1/polarity orientation.  Supports
  JLCPCB and KiCad POS formats; `origin="auto"` picks aux or lower-left by best
  position fit.
- Polarity audit: reports every diode, LED, polarized capacitor, IC, transistor
  and connector with its pin-1 net, pad-1 board/view position, KiCad rotation,
  corrected CPL rotation, correction pattern, schematic pin-1 net/function
  (e.g. `K_1`) and a `needs_review` flag when the vendor zero orientation is
  unknown.  The bottom-view pad position matches the assembly house's 2D
  preview frame.
- `manufacturing_profile` now exports `*-cpl.csv` and records the CPL
  readiness, errors and warnings in the manifest.
- `sch_parser.read_netlist` now includes `pinfunction` for each node.

### Files Changed
- `src/kicad_mcp/cpl.py` (new): PCB parsing, rotation/position rules, CPL CSV,
  BOM/CPL matching, polarity audit, `export_cpl` and `verify_cpl`.
- `src/kicad_mcp/sch_parser.py`: netlist node `pinfunction`.
- `src/kicad_mcp/manufacturing.py`: `include_cpl`, CPL export, manifest
  `cpl` section, export status fields.
- `src/kicad_mcp/server.py`: `export_cpl`, `verify_cpl`,
  `manufacturing_profile(include_cpl=...)`.
- `tests/test_cpl.py` (new): synthetic PCB/BOM/CPL fixtures; export rows,
  polarity audit, rotation/position/layer mismatch, missing/extra/duplicate,
  BOM mismatch, lower-left origin auto-detect, KiCad POS format, strict mode.
- `tests/stdio_test.py`: expected tools include `export_cpl` and `verify_cpl`.
- `pyproject.toml`, `src/kicad_mcp/__init__.py`: version 0.9.5.
- `README.md`: v0.9.5 section, install tags, 109 tools, manufacturing row,
  version history.
- `log.md`: this entry.

### Reason
The drone ESP32-2 SMT order needed a supplier-facing confirmation of D2 and
the other polarized parts.  The existing `export_pos` only wraps KiCad's POS
file and does not apply vendor rotations or audit pin 1, so a correct CPL could
not be verified from the MCP.  The supplier's 2D preview also uses a bottom-side
mirror that must be reproduced to compare pad-1 positions.

### Root Cause / Gap
- `export_pos` delegated to `kicad-cli pcb export pos`, which has no JLC
  rotation corrections, no bottom-side preview frame and no polarity audit.
- The project-local `jlc_order.py` had the rotation rules but no verifier and
  no schematic pin-1 comparison.
- `sch_parser.read_netlist` dropped `pinfunction`, so a diode's `K_1` could not
  be used to confirm that pad 1 is the cathode.

### Validation
- `pytest -q`: 49 passed (40 existing + 9 new CPL tests).
- Drone ESP32-2 board (`kicad/drone_esp32_2.kicad_pcb`):
  - `export_cpl` -> 90 SMT rows, `ok:true`, `ready:true`; identical to the
    existing `fabrication/jlc/drone_esp32_2-jlc-cpl.csv` (0 position/rotation/
    layer differences).
  - `verify_cpl` on the existing CPL -> `ok:true`, 90/90 matched, 0 missing,
    0 extra, 0 position/rotation/layer errors.
  - Polarity audit: 32 items, `polarity_ok` 32/32, `polarity_fail` 0;
    15 `no_rotation_correction` warnings (D1-D6, LED1-LED4, U1, U3, U4, U5,
    SW3) for preview review.
  - D2: `pad1_net=VIN_BB`, `pad2_net=VBAT_PROT`, schematic pin 1 `VIN_BB`
    (`K_1`), CPL rotation 0, pad-1 view (21.6, 21.5), pad-2 view (24.4, 21.5)
    -- matches the supplier's bottom 2D image (`-` left / `+` right).
  - D1: `pad1_net=VIN_BB`, `pad2_net=VBUS`, same correct pattern.
  - D3-D6: `pad1_net=VBAT`, `pad2_net=M1B..M4B`, rotations 0/180 as designed.
  - LED1-LED4: `pad1_net=GND`, `pad2_net=LEDx_A`, CPL rotation 0.
- `manufacturing_profile` on the KiCad demo: CPL export included in the
  manifest; `pytest` manufacturing test passes.

# 2026-11-30: KiCad MCP v0.9.6 hotfix: CPL THT detection

## Summary
Fixed the CPL THT classification so an explicit `smd` attr wins and NPTH
pads no longer mark a footprint as through-hole.  `verify_cpl` now accepts
the drone ESP32-2 CPL again (90/90).

## Files Changed
- `src/kicad_mcp/cpl.py`: `Footprint.through_hole` trusts an explicit `smd`
  attr, ignores `np_thru_hole` pads, and only treats `*.Cu` (or F.Cu+B.Cu)
  as a plated through-hole pad; the pad parser stores the pad type.
- `tests/test_cpl.py`: two regression tests for a mixed SMD/THT footprint
  with an explicit `smd` attr and for an NPTH `*.Mask`-only pad.
- `log.md`: this entry.

## Reason
v0.9.6's pad-based THT detection overrode explicit `smd` attrs and treated
`*.Mask` as a copper wildcard, so the drone ESP32-2 CPL reported J1 and SW3
as `extra_in_cpl` (expected 88 vs 90 rows).

## Root Cause
- `through_hole` checked `any(layer.startswith("*."))`, which matched
  `*.Mask`; SW3's NPTH mounting holes use `*.Mask` only.
- The pad fallback ran even when the footprint already declared `(attr smd)`;
  J1 (USB-C with THT shield pads) and SW3 were both classified as THT.

## Validation
- `pytest tests/test_cpl.py -q`: 12 passed.
- `pytest tests -q`: 62 passed.
- Drone ESP32-2 `verify_cpl`: `ok:true`, 90/90 matched, 0 extra, 0
  position/rotation/layer errors, polarity 32/32.
- J1/SW3 now classify as `smd` (`through_hole` false); M1 stays THT.
- The running MCP server still uses the pre-hotfix module; restart the
  OpenCode MCP client to expose the fix through `verify_cpl`.
