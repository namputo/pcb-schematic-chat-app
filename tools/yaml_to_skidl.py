#!/usr/bin/env python3
"""
YAML to SKiDL Converter

Converts circuit YAML files to KiCad netlists using SKiDL.

Usage:
    python yaml_to_skidl.py input.yml -o output_netlist

Requirements:
    pip install skidl pyyaml
"""

import argparse
import yaml
import sys
import os
from pathlib import Path

# Set up KiCad paths BEFORE importing skidl
KICAD_PATHS = [
    r"C:\Program Files\KiCad\9.0\share\kicad\symbols",
    r"C:\Program Files\KiCad\8.0\share\kicad\symbols",
    r"C:\Program Files\KiCad\7.0\share\kicad\symbols",
]

for kicad_path in KICAD_PATHS:
    if os.path.exists(kicad_path):
        os.environ['KICAD_SYMBOL_DIR'] = kicad_path
        os.environ['KICAD9_SYMBOL_DIR'] = kicad_path
        os.environ['KICAD8_SYMBOL_DIR'] = kicad_path
        os.environ['KICAD7_SYMBOL_DIR'] = kicad_path
        print(f"Found KiCad symbols at: {kicad_path}")
        break

try:
    from skidl import Part, Net, generate_netlist, set_default_tool, KICAD8
    set_default_tool(KICAD8)
    SKIDL_AVAILABLE = True
except ImportError:
    SKIDL_AVAILABLE = False
    print("Warning: SKiDL not installed. Install with: pip install skidl")


# Mapping from YAML component types to KiCad library symbols (KiCad 9.0)
COMPONENT_MAP = {
    # Passives
    "resistor": ("Device", "R"),
    "capacitor": ("Device", "C"),
    "capacitor_polarized": ("Device", "C_Polarized"),  # KiCad 9.0 uses C_Polarized, not CP
    "inductor": ("Device", "L"),

    # Diodes
    "diode": ("Device", "D_Schottky"),
    "led": ("Device", "LED"),
    "zener": ("Device", "D_Zener"),
    "tvs": ("Device", "D_TVS"),

    # Transistors - Note: MOSFETs are in Transistor_FET library in KiCad 9.0
    "transistor_npn": ("Transistor_BJT", "BC547"),
    "transistor_pnp": ("Transistor_BJT", "BC557"),
    "nmos": ("Transistor_FET", "Q_NMOS_GDS"),  # Fixed: was in Device
    "pmos": ("Transistor_FET", "Q_PMOS_GDS"),

    # ICs - will be handled specially
    "ic": None,
    "vreg": ("Regulator_Linear", "AMS1117-3.3"),

    # Connectors
    "connector": ("Connector_Generic", "Conn_01x02"),

    # Relays - Uses EN50005 pin naming: A1, A2 for coil, 11/12/14 for contacts
    "relay": ("Relay", "Relay_SPDT"),
}

# Pin mapping for components with different pin numbering between YAML and KiCad
# Format: component_type -> {yaml_pin: kicad_pin}
PIN_MAP = {
    # YAML relay pins: 1=coil+, 2=coil-, 3=NC, 4=NO, 5=COM
    # KiCad Relay_SPDT: A1=coil+, A2=coil-, 12=NC, 14=NO, 11=COM
    "relay": {"1": "A1", "2": "A2", "3": "12", "4": "14", "5": "11"},
}


def parse_yaml(yaml_path: str) -> dict:
    """Parse the circuit YAML file."""
    with open(yaml_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)


def get_connector_symbol(pin_count: int) -> tuple:
    """Get the appropriate connector symbol based on pin count."""
    return ("Connector_Generic", f"Conn_01x{pin_count:02d}")


