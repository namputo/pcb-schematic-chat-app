#!/usr/bin/env python3
"""
YAML to KiCad Schematic Converter

Converts circuit YAML files to KiCad 6+ schematic (.kicad_sch) files.

Usage:
    python yaml_to_kicad_sch.py input.yml -o output.kicad_sch

Requirements:
    pip install kiutils pyyaml
"""

import argparse
import yaml
import os
import re
import uuid
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, field

from kiutils.schematic import Schematic
from kiutils.symbol import SymbolLib, Symbol
from kiutils.items.schitems import SchematicSymbol, GlobalLabel, LocalLabel
from kiutils.items.common import Position, Property, Effects, Font, Justify


# ============================================================================
# CONFIGURATION
# ============================================================================

# KiCad symbol library paths
KICAD_PATHS = [
    r"C:\Program Files\KiCad\9.0\share\kicad\symbols",
    r"C:\Program Files\KiCad\8.0\share\kicad\symbols",
    r"C:\Program Files\KiCad\7.0\share\kicad\symbols",
]

# Find KiCad installation
KICAD_SYMBOL_DIR = None
for path in KICAD_PATHS:
    if os.path.exists(path):
        KICAD_SYMBOL_DIR = path
        break

# Component type to KiCad library:symbol mapping
COMPONENT_MAP = {
    'resistor': 'Device:R',
    'capacitor': 'Device:C',
    'capacitor_polarized': 'Device:C_Polarized',
    'inductor': 'Device:L',
    'diode': 'Device:D_Schottky',
    'led': 'Device:LED',
    'zener': 'Device:D_Zener',
    'tvs': 'Device:D_TVS',
    'nmos': 'Transistor_FET:Q_NMOS_GDS',
    'pmos': 'Transistor_FET:Q_PMOS_GDS',
    'relay': 'Relay:Relay_SPDT',
    'connector': 'Connector_Generic:Conn_01x{N}',
    'vreg': 'Regulator_Linear:AMS1117-3.3',
}

# IC-specific mappings
IC_MAP = {
    'ULN2003': 'Transistor_Array:ULN2003A',
    'PC817': 'Isolator:PC817',
    'LTV-817': 'Isolator:PC817',
}

# Pin mapping for components with different numbering
PIN_MAP = {
    'relay': {'1': 'A1', '2': 'A2', '3': '12', '4': '14', '5': '11'},
}

# Power rail labels (these become GlobalLabels)
POWER_RAILS = {'+36V', '+12V', '+5V', '+3.3V', 'GND', '36V', '12V', '5V', '3V3', '3.3V'}

# Layout constants (in mm)
GRID_MM = 2.54
SECTION_WIDTH = 100
SECTION_HEIGHT = 80
COMPONENT_SPACING_X = 25
COMPONENT_SPACING_Y = 15
START_X = 50
START_Y = 50


# ============================================================================
# DATA CLASSES
# ============================================================================

@dataclass
class ComponentPlacement:
    """Tracks component placement information"""
    ref: str
    lib_id: str
    position: Tuple[float, float]
    rotation: float = 0
    properties: Dict[str, str] = field(default_factory=dict)
    comp_type: str = ""


@dataclass
class Section:
    """Groups components into logical sections"""
    name: str
    components: List[str] = field(default_factory=list)
    row: int = 0
    col: int = 0


# ============================================================================
# SYMBOL CACHE
# ============================================================================

_symbol_cache: Dict[str, Symbol] = {}


def load_symbol(lib_id: str) -> Optional[Symbol]:
    """Load a symbol definition from KiCad library."""
    if lib_id in _symbol_cache:
        return _symbol_cache[lib_id]

    if not KICAD_SYMBOL_DIR:
        print(f"  Warning: KiCad symbol directory not found")
        return None

    try:
        lib_name, sym_name = lib_id.split(':')
        lib_path = os.path.join(KICAD_SYMBOL_DIR, f"{lib_name}.kicad_sym")

        if not os.path.exists(lib_path):
            print(f"  Warning: Library not found: {lib_path}")
            return None

        lib = SymbolLib.from_file(lib_path)
        for sym in lib.symbols:
            if sym.entryName == sym_name:
                _symbol_cache[lib_id] = sym
                return sym

        print(f"  Warning: Symbol {sym_name} not found in {lib_name}")
        return None

    except Exception as e:
        print(f"  Warning: Error loading symbol {lib_id}: {e}")
        return None


# ============================================================================
# SECTION DETECTION
# ============================================================================

