---
name: drone-pcb-design
description: Design and review drone electronics including flight controllers, ESC interfaces, power distribution, IMU, barometer, magnetometer, GPS, optical-flow sensors, vibration, EMI, and flight-critical reliability. Extend general-pcb-design (드론 FC, IMU, 기압계, GPS, 모터 전류, 진동, EMI).
---

# Drone PCB Design Engineering

## Relationship to the general standard
This skill extends `general-pcb-design`. Apply the general standard first, then apply these drone-specific constraints. If rules conflict, follow the component datasheet, applicable safety requirements, and verified system architecture; document the resolution.

## Authorization and evidence
Follow the `general-pcb-design` authorization gate and evidence classification.
Start read-only; do not modify PCB or schematic files without explicit approval
of the exact change. Use `dry_run=True`, `expected_revision` and `backup=True`
on authorized edits, and `confirm=True` where required. Never infer vibration,
magnetic interference, thermal performance or flight safety from PCB geometry;
mark those as requiring measurement or system testing.

## Stop conditions
Stop and report UNKNOWN when the aircraft/frame, motor/ESC current, sensor MPNs,
board orientation or battery configuration is unknown, or when a required
datasheet or flight-test measurement is missing. Do not infer flight readiness
from PCB geometry or DRC alone.

## Scope
Applies to flight controllers (FC), sensor boards, power-distribution boards (PDB), ESC interface boards, GPS/compass boards, optical-flow/rangefinder interfaces, and related drone electronics.

## Required system intake
Identify:
- Aircraft type, size, propulsion architecture, battery chemistry and cell count.
- Motor/ESC current and voltage ranges, peak conditions, and power topology.
- FC mounting pattern, soft-mount arrangement, board orientation, and vibration environment.
- Sensor suite and exact MPNs: IMU, barometer, magnetometer, GNSS, optical flow, rangefinder.
- MCU, clock, memory, radio, telemetry, receiver, USB, and debug interfaces.
- Required flight modes, update rates, latency, failsafe behavior, and redundancy.
- Connector locations, cable lengths, pinouts, voltage levels, and harness routing.
- Environmental conditions: temperature, moisture, dust, vibration, shock, and prop wash.

Do not assume a generic FC layout is correct for every airframe.

## Flight-critical architecture
- Separate high-current propulsion paths from low-level sensor and logic paths.
- Define power domains explicitly: battery/VBAT, regulated rails, analog sensor rails, digital rails, and externally supplied rails.
- Prevent back-powering through signal pins and USB/receiver/telemetry interfaces.
- Define startup, brownout, reset, and power-loss behavior.
- Consider independent or filtered sensor power where justified by sensor requirements.
- Ensure a fault in an accessory rail cannot unintentionally reset the flight controller.

## IMU placement and routing
- Place the IMU according to the airframe's intended measurement reference point and mechanical layout; geometric PCB center is not an absolute rule.
- Follow the exact IMU manufacturer's orientation, land pattern, soldering, keepout, decoupling, and layout guidance.
- Keep IMU supply clean and locally decoupled.
- Keep switching regulators, inductors, high-current loops, magnetic components, and hot devices away from the IMU as far as practical.
- Avoid routing noisy switching nodes or high-current paths directly beneath the IMU when the package/layout guidance indicates sensitivity.
- Avoid local PCB flex, mounting stress, and uneven mechanical support near the IMU.
- Ensure firmware axis mapping and board orientation can be documented and verified.
- Do not promise vibration immunity from placement alone; validate on the assembled aircraft.

## Barometer
- Keep away from heat sources and strong local thermal gradients.
- Provide pressure access consistent with the sensor and enclosure design.
- Shield from direct prop wash, dynamic pressure, dust, and moisture without sealing the pressure port.
- Use appropriate foam or enclosure treatment only after testing response time and pressure behavior.
- Do not place it near regulators or processors solely for routing convenience.

## Magnetometer and GNSS
- Keep magnetometers away from battery currents, motor phases, inductors, switching converters, speakers, and magnetic fasteners.
- Consider current-dependent magnetic fields from power wiring and connectors.
- Prefer an external compass/GNSS module when the FC location is magnetically noisy.
- Respect GNSS antenna ground-plane, keepout, feed, and enclosure requirements.
- Keep RF feedlines controlled and short where applicable.
- Do not route switching signals under an antenna keepout unless antenna documentation explicitly allows it.

