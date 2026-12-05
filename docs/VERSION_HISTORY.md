# Version History

Release notes for KiCad_MCP versions before v0.9.11. For the current release, see the [README](../README.md).

## What's new in v0.9.10

- **Core profile** (`KICAD_MCP_PROFILE=core`): a compact capability-oriented
  surface for agents:
  - `system_info`, `system_capabilities`
  - `project_describe`
  - `board_describe`, `board_footprint`, `board_net`, `board_edit`, `board_validate`
  - `sch_describe`, `sch_component`, `sch_edit`, `sch_validate`
  - `manufacturing_build`, `manufacturing_verify`
  - `autoroute_plan`, `autoroute_run`, `autoroute_compare`
  - `review_run`
- **Resources** for large data: `kicad://project/{path}`, `kicad://board/{path}`,
  `kicad://schematic/{path}`, `kicad://netlist/{path}`, `kicad://drc/{path}`,
  `kicad://erc/{path}`, `kicad://manufacturing/{dir}`.
- **Prompts**: `review_board`, `release_board`, `autoroute_board`, `fix_drc`.
- **Schema fix**: `get_board_info`/`board_describe` footprint `position_mm` now
  returns floats, not strings.
- **Combined checks**: `board_validate` runs DRC, mechanical, silk, GND-island,
  sliver, keepout and duplicate-track checks; `sch_validate` runs ERC and
  connectivity; `review_run` returns PASS/CONDITIONAL/FAIL.
- **Manufacturing release**: `manufacturing_build` creates the package and a
  zip; `manufacturing_verify` checks manifest/hash consistency and optional
  CPL/BOM.
- **Autoroute plan/compare**: `autoroute_plan` exports the DSN and settings
  without running; `autoroute_compare` compares result manifests.
- The full 139-tool profile remains the default; select `core` with
  `KICAD_MCP_PROFILE=core`.

## What's new in v0.9.9

- **Freerouting 2.6.0 from Git**: `scripts/install_freerouting_from_git.ps1`
  clones tag `v2.6.0` from `https://github.com/freerouting/freerouting`, builds
  the executable JAR with the Gradle wrapper (`executableJar`), and installs it
  under `%USERPROFILE%\.kicad-mcp\freerouting\freerouting-2.6.0.jar` with an
  `install.json` record (tag, commit, SHA-256, Java home, build time).
- **Managed JAR detection**: `check_autorouter` and `autoroute` prefer the
  MCP-managed Git install, then the official KiCad plugin, then the legacy
  `~/.kicad-mcp/freerouting.jar`; `FREEROUTING_JAR` / `FREEROUTING_JAVA` still
  override. `check_autorouter` reports `install_source` (`git`, `managed`,
  `kicad-plugin`, `override`) and the Git install metadata.
- **Managed Temurin JDK**: the MCP also detects JDKs under
  `%USERPROFILE%\.kicad-mcp\jdk` and `<repo>/tools/jdk*`, ranked by full version,
  so Temurin 25.0.5.1+2 or newer is preferred over older JDK 25 installs.
  `check_autorouter` reports `java_version` and `java_security_ok`.
- **Project-aware autorouting**: `autoroute(use_project_rules=True)` passes the
  DSN plus `.kicad_pcb` / `.kicad_pro` / `.kicad_dru` to Freerouting, so zone
  clearances/min thickness, copper-to-edge and hole clearances, minimum track
  width and KiCad custom rules are honoured (the DSN alone carries only
  net-class clearances).
- **Routing tuning**: `ignore_net_classes` (e.g. GND handled by zones),
  `priority_net_classes` (USB/analog first), `plane_as_priority` /
  `plane_share_gap_um`, `via_costs` / `plane_via_costs` / `plane_nets`,
  `optimizer_patience` (`balanced`/`patient`/`exhaustive`),
  `optimizer_max_passes`, `optimizer_improvement_threshold`,
  `optimizer_via_nudge`, `stagnation_pass_limit`, `max_threads`, `seed`.
- **Routing result manifest**: Freerouting runs with
  `--router.result_json=<ses>.result.json`; `autoroute` returns the path,
  `routing_result` and a compact `routing_summary` (final state, score,
  incomplete connections, clearance violations, traces/vias/length).
- **Post-route refill**: `refill=True` (default) refills copper zones after the
  SES import; run `run_drc` afterwards.
