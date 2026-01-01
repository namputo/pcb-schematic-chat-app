"""
Multi-instance label handling for WireViz-Schematic.

Labels (VCC, GND, signal names) can appear multiple times in a schematic,
with all instances being electrically connected. This module handles the
expansion of label references into unique WireViz connector instances.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional, Set

from .parser import SchematicData, ComponentData, NetData
from .components import is_label_component


@dataclass
class LabelUsage:
    """Tracks where a label is used."""
    label_ref: str  # Original label reference (e.g., 'VCC')
    net_name: str  # Net where it's used
    connected_to: List[str]  # Other components in the same net
    instance_id: int  # Instance number (0, 1, 2, ...)


@dataclass
class LabelExpansion:
    """Result of expanding labels into unique instances."""
    # Map: original_ref -> list of instance names (e.g., 'VCC' -> ['VCC_0', 'VCC_1'])
    instances: Dict[str, List[str]] = field(default_factory=dict)

    # Map: instance_name -> original label ref (e.g., 'VCC_0' -> 'VCC')
    instance_to_label: Dict[str, str] = field(default_factory=dict)

    # Map: instance_name -> usage info
    instance_usage: Dict[str, LabelUsage] = field(default_factory=dict)

    # Rewritten nets with label instances
    rewritten_nets: Dict[str, List[str]] = field(default_factory=dict)


def analyze_label_usage(schematic: SchematicData) -> Dict[str, List[LabelUsage]]:
    """
    Analyze how labels are used across all nets.

    Args:
        schematic: Parsed schematic data

    Returns:
        Dictionary mapping label references to their usage locations
    """
    usage: Dict[str, List[LabelUsage]] = {}

    # Get all label components
    labels = schematic.get_labels()
    label_refs = set(labels.keys())

    # Track usage counter per label
    counters: Dict[str, int] = {ref: 0 for ref in label_refs}

    # Scan all nets for label references
    for net_name, net_data in schematic.nets.items():
        # Find labels and non-labels in this net
        labels_in_net = []
        others_in_net = []

        for conn in net_data.connections:
            ref = conn.split('.')[0]
            if ref in label_refs:
                labels_in_net.append(ref)
            else:
                others_in_net.append(conn)

        # Record usage for each label found
        for label_ref in labels_in_net:
            if label_ref not in usage:
                usage[label_ref] = []

            usage[label_ref].append(LabelUsage(
                label_ref=label_ref,
                net_name=net_name,
                connected_to=others_in_net,
                instance_id=counters[label_ref],
            ))
            counters[label_ref] += 1

    return usage


def expand_labels(schematic: SchematicData) -> LabelExpansion:
    """
    Expand label references into unique instances.

    Each time a label appears in a net, it gets a unique instance name
    (e.g., VCC_0, VCC_1, VCC_2). This allows WireViz to render them
    as separate connectors while maintaining the understanding that
    they're electrically connected.

    Args:
        schematic: Parsed schematic data

    Returns:
        LabelExpansion with instance mappings and rewritten nets
    """
    expansion = LabelExpansion()

    # Analyze label usage
    label_usage = analyze_label_usage(schematic)

    # Get label components
    labels = schematic.get_labels()
    label_refs = set(labels.keys())

    # Create instances for each label usage
    for label_ref, usages in label_usage.items():
        instances = []
        for usage in usages:
            instance_name = f"{label_ref}_{usage.instance_id}"
            instances.append(instance_name)
            expansion.instance_to_label[instance_name] = label_ref
            expansion.instance_usage[instance_name] = usage

        expansion.instances[label_ref] = instances

    # Rewrite nets with label instances
    instance_counters: Dict[str, int] = {ref: 0 for ref in label_refs}

    for net_name, net_data in schematic.nets.items():
        rewritten_connections = []

        for conn in net_data.connections:
            ref = conn.split('.')[0]

            if ref in label_refs:
                # Replace with instance
                idx = instance_counters[ref]
                instance_counters[ref] = idx + 1
                instance_name = f"{ref}_{idx}"
                # Labels have single pin, reference as instance:1
                rewritten_connections.append(f"{instance_name}:1")
            else:
                # Keep as-is, but format for WireViz (ref:pin)
                if '.' in conn:
                    parts = conn.split('.', 1)
                    rewritten_connections.append(f"{parts[0]}:{parts[1]}")
                else:
                    rewritten_connections.append(conn)

        expansion.rewritten_nets[net_name] = rewritten_connections

    return expansion


def get_label_style(label_ref: str, label_data: ComponentData) -> str:
    """
    Determine the visual style for a label.

    Args:
        label_ref: Label reference name
        label_data: Label component data

    Returns:
        Style string: 'power', 'ground', or 'signal'
    """
    # Check explicit style in extra data
    explicit_style = label_data.extra.get('style')
    if explicit_style in ('power', 'ground', 'signal'):
        return explicit_style

    # Infer from label name
    upper_ref = label_ref.upper()

    # Ground patterns
    ground_patterns = ('GND', 'VSS', 'DGND', 'AGND', 'GNDA', 'GNDD', 'COM')
    if any(upper_ref.startswith(p) or upper_ref.endswith(p) for p in ground_patterns):
        return 'ground'

    # Power patterns
    power_patterns = ('VCC', 'VDD', 'V+', 'VIN', 'VOUT', '5V', '3V3', '12V', '3.3V',
                      'PWR', 'VBUS', 'VSYS', 'VBAT')
    if any(upper_ref.startswith(p) or upper_ref == p for p in power_patterns):
        return 'power'

    # Check if value suggests power
    if label_data.value:
        value_upper = label_data.value.upper()
        if 'V' in value_upper or value_upper.startswith('+') or value_upper.startswith('-'):
            return 'power'

    # Default to signal
    return 'signal'


def create_label_connector_configs(
    schematic: SchematicData,
    expansion: LabelExpansion,
) -> Dict[str, Dict]:
    """
    Create WireViz connector configurations for label instances.

    Args:
        schematic: Original schematic data
        expansion: Label expansion result

    Returns:
        Dictionary of WireViz connector configs for each label instance
    """
    labels = schematic.get_labels()
    configs = {}

    for instance_name, label_ref in expansion.instance_to_label.items():
        label_data = labels[label_ref]
        style = get_label_style(label_ref, label_data)

        # Determine display text
        display_text = label_data.value if label_data.value else label_ref

        # Create WireViz connector config
        # Labels have a single pin (pin 1)
        config = {
            'pins': [1],
            'pinlabels': [display_text],
            'style': 'simple',
            'hide_disconnected_pins': True,
        }

        # Add notes if description exists
        if label_data.description:
            config['notes'] = label_data.description

        configs[instance_name] = config

    return configs


def get_label_connections_for_wireviz(
    expansion: LabelExpansion,
) -> List[List[str]]:
    """
    Generate WireViz connection format from expanded nets.

    Args:
        expansion: Label expansion result

    Returns:
        List of connection specifications for WireViz
    """
    connections = []

    for net_name, rewritten_conns in expansion.rewritten_nets.items():
        if len(rewritten_conns) < 2:
            continue

        # Create pairwise connections (WireViz style)
        # For a net [A:1, B:2, C:3], create connections:
        #   A:1 -- B:2
        #   B:2 -- C:3
        # This maintains the electrical chain while being WireViz-friendly

        for i in range(len(rewritten_conns) - 1):
            from_conn = rewritten_conns[i]
            to_conn = rewritten_conns[i + 1]
            # Direct connection (no cable)
            connections.append([from_conn, '--', to_conn])

    return connections


def summarize_labels(schematic: SchematicData) -> Dict[str, Dict]:
    """
    Generate a summary of label usage for debugging/documentation.

    Args:
        schematic: Parsed schematic data

    Returns:
        Summary dictionary with label info
    """
    labels = schematic.get_labels()
    usage = analyze_label_usage(schematic)

    summary = {}
    for label_ref, label_data in labels.items():
        usages = usage.get(label_ref, [])
        style = get_label_style(label_ref, label_data)

        summary[label_ref] = {
            'display': label_data.value or label_ref,
            'style': style,
            'usage_count': len(usages),
            'nets': [u.net_name for u in usages],
            'connected_components': list(set(
                conn.split('.')[0] if '.' in conn else conn
                for u in usages
                for conn in u.connected_to
            )),
        }

    return summary
