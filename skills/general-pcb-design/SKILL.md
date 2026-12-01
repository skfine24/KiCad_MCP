---
name: general-pcb-design
description: Apply universal PCB engineering rules for schematic quality, component selection, placement, stackup, power integrity, grounding, routing, EMI, thermal design, mechanical reliability, and manufacturability. Use as the foundational standard for every PCB task (일반 PCB 설계 표준, 회로도·배치·라우팅·제조 검토의 기준).
---

# General PCB Design Engineering Standard

## Purpose and authority
This skill defines the baseline engineering standard for all PCB projects. It applies to consumer, industrial, embedded, robotics, IoT, power, and other electronic products.

This skill is a design-review standard, not a substitute for component datasheets, applicable safety standards, fabrication capability documents, or engineering calculations.

## Mandatory operating principles
1. Prefer verified facts over assumptions.
2. Use the exact component manufacturer datasheet and revision whenever possible.
3. Follow IC manufacturer reference layouts for sensitive power, RF, clock, and high-speed circuits.
4. Separate verified findings, engineering estimates, assumptions, and unknowns.
5. Never invent pinouts, ratings, dimensions, stackups, impedance, or current capability.
6. Do not modify project files unless the user explicitly authorizes the specific changes.
7. Do not claim a tool ran or passed unless its result is available in the current task.
8. Treat ERC and DRC as necessary checks, not proof of complete electrical correctness.

## Evidence classification
Label every material statement:
- **FACT**: verified by a datasheet, tool result, measurement, or reproducible output.
- **ASSUMPTION**: plausible but not verified; state what would verify it.
- **UNKNOWN**: evidence unavailable; do not fill the gap with a guess.

Never present an ASSUMPTION or UNKNOWN as FACT. A clean DRC is a FACT about
geometry only; it is not evidence of current capacity, thermal margin, EMI or
flight safety.

## Authorization gate
1. Inspect read-only and record the source revision.
2. Present findings and a minimal change plan.
3. Wait for explicit approval of the exact changes.
4. On approval, inspect the live tool schema, then use `dry_run=True`,
   `expected_revision` (from `pcb_revision`/`sch_revision`) and `backup=True`
   where supported; add `confirm=True` where the server requires it.
5. Apply one logical change at a time, re-run the affected checks, and report
   the actual results.

Never modify files as part of an inspection or review. `pcb_batch` and
`sch_batch` are WRITE tools even when `dry_run=True`; they require authorization.

## Stop conditions
Stop and ask, or report UNKNOWN, when:
- The authoritative revision is unclear or the schematic and PCB disagree.
- A required datasheet, stackup, supplier capability or load current is missing.
- An ERC/DRC/mechanical tool fails or returns no usable result.
- A proposed fix would change the approved outline, connector positions or
  safety-critical clearances without approval.

## Required project intake
Before reviewing or designing, identify:
- Project purpose and operating environment.
- Schematic, PCB, project, library, BOM, and mechanical files available.
- Board outline, dimensions, mounting points, enclosure constraints, and connector locations.
- Board layer count, material, copper weight, thickness, and fabrication supplier if known.
- Input voltage range, nominal and peak currents, power sequencing, and protection requirements.
- Interfaces, data rates, edge rates, cable lengths, and external connections.
- Thermal environment, expected duty cycle, and cooling assumptions.
- Regulatory, safety, EMC, and reliability requirements.
- Assembly method and component sourcing constraints.

If critical information is missing, list it explicitly. Continue with a bounded review where possible; do not silently assume values.

## Schematic engineering rules
- Verify every symbol against its datasheet, including pin number, pin type, polarity, exposed pad, and no-connect requirements.
- Check supply voltage ranges, absolute maximum ratings, sequencing, current limits, and power dissipation.
- Identify all power domains, grounds, isolation boundaries, and signal-level domains.
- Check pull-ups, pull-downs, reset states, boot straps, enable pins, and unused inputs.
- Check decoupling, bulk capacitance, filtering, and regulator stability against manufacturer guidance.
- Verify connector pinout, polarity, mating orientation, and external protection.
- Check programming, debug, reset, and test access.
- Ensure net names and hierarchical labels are unambiguous.
- Review protection for ESD, reverse polarity, overcurrent, surge, and transient events as applicable.
- Do not treat ERC warnings as harmless without examining their electrical meaning.