- **Java safety mitigation**: `autoroute` passes
  `-XX:-UseBASE64Intrinsics` to the JVM, mitigating the OpenJDK Base64
  intrinsics advisory (CVE-2026-114938); the managed JDK is Temurin 25.0.5.1+2
  or newer.
- The v0.9.8 routing-diagnostics and edit-safety work is unchanged below.

## What's new in v0.9.8

- **Failure-feedback loop** (addresses repeated failed wiring attempts):
  `validate_routing` runs a netlist-vs-schematic connectivity self-check;
  `find_near_miss` reports wire/label endpoints that almost connect with
  exact gaps; the server instructions now document the wiring rules
  (T-junctions don't auto-connect, same-net crossings don't connect,
  label anchors must coincide with wire endpoints).
- **`explain_unconnected(ref, pad)`**: why a PCB pad is unconnected ??  nearest same-net copper, obstacles within 2 mm, suggested route start.
- **`check_keepout_violations`** + automatic post-autoroute keepout check:
  detects tracks/vias inside rule-area zones with fix suggestions
  (shrink zone / delete tracks / remove keepout).
- **`predict_width_impact(net, width)`**: simulates clearance violations
  before a track-width change, so callers know when a reroute is needed.
- **Bulk placement**: `move_footprints` (single transaction, one revision
  guard) and `snap_to_grid` (grid-snap footprints, for ERC off-grid cleanup).
- **Backup management**: `list_backups` (ranked with sha256, balance check,
  operation context) and `restore_backup` (corruption-checked restore).
- **File corruption detection**: `load_file_checked` verifies parenthesis
  balance before parsing and points at backups when the file is broken.
- **sch_batch extensions**: `add_property` (LCSC/MPN fields),
  `delete_no_connect`, `move_label`, `delete_label`, `set_title_block`.
- **Server-side skill auto-loading**: the MCP server declares `instructions`
  that tell every connecting agent to load the PCB engineering skills
  (`general-pcb-design` first, then the stage-specific review skills and
  `drone-pcb-design`) automatically ??no per-session manual loading.
- **LCSC-first sourcing rule** in the server instructions: prefer LCSC-orderable
  parts and footprints matching the LCSC catalog package; verify stock/price with
  `search_lcsc` / `get_lcsc_part` / `check_orderable_pcb_bom`; fall back to
  DigiKey/IC Mart only when LCSC has no suitable in-stock part.
- **Edit-safety hardening**: `pcb_batch` `add_tracks`/`add_via` refuse unknown
  nets and verify the resolved net name after adding (no more GND tracks
  silently becoming VBAT/SW); `trim_track` accepts `keep_mm` to name the endpoint
  that must stay fixed, rejects `from_mm` that is not within 0.25 mm of an
  endpoint and refuses to collapse a track; new `set_track` sets both endpoints.
- **Footprint flips**: `move_footprint` accepts `layer` (F.Cu/B.Cu) and flips
  pads/graphics, matching `move_footprints`.
- **Board text editing**: `move_board_text` and `delete_board_text` by UUID.
- **Project-aware staging**: `edit_begin` and `pcb_batch` copy the sibling
  `.kicad_pro` and `fp-lib-table`/`sym-lib-table` so DRC and zone refill use the
  project netclasses/design rules (no more built-in-default violations).
- **Zone connection validation**: invalid `set_zone_connection` modes fail with
  the allowed list (`full`/`thermal`/`none`/`tht_thermal`/`inherited`) instead
  of silently doing nothing; `pcb_batch` failures surface a top-level `error`
  and `failed_operations`.