## Optical flow and range sensors
- Verify sensor interface, supply voltage, logic levels, current demand, connector pin order, and cable length.
- Check UART/I2C/SPI electrical requirements and pull-ups.
- Consider optical aperture, lens clearance, sensor-to-ground orientation, and vibration.
- Keep optical windows free of silkscreen, enclosure obstructions, and reflective contamination.
- For downward-facing optical flow, assess lighting, surface texture, height range, and mechanical alignment at system level.
- Validate time synchronization and data latency in firmware and flight testing.

## ESC and motor power
- Treat motor phase and battery paths as high-noise/high-current networks.
- Keep motor-phase routing off sensitive FC boards unless the architecture requires it.
- Use appropriate connector, copper, via, fuse, and protection ratings.
- Minimize battery input and return loop area.
- Keep switching regulator loops compact.
- Ensure ESC telemetry and control signals have compatible logic levels and defined grounds.
- Consider transient suppression and input filtering based on measured or specified transients.
- Do not assume a power trace is safe based only on nominal motor current.

## Power integrity
- Calculate worst-case battery voltage, peak current, rail load, regulator efficiency, dissipation, and transient response.
- Check brownout behavior during motor acceleration and accessory startup.
- Prevent regulator thermal shutdown under expected airflow and enclosure conditions.
- Keep sensor rails free from unacceptable ripple and ground bounce.
- Verify USB, battery, and external accessory power OR-ing and reverse-current behavior.
- Provide test points for battery and critical regulated rails.

## Routing and EMI
- Keep high-current and switching loops compact.
- Route sensor buses away from motor, battery, and switching power paths.
- Maintain continuous return paths for SPI, I2C, UART, clock, and interrupt signals.
- Use series damping or filtering only when justified by signal integrity analysis.
- Avoid arbitrary ground splits; control high-current return paths through placement and topology.
- Consider receiver, telemetry, GNSS, and video transmitter coexistence.
- Validate actual noise with motors/ESCs operating, not only on a bench with propulsion disabled.

## Mechanical and environmental design
- Match mounting-hole pattern and board outline to the frame.
- Verify screw, standoff, connector, antenna, camera, and cable clearances.
- Consider soft-mount grommets and their compression range.
- Prevent heavy connectors and components from loading fragile solder joints.
- Provide strain relief for external harnesses.
- Consider conformal coating only after assessing connector, sensor, RF, pressure-port, and rework implications.
- Evaluate moisture, dust, prop wash, and crash shock.

## Required validation
- Inspect all sensor datasheets and exact pinouts.
- Verify power rails at minimum and maximum battery conditions.
- Check regulator temperature under representative loads.
- Run ERC and DRC.
- Run supported mechanical and overlap checks.
- Inspect critical power loops and return paths.
- Verify connector polarity and cable pinout against harness drawings.
- Test IMU noise and vibration with motors operating.
- Test barometer behavior in the intended enclosure.
- Test magnetometer interference across throttle/current conditions.
- Test GNSS reception in the assembled aircraft.
- Test optical-flow and range sensor alignment and latency.
- Perform staged bench tests before propeller-on flight tests.

## KiCad_MCP tool guidance
Use documented, currently registered tools only:
- Inspection: `get_board_info`, `get_board_footprint_info`, `get_pad_info`, `list_tracks`, `read_schematic`, `export_netlist`, `list_nets`, `trace_net`.
- Validation: `run_erc`, `run_drc`, `mechanical_check`, `check_courtyard`, `check_component_overlaps`, `check_silk_overlaps`, `board_edge_clearance`.
- Manufacturing: `manufacturing_profile`, `verify_manufacturing_output`, `verify_cpl`.

Do not infer physical vibration, magnetic interference, thermal performance, or flight safety from PCB geometry alone. Mark these as requiring physical measurement or system testing.

Argument notes: `run_drc(pcb_path=..., schematic_parity=True, include_items=True)`,
`check_component_overlaps(pcb_path=..., min_gap_mm=...)`,
`board_edge_clearance(pcb_path=..., min_mm=...)`,
`manufacturing_profile(pcb_path=..., schematic_path=..., output_dir=..., profile=...)`.
`manufacturing_profile` and `export_dsn` write files and require authorization.

## Report additions
Include:
- Power-domain diagram or table.
- Flight-critical signal/interface table.
- Sensor placement and interference risks.
- IMU orientation and mounting assumptions.
- Battery and propulsion current assumptions.
- Tests requiring assembled-aircraft validation.
- Flight-readiness statement explicitly separated from PCB DRC/manufacturing status.
