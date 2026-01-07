"""
Circuit Graph Builder

Builds a connectivity graph from YAML circuit definition.
The graph represents which components are connected via nets.

Usage:
    from circuit_graph import CircuitGraph

    graph = CircuitGraph.from_yaml(yaml_data)
    connected = graph.get_connected('R1')  # Components connected to R1
    net = graph.get_net_for_pin('R1', '1')  # Net name for R1 pin 1
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Set, List, Tuple, Optional
import yaml


@dataclass
class CircuitGraph:
    """Graph representation of circuit connectivity."""

    # Raw data from YAML
    components: Dict[str, dict]
    nets: Dict[str, dict]
    metadata: Dict[str, str]

    # Computed graph data
    adjacency: Dict[str, Set[str]] = field(default_factory=dict)
    pin_nets: Dict[Tuple[str, str], str] = field(default_factory=dict)
    net_components: Dict[str, List[str]] = field(default_factory=dict)
    net_pins: Dict[str, List[Tuple[str, str]]] = field(default_factory=dict)

    # Label mappings (label ref -> net name from label value)
    label_values: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_yaml(cls, yaml_data: dict) -> 'CircuitGraph':
        """Build graph from parsed YAML data."""
        components = yaml_data.get('components', {})
        nets = yaml_data.get('nets', {})
        metadata = yaml_data.get('metadata', {})

        # Create instance
        graph = cls(
            components=components,
            nets=nets,
            metadata=metadata,
            adjacency={},
            pin_nets={},
            net_components={},
            net_pins={},
            label_values={}
        )

        # Extract label values
        graph._extract_labels()

        # Build connectivity graph
        graph._build_graph()

        return graph

    @classmethod
    def from_file(cls, yaml_path: str) -> 'CircuitGraph':
        """Load YAML file and build graph."""
        with open(yaml_path, 'r', encoding='utf-8') as f:
            yaml_data = yaml.safe_load(f)
        return cls.from_yaml(yaml_data)

    def _extract_labels(self):
        """Extract label component values for net naming."""
        for ref, comp_data in self.components.items():
            if comp_data.get('type') == 'label':
                self.label_values[ref] = comp_data.get('value', ref)

    def _build_graph(self):
        """Build adjacency graph from nets."""
        adjacency = defaultdict(set)
        pin_nets = {}
        net_components = defaultdict(list)
        net_pins = defaultdict(list)

        # First pass: collect all pins for each net (by final net name)
        for net_name, net_data in self.nets.items():
            connections = net_data.get('connections', [])

            # Determine actual net name (from label if present)
            actual_net_name = self._get_net_label(connections, net_name)

            for conn in connections:
                if '.' in conn:
                    # Component.pin format
                    ref, pin = conn.rsplit('.', 1)
                    comp_data = self.components.get(ref, {})

                    # Skip labels - they're just for naming
                    if comp_data.get('type') == 'label':
                        continue

                    # Add to net (may already have components from other YAML nets
                    # with same label value)
                    if ref not in net_components[actual_net_name]:
                        net_components[actual_net_name].append(ref)
                    net_pins[actual_net_name].append((ref, pin))
                    pin_nets[(ref, pin)] = actual_net_name

        # Second pass: build adjacency from consolidated nets
        for net_name, refs_in_net in net_components.items():
            # All components in same net are connected
            for i, ref1 in enumerate(refs_in_net):
                for ref2 in refs_in_net[i+1:]:
                    adjacency[ref1].add(ref2)
                    adjacency[ref2].add(ref1)

        self.adjacency = dict(adjacency)
        self.pin_nets = pin_nets
        self.net_components = dict(net_components)
        self.net_pins = dict(net_pins)

    def _get_net_label(self, connections: List[str], default_name: str) -> str:
        """Get net name from label component if present."""
        for conn in connections:
            # Check if connection is a label reference (no dot)
            if '.' not in conn and conn in self.label_values:
                return self.label_values[conn]
        return default_name

    # =========================================================================
    # Query Methods
    # =========================================================================

    def get_connected(self, ref: str) -> Set[str]:
        """Get all components connected to ref."""
        return self.adjacency.get(ref, set())

    def get_net_for_pin(self, ref: str, pin: str) -> Optional[str]:
        """Get net name for a component pin."""
        return self.pin_nets.get((ref, pin))

    def get_pins_for_component(self, ref: str) -> List[Tuple[str, str]]:
        """Get all (pin, net_name) pairs for a component."""
        result = []
        for (r, pin), net_name in self.pin_nets.items():
            if r == ref:
                result.append((pin, net_name))
        return result

    def get_components_in_net(self, net_name: str) -> List[str]:
        """Get all components connected to a net."""
        return self.net_components.get(net_name, [])

    def get_pins_in_net(self, net_name: str) -> List[Tuple[str, str]]:
        """Get all (ref, pin) pairs in a net."""
        return self.net_pins.get(net_name, [])

    def get_common_nets(self, ref1: str, ref2: str) -> List[Tuple[str, str, str]]:
        """
        Find nets that connect ref1 and ref2.
        Returns list of (net_name, pin1, pin2) tuples.
        """
        result = []

        # Get all pins for both components
        pins1 = {net: pin for pin, net in self.get_pins_for_component(ref1)}
        pins2 = {net: pin for pin, net in self.get_pins_for_component(ref2)}

        # Find common nets
        common_nets = set(pins1.keys()) & set(pins2.keys())

        for net_name in common_nets:
            pin1 = pins1[net_name]
            pin2 = pins2[net_name]
            result.append((net_name, pin1, pin2))

        return result

    def get_all_component_refs(self, include_labels: bool = False) -> List[str]:
        """Get all component references."""
        refs = []
        for ref, comp_data in self.components.items():
            if include_labels or comp_data.get('type') != 'label':
                refs.append(ref)
        return refs

    def get_component_data(self, ref: str) -> Optional[dict]:
        """Get component data by reference."""
        return self.components.get(ref)

    def get_all_nets(self) -> List[str]:
        """Get all unique net names."""
        return list(self.net_components.keys())

    def is_power_net(self, net_name: str) -> bool:
        """Check if net is a power rail."""
        power_patterns = ['+', 'VCC', 'VDD', 'GND', 'VSS', '3V3', '5V', '12V', '36V']
        net_upper = net_name.upper()
        return any(p in net_upper for p in power_patterns)

    def get_net_label_type(self, net_name: str) -> str:
        """
        Determine if net is power, ground, or signal.
        Returns: 'ground', 'power', or 'signal'
        """
        upper = net_name.upper()

        if 'GND' in upper or 'VSS' in upper:
            return 'ground'
        elif any(p in upper for p in ['VCC', 'VDD', '+12V', '+5V', '+3.3V', '+3V3', '+36V', '12V', '5V', '36V']):
            return 'power'
        else:
            return 'signal'

    # =========================================================================
    # Analysis Methods
    # =========================================================================

    def get_connection_degree(self, ref: str) -> int:
        """Get number of components connected to ref."""
        return len(self.get_connected(ref))

    def get_most_connected(self, n: int = 5) -> List[Tuple[str, int]]:
        """Get the n most connected components."""
        degrees = [(ref, self.get_connection_degree(ref))
                   for ref in self.get_all_component_refs()]
        return sorted(degrees, key=lambda x: -x[1])[:n]

    def get_isolated_components(self) -> List[str]:
        """Get components with no connections."""
        return [ref for ref in self.get_all_component_refs()
                if self.get_connection_degree(ref) == 0]

    # =========================================================================
    # Debug / Display
    # =========================================================================

    def print_summary(self):
        """Print graph summary."""
        refs = self.get_all_component_refs()
        nets = self.get_all_nets()

        print(f"\nCircuit Graph Summary")
        print(f"=" * 50)
        print(f"Title: {self.metadata.get('title', 'Untitled')}")
        print(f"Components: {len(refs)}")
        print(f"Nets: {len(nets)}")
        print(f"Connections: {sum(len(v) for v in self.adjacency.values()) // 2}")

        print(f"\nMost connected components:")
        for ref, degree in self.get_most_connected(5):
            print(f"  {ref}: {degree} connections")

        isolated = self.get_isolated_components()
        if isolated:
            print(f"\nIsolated components: {isolated}")

        print(f"\nPower nets:")
        for net in nets:
            if self.is_power_net(net):
                print(f"  {net}: {len(self.get_components_in_net(net))} components")

    def print_component_connections(self, ref: str):
        """Print all connections for a component."""
        print(f"\nConnections for {ref}:")

        comp_data = self.get_component_data(ref)
        if comp_data:
            print(f"  Type: {comp_data.get('type')}")
            print(f"  Value: {comp_data.get('value')}")

        print(f"  Connected to: {self.get_connected(ref)}")

        print(f"  Pin nets:")
        for pin, net in self.get_pins_for_component(ref):
            print(f"    Pin {pin} -> {net}")


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage: python circuit_graph.py <yaml_file>")
        sys.exit(1)

    yaml_path = sys.argv[1]
    print(f"Loading: {yaml_path}")

    graph = CircuitGraph.from_file(yaml_path)
    graph.print_summary()

    # Test specific component
    print("\n" + "=" * 50)
    graph.print_component_connections('U1')
    graph.print_component_connections('Q1')
