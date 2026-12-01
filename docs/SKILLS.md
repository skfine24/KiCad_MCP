# PCB Engineering Skills

This document describes the PCB engineering skill suite shipped with
KiCad_MCP v0.9.7. The skills are OpenCode instructions for the agent; they are
**not** MCP tools. The KiCad_MCP server remains responsible for all KiCad
operations and still exposes the same 121 tools.

## 1. Overview

Six skills encode a complete PCB engineering workflow:

| Skill ID | Scope |
|---|---|
| `general-pcb-design` | Foundational standard for schematic quality, component selection, placement, stackup, power/ground integrity, routing, EMI, thermal, mechanical, DFM/DFA, verification and the final report |
| `drone-pcb-design` | Flight-controller specialization: IMU, barometer, magnetometer/GNSS, ESC/motor power, vibration, EMI and flight-critical validation |
| `pcb-schematic-review` | Schematic electrical review and component selection before layout |
| `pcb-placement-review` | Placement, thermal, mechanical, edge and assembly review |
| `pcb-routing-review` | Routing, power capacity, return paths, signal integrity and DRC review |
| `pcb-manufacturing-review` | Gerber, drill, BOM, POS/CPL, polarity and release readiness |

The suite is intentionally conservative:

- A clean DRC is treated as geometric evidence only, not proof of electrical,
  thermal, EMI or flight safety.
- Every material statement is labelled `FACT`, `ASSUMPTION` or `UNKNOWN`.
- Reviews start read-only; edits require explicit authorization.
- Missing datasheets, stackups, supplier capabilities or load currents are
  reported as `UNKNOWN`, never invented.

## 2. Engineering hierarchy

`general-pcb-design` is the mandatory foundational standard. The other five
skills reference and extend it; they do not duplicate the full standard.

```text
general-pcb-design (foundational standard)
├── drone-pcb-design            (flight-controller specialization)
├── pcb-schematic-review        (schematic + component selection)
├── pcb-placement-review        (placement + mechanical)
├── pcb-routing-review          (routing + electrical verification)
└── pcb-manufacturing-review    (release gate)
```

If rules conflict, the precedence is:

1. Component datasheet and manufacturer reference layout.
2. `general-pcb-design`.
3. The specialized skill.
4. Project conventions.

## 3. Directory structure

```text
skills/
├── general-pcb-design/
│   └── SKILL.md
├── drone-pcb-design/
│   └── SKILL.md
├── pcb-schematic-review/
│   └── SKILL.md
├── pcb-placement-review/
│   └── SKILL.md
├── pcb-routing-review/
│   └── SKILL.md
└── pcb-manufacturing-review/
    └── SKILL.md
```

Each `SKILL.md` has OpenCode frontmatter:

```yaml
---
name: <skill-id>
description: <what it does and when to use it, with Korean/English triggers>
---
```

The directory name is the OpenCode skill ID. The `name` field must match the
directory so the skill can be loaded by ID.

## 4. Engineering workflow

The full project review uses nine stages:

| Stage | Skill | Evidence |
|---|---|---|
| 1. Project inspection | `general-pcb-design` | file inventory, revisions, requirements |
| 2. Schematic review | `pcb-schematic-review` | `read_schematic`, `run_erc`, netlist |
| 3. Component selection review | `pcb-schematic-review` | datasheets, MPN, orderability |
| 4. Component placement review | `pcb-placement-review` | board info, overlap/courtyard/mechanical |
| 5. Routing review | `pcb-routing-review` | `list_tracks`, `run_drc` |
| 6. Electrical verification | `pcb-routing-review` | DRC, current and voltage-drop calculations |
| 7. Mechanical verification | `pcb-placement-review` | `mechanical_check`, edge/courtyard/3D |
| 8. Manufacturing verification | `pcb-manufacturing-review` | Gerber/drill/BOM/CPL + manifest |
| 9. Final engineering report | `general-pcb-design` | combined findings, PASS/CONDITIONAL/FAIL |

