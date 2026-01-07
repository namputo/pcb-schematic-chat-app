#!/usr/bin/env python3
"""
YAML to KiCad Schematic Converter v2

Converts circuit YAML files to KiCad schematics with:
- Connectivity-based layout (components sharing nets placed adjacent)
- Multi-sheet schematics (one sheet per section)
- Proper wire routing (not just labels)
- Power/GND via labels, local signals via wires

Usage:
    python yaml_to_kicad.py input.yml -o output.kicad_sch
    python yaml_to_kicad.py input.yml --multi-sheet -o output_dir/

Requirements:
    pip install kicad-sch-api pyyaml
"""

import argparse
import yaml
import sys
import os
from pathlib import Path

try:
    import kicad_sch_api as ksa
    KICAD_SCH_API_AVAILABLE = True
except ImportError:
    KICAD_SCH_API_AVAILABLE = False
    print("Warning: kicad-sch-api not installed. Install with: pip install kicad-sch-api")

# Import new modules
from circuit_graph import CircuitGraph
from section_detector import detect_sections, Section
from sheet_layout import layout_section, SheetLayout
from wire_router import route_wires, get_label_position, WireSegment

# Grid unit (2.54mm = 100 mils)
GRID = 2.54

# =============================================================================
# TYPE MAPPINGS: YAML type -> KiCad lib_id
# =============================================================================

TYPE_MAP = {
    # Passives
    "resistor": "Device:R",
    "capacitor": "Device:C",
    "capacitor_polarized": "Device:C_Polarized",
    "inductor": "Device:L",

    # Diodes
    "diode": "Device:D_Schottky",
    "led": "Device:LED",
    "tvs": "Device:D_TVS",
    "zener": "Device:D_Zener",

    # Transistors (in Transistor_FET library, not Device)
    "nmos": "Transistor_FET:Q_NMOS_GDS",
    "pmos": "Transistor_FET:Q_PMOS_GDS",
    "transistor_npn": "Transistor_BJT:BC547",
    "transistor_pnp": "Transistor_BJT:BC557",

    # Relay
    "relay": "Relay:Relay_SPDT",

    # Voltage regulator
    "vreg": "Regulator_Linear:AMS1117-3.3",

    # Connector - handled specially based on pin count
    "connector": "Connector_Generic:Conn_01x02",
}

# IC type mapping (matched by value substring)
IC_MAP = {
    "ULN2003": "Transistor_Array:ULN2003A",
    "ULN2803": "Transistor_Array:ULN2803A",
    "PC817": "Isolator:PC817",
    "LTV-817": "Isolator:PC817",
    "AMS1117": "Regulator_Linear:AMS1117-3.3",
}

# =============================================================================
# PIN MAPPINGS: YAML pin numbers -> KiCad pin identifiers
# =============================================================================

PIN_MAP = {
    # Relay SPDT (EN50005 standard)
    "Relay:Relay_SPDT": {
        "1": "A1", "2": "A2", "3": "12", "4": "14", "5": "11"
    },

    # NMOS: Gate, Drain, Source
    "Transistor_FET:Q_NMOS_GDS": {
        "1": "1", "2": "2", "3": "3"  # G, D, S
    },

    # Optocoupler PC817
    "Isolator:PC817": {
        "1": "1", "2": "2", "3": "3", "4": "4"  # A, K, E, C
    },

    # ULN2003A
    "Transistor_Array:ULN2003A": {
        "1": "1", "2": "2", "3": "3", "4": "4", "5": "5",
        "6": "6", "7": "7", "8": "8", "9": "9",
        "12": "12", "13": "13", "14": "14", "15": "15", "16": "16"
    },

    # AMS1117
    "Regulator_Linear:AMS1117-3.3": {
        "1": "1", "2": "2", "3": "3"  # GND/ADJ, VOUT, VIN
    },
}


def get_lib_id(comp_data):
    """Map YAML component type to KiCad lib_id."""
    comp_type = comp_data.get('type')
    value = comp_data.get('value', '')
    pins = comp_data.get('pins', [1, 2])

    if comp_type == 'label':
        return None

    if comp_type == 'ic':
        for key, lib_id in IC_MAP.items():
            if key in value:
                return lib_id
        return "Device:R"

    if comp_type == 'vreg':
        for key, lib_id in IC_MAP.items():
            if key in value:
                return lib_id
        return "Regulator_Linear:AMS1117-3.3"

    if comp_type == 'connector':
        n = len(pins)
        return f"Connector_Generic:Conn_01x{n:02d}"

    return TYPE_MAP.get(comp_type, "Device:R")


