# PCB Engineering Skills

This document describes the PCB engineering skill suite shipped with
KiCad_MCP v0.9.11. The skills are OpenCode instructions for the agent; they are
**not** MCP tools. The KiCad_MCP server remains responsible for all KiCad
operations and exposes the core profile (26 tools) or the full legacy profile
(139 tools) depending on `KICAD_MCP_PROFILE`.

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
| 2. Schematic review | `pcb-schematic-review` | `sch_describe`, `sch_validate`, netlist |
| 3. Component selection review | `pcb-schematic-review` | datasheets, MPN, orderability |
| 4. Component placement review | `pcb-placement-review` | board info, overlap/courtyard/mechanical |
| 5. Routing review | `pcb-routing-review` | `board_tracks`, `board_validate` |
| 6. Electrical verification | `pcb-routing-review` | DRC, current and voltage-drop calculations |
| 7. Mechanical verification | `pcb-placement-review` | `board_validate`, edge/courtyard/3D |
| 8. Manufacturing verification | `pcb-manufacturing-review` | Gerber/drill/BOM/CPL + manifest |
| 9. Final engineering report | `general-pcb-design` | combined findings, PASS/CONDITIONAL/FAIL |

Each specialized skill may run independently when explicitly requested, but its
report must state which stages were not performed.

## 5. MCP tool mapping (core profile v0.9.11)

All tool names below are registered in the core profile (26 tools). The full
139-tool profile remains available for legacy workflows. Always inspect the
live schema before calling a tool; argument names and defaults can change
between releases.

### 5.1 General and drone design

Read-only inspection:

| Purpose | Tools |
|---|---|
| Revisions | `project_describe`, `board_describe`, `sch_describe` |
| Schematic | `sch_describe`, `sch_component` |
| Connectivity | `board_net`, `board_describe` |
| Validation | `sch_validate`, `board_validate`, `drc_fix_plan` |
| Board data | `board_describe`, `board_footprint` |
| Tracks | `board_tracks` |
| Mechanical | `board_validate` |
| Power | `power_analyze` |
| Sourcing | `parts_search`, `parts_bom` |
| Manufacturing read-only | `manufacturing_verify` |
| Status | `system_info`, `system_capabilities` |

### 5.2 Schematic review

`sch_describe`, `sch_component`, `sch_validate`, `board_net`,
`project_diff`, `parts_bom`.

Argument notes:

- `sch_validate(schematic_path=..., include_items=True)`
- `sch_describe(schematic_path=..., include_components=True)`
- `sch_component(schematic_path=..., ref=...)`
- `board_net(pcb_path=..., net=..., schematic_path=...)`
- `project_diff(old_pcb_path=..., new_pcb_path=..., old_schematic_path=..., new_schematic_path=...)`
- `parts_bom(action="validate", path=...)`

### 5.3 Placement review

`board_describe`, `board_footprint`, `board_validate`, `render_pcb`.

Argument notes:

- `board_describe(pcb_path=..., include_footprints=True)`
- `board_footprint(pcb_path=..., ref=...)`
- `board_validate(pcb_path=..., min_edge_clearance_mm=...)`

### 5.4 Routing review

`board_describe`, `board_tracks`, `board_footprint`, `board_validate`,
`board_net`, `power_analyze`, `render_pcb`.

Argument notes:

- `board_describe(pcb_path=...)`
- `board_tracks(pcb_path=..., net=..., layer=..., bbox=..., limit=...)`
- `board_validate(pcb_path=..., schematic_path=..., include_items=True)`
- `power_analyze(pcb_path=..., requirements=[{net, current_a, copper_oz, temp_rise_c, max_drop_mv}])`

Authorized autoroute sequence (each step writes files and needs approval):

```text
system_info()
autoroute_plan(pcb_path=...)
autoroute_run(pcb_path=..., confirm=True)
board_validate(pcb_path=..., schematic_path=...)
manufacturing_build(pcb_path=..., schematic_path=..., output_dir=...)
```

### 5.5 Manufacturing review

`board_validate`, `sch_validate`, `manufacturing_build`,
`manufacturing_verify`, `parts_bom`.

Argument notes:

- `manufacturing_build(pcb_path=..., schematic_path=..., output_dir=..., profile=..., include_step=..., include_pdf=..., include_bom=..., include_cpl=...)`
- `manufacturing_verify(pcb_path=..., output_dir=..., manifest_path=..., cpl_path=..., bom_path=..., schematic_path=...)`
- `parts_bom(action="validate", path=...)`

### 5.6 Write tools

These tools modify files or create outputs. They require explicit authorization,
the live schema check, `dry_run=True` where supported, `expected_revision` from
`board_describe`/`sch_describe`, `backup=True` where supported, and `confirm=True`
where the server requires it.

```text
board_edit, sch_edit, manufacturing_build, manufacturing_release, autoroute_run
```

`board_edit` and `sch_edit` are write tools even when `dry_run=True`.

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

Validation date: 2026-12-03. Environment: Windows, KiCad_MCP v0.9.11,
139 full-profile tools + 26 core-profile tools.

| Check | Command | Result |
|---|---|---|
| Skill frontmatter, IDs, general-standard reference, tool names | `python scripts/validate_skills.py` | **PASS** — `OK: 6 skills, 139 full tools + 26 core tools, all frontmatter and tool references valid` |
| Release metadata (README version and tool count) | `python scripts/check_release.py` | **PASS** — `OK: version 0.9.11, 139 tools` |
| Unit and regression tests | `pytest -q --basetemp <writable-temp>` | **PASS** — 118 passed |
| Installer: dry-run | `install_skills.ps1 -DryRun` | **PASS** — 6 planned, `kicad` untouched |
| Installer: install | `install_skills.ps1` | **PASS** — 6 installed, 6/6 verified |
| Installer: re-install | `install_skills.ps1` | **PASS** — 6 skipped, 6/6 verified |
| Installer: update without approval | `install_skills.ps1 -Mode Update` | **PASS** — 6 skipped (non-interactive), 6/6 verified |
| Installer: update with approval | `install_skills.ps1 -Mode Update -Force` | **PASS** — 6 updated, 6/6 verified, `kicad` untouched |
| Unrelated skill preservation | `kicad/SKILL.md` content check | **PASS** — unchanged |

Notes:

- The default pytest base temp directory
  (`%LOCALAPPDATA%\Temp\pytest-of-<user>`) returned a Windows `PermissionError`
  in this environment. The suite passed with `--basetemp` pointed at a writable
  directory. This is an environment issue, not a code failure.
- The core profile is selected with `KICAD_MCP_PROFILE=core` (26 tools); the
  full 139-tool profile remains available for legacy workflows.
- The skill suite is documentation and workflow only. It does not add MCP tools,
  change tool schemas or alter KiCad files.
- The v0.9.7 CPL THT detection fix (explicit `smd` attr wins, NPTH handling) is
  retained; the full-profile tool registry is 139 tools.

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