Each specialized skill may run independently when explicitly requested, but its
report must state which stages were not performed.

## 5. MCP tool mapping

All tool names below are registered in the v0.9.7 server (121 tools). Always
inspect the live schema before calling a tool; argument names and defaults can
change between releases.

### 5.1 General and drone design

Read-only inspection:

| Purpose | Tools |
|---|---|
| Revisions | `sch_revision`, `pcb_revision` |
| Schematic | `read_schematic`, `list_components`, `sch_get_symbol_pins` |
| Connectivity | `export_netlist`, `list_nets`, `trace_net` |
| Validation | `run_erc`, `run_drc` |
| Board data | `get_board_info`, `get_board_footprint_info`, `get_pad_info`, `get_footprint_bbox` |
| Tracks | `list_tracks`, `find_duplicate_tracks`, `find_isolated_islands` |
| Mechanical | `mechanical_check`, `check_courtyard`, `check_component_overlaps`, `check_3d_models`, `check_silk_overlaps`, `board_edge_clearance` |
| Libraries | `search_symbols`, `search_footprints`, `get_pinout`, `get_footprint_info`, `list_libraries` |
| Sourcing | `check_orderable_bom`, `check_orderable_pcb_bom`, `bom_validate_mpn`, `search_parts`, `get_part` |
| Manufacturing read-only | `export_gerbers`, `export_drill`, `export_bom`, `export_pos`, `export_cpl`, `verify_cpl`, `verify_manufacturing_output` |
| Status | `get_kicad_version`, `doctor`, `self_test` |

### 5.2 Schematic review

`read_schematic`, `list_components`, `export_netlist`, `list_nets`,
`trace_net`, `run_erc`, `sch_revision`, `sch_get_symbol_pins`, `get_pinout`,
`get_footprint_info`, `check_orderable_bom`, `bom_validate_mpn`, `search_parts`,
`get_part`, `compare_parts`.

Argument notes:

- `run_erc(schematic_path=..., severity=..., type_filter=..., include_items=True)`
- `export_netlist(schematic_path=..., refresh=True)`
- `list_nets(schematic_path=..., refresh=True)`
- `trace_net(schematic_path=..., net_name=...)`
- `sch_revision(schematic_path=...)`

### 5.3 Placement review

`get_board_info`, `get_board_footprint_info`, `get_pad_info`,
`get_footprint_bbox`, `check_component_overlaps`, `check_courtyard`,
`mechanical_check`, `board_edge_clearance`, `check_silk_overlaps`,
`check_3d_models`, `render_pcb`.

Argument notes:

- `get_board_info(pcb_path=...)`
- `get_board_footprint_info(pcb_path=..., ref=...)`
- `get_footprint_bbox(pcb_path=..., ref=...)`
- `check_component_overlaps(pcb_path=..., min_gap_mm=...)`
- `check_courtyard(pcb_path=...)`
- `mechanical_check(pcb_path=..., min_edge_clearance_mm=...)`
- `board_edge_clearance(pcb_path=..., min_mm=...)`

### 5.4 Routing review

`get_board_info`, `list_tracks`, `get_pad_info`, `find_duplicate_tracks`,
`find_isolated_islands`, `run_drc`, `trace_net`, `pcb_revision`, `render_pcb`.

Argument notes:

- `get_board_info(pcb_path=...)`
- `list_tracks(pcb_path=..., net=..., layer=..., bbox=...)`
- `run_drc(pcb_path=..., severity=..., type_filter=..., include_items=True)`

Authorized autoroute sequence (each step writes files and needs approval):

```text
check_autorouter()
export_dsn(pcb_path=..., dsn_path=...)
autoroute(pcb_path=..., confirm=True)
import_ses(pcb_path=..., ses_path=...)
refill_zones(pcb_path=...)
run_drc(pcb_path=...)
```

### 5.5 Manufacturing review

