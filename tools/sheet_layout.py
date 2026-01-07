"""
Sheet Layout Engine

Performs per-sheet signal flow layout using topological sort.
Places connected components adjacent to each other.
Distinguishes power/GND nets (labels) from signal nets (wires).

Usage:
    from sheet_layout import layout_section, SheetLayout

    layout = layout_section(graph, section)
    for ref, pos in layout.positions.items():
        print(f"{ref}: {pos}")
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional
from collections import defaultdict, deque
from circuit_graph import CircuitGraph
from section_detector import Section


# Grid spacing in mm (KiCad uses mm)
GRID = 2.54  # 100 mils
COMP_SPACING_X = 10 * GRID  # 10 grid units horizontal
COMP_SPACING_Y = 6 * GRID   # 6 grid units vertical
MAX_COLS = 5                 # Max components per row

# Sheet margins
MARGIN_LEFT = 10 * GRID
MARGIN_TOP = 15 * GRID


@dataclass
class WireConnection:
    """Represents a wire to be drawn between two component pins."""
    ref1: str
    pin1: str
    ref2: str
    pin2: str
    net_name: str


@dataclass
class LabelConnection:
    """Represents a net label to be placed at a component pin."""
    ref: str
    pin: str
    net_name: str
    is_power: bool = False


@dataclass
class SheetLayout:
    """Complete layout for a single sheet."""
    section_name: str
    title: str
    positions: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    wire_connections: List[WireConnection] = field(default_factory=list)
    label_connections: List[LabelConnection] = field(default_factory=list)
    component_order: List[str] = field(default_factory=list)

    def get_bounds(self) -> Tuple[float, float, float, float]:
        """Get bounding box (min_x, min_y, max_x, max_y)."""
        if not self.positions:
            return (0, 0, 100, 100)

        xs = [p[0] for p in self.positions.values()]
        ys = [p[1] for p in self.positions.values()]

        return (min(xs), min(ys), max(xs) + COMP_SPACING_X, max(ys) + COMP_SPACING_Y)


def find_input_components(section_refs: Set[str], graph: CircuitGraph) -> List[str]:
    """
    Find components that receive signals from outside the section.
    These are entry points for signal flow.
    """
    inputs = []
    section_set = set(section_refs)

    for ref in section_refs:
        comp_data = graph.get_component_data(ref)
        if not comp_data:
            continue

        # Connectors are often inputs
        if comp_data.get('type') == 'connector':
            inputs.append(ref)
            continue

        # Check if component connects to external components or power nets
        for pin, net_name in graph.get_pins_for_component(ref):
            # Power nets are inputs
            if graph.is_power_net(net_name):
                if ref not in inputs:
                    inputs.append(ref)
                break

            # Connection to component outside section is an input
            net_components = set(graph.get_components_in_net(net_name))
            external = net_components - section_set
            if external:
                if ref not in inputs:
                    inputs.append(ref)
                break

    return inputs


def topological_sort_section(section_refs: Set[str], graph: CircuitGraph,
                             start_refs: List[str]) -> List[str]:
    """
    Topological sort of components based on signal flow.
    Starts from input components and follows connections.
    """
    section_set = set(section_refs)
    visited = set()
    result = []

    # BFS from start nodes
    queue = deque(start_refs)

    # Add start refs first (in order)
    for ref in start_refs:
        if ref in section_set and ref not in visited:
            result.append(ref)
            visited.add(ref)

    while queue:
        current = queue.popleft()

        # Get connected components within section
        connected = graph.get_connected(current)
        for neighbor in connected:
            if neighbor in section_set and neighbor not in visited:
                result.append(neighbor)
                visited.add(neighbor)
                queue.append(neighbor)

    # Add any remaining components not reached by BFS
    for ref in section_refs:
        if ref not in visited:
            result.append(ref)

    return result


def classify_connections(section_refs: Set[str], graph: CircuitGraph) -> Tuple[
        List[WireConnection], List[LabelConnection]]:
    """
    Classify all connections in a section:
    - Power/GND nets → LabelConnection
    - Signal nets connecting components within section → WireConnection
    - Signal nets to external components → LabelConnection
    """
    wire_conns = []
    label_conns = []

    section_set = set(section_refs)
    processed_wire_pairs = set()  # (ref1, ref2, net_name)
    processed_labels = set()      # (ref, pin, net_name)

    for ref in section_refs:
        for pin, net_name in graph.get_pins_for_component(ref):
            # Power nets always get labels
            if graph.is_power_net(net_name):
                key = (ref, pin, net_name)
                if key not in processed_labels:
                    label_conns.append(LabelConnection(
                        ref=ref, pin=pin, net_name=net_name, is_power=True
                    ))
                    processed_labels.add(key)
                continue

            # Get other components in this net
            net_components = graph.get_components_in_net(net_name)
            net_pins = graph.get_pins_in_net(net_name)

            # Find components in section and outside
            in_section = [r for r in net_components if r in section_set and r != ref]
            outside = [r for r in net_components if r not in section_set]

            # If net connects to external components, use label
            if outside:
                key = (ref, pin, net_name)
                if key not in processed_labels:
                    label_conns.append(LabelConnection(
                        ref=ref, pin=pin, net_name=net_name, is_power=False
                    ))
                    processed_labels.add(key)

            # If net connects to other components in section, create wire
            if in_section:
                for other_ref in in_section:
                    # Find the pin on other_ref for this net
                    other_pin = None
                    for r, p in net_pins:
                        if r == other_ref:
                            other_pin = p
                            break

                    if other_pin:
                        # Create canonical pair to avoid duplicates
                        pair = tuple(sorted([(ref, pin), (other_ref, other_pin)]))
                        key = (pair[0][0], pair[1][0], net_name)

                        if key not in processed_wire_pairs:
                            wire_conns.append(WireConnection(
                                ref1=pair[0][0], pin1=pair[0][1],
                                ref2=pair[1][0], pin2=pair[1][1],
                                net_name=net_name
                            ))
                            processed_wire_pairs.add(key)

    return wire_conns, label_conns


def layout_section(graph: CircuitGraph, section: Section) -> SheetLayout:
    """
    Create layout for a single section/sheet.

    1. Find input components (signal entry points)
    2. Topological sort for signal flow order
    3. Place components in grid
    4. Classify connections as wires vs labels
    """
    section_refs = set(section.refs)

    if not section_refs:
        return SheetLayout(
            section_name=section.name,
            title=section.title
        )

    # Step 1: Find input components
    inputs = find_input_components(section_refs, graph)

    # If no inputs found, use first component
    if not inputs:
        inputs = [section.refs[0]]

    # Step 2: Topological sort
    order = topological_sort_section(section_refs, graph, inputs)

    # Step 3: Place components in grid
    positions = {}
    row = 0
    col = 0

    for ref in order:
        x = MARGIN_LEFT + col * COMP_SPACING_X
        y = MARGIN_TOP + row * COMP_SPACING_Y
        positions[ref] = (x, y)

        col += 1
        if col >= MAX_COLS:
            col = 0
            row += 1

    # Step 4: Classify connections
    wire_conns, label_conns = classify_connections(section_refs, graph)

    return SheetLayout(
        section_name=section.name,
        title=section.title,
        positions=positions,
        wire_connections=wire_conns,
        label_connections=label_conns,
        component_order=order
    )


def print_layout(layout: SheetLayout):
    """Print layout summary."""
    print(f"\n{layout.title} ({layout.section_name})")
    print("=" * 60)

    print(f"\nComponent Order ({len(layout.component_order)} components):")
    for i, ref in enumerate(layout.component_order):
        pos = layout.positions.get(ref, (0, 0))
        print(f"  {i+1}. {ref} at ({pos[0]:.1f}, {pos[1]:.1f}) mm")

    print(f"\nWire Connections ({len(layout.wire_connections)}):")
    for wire in layout.wire_connections[:10]:  # Show first 10
        print(f"  {wire.ref1}.{wire.pin1} -- {wire.ref2}.{wire.pin2} ({wire.net_name})")
    if len(layout.wire_connections) > 10:
        print(f"  ... and {len(layout.wire_connections) - 10} more")

    print(f"\nLabel Connections ({len(layout.label_connections)}):")
    power_labels = [l for l in layout.label_connections if l.is_power]
    signal_labels = [l for l in layout.label_connections if not l.is_power]

    print(f"  Power/GND labels: {len(power_labels)}")
    for label in power_labels[:5]:
        print(f"    {label.ref}.{label.pin} -> {label.net_name}")
    if len(power_labels) > 5:
        print(f"    ... and {len(power_labels) - 5} more")

    print(f"  Signal labels (cross-sheet): {len(signal_labels)}")
    for label in signal_labels[:5]:
        print(f"    {label.ref}.{label.pin} -> {label.net_name}")
    if len(signal_labels) > 5:
        print(f"    ... and {len(signal_labels) - 5} more")

    bounds = layout.get_bounds()
    print(f"\nSheet bounds: ({bounds[0]:.1f}, {bounds[1]:.1f}) to ({bounds[2]:.1f}, {bounds[3]:.1f}) mm")


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    import sys
    from circuit_graph import CircuitGraph
    from section_detector import detect_sections

    if len(sys.argv) < 2:
        print("Usage: python sheet_layout.py <yaml_file>")
        sys.exit(1)

    yaml_path = sys.argv[1]
    print(f"Loading: {yaml_path}")

    # Build graph and detect sections
    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)

    # Layout each section
    for section_name, section in sections.items():
        layout = layout_section(graph, section)
        print_layout(layout)
