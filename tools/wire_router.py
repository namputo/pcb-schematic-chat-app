"""
Wire Router

Routes orthogonal wires between component pins.
Uses simple L-shaped routing (no maze routing needed for schematics).

Usage:
    from wire_router import route_wires, WireSegment

    segments = route_wires(layout, pin_positions)
    for seg in segments:
        print(f"Wire: ({seg.x1}, {seg.y1}) to ({seg.x2}, {seg.y2})")
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional
from sheet_layout import SheetLayout, WireConnection, LabelConnection


# Wire routing parameters
GRID = 2.54  # mm per grid unit
WIRE_OFFSET = GRID  # Offset for L-shaped routing


@dataclass
class WireSegment:
    """A single wire segment (always horizontal or vertical)."""
    x1: float
    y1: float
    x2: float
    y2: float
    net_name: str

    def is_horizontal(self) -> bool:
        return abs(self.y1 - self.y2) < 0.01

    def is_vertical(self) -> bool:
        return abs(self.x1 - self.x2) < 0.01

    def length(self) -> float:
        return abs(self.x2 - self.x1) + abs(self.y2 - self.y1)


@dataclass
class RoutedNet:
    """Complete routing for a net."""
    net_name: str
    segments: List[WireSegment] = field(default_factory=list)
    junctions: List[Tuple[float, float]] = field(default_factory=list)


def get_pin_position_estimate(component_pos: Tuple[float, float],
                               pin: str, comp_type: str = None) -> Tuple[float, float]:
    """
    Estimate pin position based on component position and pin number.
    This is a rough estimate - actual positions come from KiCad symbols.

    For most 2-pin components:
    - Pin 1 is on left (-5.08mm from center)
    - Pin 2 is on right (+5.08mm from center)

    For ICs:
    - Left pins are odd, right pins are even (roughly)
    """
    x, y = component_pos

    # Default pin spacing
    PIN_OFFSET = 5.08  # 2 grid units

    try:
        pin_num = int(pin)
    except ValueError:
        # Named pin - put on right
        return (x + PIN_OFFSET, y)

    # Simple 2-pin components
    if pin_num == 1:
        return (x - PIN_OFFSET, y)
    elif pin_num == 2:
        return (x + PIN_OFFSET, y)
    else:
        # Multi-pin IC - spread vertically
        # Odd pins on left, even pins on right
        if pin_num % 2 == 1:
            y_offset = ((pin_num - 1) // 2) * GRID
            return (x - PIN_OFFSET, y + y_offset)
        else:
            y_offset = ((pin_num - 2) // 2) * GRID
            return (x + PIN_OFFSET, y + y_offset)


def route_l_shaped(p1: Tuple[float, float], p2: Tuple[float, float],
                   net_name: str, prefer_horizontal_first: bool = True) -> List[WireSegment]:
    """
    Route an L-shaped wire between two points.

    Args:
        p1: Start point (x, y)
        p2: End point (x, y)
        net_name: Net name for the wire
        prefer_horizontal_first: If True, go horizontal then vertical

    Returns:
        List of 1-2 WireSegments
    """
    x1, y1 = p1
    x2, y2 = p2

    # If points are aligned, single segment
    if abs(x1 - x2) < 0.01:
        return [WireSegment(x1, y1, x2, y2, net_name)]
    if abs(y1 - y2) < 0.01:
        return [WireSegment(x1, y1, x2, y2, net_name)]

    # L-shaped routing
    if prefer_horizontal_first:
        # Horizontal first, then vertical
        mid_x = x2
        return [
            WireSegment(x1, y1, mid_x, y1, net_name),  # Horizontal
            WireSegment(mid_x, y1, x2, y2, net_name),  # Vertical
        ]
    else:
        # Vertical first, then horizontal
        mid_y = y2
        return [
            WireSegment(x1, y1, x1, mid_y, net_name),  # Vertical
            WireSegment(x1, mid_y, x2, y2, net_name),  # Horizontal
        ]


def route_star(center: Tuple[float, float], points: List[Tuple[float, float]],
               net_name: str) -> Tuple[List[WireSegment], List[Tuple[float, float]]]:
    """
    Route wires from multiple points to a common center (star topology).
    Used when a net connects 3+ pins.

    Returns:
        (segments, junctions) - wire segments and junction points
    """
    segments = []
    junctions = []

    if len(points) < 2:
        return segments, junctions

    # Use first point as hub
    hub = center

    for point in points:
        if point == hub:
            continue

        wire_segs = route_l_shaped(point, hub, net_name)
        segments.extend(wire_segs)

    # Junction at hub if 3+ wires meet
    if len(points) >= 3:
        junctions.append(hub)

    return segments, junctions


def route_wire_connection(conn: WireConnection,
                          positions: Dict[str, Tuple[float, float]]) -> List[WireSegment]:
    """
    Route a single wire connection between two component pins.
    """
    if conn.ref1 not in positions or conn.ref2 not in positions:
        return []

    # Get estimated pin positions
    p1 = get_pin_position_estimate(positions[conn.ref1], conn.pin1)
    p2 = get_pin_position_estimate(positions[conn.ref2], conn.pin2)

    return route_l_shaped(p1, p2, conn.net_name)


def route_wires(layout: SheetLayout) -> Tuple[List[WireSegment], List[Tuple[float, float]]]:
    """
    Route all wire connections in a layout.

    Returns:
        (segments, junctions) - all wire segments and junction points
    """
    all_segments = []
    all_junctions = []

    # Group connections by net (for multi-pin nets)
    nets = {}  # net_name -> list of (ref, pin)
    for conn in layout.wire_connections:
        net = conn.net_name
        if net not in nets:
            nets[net] = []
        nets[net].append((conn.ref1, conn.pin1))
        nets[net].append((conn.ref2, conn.pin2))

    # Remove duplicates while preserving order
    for net in nets:
        seen = set()
        unique = []
        for item in nets[net]:
            if item not in seen:
                seen.add(item)
                unique.append(item)
        nets[net] = unique

    # Route each net
    for net_name, pins in nets.items():
        if len(pins) < 2:
            continue

        # Get pin positions
        pin_positions = []
        for ref, pin in pins:
            if ref in layout.positions:
                pos = get_pin_position_estimate(layout.positions[ref], pin)
                pin_positions.append(pos)

        if len(pin_positions) < 2:
            continue

        if len(pin_positions) == 2:
            # Simple 2-point connection
            segments = route_l_shaped(pin_positions[0], pin_positions[1], net_name)
            all_segments.extend(segments)
        else:
            # Multi-point net - use star topology
            # Find center point
            avg_x = sum(p[0] for p in pin_positions) / len(pin_positions)
            avg_y = sum(p[1] for p in pin_positions) / len(pin_positions)

            # Snap to grid
            center = (round(avg_x / GRID) * GRID, round(avg_y / GRID) * GRID)

            segments, junctions = route_star(center, pin_positions, net_name)
            all_segments.extend(segments)
            all_junctions.extend(junctions)

    return all_segments, all_junctions


def get_label_position(layout: SheetLayout, label: LabelConnection) -> Optional[Tuple[float, float]]:
    """
    Get position for a net label.
    """
    if label.ref not in layout.positions:
        return None

    return get_pin_position_estimate(layout.positions[label.ref], label.pin)


def print_routing(layout: SheetLayout):
    """Print routing summary."""
    segments, junctions = route_wires(layout)

    print(f"\n{layout.title} - Wire Routing")
    print("=" * 60)

    print(f"\nWire Segments ({len(segments)}):")
    for seg in segments[:15]:
        direction = "H" if seg.is_horizontal() else "V"
        print(f"  [{direction}] ({seg.x1:.1f}, {seg.y1:.1f}) -> ({seg.x2:.1f}, {seg.y2:.1f}) : {seg.net_name}")
    if len(segments) > 15:
        print(f"  ... and {len(segments) - 15} more")

    print(f"\nJunctions ({len(junctions)}):")
    for junc in junctions:
        print(f"  ({junc[0]:.1f}, {junc[1]:.1f})")

    # Calculate total wire length
    total_length = sum(seg.length() for seg in segments)
    print(f"\nTotal wire length: {total_length:.1f} mm")

    # Count labels
    power_labels = [l for l in layout.label_connections if l.is_power]
    signal_labels = [l for l in layout.label_connections if not l.is_power]

    print(f"\nLabels to place:")
    print(f"  Power/GND: {len(power_labels)}")
    print(f"  Cross-sheet signals: {len(signal_labels)}")


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    import sys
    from circuit_graph import CircuitGraph
    from section_detector import detect_sections
    from sheet_layout import layout_section

    if len(sys.argv) < 2:
        print("Usage: python wire_router.py <yaml_file>")
        sys.exit(1)

    yaml_path = sys.argv[1]
    print(f"Loading: {yaml_path}")

    # Build graph and detect sections
    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)

    # Route each section
    for section_name, section in sections.items():
        layout = layout_section(graph, section)
        print_routing(layout)
