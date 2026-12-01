---
name: pcb-schematic-review
description: Review KiCad schematics for electrical correctness, pin mapping, power domains, net connectivity, component ratings, protection, interface compatibility, BOM completeness, and ERC findings before PCB layout (회로도 검토, ERC, 핀맵, 전원 도메인, BOM).
---

# PCB Schematic Review

## Purpose
Perform a structured electrical review of a KiCad schematic before placement and routing. This skill is review-first and read-only unless the user explicitly authorizes edits.

## Relationship to the general standard
This skill extends `general-pcb-design` (v1.0). Load and apply that standard
first: it supplies the mandatory principles, severity scale, report format and
authorization rules. This skill adds only the schematic and component-selection
procedure and checks below.

## Authorization and evidence
- Start read-only; do not modify project files without explicit approval of the
  exact change.
- On authorized edits, inspect the live tool schema, use `dry_run=True`,
  `expected_revision` (from `sch_revision`) and `backup=True` where supported,
  and `confirm=True` where the server requires it.
- Report only results actually obtained in this task; never fabricate ERC counts
  or a PASS status.
- Label findings FACT (tool/datasheet evidence), ASSUMPTION or UNKNOWN.

## Stop conditions
Stop and report UNKNOWN when the authoritative revision is unclear, the
schematic and PCB disagree, a required datasheet or load current is missing, or
`run_erc` fails or returns no usable result.

## Required inputs
- KiCad project and `.kicad_sch` file.
- Project libraries and symbol definitions where available.
- BOM or component list, if available.
- Datasheets for critical ICs, connectors, regulators, protection devices, and power components.
- System requirements: input/output voltage, current, interfaces, operating conditions, and safety constraints.

## Review workflow

### 1. Project and schematic integrity
- Identify the active project and schematic revision.
- Confirm hierarchical sheets and project-local libraries resolve.
- Check for missing symbols, broken references, duplicate references, and unresolved library links.
- Read the schematic and component inventory before interpreting circuit function.
- Identify power symbols, global labels, local labels, hierarchical labels, and no-connect markers.

### 2. Pin-level verification
For every critical IC and connector:
- Compare symbol pin numbers and names with the exact datasheet pinout.
- Verify power, ground, exposed pad, enable, reset, boot, clock, analog, and interface pins.
- Check pin electrical types and unintended outputs connected together.
- Verify unused pins are handled according to the datasheet.
- Check connector pin numbering from the mating-face and PCB views; avoid mirrored assumptions.
- Verify polarity for diodes, LEDs, electrolytic/tantalum capacitors, transistors, MOSFETs, and batteries.

### 3. Power-tree review
Create a table of each power domain:
- Source and input range.
- Regulator or conversion stage.
- Nominal output and tolerance.
- Maximum continuous and peak current.
- Loads and estimated load budget.
- Protection and sequencing.
- Expected ripple/noise constraints.

Check:
- Regulator input/output ratings and dropout/headroom.
- Inductor saturation and current rating.
- Diode/MOSFET voltage/current/thermal ratings.
- Feedback divider and reference values.
- Compensation and capacitor requirements.
- Reverse-current, reverse-polarity, overcurrent, and transient behavior.
- Power-good, enable, reset, and sequencing dependencies.
- Back-power paths through I/O, USB, and external connectors.

Do not calculate a definitive load budget without known or explicitly estimated load currents.

### 4. Decoupling and analog review
- Confirm local bypass capacitors on IC supply pins as recommended by datasheets.
- Check bulk capacitance at power entry and load groups.
- Verify capacitor voltage rating, dielectric, tolerance, ESR, and DC-bias derating where relevant.
- Review ADC references, analog inputs, sensor supplies, op-amp stability, and input filtering.
- Check resistor/capacitor values and filter cutoff against intended signal bandwidth.
- Identify sensitive analog nets and their likely noise sources.

### 5. Interface review
Review each interface for:
- Voltage-level compatibility.
- Pull-up/pull-down requirements.
- Pin direction and mapping.
- Termination and biasing.
- Maximum bus speed and capacitance.
- Connector pinout and cable length.
- ESD/surge protection for external ports.
- Isolation requirements where applicable.

Include I2C, SPI, UART, USB, CAN, RS-485, Ethernet, SWD/JTAG, PWM, ADC, RF, and other interfaces only when present.

### 6. Clock, reset, and boot review
- Verify crystal/oscillator frequency and load network.
- Check clock input/output compatibility.
- Verify reset polarity, pull state, and reset timing.
- Check boot strap states at power-up and reset.
- Verify programming/debug connector pinout.
- Ensure watchdog and brownout functions are considered where required.

### 7. Protection and safety
- Review fuse, TVS, ESD, reverse-polarity, overvoltage, overcurrent, and inrush protection.
- Check component ratings against real operating and fault conditions.
- Review isolation barriers, creepage, and clearance against applicable standards.
- Identify exposed hazardous voltages and user-accessible connectors.
- Do not certify compliance; identify the standard and engineering evidence needed.

### 8. BOM and sourcing review
- Check that every fitted component has a usable value, footprint, and reference.
- Identify generic or ambiguous part descriptions.
- Check MPN and manufacturer data for critical components.
- Separate electrical equivalence from sourcing availability.
- Do not automatically accept a vendor search result as a valid substitute.

## KiCad_MCP tools
Use actual registered schemas. Typical documented tools:
- `read_schematic`
- `list_components`
- `export_netlist`
- `list_nets`
- `trace_net`
- `run_erc`
- `sch_revision`
- `check_orderable_bom` and `bom_validate_mpn` where available and relevant

Use `run_erc` to obtain actual ERC output. Review severity and context; do not treat zero ERC errors as proof of schematic correctness.

Argument notes: `run_erc(schematic_path=..., severity=..., type_filter=..., include_items=True)`,
`export_netlist(schematic_path=..., refresh=True)`,
`list_nets(schematic_path=..., refresh=True)`,
`trace_net(schematic_path=..., net_name=...)`,
`sch_revision(schematic_path=...)`.

## Editing restrictions
Do not call `sch_batch`, `sch_set_value`, `sch_set_property`, `sch_add_symbol`, `sch_add_wire`, or `sch_delete_item` unless the user explicitly authorizes the exact modification. If authorized, inspect tool schemas, use dry-run where supported, preserve a backup/revision, and report the changes.

## Severity
- CRITICAL: wrong pinout/polarity, unsafe power path, absolute-maximum violation, shorted supplies, missing essential ground, or likely destructive fault.
- HIGH: likely functional failure, regulator instability, incompatible logic levels, missing required bias/termination, or unsafe external interface.
- MEDIUM: inadequate margin, questionable filtering, incomplete debug access, or unclear design intent.
- LOW: naming, annotation, documentation, or maintainability issue.

## Output
1. Schematic/project revision and sheets inspected.
2. Power-domain table.
3. Interface and connector pinout table.
4. Critical component/datasheet verification table.
5. ERC results actually executed.
6. Findings with severity, reference/net/pin, evidence, impact, and correction.
7. Missing datasheets and assumptions.
8. Readiness: PASS / CONDITIONAL PASS / FAIL.

Do not approve PCB layout while unresolved CRITICAL or HIGH schematic findings remain unless the user explicitly accepts a documented exception.