def detect_sections(components: Dict, metadata: Dict = None) -> Dict[str, Section]:
    """
    Detect and group components into logical sections.

    This is YAML-driven - uses the `section:` field on each component.
    Section layout (row, col) is auto-calculated based on section count.

    Args:
        components: Dict of component ref -> component data
        metadata: Optional metadata dict containing 'sections' definitions
    """
    if metadata is None:
        metadata = {}

    sections = {}

    # Create sections from YAML metadata
    yaml_sections = metadata.get('sections', {})
    section_idx = 0
    for section_name, section_title in yaml_sections.items():
        row = section_idx // 3
        col = section_idx % 3
        sections[section_name] = Section(section_title, row=row, col=col)
        section_idx += 1

    # Always have misc section for uncategorized
    if 'misc' not in sections:
        row = section_idx // 3
        col = section_idx % 3
        sections['misc'] = Section('Miscellaneous', row=row, col=col)

    # Assign components to sections based on their `section:` field
    for ref, comp_data in components.items():
        comp_type = comp_data.get('type', '')

        # Skip labels
        if comp_type == 'label':
            continue

        # Use explicit section from YAML, or fall back to misc
        section_id = comp_data.get('section', 'misc')

        # Auto-create section if component references one not in metadata
        if section_id not in sections:
            row = len(sections) // 3
            col = len(sections) % 3
            sections[section_id] = Section(
                section_id.replace('_', ' ').title(),
                row=row,
                col=col
            )

        sections[section_id].components.append(ref)

    return sections


def calculate_position(section: Section, index: int) -> Tuple[float, float]:
    """Calculate component position within a section."""
    base_x = START_X + section.col * SECTION_WIDTH
    base_y = START_Y + section.row * SECTION_HEIGHT

    # Grid within section (3 columns)
    cols_per_section = 3
    col = index % cols_per_section
    row = index // cols_per_section

    x = base_x + col * COMPONENT_SPACING_X
    y = base_y + row * COMPONENT_SPACING_Y

    # Snap to grid
    x = round(x / GRID_MM) * GRID_MM
    y = round(y / GRID_MM) * GRID_MM

    return (x, y)


# ============================================================================
# LABEL CLASSIFICATION
# ============================================================================

def is_power_rail(label_text: str) -> bool:
    """Check if a label is a power rail."""
    normalized = label_text.replace('+', '').replace('.', '').upper()
    return label_text in POWER_RAILS or normalized in {'36V', '12V', '5V', '3V3', '33V', 'GND', 'VCC', 'VDD'}


def get_label_text(net_name: str, connections: List[str], components: Dict) -> str:
    """Get the display text for a net label."""
    # Check if any connection is a label component
    for conn in connections:
        if '.' not in conn:  # No pin = might be a label
            comp_data = components.get(conn, {})
            if comp_data.get('type') == 'label':
                return comp_data.get('value', conn)

    # Default to net name
    return net_name


# ============================================================================
# SCHEMATIC GENERATION
# ============================================================================

def get_lib_id(comp_data: Dict) -> str:
    """Get the KiCad library:symbol ID for a component."""
    comp_type = comp_data.get('type', '')
    value = comp_data.get('value', '')
    pins = comp_data.get('pins', [1, 2])

    # Handle ICs specially
    if comp_type == 'ic':
        for key, lib_id in IC_MAP.items():
            if key in value:
                return lib_id
        return 'Device:R'  # Fallback

    # Handle connectors with variable pin counts
    if comp_type == 'connector':
        n = len(pins)
        return f'Connector_Generic:Conn_01x{n:02d}'

    # Handle voltage regulators
    if comp_type == 'vreg':
        if 'AMS1117' in value:
            return 'Regulator_Linear:AMS1117-3.3'
        return 'Regulator_Linear:LM7805_TO220'

    # Standard mapping
    return COMPONENT_MAP.get(comp_type, 'Device:R')