def translate_pin(lib_id, yaml_pin):
    """Translate YAML pin number to KiCad pin identifier."""
    yaml_pin_str = str(yaml_pin)
    if lib_id in PIN_MAP:
        return PIN_MAP[lib_id].get(yaml_pin_str, yaml_pin_str)
    return yaml_pin_str


# =============================================================================
# SINGLE SHEET GENERATION
# =============================================================================

def generate_sheet(graph: CircuitGraph, section: Section,
                   output_path: str) -> str:
    """
    Generate a single KiCad schematic sheet for a section.

    Args:
        graph: Circuit connectivity graph
        section: Section to generate
        output_path: Output file path

    Returns:
        Path to generated schematic
    """
    print(f"\n  Generating: {section.title}")

    # Get layout for this section
    layout = layout_section(graph, section)

    # Create schematic
    sch = ksa.create_schematic(section.title)

    # Place components
    components_added = 0
    for ref in layout.component_order:
        comp_data = graph.get_component_data(ref)
        if not comp_data:
            continue

        lib_id = get_lib_id(comp_data)
        if not lib_id:
            continue

        pos = layout.positions.get(ref)
        if not pos:
            continue

        value = comp_data.get('value', '')
        footprint = comp_data.get('footprint', '')

        try:
            comp = sch.components.add(
                lib_id=lib_id,
                reference=ref,
                value=value,
                position=pos,
                footprint=footprint
            )

            # Add hidden properties
            hidden_props = []
            if comp_data.get('mpn'):
                hidden_props.append(("MPN", comp_data['mpn']))
            if comp_data.get('manufacturer'):
                hidden_props.append(("Manufacturer", comp_data['manufacturer']))
            if comp_data.get('description'):
                hidden_props.append(("Description", comp_data['description']))

            for prop_name, prop_value in hidden_props:
                try:
                    comp.set_property(prop_name, prop_value)
                    try:
                        comp.set_property_effects(prop_name, {"hide": True})
                    except:
                        pass
                except:
                    pass

            components_added += 1

        except Exception as e:
            print(f"    Warning: Failed to add {ref}: {e}")

    print(f"    Components: {components_added}")

    # Add wires
    segments, junctions = route_wires(layout)
    wires_added = 0

    for seg in segments:
        try:
            sch.wires.add(
                start=(seg.x1, seg.y1),
                end=(seg.x2, seg.y2)
            )
            wires_added += 1
        except Exception as e:
            pass  # Some segments may fail

    print(f"    Wires: {wires_added}")

    # Add junctions
    for junc in junctions:
        try:
            sch.add_junction(position=junc)
        except:
            pass

    # Add labels (power/GND and cross-sheet signals)
    labels_added = 0
    for label_conn in layout.label_connections:
        pos = get_label_position(layout, label_conn)
        if pos:
            try:
                # Use power port for power nets, hierarchical label for signals
                if label_conn.is_power:
                    # Try to add as power symbol (fallback to label)
                    try:
                        sch.add_power_port(label_conn.net_name, position=pos)
                    except:
                        sch.add_label(label_conn.net_name, position=pos)
                else:
                    # Cross-sheet signal - use hierarchical label
                    try:
                        sch.add_hierarchical_label(label_conn.net_name, position=pos)
                    except:
                        sch.add_label(label_conn.net_name, position=pos)
                labels_added += 1
            except:
                pass

    print(f"    Labels: {labels_added}")

    # Save schematic
    sch.save(output_path)
    print(f"    Saved: {output_path}")

    return output_path


# =============================================================================
# MULTI-SHEET PROJECT
# =============================================================================

