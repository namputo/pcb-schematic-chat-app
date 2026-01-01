"""
WireViz format converter for WireViz-Schematic.

This module converts the extended schematic YAML format to WireViz-native
format and generates the final diagram.
"""

import os
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple, Union
import yaml

from .parser import parse_schematic_yaml, SchematicData, ComponentData
from .components import (
    get_component_info,
    is_label_component,
    is_special_component,
    COMPONENT_TYPES,
)
from .labels import (
    expand_labels,
    create_label_connector_configs,
    get_label_style,
    LabelExpansion,
)
from .image_gen import generate_component_image, generate_label_image


def convert_to_wireviz(yaml_content: str, generate_images: bool = True) -> Dict[str, Any]:
    """
    Convert extended schematic YAML to WireViz-native format.

    Args:
        yaml_content: Extended schematic YAML string
        generate_images: Whether to generate Schemdraw component images

    Returns:
        Dictionary in WireViz YAML format
    """
    # Parse the extended format
    schematic = parse_schematic_yaml(yaml_content)

    # Expand labels into unique instances
    label_expansion = expand_labels(schematic)

    # Build WireViz connectors
    connectors = {}

    # Add regular components as connectors
    for ref, comp in schematic.get_regular_components().items():
        connector_config = _component_to_connector(comp, generate_images)
        connectors[ref] = connector_config

    # Add label instances as connectors
    label_configs = create_label_connector_configs(schematic, label_expansion)
    for instance_name, config in label_configs.items():
        # Generate label image
        if generate_images:
            label_ref = label_expansion.instance_to_label[instance_name]
            label_data = schematic.components[label_ref]
            style = get_label_style(label_ref, label_data)
            display_text = label_data.value or label_ref

            try:
                image_path = generate_label_image(label_ref, display_text, style)
                config['image'] = {
                    'src': image_path,
                }
            except Exception:
                pass  # Skip image on error

        connectors[instance_name] = config

    # Build connections
    connections = _build_connections(schematic, label_expansion)

    # Build WireViz structure
    # Note: WireViz doesn't accept 'metadata' section, so we don't include it
    wireviz_data = {
        'connectors': connectors,
        'connections': connections,
    }

    # Add options (WireViz native options, not our metadata)
    options = {}
    if options:
        wireviz_data['options'] = options

    # Let WireViz use its default routing
    # Previously had splines override which caused issues
    # Now using WireViz defaults for natural wire routing

    return wireviz_data


def _component_to_connector(
    comp: ComponentData,
    generate_images: bool = True,
) -> Dict[str, Any]:
    """
    Convert a component to WireViz connector format.

    Args:
        comp: Parsed component data
        generate_images: Whether to generate Schemdraw image

    Returns:
        WireViz connector configuration dict
    """
    comp_def = get_component_info(comp.type)

    # Base connector config
    config: Dict[str, Any] = {}

    # Pins - WireViz needs numeric pins for connections to work
    if comp.pins:
        config['pins'] = comp.pins

    # Pin labels - use component's pinlabels or default to pin numbers as strings
    if comp.pinlabels:
        config['pinlabels'] = [str(p) for p in comp.pinlabels]
    elif comp.pins:
        config['pinlabels'] = [str(p) for p in comp.pins]

    # Add manufacturer/part number info if present
    if comp.manufacturer:
        config['manufacturer'] = comp.manufacturer
    if comp.mpn:
        config['mpn'] = comp.mpn
    if comp.pn:
        config['pn'] = comp.pn

    # Generate and add image first (to know if we have one)
    has_image = False
    if generate_images and comp_def and comp_def.schemdraw_element:
        try:
            image_path = generate_component_image(
                comp.type,
                value=comp.value,
                show_label=True,  # Value shown on the image itself
            )
            config['image'] = {
                'src': image_path,
                # No caption - value is already shown on the schemdraw symbol
            }
            has_image = True
        except Exception:
            pass  # Skip image on error

    # Build notes from various fields
    # Don't include value if it's already shown on the image
    notes_parts = []
    if comp.value and not has_image:
        # Only add value to notes if there's no image showing it
        notes_parts.append(str(comp.value))
    if comp.footprint:
        notes_parts.append(comp.footprint)
    if comp.tolerance:
        notes_parts.append(f"±{comp.tolerance}")
    if comp.power_rating:
        notes_parts.append(comp.power_rating)
    if comp.description and not notes_parts:
        notes_parts.append(comp.description)

    if notes_parts:
        config['notes'] = ' '.join(notes_parts)

    return config