`run_erc`, `run_drc`, `mechanical_check`, `check_courtyard`,
`check_component_overlaps`, `check_silk_overlaps`, `board_edge_clearance`,
`export_gerbers`, `export_drill`, `export_bom`, `export_pos`, `export_cpl`,
`verify_cpl`, `manufacturing_profile`, `verify_manufacturing_output`,
`export_step`, `export_pdf`.

Argument notes:

- `export_gerbers(pcb_path=..., output_dir=..., layers=..., profile=...)`
- `export_drill(pcb_path=..., output_dir=...)`
- `export_bom(schematic_path=..., output_path=...)`
- `export_pos(pcb_path=..., output_path=...)`
- `export_cpl(pcb_path=..., output_path=..., bom_path=..., schematic_path=..., include_tht=..., strict=...)`
- `verify_cpl(pcb_path=..., cpl_path=..., bom_path=..., schematic_path=..., position_tolerance_mm=..., rotation_tolerance_deg=..., strict=...)`
- `manufacturing_profile(pcb_path=..., schematic_path=..., output_dir=..., profile=...)`
- `verify_manufacturing_output(output_dir=..., manifest_path=...)`

### 5.6 Write tools

These tools modify files or create outputs. They require explicit authorization,
the live schema check, `dry_run=True` where supported, `expected_revision` from
`pcb_revision`/`sch_revision`, `backup=True` where supported, and `confirm=True`
where the server requires it.

```text
pcb_batch, move_footprint, place_footprint, delete_footprint,
set_footprint_value, replace_footprint, replace_footprints,
set_footprint_attributes, set_footprint_lib_id, set_track_width,
set_via_size, widen_net, add_tracks, add_via, delete_tracks, trim_track,
prune_dangling, refill_zones, clear_routing, add_board_text,
fix_starved_thermals, set_zone_connection, add_zone, add_keepout,
set_zone_priority, remove_islands, delete_zone, export_dsn, import_ses,
autoroute, edit_begin, edit_commit, manufacturing_profile,
sch_batch, sch_add_wire, sch_add_label, sch_add_no_connect,
sch_set_value, sch_set_property, sch_add_symbol, sch_delete_item
```

`pcb_batch` and `sch_batch` are write tools even when `dry_run=True`.

## 6. Installation

### 6.1 Installer

```powershell
git clone https://github.com/skfine24/KiCad_MCP.git
cd KiCad_MCP

.\scripts\install_skills.ps1                        # install missing skills
.\scripts\install_skills.ps1 -Mode Update           # update existing skills (prompts)
.\scripts\install_skills.ps1 -Mode Update -Force    # update without prompts
.\scripts\install_skills.ps1 -DryRun                # preview only
```

Default target: `%USERPROFILE%\.config\opencode\skills`.

Behavior:

| Situation | Install mode | Update mode |
|---|---|---|
| Skill missing | copied | copied |
| Skill exists | skipped with a warning | replaced only with `-Force` or interactive approval |
| Unrelated skill (for example `kicad`) | untouched | untouched |
| Verification | all six `SKILL.md` files checked | all six `SKILL.md` files checked |

The installer validates source frontmatter before copying and verifies the
installed `SKILL.md` files (existence and `name` match) afterwards.

### 6.2 Repository as a skill source

OpenCode does not auto-discover the repository `skills/` directory. Either copy
the skills with the installer, or add the directory to the OpenCode `skills`
config array (relative paths resolve from the OpenCode working directory):

```jsonc
{
  "skills": ["./skills"]
}
```

Project-local `.opencode/skills` takes precedence over the global
`~/.config/opencode/skills` directory when the same skill ID exists.

### 6.3 Verification after installation

```powershell
python scripts/validate_skills.py
```

The validator checks frontmatter, IDs, the `general-pcb-design` reference and
every backticked MCP tool name against the live server registry.

## 7. Invocation

Reference a skill by ID in an OpenCode prompt:

```text
@pcb-schematic-review review kicad/drone_esp32_2.kicad_sch
@pcb-placement-review check IMU, barometer and connector placement
@pcb-routing-review review power widths and return paths
@pcb-manufacturing-review verify Gerber, drill, BOM and CPL
@drone-pcb-design review the flight-controller power and sensor architecture
```

The agent can also load a skill with the `skill` tool:

```json
{ "id": "general-pcb-design" }
```

OpenCode advertises only skills that have a `description`. The full body is
loaded on demand; supporting files are read only when the skill directs it.

## 8. Safety and authorization

- Initial inspection is read-only.
- Never modify PCB or schematic files without explicit authorization for the
  exact change.
- Use `dry_run=True`, `expected_revision` and `backup=True` where supported;
  use `confirm=True` where the server requires it.
- Never fabricate ERC/DRC results or counts.
- Never invent component specifications, pinouts, ratings or footprint
  approvals.
- Never claim manufacturing readiness without actual validation.
- Treat ERC/DRC as necessary checks, not proof of electrical, thermal, EMI,
  safety or flight performance.
- Report `FACT` / `ASSUMPTION` / `UNKNOWN` explicitly.
- Stop and ask when the revision, datasheet, stackup, supplier capability or
  load current is missing.

## 9. Validation report

Validation date: 2026-12-01. Environment: Windows, KiCad_MCP v0.9.7,
121 registered tools.

| Check | Command | Result |
|---|---|---|
| Skill frontmatter, IDs, general-standard reference, tool names | `python scripts/validate_skills.py` | **PASS** — `OK: 6 skills, 121 registered tools, all frontmatter and tool references valid` |
| Release metadata (README version and tool count) | `python scripts/check_release.py` | **PASS** — `OK: version 0.9.7, 121 tools` |
| Unit and regression tests | `pytest -q --basetemp <writable-temp>` | **PASS** — 65 passed |
| Installer: dry-run | `install_skills.ps1 -DryRun` | **PASS** — 6 planned, `kicad` untouched |
| Installer: install | `install_skills.ps1` | **PASS** — 6 installed, 6/6 verified |
| Installer: re-install | `install_skills.ps1` | **PASS** — 6 skipped, 6/6 verified |
| Installer: update without approval | `install_skills.ps1 -Mode Update` | **PASS** — 6 skipped (non-interactive), 6/6 verified |
| Installer: update with approval | `install_skills.ps1 -Mode Update -Force` | **PASS** — 6 updated, 6/6 verified |
| Unrelated skill preservation | `kicad/SKILL.md` content check | **PASS** — unchanged |

Notes:

- The default pytest base temp directory
  (`%LOCALAPPDATA%\Temp\pytest-of-<user>`) returned a Windows `PermissionError`
  in this environment. The suite passed with `--basetemp` pointed at a writable
  directory. This is an environment issue, not a code failure.
- The MCP server tool registry is unchanged at 121 tools; the CPL THT detection
  behavior was improved in this release.
- The skill suite itself is documentation and workflow only. It adds no MCP
  tools and does not change tool schemas; the v0.9.7 release also includes the
  CPL THT detection fix.

## 10. Maintenance

### Add a skill

1. Create `skills/<skill-id>/SKILL.md`.
2. Use lowercase kebab-case for `<skill-id>` and set `name` to the same value.
3. Add a trigger-rich `description` (English plus Korean keywords where useful).
4. Reference `general-pcb-design` from every specialized skill.
5. Add the ID to `SKILL_IDS` in `scripts/validate_skills.py` and
   `$SkillNames` in `scripts/install_skills.ps1`.
6. Run `python scripts/validate_skills.py` and `pytest -q`.

### Tool drift

If the server adds or removes tools, update the expected count in
`scripts/validate_skills.py` and re-run the validator. Never reference a tool
that is not registered in the connected server.

### Versioning

The skill suite is bundled with the package release. The server version is the
single source of truth in `src/kicad_mcp/__init__.py`; README metadata is
checked by `scripts/check_release.py`.