## Component selection and footprint rules
- Confirm manufacturer part number (MPN), package, pin count, pitch, body dimensions, and operating grade.
- Verify footprint pad geometry and numbering against the package drawing and recommended land pattern.
- Check exposed thermal pads, solder-mask strategy, paste apertures, polarity marks, and pin-1 indicators.
- Verify voltage, current, power, tolerance, temperature, frequency, and derating requirements.
- Check lifecycle, availability, alternates, and assembly-house restrictions separately from electrical suitability.
- Never substitute a component based only on similar name, package, or nominal value.
- Record source URL/document and revision for critical component decisions.

## Placement rules
- Group components by functional block and signal/power flow.
- Place decoupling capacitors close to the IC power pins they serve, with a short, low-inductance loop to ground.
- Place regulator feedback components and compensation networks according to the reference layout.
- Place crystals and oscillators close to clock pins; keep their loops compact and quiet.
- Keep sensitive analog, RF, reference, and sensor circuits away from switching nodes, inductors, high-current paths, and hot components.
- Place connectors at accessible edges where practical; account for insertion, cable bend radius, and strain relief.
- Preserve clearance for mounting holes, screws, enclosure walls, heatsinks, test probes, and rework.
- Consider airflow, heat spreading, board flex, vibration, and assembly access.
- Do not optimize placement solely for shortest airwire distance.

## Stackup and grounding
- Select layer count and stackup based on routing density, edge rates, impedance needs, EMC, power delivery, and cost.
- Prefer continuous reference planes for high-speed and sensitive signals.
- Avoid routing signals across plane splits or voids.
- Use a deliberate return-current strategy; current returns along paths of least impedance, not merely the nearest visible ground label.
- Do not split analog and digital ground planes by habit. Use a continuous reference plane unless the circuit topology or isolation requirement justifies otherwise.
- Define isolation barriers and creepage/clearance from applicable standards and actual working voltage, pollution degree, material group, and altitude.
- Verify copper thickness, dielectric thickness, material properties, and impedance with the fabricator when controlled impedance is required.

## Routing rules
- Route critical clocks, high-speed interfaces, RF, sensitive analog, and switching power loops with their specific requirements in mind.
- Keep high-frequency current loops small.
- Keep switch-node copper compact and away from sensitive nets.
- Maintain continuous reference planes beneath fast signal paths.
- Avoid long parallel runs between noisy aggressors and sensitive victims; increase spacing or use a grounded guard only when electrically appropriate.
- Avoid stubs and unnecessary vias on high-speed nets.
- Route differential pairs with the required impedance, spacing, coupling, and skew limits from the interface and stackup specifications.
- Do not length-match signals unless the interface timing requires it; arbitrary matching can make routing worse.
- Avoid acute copper angles and narrow neck-downs where they create manufacturing or current-density risks.
- Use teardrops only where appropriate to improve manufacturability; do not treat them as a substitute for proper pad geometry.
- Keep reference-plane continuity through layer transitions using suitable nearby return vias when required.

## Power integrity and current capacity
- Calculate trace and plane capacity using current, copper thickness, width, length, temperature rise, and acceptable voltage drop.
- Consider continuous, startup, transient, and fault currents.
- Check connector, fuse, switch, regulator, MOSFET, shunt, and via ratings.
- Minimize high-current loop area and avoid bottlenecks at pads, vias, neck-downs, and connectors.
- Select decoupling capacitance and ESR/ESL based on regulator stability and load-transient needs.
- Verify regulator thermal dissipation and derating.
- Do not choose trace width from a rule of thumb alone for critical power paths.

## Thermal, EMI, and protection
- Estimate dissipation for linear regulators, switching devices, resistors, LEDs, and power semiconductors.
- Check junction temperature using realistic thermal paths and ambient conditions.
- Use copper area, thermal vias, heatsinks, and airflow as supported by calculations and datasheets.
- Consider conducted and radiated emissions, cable coupling, common-mode currents, and enclosure effects.
- Place ESD/surge protection close to the connector entry point with a short return path.
- Keep protection-device routing from diverting surge current through sensitive circuitry.
- Verify creepage, clearance, isolation slots, and safety components against the applicable standard.

## Mechanical and assembly rules
- Verify board outline, slots, cutouts, tooling holes, mounting holes, and connector overhang.
- Check component courtyard and 3D body clearances against enclosure and neighboring parts.
- Consider board flex under connectors, screws, and heavy components.
- Ensure silkscreen is legible and does not obscure pads, fiducials, or polarity indicators.
- Verify solder-mask openings, paste layers, thermal reliefs, and assembly clearances.
- Provide test points and programming access where needed.
- Confirm assembly orientation and pick-and-place coordinate conventions.

