---
name: pcb-placement-review
description: Review KiCad PCB component placement, functional grouping, decoupling, thermal zones, mechanical clearances, connectors, sensitive circuits, and manufacturability before routing (부품 배치, 배치 검토, 마운팅홀, 열, 기구 간섭).
---

# PCB Component Placement Review

## Purpose
Evaluate component positions, rotations, spacing, functional grouping, thermal behavior, mechanical constraints, and routing feasibility before detailed routing begins.

This skill does not assume that a visually neat placement is electrically or mechanically correct.

## Relationship to the general standard
This skill extends `general-pcb-design` (v1.0). Load and apply that standard
first: it supplies the mandatory principles, severity scale, report format and
authorization rules. This skill adds only the placement and mechanical review
procedure below.

## Authorization and evidence
- Start read-only; do not move, rotate, place, replace or delete footprints
  without explicit approval of the exact change.
- On authorized edits, inspect the live tool schema, use `dry_run=True`,
  `expected_revision` (from `pcb_revision`) and `backup=True` where supported,
  and `confirm=True` where the server requires it.
- Report only results actually obtained in this task; never fabricate overlap or
  clearance results.
- Label findings FACT (tool/3D/datasheet evidence), ASSUMPTION or UNKNOWN.

## Stop conditions
Stop and report UNKNOWN when the revision or board outline is unclear, required
3D models or courtyard data are missing (state which checks could not run), or a
mechanical/overlap tool fails or returns no usable result.

## Required inputs
- `.kicad_pcb` and associated `.kicad_pro` when available.
- Schematic/netlist and component inventory.
- Component datasheets and package drawings for critical parts.
- Board outline, mounting-hole drawing, enclosure/3D model, connector constraints.
- Stackup and fabrication/assembly rules.
- Thermal, airflow, vibration, and environmental requirements.

## Workflow

### 1. Establish geometry and revision
- Read board dimensions, outline, layer stackup, netclasses, mounting holes, and board revision.
- Identify placed and unplaced footprints.
- Identify edge connectors, mechanical interfaces, keepouts, and fixed components.
- Compare PCB footprint references and values against the schematic and BOM.
- Do not assume board origin or coordinate conventions without checking.

### 2. Functional grouping
Group by functional block:
- Power entry and protection.
- Power conversion and distribution.
- MCU/processor and clock.
- Analog front end and references.
- Sensors and RF.
- Memory and high-speed interfaces.
- Connectors and external interfaces.
- Programming, debug, and test points.

Check that signal and power flow are logical and that high-noise blocks are not interleaved with sensitive blocks without justification.

### 3. Critical placement
- Decoupling capacitors should be close to the relevant IC power pins with short supply/ground loops.
- Regulator input/output capacitors, inductor, feedback network, and catch components must follow the regulator reference layout.
- Crystal/oscillator components should be close to clock pins with compact routing.
- RF components and antenna feeds must follow the RF reference design and keepout.
- Analog references and high-impedance nodes should be protected from switching and digital noise.
- Sensors must follow their own datasheet and system mechanical requirements.

### 4. Mechanical clearance
- Check board edge clearance for components, pads, copper, connectors, and protruding parts.
- Check mounting holes, screw heads, standoffs, washers, and enclosure walls.
- Check connector mating access, cable exit direction, bend radius, and strain relief.
- Check heatsink, shield, battery, display, and external module clearance.
- Compare 3D body models and courtyard data; note when model data is absent or unreliable.
- Check board flex risk near heavy components, connectors, and mounting points.

### 5. Thermal placement
- Identify likely heat sources and heat-sensitive components.
- Estimate power dissipation from documented operating conditions.
- Check spacing, copper area availability, thermal-via needs, heatsink access, and airflow.
- Avoid placing temperature-sensitive references, sensors, batteries, or crystals near heat sources.
- Do not claim thermal compliance from placement inspection alone.

### 6. Routing feasibility
- Check whether critical nets can be routed without excessive vias, stubs, neck-downs, or plane interruptions.
- Reserve routes for clocks, differential pairs, RF, high-current paths, and sensitive analog nets.
- Check connector-to-protection-to-IC path order for external interfaces.
- Check power-entry and return-path feasibility.
- Identify congestion and escape-routing constraints for fine-pitch packages.
- Preserve continuous reference-plane paths beneath high-speed nets.

### 7. Assembly and serviceability
- Check component-to-component clearance and assembly access.
- Check polarity and pin-1 visibility.
- Check test-point access and probe clearance.
- Check fiducial and tooling requirements with the assembly supplier.
- Check that silkscreen references do not overlap pads or obscure polarity marks.
- Consider rework access for fine-pitch and bottom-side components.

## KiCad_MCP tools
Use actual registered schemas. Typical documented tools:
- `get_board_info`
- `get_board_footprint_info`
- `get_pad_info`
- `get_footprint_bbox`
- `check_component_overlaps`
- `check_courtyard`
- `mechanical_check`
- `board_edge_clearance`
- `check_silk_overlaps`
- `render_pcb`

Use `render_pcb` for visual context when supported, but do not rely on rendering alone for exact clearances.

Argument notes: `get_board_info(pcb_path=...)`,
`get_board_footprint_info(pcb_path=..., ref=...)`,
`get_footprint_bbox(pcb_path=..., ref=...)`,
`check_component_overlaps(pcb_path=..., min_gap_mm=...)`,
`check_courtyard(pcb_path=...)`,
`mechanical_check(pcb_path=..., min_edge_clearance_mm=...)`,
`board_edge_clearance(pcb_path=..., min_mm=...)`.

## Editing restrictions
Do not move, rotate, replace, delete, or place footprints without explicit authorization. For authorized changes, use supported transactional tools, dry-run, expected revision, backup, and post-change DRC/mechanical checks where available.

## Severity
- CRITICAL: component collision causing likely short, mechanical interference with safety/function, or placement violating required isolation.
- HIGH: impossible/unsafe connector access, inadequate power-loop placement, serious thermal concentration, or unrouteable critical nets.
- MEDIUM: congestion, poor serviceability, excessive route length, or marginal assembly clearance.
- LOW: cosmetic alignment, silkscreen readability, or minor optimization.

## Output
- Board revision and geometry.
- Functional block assessment.
- Critical placement table.
- Mechanical/edge/courtyard/3D overlap findings.
- Thermal and routing-feasibility risks.
- Missing 3D models/datasheets.
- Recommended placement changes with reference designators and rationale.
- Status: PASS / CONDITIONAL PASS / FAIL.

A placement review cannot certify vibration, thermal, RF, or enclosure performance without the relevant physical/system evidence.
