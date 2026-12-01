---
name: pcb-manufacturing-review
description: Prepare and verify KiCad PCB manufacturing deliverables including Gerber, drill, BOM, POS/CPL, polarity, assembly, mechanical outputs, fabrication constraints, and release readiness (Gerber, 드릴, BOM, CPL, POS, 제조 검토, 발주).
---

# PCB Manufacturing Review

## Purpose
Verify that manufacturing outputs accurately represent the approved PCB revision and meet the selected fabricator and assembly supplier requirements.

This skill is a release gate. It must not modify source design files or release files without explicit user authorization.

## Relationship to the general standard
This skill extends `general-pcb-design` (v1.0). Load and apply that standard
first: it supplies the mandatory principles, severity scale, report format and
authorization rules. This skill adds only the manufacturing release procedure
and checks below.

## Authorization and evidence
- Start read-only; do not generate, overwrite or delete release files without
  explicit approval of the target directory and the exact outputs.
- `manufacturing_profile` and `export_dsn` write files; treat them as authorized
  writes. Use `expected_revision`/`backup=True` where supported.
- Report only files and results actually produced in this task; never claim a
  file exists, was inspected or passed without the tool result.
- Label findings FACT (tool output/hash), ASSUMPTION or UNKNOWN.

## Stop conditions
Stop and report FAIL or UNKNOWN when ERC/DRC gates are not passed, the supplier
or process profile is unknown, the source revision is stale or ambiguous, or a
required output cannot be generated and verified.

## Required inputs
- Approved `.kicad_pcb` and `.kicad_pro`.
- Approved schematic and BOM.
- Manufacturer name and exact fabrication/assembly service.
- Layer count, board thickness, copper weight, material, finish, solder mask, and tolerances.
- Assembly side(s), component sourcing rules, and accepted alternates.
- Required Gerber, drill, BOM, CPL/POS, STEP, and drawing formats.
- Board revision and release identifier.

If the manufacturer or process profile is unknown, produce a generic review and clearly mark supplier-specific checks as not verified.

## Release workflow

### 1. Source revision and consistency
- Record source file paths, revision/hash where available, board dimensions, layer count, and date.
- Confirm the PCB, schematic, BOM, and CPL refer to the same approved revision.
- Confirm no unreviewed edits remain.
- Confirm ERC/DRC and mechanical checks have been run on the release candidate.
- Do not assume an export generated from an old file is current.

### 2. Fabrication configuration
Verify:
- Board outline is closed and unambiguous.
- Slots, cutouts, castellations, and NPTH/PTH holes are represented correctly.
- Copper layers match the actual stackup.
- Solder mask and paste layers are present and correctly named.
- Silkscreen layers and polarity markings are legible.
- Edge clearance, minimum trace/space, annular ring, drill, and via constraints match the supplier's current capabilities.
- Copper-to-edge and hole-to-copper clearances meet supplier and design requirements.
- Controlled impedance requirements are documented and confirmed with the supplier.
- Surface finish, board thickness, material, and copper weight are explicitly specified.

### 3. Gerber and drill verification
- Export required copper, mask, silkscreen, paste, and outline layers.
- Verify all required copper layers are included, including inner layers.
- Verify drill files distinguish plated and non-plated holes where required.
- Check drill sizes, slots, tool tables, and hole counts.
- Inspect Gerbers in an independent viewer when available.
- Confirm outline origin, dimensions, and orientation.
- Check for missing layers, mirrored layers, accidental text, and unintended copper.
- Compare Gerber output to the source PCB revision.

### 4. BOM verification
- Verify reference designators, quantities, values, footprints, MPNs, manufacturer, and descriptions.
- Identify DNP/DNI parts and ensure they are excluded or explicitly marked.
- Identify ambiguous generic parts and missing MPNs.
- Verify package and footprint compatibility.
- Verify alternates by electrical, mechanical, thermal, and sourcing equivalence.
- Check stock, MOQ, and price as time-sensitive vendor data; record retrieval time/source.
- Do not treat an available part as automatically equivalent.