- **Gerber/drill exports**: `profile="standard"` includes every inner copper
  layer (`In1.Cu` ??; exports return `stale_files` and a SHA-256 `manifest`;
  `export_drill` validates `map_format` (pdf/gerberx2/ps/dxf/svg).
- **Schematic**: `move_wire_endpoint`/`set_wire` edit wire endpoints;
  `trace_schematic_pin` reports a pin's net and all connected pins;
  `netlist_diff` compares two netlists.
- **3D models**: `get_board_footprint_info` returns each model's raw filename,
  expanded path (`${KIPRJMOD}`/`${KICAD*_3DMODEL_DIR}`) and existence.
- Tool count: 139 (7 new).

## What's new in v0.9.7

- **PCB engineering skill suite**: six OpenCode skills under `skills/` ??  `general-pcb-design` (foundational standard), `drone-pcb-design`, and four
  review skills (`pcb-schematic-review`, `pcb-placement-review`,
  `pcb-routing-review`, `pcb-manufacturing-review`). They document the
  read-only review workflow, severity scale, evidence labels, authorization
  gates and the 9-stage project review.
- **Skill installer**: `scripts/install_skills.ps1` installs or updates the six
  skills in `%USERPROFILE%\.config\opencode\skills`, preserves unrelated
  skills (including the existing `kicad` skill), and verifies every `SKILL.md`
  after installation.
- **Skill validator**: `scripts/validate_skills.py` checks frontmatter, skill
  IDs, the `general-pcb-design` reference and every backticked MCP tool name
  against the live 121-tool registry.
- **CPL THT detection fix**: an explicit `smd` attribute now wins over
  pad-layer heuristics, `np_thru_hole` pads are ignored, and only `*.Cu`
  (or F.Cu+B.Cu) marks a pad as plated through-hole. Regression tests added.
- **Tool registry unchanged**: the MCP server still exposes the same 121
  tools; the CPL THT classification behavior is improved.

## What's new in v0.9.6

- **`check_autorouter`**: reports the detected Freerouting JAR version, Java
  major, readiness (`ok`) and the manual install steps. `autoroute` refuses a
  JAR older than 2.6.0 and a Java runtime older than 25, returning the install
  guide instead of running.
- **Manual Freerouting install**: the `kicad` skill
  (`C:\Users\<user>\.config\opencode\skills\kicad\SKILL.md`) documents
  downloading `freerouting-2.6.0.jar`, placing it at
  `%USERPROFILE%\.kicad-mcp\freerouting.jar` or installing the official KiCad
  plugin, installing Temurin JDK 25+, and verifying with `check_autorouter`.
- **`autoroute`**: exports a Specctra DSN, runs the Freerouting 2.6.0 executable
  JAR with a Java 25+ runtime, and imports the SES back into the board. The JAR
  is auto-detected from the official KiCad Freerouting plugin
  (`Documents/KiCad/<version>/3rdparty/plugins/app_freerouting_kicad-plugin`);
  override the JAR or Java with `FREEROUTING_JAR` / `FREEROUTING_JAVA`.
- **Board inspection**: `get_board_footprint_info`, `get_pad_info`,
  `list_tracks` and `get_footprint_bbox` read placed footprints, pads, tracks
  and vias without ad-hoc pcbnew scripts.
- **Bulk PCB editing**: `replace_footprints`, `move_footprint`,
  `set_footprint_attributes`, `set_footprint_lib_id`, `set_via_size`,
  `clear_routing`, `add_board_text`, `widen_net` and `fix_starved_thermals` run
  through `pcb_batch` (one load/save, dry-run, expected revision).
- **LCSC filters**: `search_lcsc` accepts `catalog_ids`, `package`, `min_stock`
  and `basic_only`/`basic_parts`; `get_lcsc_part` and `get_lcsc_alternatives`
  accept `lcsc_id`/`code` aliases, and the alternatives tool filters by package
  and stock.
- **Schematic editing**: `sch_add_symbol` returns pin sheet positions,
  `sch_get_symbol_pins` reads them for any placed symbol (including embedded
  project-local symbols), and `sch_batch` applies symbol/wire/label/no-connect/
  property edits in one save.
- **CPL THT detection**: footprints with through-hole pads but a missing `attr`
  flag are detected from the pad layer set; `D_SMC`/`D_SMA`/`D_SMB` rotation
  entries are documented (still confirm the cathode direction in the assembly
  preview).
- **DeviceMart removed**: the DeviceMart adapter, guest-cart tools and the
  `devicemart`/`both` site options are gone. `www.devicemart.co.kr` stopped
  accepting TCP connections (DNS resolves, port 443 refused/timeout), so the
  tools could not work. Use DigiKey Korea, IC Mart or LCSC instead.

## What's new in v0.9.5

- **`export_cpl`**: writes a JLCPCB CPL (`Designator,Mid X,Mid Y,Rotation,
  Layer`) with the bottom-side mirror, the Fabrication Toolkit / JLC-KiCad-Tools
  rotation database, per-footprint `FT Rotation Offset` / `Rotation Offset`
  overrides and position offsets.  Supports the aux/drill origin (Y-up, matching
  the Gerbers) and the lower-left origin.
- **Polarity audit**: every diode, LED, polarized capacitor, IC, transistor and
  connector is listed with its pin-1 net, pad-1 board position, pad-1 position
  in the assembly house's bottom-view frame, the KiCad rotation, the corrected
  CPL rotation and the correction pattern.  When a schematic is supplied, the
  PCB pad-1 net is compared with the netlist pin-1 net and pin function
  (e.g. `K_1` for a diode cathode).  The audit reports `polarity_ok` /
  `polarity_fail` and the actual CPL rotation per part.  Footprints without a
  known vendor rotation correction are flagged for preview review.
- **`verify_cpl`**: checks an existing CPL (ours or a supplier's corrected
  file) against the PCB, BOM and schematic: missing/extra/duplicate designators,
  mid X/Y within tolerance, rotation within tolerance (bottom-side mirror +
  vendor correction), layer, BOM/CPL match, and the polarity audit.  It
  auto-detects the JLCPCB and KiCad POS formats and, with `origin="auto"`,
  selects the aux or lower-left frame by best position fit.
- **`manufacturing_profile`** now also exports `*-cpl.csv` and records the CPL
  readiness, errors and warnings in the manifest.

## What's new in v0.9.4

- **Silkscreen check**: `check_silk_overlaps(pcb_path, min_gap_mm=0.0,
  include_text=True)` reports `silk_overlaps` (partial intersections),
  `silk_duplicates` (coincident items such as stacked labels), `silk_close_pairs`
  (gap below `min_gap_mm`) and `silk_over_pads` (silk crossing a pad) for the
  same board side. It covers footprint silk graphics, visible text fields
  (Reference, Value and custom properties such as LCSC/MPN) and board-level
  silk texts. Rectangles are decomposed into their four outline edges, and text
  uses the effective glyph shape (`GetEffectiveTextShape`) instead of the
  padded text box. Graphics of the same footprint are skipped (their outline
  meets at corners) while text-text pairs are still compared, so stacked
  property labels are caught.
- **3D-model orientation fix** in `check_component_overlaps`: KiCad 3D models
  are Y-up, so the model Y is negated before mapping to board coordinates.
  Asymmetric bodies (e.g. Molex connectors) are no longer shifted.
- **PCB net creation**: `find_net` now creates a missing net on the board
  instead of failing, so tracks and vias can be added for a net that is not yet
  present in the `.kicad_pcb`.

## What's new in v0.9.3

- **Physical body overlaps**: `check_component_overlaps(pcb_path,
  min_gap_mm=0.0)` builds each footprint's body box from its 3D-model vertex
  bounding box (leads included) when consistent with the fab outline, otherwise
  from the fab outline, then the pads. Same-side intersections are reported as
  `body_overlaps`, pairs nearer than `min_gap_mm` as `close_pairs`, and courtyard
  overlaps where the bodies do not touch are returned separately as cosmetic.

## What's new in v0.9.2

- **Bottom-side footprints are flipped correctly**: `place_footprint(layer="B.Cu")`
  and `replace_footprint` now move pads, silkscreen, courtyard and fab items to
  B.Cu/B.* instead of only changing the footprint layer.
- **Inner copper layers**: `add_tracks` and `pcb_batch` accept
  `In1.Cu`..`In30.Cu`.
- **Project footprint libraries**: `Library:Footprint` resolves through the
  project's `fp-lib-table` (including `${KIPRJMOD}`); absolute/UNC `.kicad_mod`
  paths and board-relative paths work, with a file-name fallback.
- **Manufacturing layers**: `manufacturing_profile` detects the board's copper
  count and always exports inner layers (In1/In2 on 4-layer boards).
- **Staged refills keep project rules**: staging copies now include the sibling
  `.kicad_pro`, so `refill_first` uses the project netclasses instead of the
  built-in 0.2 mm defaults (which re-fragmented GND planes).
- **New tools**: `delete_footprint`, `set_track_width`, `export_dsn`,
  `import_ses`.
- **`sch_delete_item`** accepts `uuid` as an alias for `item_uuid`.
- **Atomic writes** retry `os.replace` on transient Windows/NAS sharing
  violations.
- **`pcb_batch`** documents every supported operation and its parameters.

## What's new in v0.9.1

- **PCB-side LCSC sourcing**: `apply_lcsc_bom_to_pcb` writes LCSC/MPN/
  Manufacturer/Supplier/Supplier Part/Stock fields to PCB footprints in one
  pcbnew batch save; fields are hidden by default so sourcing metadata is not
  printed on the silkscreen. `check_orderable_pcb_bom` reports the PCB BOM as
  `orderable`, `needs_review`, `low_stock`, `not_found`, or `not_orderable`.
- **LCSC alternatives**: `get_lcsc_alternatives` returns LCSC's alternative-part
  list for a product code (useful for out-of-stock parts such as AP63203WU-7).
- **MOQ/subtotal metadata**: sourcing reports now include `moq`, `order_qty`,
  `subtotal`, and currency for each group.

## What's new in v0.9.0

- **LCSC vendor search**: `search_lcsc`, `search_lcsc_bom`, `get_lcsc_part`.
  LCSC is also available through `search_parts(site="lcsc")`,
  `get_part(site="lcsc")`, and `compare_parts`. Results include the LCSC part
  number, MPN, brand, package, USD price tiers, stock, and product URL.
- **Orderable-BOM workflow**: `check_orderable_bom` reads a schematic, groups
  components by value/footprint/MPN/LCSC, searches LCSC, and reports each group
  as `orderable`, `needs_review`, `low_stock`, `not_found`, or `not_orderable`
  against the BOM quantity. `prepare_orderable_bom` optionally writes LCSC/MPN/
  Manufacturer/Supplier/Supplier Part/Stock/Datasheet properties back to the
  schematic in one save. `strict=True` blocks writes unless every group is
  exactly orderable; generic-value matches stay `needs_review` unless
  `allow_generic=True`. `apply_lcsc_to_schematic` sets one symbol from an LCSC
  code.
- **Design flow**: run `check_orderable_bom` after schematic capture, resolve
  any `needs_review`/`low_stock`/`not_found`/`not_orderable` groups, then run
  `prepare_orderable_bom(apply=True)` so the PCB is built from orderable parts.

## What's new in v0.8.0

The former standalone `parts-purchase` MCP server is merged into this package.
There is no second process and no second opencode entry; part search and BOM
purchasing are regular tools here.

- **Vendor search**: `search_parts`, `search_digikey`, `search_icmart`,
  `compare_parts`, `get_part` and per-site product lookups.
  DigiKey Korea returns KRW price tiers, stock, MOQ/order multiple and the exact
  DigiKey product number (Product Information V4 API).
- **BOM purchasing**: `bom_purchase_list` prices BOM items against
  DigiKey/IC Mart and recommends the cheapest available option;
  `check_digikey_bom` strictly requires an exact MPN or DigiKey product number
  for every non-module item.
- **DeviceMart guest cart** (removed in v0.9.6): `add_to_cart_devicemart`,
  `get_devicemart_cart`, `remove_from_cart_devicemart`. No login, no checkout
  automation; the cart survived restarts via a persisted cookie file.
- Modules (Pico/Pico W, VL53L0X/L1X/L5CX, TTP223 module, WS2812B strip) are
  excluded from the purchase BOM by default (`include_modules=True` to include
  them). KiCad BOM files are never modified by these tools.
- Network tools are annotated `openWorldHint`; no request is made until a tool
  is called.

Everything from v0.6.0/v0.7.0 is unchanged: fresh netlists, structured DRC/ERC,
transactional `pcb_batch`, schematic text editing, library search, mechanical
checks and manufacturing manifests.

## Version history

| Version | Change |
|---|---|
| 0.9.11 | Core profile Phase 2/P1/P2/P3/P4: `RevisionCache` (board/netlist/DRC/ERC by SHA + project/rules/kicad-cli revision), `project_diff`, `parts_search`/`parts_bom`, `power_analyze` (IPC-2221 width/voltage drop), `drc_fix_plan`, `kicad://stackup` resource; pcbnew bundle (islands/duplicates/mechanical/silk in one board load), `manufacturing_release` (build+verify+zip), `review_run` JSON/Markdown report artifacts; domain/services/adapters layer (`domain/models.py`, `services/*`, `adapters/metrics.py`), JSONL metrics + cache hit rate + slowest tools/services, contract tests + optional golden-board test, `scripts/ci_check.py` + GitHub Actions CI, legacy helper cleanup; full→core migration guide + `kicad://capabilities`, package release script, manual KiCad CI; core surface 26 tools / 8 resources / 4 prompts; full 139-tool profile retained as legacy |
| 0.9.10 | Core MCP profile (`KICAD_MCP_PROFILE=core`): 18 capability tools (`system_info`, `system_capabilities`, `project_describe`, `board_describe`/`board_footprint`/`board_net`/`board_edit`/`board_validate`, `sch_describe`/`sch_component`/`sch_edit`/`sch_validate`, `manufacturing_build`/`manufacturing_verify`, `autoroute_plan`/`autoroute_run`/`autoroute_compare`, `review_run`), board/schematic/netlist/DRC/ERC/manifest resources, review/release/autoroute/fix_drc prompts; float `position_mm` schema fix; combined validation and release build/verify |
| 0.9.9 | Git-based Freerouting 2.6.0 installer (`scripts/install_freerouting_from_git.ps1`: clone tag v2.6.0, Gradle `executableJar`, install under `%USERPROFILE%\.kicad-mcp\freerouting` with `install.json` metadata); managed JAR + managed Temurin JDK detection (25.0.5.1+2 preferred, version-sorted); `check_autorouter` reports `install_source`, Git metadata, `java_version`/`java_security_ok`; project-aware autoroute (`use_project_rules` passes DSN + `.kicad_pcb`/`.kicad_pro`/`.kicad_dru`); tuning (`ignore_net_classes`, `priority_net_classes`, `plane_as_priority`, `via_costs`, `optimizer_patience`/`max_passes`, `stagnation_pass_limit`, `max_threads`, `seed`); `routing_result`/`routing_summary` from `--router.result_json`; post-route `refill`; `-XX:-UseBASE64Intrinsics` (CVE-2026-114938 mitigation) |
| 0.9.8 | Routing diagnostics suite (validate_routing, find_near_miss, explain_unconnected, check_keepout_violations, predict_width_impact, suggest_stitching_vias, copper_sliver_locations), bulk placement, backup management, extended sch_batch ops, skill auto-loading, LCSC-first sourcing, and edit-safety hardening (strict net resolution, `trim_track` `keep_mm` + `set_track`, footprint `layer` flip, `move_board_text`/`delete_board_text`, project-aware staging, zone-mode validation + batch errors, dynamic Gerber inner layers + manifest/stale files, drill `map_format` validation, `move_wire_endpoint`/`set_wire`, `trace_schematic_pin`, `netlist_diff`, 3D model path resolution) |
| 0.9.7 | PCB engineering skill suite (6 OpenCode skills), `scripts/install_skills.ps1`, `scripts/validate_skills.py`, `docs/SKILLS.md`; CPL THT detection fix (explicit `smd`, NPTH handling); 121 tools unchanged |
| 0.9.6 | Board-query/bulk-edit tools, LCSC catalog/package/stock filters, schematic pin positions + `sch_batch`, CPL THT detection from pads, `check_autorouter` (Freerouting 2.6.0+/Java 25+ with manual install guide), `autoroute` refuses older JARs; DeviceMart removed |
| 0.9.5 | CPL export `export_cpl` (bottom mirror + vendor rotation DB + per-footprint offsets + polarity audit); CPL verification `verify_cpl` (placement/rotation/layer/BOM/pin-1 check); manufacturing profile exports CPL |
| 0.9.4 | Silkscreen check `check_silk_overlaps` (overlaps, coincident duplicates, close pairs, silk over pads); 3D-model Y-axis fix in body overlap check; `find_net` creates missing nets |
| 0.9.3 | Physical body overlap check `check_component_overlaps` from 3D models / fab outlines / pads |
| 0.9.2 | MCP fixes: bottom-side flip, inner-layer tracks, project libraries, 4-layer manufacturing, staged refills, delete_footprint/set_track_width/DSN-SES |
| 0.8.1 | Maintenance: UTF-8 enforcement, dead-code cleanup, standalone parts server removed |
| 0.8.0 | Vendor part search + BOM purchase lists + DeviceMart cart merged in (14 tools) |
| 0.7.0 | Version bump only (release marker for the DigiKey BOM workflow) |
| 0.6.0 | Fresh netlists, structured DRC/ERC, transactional PCB/schematic editing, library/mechanical/manufacturing/BOM tools |
| 0.5.2 | Deployable package, portable tests, opencode setup |
| 0.5.1 | IPC tool import fix, stdout JSON parse fix |