def create_schematic(yaml_data: Dict, output_path: str):
    """Create KiCad schematic from YAML data."""
    components = yaml_data.get('components', {})
    nets = yaml_data.get('nets', {})
    metadata = yaml_data.get('metadata', {})

    print(f"\nProcessing circuit: {metadata.get('title', 'Untitled')}")

    # Create new schematic
    sch = Schematic.create_new()

    # Set title block
    if sch.titleBlock:
        sch.titleBlock.title = metadata.get('title', 'Circuit')
        sch.titleBlock.revision = metadata.get('revision', '1.0')
        sch.titleBlock.date = metadata.get('date', '')
        sch.titleBlock.company = metadata.get('author', '')

    # Detect sections and calculate placements
    print("\nDetecting sections...")
    sections = detect_sections(components, metadata)

    placements: Dict[str, ComponentPlacement] = {}

    # Calculate component positions
    for section_id, section in sections.items():
        if section.components:
            print(f"  {section.name}: {len(section.components)} components")
        for idx, ref in enumerate(section.components):
            comp_data = components.get(ref, {})
            lib_id = get_lib_id(comp_data)
            pos = calculate_position(section, idx)

            placements[ref] = ComponentPlacement(
                ref=ref,
                lib_id=lib_id,
                position=pos,
                rotation=0,
                properties={
                    'value': comp_data.get('value', ''),
                    'footprint': comp_data.get('footprint', ''),
                    'mpn': comp_data.get('mpn', ''),
                    'manufacturer': comp_data.get('manufacturer', ''),
                },
                comp_type=comp_data.get('type', '')
            )

    # Load symbols and add to schematic
    print("\nAdding symbols...")
    lib_symbols_added = set()

    for ref, placement in placements.items():
        # Load symbol definition
        symbol_def = load_symbol(placement.lib_id)

        # Add to lib_symbols if not already added
        if symbol_def and placement.lib_id not in lib_symbols_added:
            # Clone the symbol for embedding
            lib_symbol = symbol_def
            sch.libSymbols.append(lib_symbol)
            lib_symbols_added.add(placement.lib_id)

        # Create symbol instance
        sym = SchematicSymbol()
        sym.libId = placement.lib_id
        sym.position = Position(
            X=placement.position[0],
            Y=placement.position[1],
            angle=placement.rotation
        )
        sym.uuid = str(uuid.uuid4())
        sym.unit = 1
        sym.inBom = True
        sym.onBoard = True

        # Add properties
        prop_y_offset = 0
        props = []

        # Reference
        props.append(Property(
            key="Reference",
            value=ref,
            id=0,
            position=Position(X=placement.position[0] + 2, Y=placement.position[1] - 5),
            effects=Effects(font=Font(height=1.27, width=1.27))
        ))

        # Value
        props.append(Property(
            key="Value",
            value=placement.properties.get('value', ''),
            id=1,
            position=Position(X=placement.position[0] + 2, Y=placement.position[1] + 5),
            effects=Effects(font=Font(height=1.27, width=1.27))
        ))

        # Footprint
        props.append(Property(
            key="Footprint",
            value=placement.properties.get('footprint', ''),
            id=2,
            position=Position(X=placement.position[0], Y=placement.position[1]),
            effects=Effects(font=Font(height=1.27, width=1.27), hide=True)
        ))

        # Datasheet
        props.append(Property(
            key="Datasheet",
            value="~",
            id=3,
            position=Position(X=placement.position[0], Y=placement.position[1]),
            effects=Effects(font=Font(height=1.27, width=1.27), hide=True)
        ))

        # MPN
        if placement.properties.get('mpn'):
            props.append(Property(
                key="MPN",
                value=placement.properties.get('mpn', ''),
                id=4,
                position=Position(X=placement.position[0], Y=placement.position[1]),
                effects=Effects(font=Font(height=1.27, width=1.27), hide=True)
            ))

        # Manufacturer
        if placement.properties.get('manufacturer'):
            props.append(Property(
                key="Manufacturer",
                value=placement.properties.get('manufacturer', ''),
                id=5,
                position=Position(X=placement.position[0], Y=placement.position[1]),
                effects=Effects(font=Font(height=1.27, width=1.27), hide=True)
            ))

        sym.properties = props
        sch.schematicSymbols.append(sym)

    print(f"  Added {len(placements)} symbols")

    # Process nets and add labels
    print("\nAdding labels...")
    label_count = 0

    for net_name, net_data in nets.items():
        connections = net_data.get('connections', [])
        if not connections:
            continue

        # Get label text
        label_text = get_label_text(net_name, connections, components)
        is_global = is_power_rail(label_text)

        # Add label for each component pin in the net
        for conn in connections:
            if '.' in conn:
                ref, pin = conn.rsplit('.', 1)

                if ref not in placements:
                    continue

                placement = placements[ref]

                # Calculate label position (offset from component)
                label_x = placement.position[0] + 10
                label_y = placement.position[1]

                # Snap to grid
                label_x = round(label_x / GRID_MM) * GRID_MM
                label_y = round(label_y / GRID_MM) * GRID_MM

                if is_global:
                    label = GlobalLabel()
                    label.text = label_text
                    label.shape = 'input' if label_text == 'GND' else 'output'
                    label.position = Position(X=label_x, Y=label_y, angle=0)
                    label.uuid = str(uuid.uuid4())
                    label.effects = Effects(font=Font(height=1.27, width=1.27))
                    sch.globalLabels.append(label)
                else:
                    label = LocalLabel()
                    label.text = label_text
                    label.position = Position(X=label_x, Y=label_y, angle=0)
                    label.uuid = str(uuid.uuid4())
                    label.effects = Effects(font=Font(height=1.27, width=1.27))
                    sch.labels.append(label)

                label_count += 1

    print(f"  Added {label_count} labels")

    # Write schematic
    print(f"\nWriting schematic: {output_path}")
    sch.to_file(output_path)
    print(f"Done! Schematic written to: {output_path}")


# ============================================================================
# MAIN
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Convert circuit YAML to KiCad schematic'
    )
    parser.add_argument('input', help='Input YAML file')
    parser.add_argument('-o', '--output', help='Output .kicad_sch file',
                       default='circuit.kicad_sch')

    args = parser.parse_args()

    print(f"Reading: {args.input}")

    with open(args.input, 'r', encoding='utf-8') as f:
        yaml_data = yaml.safe_load(f)

    if KICAD_SYMBOL_DIR:
        print(f"Using KiCad symbols from: {KICAD_SYMBOL_DIR}")
    else:
        print("Warning: KiCad symbol directory not found")

    create_schematic(yaml_data, args.output)


if __name__ == '__main__':
    main()
