# Circuit YAML Schema Documentation

This document describes the YAML schema for defining electronic circuits in the PCB Schematic Chat App.

## Overview

The YAML schema allows users to describe circuits with components and connections. The system converts this YAML to schematic diagrams using schemdraw.

## Schema Structure

### 1. Components

Define electronic components with their properties.

```yaml
components:
  <reference_designator>:
    type: <component_type>
    value: <component_value>      # optional
    pins: [<pin_names>]            # optional, list of pin names
    description: <description>      # optional
    # Optional detailed properties
    footprint: <footprint>         # optional
    power_rating: <power_rating>   # optional
    tolerance: <tolerance>         # optional
    manufacturer_pn: <part_number> # optional
```

#### Component Types
- `resistor` - Resistors
- `capacitor` - Capacitors
- `inductor` - Inductors
- `diode` - Diodes
- `led` - LEDs
- `transistor` - Transistors (BJT, MOSFET, etc.)
- `ic` - Integrated circuits
- `voltage_source` - Voltage/power sources
- `ground` - Ground symbol
- `switch` - Switches
- `connector` - Connectors/headers
- `battery` - Batteries
- `fuse` - Fuses
- `crystal` - Crystals/oscillators
- `label` - **Net labels (special component)** - See section below

#### Label Components (Special)

**Labels are a special component type** for creating clean, professional schematics. They work like net labels in KiCad, Eagle, and other professional schematic tools.

**Key Properties:**
- **Can appear multiple times** in a schematic (unlike regular components which appear once)
- All instances of the same label are **electrically connected**
- **No pins** - labels are single connection points
- **Global scope** - all labels with the same name are part of the same net

**When to use Labels:**
- Power distribution (VCC, 3V3, 5V, etc.) connecting to multiple components
- Ground connections (GND, DGND, AGND)
- Clock or reset signals shared across many ICs
- Any connection that would create visual clutter with long wires

**Example - Label Definition:**
```yaml
components:
  VCC:
    type: label
    value: "+5V"  # Optional display text (defaults to component name)

  GND:
    type: label
```

**Example - Label Usage in Nets:**
```yaml
nets:
  power_to_ic1:
    connections: [VCC, U1.VCC]  # VCC label appears here

  power_to_ic2:
    connections: [VCC, U2.VCC]  # Same VCC label appears again

  ground_from_ic1:
    connections: [U1.GND, GND]  # GND label appears here

  ground_from_ic2:
    connections: [U2.GND, GND]  # GND label appears again
```

**Visual Result:**
- VCC label appears twice (near U1 and U2), both electrically connected
- GND label appears twice (near U1 and U2), both electrically connected
- Much cleaner than drawing long wires across the schematic

**Comparison:**

*Without Labels (cluttered):*
```
VIN+ ──────┬─────────┬───── U1.VCC
           │         │
           └─────────┴───── U2.VCC
```

*With Labels (clean):*
```
VIN+ ─── VCC         VCC ─── U1.VCC
                     VCC ─── U2.VCC
```

### 2. Nets (Connections)

Define electrical connections between component pins.

```yaml
nets:
  <net_name>:
    connections:
      - <component>.<pin>
      - <component>.<pin>
      - ...
    description: <optional_description>
```

### 3. Circuit Metadata (Optional)

```yaml
metadata:
  title: <circuit_name>
  description: <circuit_description>
  version: <version_number>
  author: <author_name>
```

## Example Circuits

### Simple LED Circuit

```yaml
metadata:
  title: Simple LED Circuit
  description: Basic LED with current limiting resistor

components:
  V1:
    type: voltage_source
    value: 5V
    pins: ['+', '-']

  R1:
    type: resistor
    value: 220
    tolerance: 5%
    pins: ['1', '2']

  D1:
    type: led
    value: Red
    pins: ['anode', 'cathode']

  GND:
    type: ground

nets:
  VCC:
    connections:
      - V1.+
      - R1.1
    description: Power supply

  LED_ANODE:
    connections:
      - R1.2
      - D1.anode
    description: LED positive connection

  GND:
    connections:
      - D1.cathode
      - V1.-
      - GND
    description: Ground net
```

### Voltage Divider

