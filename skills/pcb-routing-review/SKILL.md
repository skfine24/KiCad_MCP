---
name: pcb-routing-review
description: Review KiCad PCB routing for power trace capacity, return paths, signal integrity, differential pairs, switching loops, vias, clearances, copper zones, and DRC issues (라우팅 검토, DRC, 리턴 경로, 신호 무결성, 전원 무결성).
---

# PCB Routing Review

## Purpose
Review routed copper for electrical, signal-integrity, power-integrity, EMI, and manufacturing risks. Distinguish geometric DRC compliance from engineering adequacy.

## Relationship to the general standard
This skill extends `general-pcb-design` (v1.0). Load and apply that standard
first: it supplies the mandatory principles, severity scale, report format and
authorization rules. This skill adds only the routing and electrical verification
procedure below.

## Authorization and evidence
- Start read-only; do not add, move, widen or delete tracks/vias, refill zones or
  autoroute without explicit approval of the exact change.
- On authorized edits, inspect the live tool schema, use `dry_run=True`,
  `expected_revision` (from `board_describe`) and `backup=True` where supported,
  and `confirm=True` where the server requires it.
- Report only results actually obtained in this task; never fabricate DRC counts
  or claim zero unconnected nets without the tool output.
- Label findings FACT (tool/datasheet/calculation evidence), ASSUMPTION or UNKNOWN.

## Stop conditions
Stop and report UNKNOWN when the PCB and netlist disagree, the stackup or copper
weight is missing, the load current is unknown, or `board_validate` fails or returns no
usable result.

## Required inputs
- `.kicad_pcb`, `.kicad_pro`, and schematic/netlist.
- Board stackup and copper weights.
- Netclasses and design rules.
- Current, voltage, transient, and temperature requirements.
- Interface specifications and target data rates/edge rates.
- Fabricator minimum trace/space/via capabilities.
- Impedance requirements and stackup calculations where applicable.

## Workflow

### 1. Board and net inventory
- Read board info, copper layers, stackup, netclasses, unconnected pads, tracks, vias, and zones.
- Identify power, ground, high-current, high-speed, RF, clock, analog, and safety nets.
- Compare PCB connectivity with schematic/netlist where available.
- Identify unconnected pads, isolated islands, duplicate tracks, dangling segments, and unexpected net assignments.

### 2. Power routing
For each power net, record:
- Nominal and maximum voltage.
- Continuous and peak current.
- Trace/plane length and copper thickness.
- Width, via count, connector/pad bottlenecks.
- Allowed voltage drop and temperature rise.

Check:
- Narrow necks at pads, vias, connectors, fuses, and switches.
- Current sharing in parallel copper paths.
- Via barrel capacity and thermal behavior.
- Return path and loop area.
- Clearance for voltage and transient requirements.
- Whether calculations use actual copper thickness and temperature assumptions.

Do not declare a power trace adequate without the required load and stackup data.

### 3. Ground and return paths
- Verify continuous reference plane under high-speed and sensitive signals.
- Identify slots, splits, voids, cutouts, and plane necks.
- Check signal layer transitions and nearby return vias where needed.
- Check high-current return paths do not compromise sensitive analog references.
- Check zone connectivity, thermal reliefs, isolated islands, and starved thermals.
- Do not recommend arbitrary ground-plane splitting.

### 4. Signal integrity
- Identify clocks, fast edges, differential pairs, RF, USB, Ethernet, memory buses, and other controlled interfaces.
- Verify impedance targets against the actual stackup and fabricator calculation.
- Check differential pair width, spacing, coupling, polarity, and skew against interface requirements.
- Check length matching only where specified.
- Check stubs, branch points, vias, layer transitions, and reference-plane discontinuities.
- Check series termination and source/load termination against the topology and edge rate.
- Do not infer signal integrity from trace appearance alone.

### 5. Analog and sensitive nets
- Identify high-impedance, low-level, reference, ADC, sensor, and feedback nets.
- Check proximity and parallel exposure to clocks, switching nodes, and high-current paths.
- Review guard/return strategy and filtering.
- Check that feedback sense traces use the intended quiet reference and Kelvin connection where required.
- Identify contamination from shared return impedance.

### 6. Switching power and EMI
- Identify regulator hot loops and switch nodes from the schematic and component datasheet.
- Check input bypass loop, switching node area, inductor placement, and output-current loop.
- Keep switch nodes compact and away from sensitive signals.
- Check high-current commutation loops and connector return paths.
- Review filtering and protection placement at external interfaces.
- Do not assume a ground pour automatically provides effective shielding.

### 7. Clearance and fabrication
- Run actual DRC and inspect all relevant violations.
- Check trace-to-trace, copper-to-edge, via-to-pad, drill, solder-mask, and high-voltage clearances.
- Verify minimum annular ring, drill, aspect ratio, and copper spacing with the fabricator.
- Check copper slivers, acute angles, neck-downs, and unsupported small features.
- Confirm zone refill and connectivity after edits.

## KiCad_MCP tools
Typical documented core tools:
- `board_describe`
- `board_tracks`
- `board_footprint`
- `board_validate`
- `board_net`
- `render_pcb`
- `power_analyze`

Potential editing/repair tools include `board_edit` and `autoroute_run`. They must not be used unless the user authorizes modifications. Inspect actual schemas and dry-run/confirmation/revision behavior first.

Argument notes:
- `board_describe(pcb_path=...)`
- `board_tracks(pcb_path=..., net=..., layer=..., bbox=..., limit=...)`
- `board_validate(pcb_path=..., schematic_path=..., include_items=True)`
- `power_analyze(pcb_path=..., requirements=[{net, current_a, copper_oz, temp_rise_c, max_drop_mv}])`

Authorized autoroute sequence (each step writes files and needs approval):
`system_info()` → `autoroute_plan(pcb_path=...)` →
`autoroute_run(pcb_path=..., confirm=True)` →
`board_validate(pcb_path=..., schematic_path=...)` →
`manufacturing_build(...)`.
Never claim the routed board is clean until `board_validate` output confirms it.

## Important limitations
- DRC does not prove current capacity, voltage drop, thermal margin, impedance, crosstalk, or EMC compliance.
- A visual review does not replace field-solver or impedance calculation for controlled interfaces.
- A connected net does not prove correct pin assignment or intended circuit behavior.
- Zone fill and connectivity must be rechecked after geometry changes.
- Tool-reported widths and lengths must be interpreted with actual copper layers and stackup.

## Severity
- CRITICAL: short, wrong-net connection, unsafe clearance, unconnected critical power/ground, or likely destructive current path.
- HIGH: insufficient power capacity, broken return path, serious SI/PI risk, or major switching-loop problem.
- MEDIUM: excessive vias/stubs, avoidable congestion, questionable zone connection, or marginal clearance.
- LOW: minor geometry or documentation improvement.

## Output
- Board revision and layers inspected.
- DRC result and actual violation counts.
- Power-net capacity table with assumptions and calculation method.
- Return-path and plane-continuity findings.
- High-speed/differential/RF review.
- Switching-loop and EMI risks.
- Via and fabrication review.
- Findings with severity, location, net, evidence, and corrective action.
- Unverified calculations and missing requirements.
- Status: PASS / CONDITIONAL PASS / FAIL.