### 5. CPL/POS verification
- Verify reference designators and component count.
- Verify X/Y origin, units, board side, and coordinate frame.
- Verify rotation convention and bottom-side mirroring.
- Verify footprint centroid and rotation against the PCB.
- Check THT parts and excluded components.
- Check polarity of diodes, LEDs, polarized capacitors, IC pin 1, connectors, and transistors.
- Compare BOM and CPL designator sets for missing, extra, and duplicate entries.
- Inspect supplier-specific rotation corrections and confirm with an assembly preview.
- Do not assume a rotation convention without the supplier's documentation.

### 6. Mechanical and assembly outputs
- Verify board outline, dimensions, mounting holes, and connector positions.
- Verify 3D model availability and orientation for critical mechanical parts.
- Check component height and enclosure clearance where mechanical data exists.
- Verify fiducials, tooling holes, panelization, and assembly clearances with the supplier.
- Verify STEP/PDF/drawing outputs if required.
- Confirm no silkscreen obscures pads, fiducials, or polarity marks.

### 7. Manufacturing manifest
Use the supported `manufacturing_profile` tool where appropriate to generate the supplier profile outputs and manifest.
Use `verify_manufacturing_output` to validate the generated deliverables.
Use `verify_cpl` to compare CPL against PCB/BOM/schematic where supported.
Record hashes and output paths returned by tools.

Do not claim a file exists, was inspected, or passed unless the tool result confirms it.

## KiCad_MCP tools
Typical documented tools:
- `run_erc`, `run_drc`
- `mechanical_check`, `check_courtyard`, `check_component_overlaps`, `check_silk_overlaps`, `board_edge_clearance`
- `export_gerbers`, `export_drill`, `export_bom`, `export_pos`, `export_cpl`
- `verify_cpl`, `manufacturing_profile`, `verify_manufacturing_output`
- `export_step`, `export_pdf`

Inspect live schemas before use. Export tools may write files; use only after the user authorizes the export and target directory.

Argument notes: `export_gerbers(pcb_path=..., output_dir=..., layers=..., profile=...)`,
`export_drill(pcb_path=..., output_dir=...)`,
`export_bom(schematic_path=..., output_path=...)`,
`export_pos(pcb_path=..., output_path=...)`,
`export_cpl(pcb_path=..., output_path=..., bom_path=..., schematic_path=..., include_tht=..., strict=...)`,
`verify_cpl(pcb_path=..., cpl_path=..., bom_path=..., schematic_path=..., position_tolerance_mm=..., rotation_tolerance_deg=..., strict=...)`,
`manufacturing_profile(pcb_path=..., schematic_path=..., output_dir=..., profile=...)`,
`verify_manufacturing_output(output_dir=..., manifest_path=...)`.

## Release blocking conditions
Block manufacturing release for:
- Unresolved critical ERC/DRC or connectivity issue.
- Unverified board outline or incorrect layer stackup.
- Missing/incorrect drill or copper layer.
- BOM/CPL mismatch.
- Unresolved critical polarity or pin-1 ambiguity.
- Wrong board revision or stale output.
- Fabrication limits exceeded.
- Missing required supplier specification.
- Any unverified safety-critical clearance or isolation requirement.

Warnings may be accepted only when documented with rationale and authorized by the user.

## Severity
- CRITICAL: wrong revision, missing layer/drill, incorrect polarity, short/open, or safety/fabrication blocker.
- HIGH: BOM/CPL mismatch, invalid outline, supplier capability violation, or missing essential manufacturing data.
- MEDIUM: assembly risk, unclear marking, incomplete 3D/drawing data, or sourcing concern.
- LOW: cosmetic documentation or optimization.

## Output
- Supplier and process profile.
- Source revision and hashes.
- ERC/DRC and mechanical check results actually executed.
- Gerber/drill layer inventory and inspection status.
- BOM reconciliation.
- CPL/POS reconciliation and polarity status.
- STEP/drawing status.
- Missing supplier confirmations.
- Findings table with severity and evidence.
- Release decision: PASS / CONDITIONAL PASS / FAIL.

PASS is permitted only when every required deliverable was generated and verified against the correct source revision and supplier requirements. A successful export command alone is not a manufacturing pass.