```yaml
metadata:
  title: Voltage Divider
  description: Simple resistive voltage divider

components:
  VIN:
    type: voltage_source
    value: 12V
    pins: ['+', '-']

  R1:
    type: resistor
    value: 10k
    pins: ['1', '2']

  R2:
    type: resistor
    value: 10k
    pins: ['1', '2']

  GND:
    type: ground

nets:
  INPUT:
    connections:
      - VIN.+
      - R1.1
    description: Input voltage

  OUTPUT:
    connections:
      - R1.2
      - R2.1
    description: Divided output voltage

  GND:
    connections:
      - R2.2
      - VIN.-
      - GND
```

### RC Filter Circuit

```yaml
metadata:
  title: RC Low-Pass Filter
  description: First-order RC low-pass filter

components:
  VIN:
    type: voltage_source
    value: AC
    pins: ['+', '-']

  R1:
    type: resistor
    value: 1k
    pins: ['1', '2']

  C1:
    type: capacitor
    value: 100n
    tolerance: 10%
    pins: ['1', '2']

  GND:
    type: ground

nets:
  INPUT:
    connections:
      - VIN.+
      - R1.1

  OUTPUT:
    connections:
      - R1.2
      - C1.1

  GND:
    connections:
      - C1.2
      - VIN.-
      - GND
```

## Component Pin Numbering (IMPORTANT)

**Always use NUMBERS for pins**, matching datasheet conventions. Pin labels are for display only.

### Standard Pin Numbers

| Component Type | pins (IDs) | pinlabels (display) | Notes |
|----------------|------------|---------------------|-------|
| Resistor, Capacitor, Inductor | `[1, 2]` | `[1, 2]` | Two terminals |
| Diode, LED, Zener | `[1, 2]` | `[A, K]` | 1=anode, 2=cathode |
| Battery, Voltage Source | `[1, 2]` | `[+, -]` | 1=positive, 2=negative |
| NPN/PNP Transistor | `[1, 2, 3]` | `[B, C, E]` | Base, Collector, Emitter |
| NMOS/PMOS | `[1, 2, 3]` | `[G, D, S]` | Gate, Drain, Source |

### IC Components

For ICs, specify `pins` (numbers) and `pinlabels` (names):

```yaml
components:
  # 555 Timer
  U1:
    type: 555
    value: NE555
    pins: [1, 2, 3, 4, 5, 6, 7, 8]
    pinlabels: [GND, TRIG, OUT, RESET, CTRL, THR, DIS, VCC]

  # Op-Amp
  U2:
    type: opamp
    value: LM358
    pins: [1, 2, 3, 4, 5]
    pinlabels: [OUT, IN-, IN+, V-, V+]

  # Voltage Regulator
  U3:
    type: vreg
    value: LM7805
    pins: [1, 2, 3]
    pinlabels: [IN, GND, OUT]
```

### Connections Use Pin Numbers

In nets, always reference by pin NUMBER:

```yaml
nets:
  power_to_ic:
    connections: [VCC, U1.8]    # VCC to IC pin 8
  resistor_to_led:
    connections: [R1.2, D1.1]   # R1 pin 2 to LED anode (pin 1)
```

### Pin Alias Support

For convenience, these aliases are accepted in connections:
- Diodes: `anode`→1, `cathode`→2, `A`→1, `K`→2
- Batteries: `+`→1, `-`→2, `positive`→1, `negative`→2
- Transistors: `B`→1, `C`→2, `E`→3 (NPN/PNP)
- MOSFETs: `G`→1, `D`→2, `S`→3

## Best Practices

1. **Reference Designators**: Follow standard conventions (R for resistor, C for capacitor, U for IC, etc.)
2. **Net Names**: Use descriptive names (VCC, GND, OUTPUT, etc.)
3. **Units**: Specify units clearly (k, M for resistors; n, u, m for capacitors)
4. **Ground**: Always include a ground reference
5. **Documentation**: Add descriptions for complex circuits
6. **Optional Fields**: Include footprints and part numbers for BOM generation

## Validation Rules

- All component references in nets must be defined in components section
- All pin references must exist in the component's pin list
- Net names should be unique
- Component reference designators should be unique