def generate_multi_sheet(yaml_path: str, output_dir: str):
    """
    Generate multi-sheet KiCad project from YAML.

    Creates:
    - Root schematic with sheet symbols
    - Sub-sheets for each section
    """
    if not KICAD_SCH_API_AVAILABLE:
        print("Error: kicad-sch-api not installed")
        sys.exit(1)

    # Load YAML
    print(f"Reading: {yaml_path}")
    with open(yaml_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)

    metadata = data.get('metadata', {})
    title = metadata.get('title', 'Untitled Circuit')

    # Build circuit graph
    print("Building circuit graph...")
    graph = CircuitGraph.from_yaml(data)

    # Detect sections
    print("Detecting sections...")
    sections = detect_sections(graph)

    print(f"\nCircuit: {title}")
    print(f"Components: {len(graph.get_all_component_refs())}")
    print(f"Nets: {len(graph.get_all_nets())}")
    print(f"Sections: {len(sections)}")

    for name, section in sections.items():
        print(f"  {section.title}: {len(section.refs)} components")

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Generate sub-sheets
    print("\nGenerating sub-sheets...")
    sheet_paths = {}

    for section_name, section in sections.items():
        filename = f"{section_name}.kicad_sch"
        filepath = os.path.join(output_dir, filename)
        generate_sheet(graph, section, filepath)
        sheet_paths[section_name] = filename

    # Generate root schematic with sheet symbols
    print("\nGenerating root schematic...")
    root_path = os.path.join(output_dir, f"{Path(yaml_path).stem}.kicad_sch")
    root_sch = ksa.create_schematic(title)

    # Add sheet symbols for each sub-sheet
    y_pos = 30
    for section_name, filename in sheet_paths.items():
        section = sections[section_name]
        try:
            root_sch.add_sheet_symbol(
                name=section.title,
                filename=filename,
                position=(50, y_pos),
                size=(40, 20)
            )
            y_pos += 30
        except Exception as e:
            print(f"  Warning: Could not add sheet symbol for {section_name}: {e}")

    root_sch.save(root_path)
    print(f"Saved root: {root_path}")

    print("\nDone! Open the root schematic in KiCad.")


# =============================================================================
# SINGLE-SHEET MODE (FLAT)
# =============================================================================

def generate_single_sheet(yaml_path: str, output_path: str):
    """
    Generate single flat schematic (all sections on one sheet).
    Uses new layout engine but combines all sections.
    """
    if not KICAD_SCH_API_AVAILABLE:
        print("Error: kicad-sch-api not installed")
        sys.exit(1)

    # Load YAML
    print(f"Reading: {yaml_path}")
    with open(yaml_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)

    metadata = data.get('metadata', {})
    title = metadata.get('title', 'Untitled Circuit')

    # Build circuit graph
    print("Building circuit graph...")
    graph = CircuitGraph.from_yaml(data)

    # Detect sections
    print("Detecting sections...")
    sections = detect_sections(graph)

    print(f"\nCircuit: {title}")
    print(f"Components: {len(graph.get_all_component_refs())}")
    print(f"Sections: {len(sections)}")

    # Create combined section with all components
    all_refs = []
    for section in sections.values():
        all_refs.extend(section.refs)

    combined_section = Section(
        name='all',
        title=title,
        refs=all_refs
    )

    # Generate single sheet
    generate_sheet(graph, combined_section, output_path)

    print(f"\nDone! Open {output_path} in KiCad.")


# =============================================================================
# MAIN
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Convert circuit YAML to KiCad schematic (v2)',
    )
    parser.add_argument('input', help='Input YAML file path')
    parser.add_argument('-o', '--output', help='Output path (file or directory)',
                        default='output.kicad_sch')
    parser.add_argument('--multi-sheet', action='store_true',
                        help='Generate multi-sheet project (one sheet per section)')
    parser.add_argument('--sections', action='store_true',
                        help='Show detected sections and exit')

    args = parser.parse_args()

    # Load YAML for section preview
    if args.sections:
        with open(args.input, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        graph = CircuitGraph.from_yaml(data)
        sections = detect_sections(graph)
        print(f"\nDetected sections in {args.input}:\n")
        for name, section in sections.items():
            print(f"{section.title} ({name})")
            print(f"  Components: {', '.join(sorted(section.refs))}")
            print(f"  Cross-sheet nets: {', '.join(sorted(section.cross_sheet_nets))}")
            print()
        return

    if args.multi_sheet:
        # Multi-sheet mode: output is a directory
        output_dir = args.output
        if output_dir.endswith('.kicad_sch'):
            output_dir = output_dir.replace('.kicad_sch', '')
        generate_multi_sheet(args.input, output_dir)
    else:
        # Single-sheet mode
        output_path = args.output
        if not output_path.endswith('.kicad_sch'):
            output_path += '.kicad_sch'
        generate_single_sheet(args.input, output_path)


if __name__ == '__main__':
    main()