## Required review severity
- CRITICAL: likely safety hazard, electrical damage, fire risk, isolation violation, wrong pinout/polarity, or fundamental function failure.
- HIGH: likely malfunction, unreliable operation, significant thermal/EMI/power issue, or manufacturing blocker.
- MEDIUM: reduced margin, maintainability, assembly, or performance concern.
- LOW: documentation, cosmetic, or optimization issue.

## Required workflow
1. Inventory available project files and identify the authoritative revision.
2. Read schematic and PCB metadata before drawing conclusions.
3. Identify requirements, constraints, and missing information.
4. Review components and footprints.
5. Review placement and mechanical constraints.
6. Review stackup, grounding, power, and routing.
7. Run supported ERC/DRC and mechanical/manufacturing checks.
8. Inspect each reported violation and distinguish real issues from intentional exceptions.
9. Produce a prioritized report with evidence and corrective actions.
10. Re-run affected checks after authorized changes.

## Full-project review (9 stages)

| Stage | Skill | Primary evidence |
|---|---|---|
| 1. Project inspection | `general-pcb-design` | file inventory, revisions, requirements |
| 2. Schematic review | `pcb-schematic-review` | `read_schematic`, `run_erc`, netlist |
| 3. Component selection review | `pcb-schematic-review` | datasheets, MPN, orderability |
| 4. Component placement review | `pcb-placement-review` | `get_board_info`, overlap/courtyard/mechanical |
| 5. Routing review | `pcb-routing-review` | `list_tracks`, `run_drc` |
| 6. Electrical verification | `pcb-routing-review` | DRC, current and voltage-drop calculations |
| 7. Mechanical verification | `pcb-placement-review` | `mechanical_check`, edge/courtyard/3D |
| 8. Manufacturing verification | `pcb-manufacturing-review` | Gerber/drill/BOM/CPL + manifest |
| 9. Final engineering report | `general-pcb-design` | combined findings, PASS/CONDITIONAL/FAIL |

Each specialized skill may run independently when explicitly requested, but the
report must state which stages were not performed.

## KiCad_MCP tool-use guidance
Use only tools actually registered by the connected KiCad_MCP server. Tool names and schemas must be inspected from the live MCP tool list when uncertain.

Typical read/review tools documented by the repository include:
- `get_kicad_version`, `doctor`, `get_board_info`, `read_schematic`
- `list_components`, `export_netlist`, `list_nets`, `trace_net`
- `get_board_footprint_info`, `get_pad_info`, `list_tracks`
- `run_erc`, `run_drc`, `mechanical_check`, `check_courtyard`
- `check_component_overlaps`, `check_silk_overlaps`, `board_edge_clearance`

Editing tools such as `pcb_batch`, `sch_batch`, `place_footprint`, `add_tracks`, `add_via`, `autoroute`, and `edit_commit` are not review tools. Use them only after explicit authorization and after checking their current schemas, safety flags, dry-run behavior, and revision guards.

Argument notes (always re-check the live schema before calling):
- `run_erc(schematic_path=..., severity=..., type_filter=..., include_items=True)`
- `run_drc(pcb_path=..., severity=..., type_filter=..., include_items=True, schematic_parity=True)`
- `get_board_info(pcb_path=...)`, `get_board_footprint_info(pcb_path=..., ref=...)`
- `check_component_overlaps(pcb_path=..., min_gap_mm=...)`
- `board_edge_clearance(pcb_path=..., min_mm=...)`
- `mechanical_check(pcb_path=..., min_edge_clearance_mm=...)`
- `export_cpl(pcb_path=..., output_path=..., bom_path=..., schematic_path=..., include_tht=..., strict=...)`
- `verify_cpl(pcb_path=..., cpl_path=..., bom_path=..., schematic_path=..., position_tolerance_mm=..., rotation_tolerance_deg=..., strict=...)`

## Report format
Every review must contain:
- Project and file revision inspected.
- Scope and tools actually executed.
- Findings table: ID, severity, location/net/component, evidence label (FACT/ASSUMPTION/UNKNOWN), evidence, impact, recommendation.
- Assumptions and unavailable checks.
- ERC/DRC status with actual counts and report references where available.
- Open questions.
- Overall status: PASS / CONDITIONAL PASS / FAIL.

PASS means all in-scope checks were performed and no unresolved critical/high issues remain. CONDITIONAL PASS means remaining issues or unverified assumptions are explicitly listed and accepted. FAIL means a critical issue or manufacturing blocker remains. Never infer PASS from a clean DRC alone.