def create_skidl_circuit(yaml_data: dict, output_path: str = None):
    """
    Convert YAML circuit definition to SKiDL and generate netlist.
    """
    if not SKIDL_AVAILABLE:
        print("Error: SKiDL is not installed. Install with: pip install skidl")
        sys.exit(1)

    components = yaml_data.get('components', {})
    nets_data = yaml_data.get('nets', {})
    metadata = yaml_data.get('metadata', {})

    print(f"\nProcessing circuit: {metadata.get('title', 'Untitled')}")

    # Count non-label components
    part_count = len([c for c in components if components[c].get('type') != 'label'])
    print(f"  Components: {part_count}")
    print(f"  Nets: {len(nets_data)}")

    # Store created parts and nets
    parts = {}
    part_types = {}  # Store component type for pin mapping

    # First pass: Create all parts (skip labels)
    print("\nCreating components...")
    for ref, comp_data in components.items():
        comp_type = comp_data.get('type')
        value = comp_data.get('value', '')
        footprint = comp_data.get('footprint', '')
        pins = comp_data.get('pins', [1, 2])
        mpn = comp_data.get('mpn', '')
        manufacturer = comp_data.get('manufacturer', '')

        # Skip labels - they become net names
        if comp_type == 'label':
            continue

        try:
            # Handle connectors with variable pin counts
            if comp_type == 'connector':
                lib, symbol = get_connector_symbol(len(pins))
            # Handle ICs specially based on value
            elif comp_type == 'ic':
                if 'ULN2003' in value:
                    lib, symbol = 'Transistor_Array', 'ULN2003A'  # Fixed: was Driver_Motor
                elif 'PC817' in value or 'LTV-817' in value:
                    lib, symbol = 'Isolator', 'PC817'
                else:
                    lib, symbol = 'Device', 'R'  # Placeholder
                    print(f"  Warning: Unknown IC '{value}', using placeholder")
            # Handle voltage regulators
            elif comp_type == 'vreg':
                if 'AMS1117' in value:
                    lib, symbol = 'Regulator_Linear', 'AMS1117-3.3'
                else:
                    lib, symbol = 'Regulator_Linear', 'LM7805_TO220'
            else:
                mapping = COMPONENT_MAP.get(comp_type)
                if mapping is None:
                    print(f"  Warning: Unknown component type '{comp_type}' for {ref}")
                    continue
                lib, symbol = mapping

            # Create the part
            part = Part(lib, symbol, value=value, footprint=footprint)
            part.ref = ref

            # Add custom fields
            if mpn:
                part.fields['MPN'] = mpn
            if manufacturer:
                part.fields['Manufacturer'] = manufacturer

            parts[ref] = part
            part_types[ref] = comp_type  # Store type for pin mapping
            print(f"  {ref}: {lib}:{symbol} [{footprint}]")

        except Exception as e:
            print(f"  ERROR creating {ref}: {e}")

    # Second pass: Create nets and connect pins
    print("\nCreating nets...")
    for net_name, net_data in nets_data.items():
        connections = net_data.get('connections', [])

        if not connections:
            continue

        # Check if this net connects to a label - use label value as net name
        label_name = None
        for conn in connections:
            if '.' not in conn and conn in components:
                comp_data = components.get(conn, {})
                if comp_data.get('type') == 'label':
                    label_name = comp_data.get('value', conn)
                    break

        # Create the net
        display_name = label_name or net_name
        net = Net(display_name)

        # Connect pins
        connected_pins = []
        for conn in connections:
            if '.' in conn:
                ref, pin_str = conn.rsplit('.', 1)

                if ref not in parts:
                    continue

                try:
                    part = parts[ref]
                    comp_type = part_types.get(ref)

                    # Translate pin number if mapping exists
                    kicad_pin = pin_str
                    if comp_type in PIN_MAP:
                        kicad_pin = PIN_MAP[comp_type].get(pin_str, pin_str)

                    # SKiDL uses pin names or numbers
                    net += part[kicad_pin]
                    connected_pins.append(f"{ref}.{kicad_pin}")
                except Exception as e:
                    print(f"  Warning: Could not connect {conn}: {e}")

        if connected_pins:
            print(f"  {display_name}: {', '.join(connected_pins[:3])}{'...' if len(connected_pins) > 3 else ''}")

    # Generate netlist
    netlist_path = output_path or "circuit.net"

    print(f"\nGenerating netlist: {netlist_path}")
    generate_netlist(file_=netlist_path)
    print(f"Done! Netlist written to: {netlist_path}")

    return parts


def main():
    parser = argparse.ArgumentParser(
        description='Convert circuit YAML to KiCad netlist using SKiDL',
    )
    parser.add_argument('input', help='Input YAML file path')
    parser.add_argument('-o', '--output', help='Output netlist file path', default='circuit.net')

    args = parser.parse_args()

    print(f"Reading: {args.input}")
    yaml_data = parse_yaml(args.input)

    if not SKIDL_AVAILABLE:
        print("\nError: SKiDL not installed. Install with: pip install skidl")
        sys.exit(1)

    create_skidl_circuit(yaml_data, args.output)


if __name__ == '__main__':
    main()
