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

## Component Pin Naming Conventions

### Standard Pins
- Resistors, Capacitors, Inductors: `['1', '2']`
- Diodes, LEDs: `['anode', 'cathode']` or `['A', 'K']`
- Transistors (BJT): `['B', 'C', 'E']` or `['base', 'collector', 'emitter']`
- MOSFETs: `['G', 'D', 'S']` or `['gate', 'drain', 'source']`
- Voltage Sources: `['+', '-']` or `['pos', 'neg']`

### Custom Pins
For ICs and complex components, use custom pin names matching the datasheet:
```yaml
components:
  U1:
    type: ic
    description: 555 Timer
    pins: ['GND', 'TRIG', 'OUT', 'RESET', 'CTRL', 'THR', 'DIS', 'VCC']
```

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
