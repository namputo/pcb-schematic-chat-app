"""
Extended YAML parser for WireViz-Schematic.

This module parses the extended YAML format that supports electrical components,
validates the structure, and prepares data for conversion to WireViz format.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Union
import yaml

from .components import (
    get_component_info,
    get_default_pins,
    get_default_pinlabels,
    resolve_pin,
    is_label_component,
)


@dataclass
class ComponentData:
    """Parsed component data."""
    reference: str  # Reference designator (R1, U1, VCC)
    type: str  # Component type (resistor, led, label, 555)
    value: Optional[str] = None  # Component value (10k, Red, +5V)
    pins: List[int] = field(default_factory=list)  # Pin numbers
    pinlabels: List[str] = field(default_factory=list)  # Pin display labels
    description: Optional[str] = None
    footprint: Optional[str] = None
    manufacturer: Optional[str] = None
    mpn: Optional[str] = None  # Manufacturer part number
    pn: Optional[str] = None  # Internal part number
    tolerance: Optional[str] = None
    power_rating: Optional[str] = None
    voltage_rating: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)  # Additional fields


@dataclass
class NetData:
    """Parsed net/connection data."""
    name: str
    connections: List[str]  # List of "component.pin" or "label" references
    description: Optional[str] = None


@dataclass
class MetadataData:
    """Parsed metadata."""
    title: Optional[str] = None
    description: Optional[str] = None
    version: Optional[str] = None
    author: Optional[str] = None


@dataclass
class SchematicData:
    """Complete parsed schematic data."""
    metadata: MetadataData
    components: Dict[str, ComponentData]
    nets: Dict[str, NetData]

    def get_labels(self) -> Dict[str, ComponentData]:
        """Get all label components."""
        return {
            ref: comp for ref, comp in self.components.items()
            if is_label_component(comp.type)
        }

    def get_regular_components(self) -> Dict[str, ComponentData]:
        """Get all non-label components."""
        return {
            ref: comp for ref, comp in self.components.items()
            if not is_label_component(comp.type)
        }


class SchematicParseError(Exception):
    """Error during schematic YAML parsing."""
    pass


def parse_schematic_yaml(yaml_content: str) -> SchematicData:
    """
    Parse extended schematic YAML content.

    Args:
        yaml_content: YAML string content

    Returns:
        SchematicData object with parsed components and nets

    Raises:
        SchematicParseError: If YAML is invalid or has structural issues
    """
    try:
        data = yaml.safe_load(yaml_content)
    except yaml.YAMLError as e:
        raise SchematicParseError(f"Invalid YAML syntax: {e}")

    if not isinstance(data, dict):
        raise SchematicParseError("YAML must be a dictionary at top level")

    # Parse metadata
    metadata = _parse_metadata(data.get("metadata", {}))

    # Parse components
    components = _parse_components(data.get("components", {}))

    # Parse nets
    nets = _parse_nets(data.get("nets", {}), components)

    return SchematicData(
        metadata=metadata,
        components=components,
        nets=nets,
    )


def _parse_metadata(metadata_dict: Dict) -> MetadataData:
    """Parse metadata section."""
    if not isinstance(metadata_dict, dict):
        return MetadataData()

    return MetadataData(
        title=metadata_dict.get("title"),
        description=metadata_dict.get("description"),
        version=str(metadata_dict.get("version")) if "version" in metadata_dict else None,
        author=metadata_dict.get("author"),
    )


def _parse_components(components_dict: Dict) -> Dict[str, ComponentData]:
    """Parse components section."""
    if not isinstance(components_dict, dict):
        raise SchematicParseError("'components' must be a dictionary")

    parsed = {}
    for ref, comp_data in components_dict.items():
        if not isinstance(comp_data, dict):
            raise SchematicParseError(f"Component '{ref}' must be a dictionary")

        comp_type = comp_data.get("type")
        if not comp_type:
            raise SchematicParseError(f"Component '{ref}' missing required 'type' field")

        # Get component definition for defaults
        comp_def = get_component_info(comp_type)

        # Parse pins - support both list of ints and list of strings
        pins_raw = comp_data.get("pins")
        if pins_raw:
            pins = [int(p) if isinstance(p, int) else _parse_pin_value(p) for p in pins_raw]
        elif comp_def:
            pins = get_default_pins(comp_type)
        else:
            pins = [1, 2]  # Default to 2-pin

        # Parse pinlabels
        pinlabels_raw = comp_data.get("pinlabels")
        if pinlabels_raw:
            pinlabels = [str(p) for p in pinlabels_raw]
        elif comp_def:
            pinlabels = get_default_pinlabels(comp_type)
        else:
            pinlabels = [str(p) for p in pins]

        # Standard fields
        parsed[ref] = ComponentData(
            reference=ref,
            type=comp_type,
            value=_get_string_value(comp_data, "value"),
            pins=pins,
            pinlabels=pinlabels,
            description=comp_data.get("description"),
            footprint=comp_data.get("footprint"),
            manufacturer=comp_data.get("manufacturer"),
            mpn=comp_data.get("mpn"),
            pn=comp_data.get("pn"),
            tolerance=comp_data.get("tolerance"),
            power_rating=comp_data.get("power_rating"),
            voltage_rating=comp_data.get("voltage_rating"),
            extra={k: v for k, v in comp_data.items()
                   if k not in ("type", "value", "pins", "pinlabels", "description",
                              "footprint", "manufacturer", "mpn", "pn",
                              "tolerance", "power_rating", "voltage_rating")},
        )

    return parsed


def _parse_pin_value(pin_str: str) -> int:
    """Parse a pin value that might be '+' or '-' to a number."""
    pin_str = str(pin_str).strip()
    if pin_str in ('+', 'positive', 'pos'):
        return 1
    elif pin_str in ('-', 'negative', 'neg'):
        return 2
    try:
        return int(pin_str)
    except ValueError:
        # Assume it's a string label, return its position (1-indexed)
        return 1


def _get_string_value(data: Dict, key: str) -> Optional[str]:
    """Get a string value from dict, converting numbers to strings."""
    val = data.get(key)
    if val is None:
        return None
    return str(val)


def _parse_nets(nets_dict: Dict, components: Dict[str, ComponentData]) -> Dict[str, NetData]:
    """Parse nets/connections section."""
    if not isinstance(nets_dict, dict):
        raise SchematicParseError("'nets' must be a dictionary")

    parsed = {}
    for net_name, net_data in nets_dict.items():
        if not isinstance(net_data, dict):
            raise SchematicParseError(f"Net '{net_name}' must be a dictionary")

        connections_raw = net_data.get("connections", [])
        if not isinstance(connections_raw, list):
            raise SchematicParseError(f"Net '{net_name}' connections must be a list")

        # Validate connections reference valid components/pins
        validated_connections = []
        for conn in connections_raw:
            conn_str = str(conn)
            validated = _validate_connection(conn_str, components)
            validated_connections.append(validated)

        parsed[net_name] = NetData(
            name=net_name,
            connections=validated_connections,
            description=net_data.get("description"),
        )

    return parsed


def _validate_connection(conn_str: str, components: Dict[str, ComponentData]) -> str:
    """
    Validate a connection reference and normalize it.

    Args:
        conn_str: Connection string (e.g., 'R1.1', 'LED1.anode', 'VCC')
        components: Parsed components dictionary

    Returns:
        Normalized connection string (component.pin_number)

    Raises:
        SchematicParseError: If connection is invalid
    """
    if '.' in conn_str:
        parts = conn_str.split('.', 1)
        ref = parts[0]
        pin_ref = parts[1]
    else:
        # No pin specified - might be a label or single-pin component
        ref = conn_str
        pin_ref = None

    # Check component exists
    if ref not in components:
        raise SchematicParseError(f"Connection references unknown component: '{ref}'")

    comp = components[ref]

    # For labels and single-pin components, pin is implicit
    if is_label_component(comp.type) or len(comp.pins) == 1:
        return ref  # Labels are referenced without pin

    # Resolve pin reference to number
    if pin_ref is None:
        raise SchematicParseError(
            f"Connection to '{ref}' requires pin specification (e.g., '{ref}.1')"
        )

    try:
        pin_num = resolve_pin(comp.type, pin_ref)
    except ValueError:
        # Try direct match with pinlabels
        if pin_ref in comp.pinlabels:
            idx = comp.pinlabels.index(pin_ref)
            pin_num = comp.pins[idx]
        else:
            try:
                pin_num = int(pin_ref)
            except ValueError:
                raise SchematicParseError(
                    f"Cannot resolve pin '{pin_ref}' for component '{ref}' (type: {comp.type})"
                )

    # Verify pin exists on component
    if pin_num not in comp.pins:
        raise SchematicParseError(
            f"Component '{ref}' does not have pin {pin_num}. Available pins: {comp.pins}"
        )

    return f"{ref}.{pin_num}"


def validate_schematic(schematic: SchematicData) -> List[str]:
    """
    Perform additional validation on parsed schematic.

    Args:
        schematic: Parsed schematic data

    Returns:
        List of warning messages (empty if no issues)
    """
    warnings = []

    # Check for unused components
    used_refs = set()
    for net in schematic.nets.values():
        for conn in net.connections:
            ref = conn.split('.')[0]
            used_refs.add(ref)

    for ref in schematic.components:
        if ref not in used_refs:
            warnings.append(f"Component '{ref}' is not connected to any net")

    # Check for labels used only once (defeats their purpose)
    label_usage = {}
    for net in schematic.nets.values():
        for conn in net.connections:
            ref = conn.split('.')[0]
            comp = schematic.components.get(ref)
            if comp and is_label_component(comp.type):
                label_usage[ref] = label_usage.get(ref, 0) + 1

    for label, count in label_usage.items():
        if count == 1:
            warnings.append(
                f"Label '{label}' is only used once. Labels are meant for multiple connections."
            )

    return warnings