def _build_connections(
    schematic: SchematicData,
    label_expansion: LabelExpansion,
) -> List[List[Any]]:
    """
    Build WireViz connections from nets.

    WireViz connection format:
    Each connection is a list of dicts and markers:
    [
        {CONNECTOR1: [pins]},
        '--',  # or cable reference
        {CONNECTOR2: [pins]}
    ]

    Args:
        schematic: Parsed schematic data
        label_expansion: Expanded labels

    Returns:
        List of WireViz connection specifications
    """
    connections = []
    labels = schematic.get_labels()
    label_refs = set(labels.keys())

    # Track which label instance we're on for each label
    label_counters: Dict[str, int] = {ref: 0 for ref in label_refs}

    for net_name, net_data in schematic.nets.items():
        # Build list of connection points for this net
        conn_points = []  # List of (connector_name, pin) tuples

        for conn in net_data.connections:
            if '.' in conn:
                ref, pin = conn.split('.', 1)
            else:
                ref = conn
                pin = '1'  # Default pin for labels

            if ref in label_refs:
                # Use the next label instance
                idx = label_counters[ref]
                label_counters[ref] = idx + 1
                instance_name = f"{ref}_{idx}"
                conn_points.append((instance_name, 1))
            else:
                # Try to convert pin to int if possible
                try:
                    pin_num = int(pin)
                except ValueError:
                    pin_num = pin
                conn_points.append((ref, pin_num))

        # Create pairwise connections for this net
        # WireViz format: [{CONN: [pins]}, '--', {CONN: [pins]}]
        for i in range(len(conn_points) - 1):
            from_conn, from_pin = conn_points[i]
            to_conn, to_pin = conn_points[i + 1]

            # Build WireViz connection format
            connection = [
                {from_conn: [from_pin]},
                '--',
                {to_conn: [to_pin]}
            ]
            connections.append(connection)

    return connections


def generate_diagram(
    yaml_content: str,
    output_path: Optional[str] = None,
    output_formats: List[str] = None,
) -> Dict[str, Any]:
    """
    Generate diagram from extended schematic YAML.

    Args:
        yaml_content: Extended schematic YAML string
        output_path: Base path for output files (without extension)
        output_formats: List of formats to generate ('svg', 'png', 'html')

    Returns:
        Dictionary with:
            - 'wireviz_yaml': Generated WireViz YAML string
            - 'svg': SVG content (if requested)
            - 'png': PNG bytes (if requested)
            - 'bom': BOM data
            - 'output_files': List of generated file paths
    """
    if output_formats is None:
        output_formats = ['svg']

    # Convert to WireViz format
    wireviz_data = convert_to_wireviz(yaml_content, generate_images=True)

    # Generate WireViz YAML string
    wireviz_yaml = yaml.dump(wireviz_data, default_flow_style=False, allow_unicode=True)

    result = {
        'wireviz_yaml': wireviz_yaml,
        'wireviz_data': wireviz_data,
        'output_files': [],
    }

    # Use temporary directory if no output path specified
    if output_path is None:
        temp_dir = tempfile.mkdtemp(prefix='wireviz_schematic_')
        output_path = os.path.join(temp_dir, 'schematic')

    try:
        # Import WireViz and generate
        from wireviz.wireviz import parse as wireviz_parse

        # Get output directory and name from path
        output_dir = os.path.dirname(output_path)
        output_name = os.path.basename(output_path)

        # Generate diagram using WireViz with the data dict
        wireviz_parse(
            wireviz_data,
            output_formats=('svg', 'png', 'tsv'),
            output_dir=output_dir if output_dir else '.',
            output_name=output_name,
        )

        # Read generated outputs
        svg_path = f"{output_path}.svg"
        png_path = f"{output_path}.png"
        bom_path = f"{output_path}.bom.tsv"

        if 'svg' in output_formats and os.path.exists(svg_path):
            with open(svg_path, 'r', encoding='utf-8') as f:
                result['svg'] = f.read()
            result['output_files'].append(svg_path)

        if 'png' in output_formats and os.path.exists(png_path):
            with open(png_path, 'rb') as f:
                result['png'] = f.read()
            result['output_files'].append(png_path)

        if os.path.exists(bom_path):
            with open(bom_path, 'r', encoding='utf-8') as f:
                result['bom'] = f.read()
            result['output_files'].append(bom_path)

    except ImportError:
        # WireViz not installed - return just the YAML
        result['error'] = 'WireViz not installed. Install with: pip install wireviz'
    except Exception as e:
        result['error'] = str(e)

    return result


def generate_bom(yaml_content: str) -> str:
    """
    Generate Bill of Materials from schematic YAML.

    Args:
        yaml_content: Extended schematic YAML string

    Returns:
        TSV-formatted BOM string
    """
    schematic = parse_schematic_yaml(yaml_content)

    # BOM header
    lines = ['Reference\tType\tValue\tFootprint\tManufacturer\tMPN\tDescription']

    # Add each component (excluding labels)
    for ref, comp in sorted(schematic.get_regular_components().items()):
        row = [
            ref,
            comp.type,
            comp.value or '',
            comp.footprint or '',
            comp.manufacturer or '',
            comp.mpn or '',
            comp.description or '',
        ]
        lines.append('\t'.join(row))

    return '\n'.join(lines)


def validate_yaml(yaml_content: str) -> Dict[str, Any]:
    """
    Validate extended schematic YAML without generating diagram.

    Args:
        yaml_content: Extended schematic YAML string

    Returns:
        Dictionary with 'valid', 'errors', and 'warnings' keys
    """
    result = {
        'valid': True,
        'errors': [],
        'warnings': [],
    }

    try:
        from .parser import validate_schematic
        schematic = parse_schematic_yaml(yaml_content)
        result['warnings'] = validate_schematic(schematic)

        # Additional validation
        result['component_count'] = len(schematic.components)
        result['net_count'] = len(schematic.nets)
        result['label_count'] = len(schematic.get_labels())

    except Exception as e:
        result['valid'] = False
        result['errors'].append(str(e))

    return result
