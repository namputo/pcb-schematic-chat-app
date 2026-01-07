#!/usr/bin/env python3
"""
Smart Drawer for KiCad Schematics

Graph-based placement and pragmatic wiring with:
1. Signal-flow component ordering (BFS from inputs)
2. Power symbols at each power pin (pointing away from component)
3. Global labels for cross-sheet signals
4. Direct L-wire for 2-pin signal nets
5. Net labels for 3+ pin signal nets (cleaner than trunk wiring)

All labels and symbols use unified rotation rule: point AWAY from component.

Usage:
    from smart_drawer import SmartDrawer, generate_smart_project

    drawer = SmartDrawer(sch, graph, lib_id_func, translate_pin_func)
    drawer.draw_section(section_refs, all_section_refs_map)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional
from collections import defaultdict
import uuid


def to_tuple(pos) -> Tuple[float, float]:
    """Convert Point object or tuple to tuple."""
    if hasattr(pos, 'x') and hasattr(pos, 'y'):
        return (pos.x, pos.y)
    return tuple(pos)


# Layout constants (in mm)
GRID = 2.54              # KiCad grid unit
START_X = 30.0           # Left margin
START_Y = 40.0           # Top margin
COLUMN_SPACING = 50.0    # Horizontal spacing (default)
TIGHT_SPACING = 25.0     # Reduced spacing for directly connected pairs
ROW_SPACING = 30.0       # Vertical spacing between rows
MAX_ROW_WIDTH = 200.0    # Max width before wrapping to new row
WIRE_STUB = 5.0          # Short wire stub to labels/symbols

# Label rotation mapping - labels point AWAY from component
# KiCad 9 label rotation: 0=connects-right (text left), 180=connects-left (text right)
# The rotation specifies where the connection point is, not where text extends
LABEL_ROTATION = {
    'right': 180,  # Pin exits right → connect on right → rotation 180
    'left': 0,     # Pin exits left → connect on left → rotation 0
    'up': 270,     # Pin exits up → connect on top → rotation 270
    'down': 90,    # Pin exits down → connect on bottom → rotation 90
}


@dataclass
class NetInfo:
    """Information about a net for wiring decisions."""
    net_name: str
    net_type: str  # 'power', 'ground', 'signal'
    pins_local: List[Tuple[str, str]]  # [(ref, pin), ...] in this section
    pins_external: List[Tuple[str, str]]  # [(ref, pin), ...] in other sections
    needs_global: bool  # True if cross-sheet connection needed
    local_count: int




class SmartDrawer:
    """
    Draws schematic with graph-based placement and smart wiring.
    """

    _power_ref_counter = 0

    def __init__(self, sch, graph, lib_id_func, translate_pin_func):
        """
        Args:
            sch: kicad-sch-api Schematic object
            graph: CircuitGraph with connectivity info
            lib_id_func: Function to get KiCad lib_id from component data
            translate_pin_func: Function to translate YAML pin to KiCad pin
        """
        self.sch = sch
        self.graph = graph
        self.get_lib_id = lib_id_func
        self.translate_pin = translate_pin_func

        # State tracking
        self.placed: Dict[str, dict] = {}  # ref -> {'pos': (x,y), 'pins': {pin: (x,y)}}
        self.section_refs: Set[str] = set()
        self.all_sections: Dict[str, Set[str]] = {}  # section_name -> refs

        # Global labels to inject post-save (workaround for kicad-sch-api bug)
        self._pending_global_labels: List[dict] = []

        # Reset power counter for each drawer instance
        SmartDrawer._power_ref_counter = 0

    # =========================================================================
    # Net Analysis
    # =========================================================================

    def analyze_nets(self, section_refs: Set[str]) -> Dict[str, NetInfo]:
        """
        Analyze all nets and categorize them for wiring decisions.

        Returns dict of net_name -> NetInfo
        """
        net_info = {}

        for net_name in self.graph.get_all_nets():
            all_pins = self.graph.get_pins_in_net(net_name)

            pins_local = [(ref, pin) for ref, pin in all_pins
                          if ref in section_refs]
            pins_external = [(ref, pin) for ref, pin in all_pins
                             if ref not in section_refs]

            # Determine net type
            net_type = self.graph.get_net_label_type(net_name)

            net_info[net_name] = NetInfo(
                net_name=net_name,
                net_type=net_type,
                pins_local=pins_local,
                pins_external=pins_external,
                needs_global=len(pins_external) > 0,
                local_count=len(pins_local)
            )

        return net_info

    # =========================================================================
    # Signal-Flow Component Ordering
    # =========================================================================

    def order_by_signal_flow(self, section_refs: Set[str]) -> List[str]:
        """
        Order components by signal flow using BFS from input components.
        Keeps directly-connected pairs (like RC snubbers) together.

        Returns ordered list of component refs.
        """
        # Find seed components (connectors or components with external inputs)
        seeds = self._find_input_components(section_refs)

        if not seeds:
            # Fallback: start with most connected component
            seeds = [self._find_most_connected(section_refs)]

        # BFS traversal following signal nets (not power)
        ordered = []
        visited = set()
        queue = list(seeds)

        while queue:
            ref = queue.pop(0)
            if ref in visited or ref not in section_refs:
                continue

            visited.add(ref)
            ordered.append(ref)

            # Check for directly-connected partner (2-pin signal net)
            # This keeps RC pairs, LED+resistor pairs, etc. together
            for partner_ref in self._get_signal_connected(ref, section_refs):
                if partner_ref not in visited and self._are_directly_connected(ref, partner_ref):
                    visited.add(partner_ref)
                    ordered.append(partner_ref)
                    # Also add partner's connections to queue
                    for next_ref in self._get_signal_connected(partner_ref, section_refs):
                        if next_ref not in visited:
                            queue.append(next_ref)

            # Add remaining connected components via signal nets
            for connected_ref in self._get_signal_connected(ref, section_refs):
                if connected_ref not in visited:
                    queue.append(connected_ref)

        # Add any missed components (not connected via signals)
        for ref in section_refs:
            if ref not in visited and not ref.startswith('L_'):
                ordered.append(ref)

        return ordered

    def _find_input_components(self, section_refs: Set[str]) -> List[str]:
        """Find connectors or components with external connections."""
        seeds = []

        for ref in section_refs:
            if ref.startswith('L_'):
                continue

            comp_data = self.graph.get_component_data(ref)
            if not comp_data:
                continue

            # Connectors are inputs
            if comp_data.get('type') == 'connector':
                seeds.append(ref)
                continue

            # Components with external connections could be inputs
            for pin, net_name in self.graph.get_pins_for_component(ref):
                all_in_net = self.graph.get_components_in_net(net_name)
                if any(r not in section_refs for r in all_in_net):
                    seeds.append(ref)
                    break

        return seeds

    def _find_most_connected(self, section_refs: Set[str]) -> str:
        """Find the most connected component in section."""
        best_ref = None
        best_degree = -1

        for ref in section_refs:
            if ref.startswith('L_'):
                continue
            degree = self.graph.get_connection_degree(ref)
            if degree > best_degree:
                best_degree = degree
                best_ref = ref

        return best_ref or list(section_refs)[0]

    def _get_signal_connected(self, ref: str, section_refs: Set[str]) -> List[str]:
        """Get components connected via signal nets (not power)."""
        connected = []

        for pin, net_name in self.graph.get_pins_for_component(ref):
            if self.graph.is_power_net(net_name):
                continue

            for other_ref in self.graph.get_components_in_net(net_name):
                if other_ref != ref and other_ref in section_refs:
                    if other_ref not in connected:
                        connected.append(other_ref)

        return connected

    def _are_directly_connected(self, ref1: str, ref2: str) -> bool:
        """Check if two components share a 2-pin signal net (tight pair)."""
        for pin, net_name in self.graph.get_pins_for_component(ref1):
            if self.graph.is_power_net(net_name):
                continue

            # Get all components in this net
            components_in_net = self.graph.get_components_in_net(net_name)
            # 2-pin net means exactly 2 components connected
            if len(components_in_net) == 2 and ref2 in components_in_net:
                return True

        return False

    # =========================================================================
    # Component Placement
    # =========================================================================

    def place_component(self, ref: str, position: Tuple[float, float],
                        rotation: int = 0) -> bool:
        """Place a component and record its pin positions."""
        comp_data = self.graph.get_component_data(ref)
        if not comp_data:
            print(f"    Warning: No data for {ref}")
            return False

        lib_id = self.get_lib_id(comp_data)
        if not lib_id:
            return False

        value = comp_data.get('value', '')
        footprint = comp_data.get('footprint', '')

        try:
            comp = self.sch.components.add(
                lib_id=lib_id,
                reference=ref,
                value=value,
                position=position,
                footprint=footprint,
                rotation=rotation
            )

            # Get actual pin positions
            pins = {}
            for pin_info in self.sch.list_component_pins(ref):
                pin_num = pin_info[0] if isinstance(pin_info, tuple) else pin_info.number
                pin_pos = self.sch.get_component_pin_position(ref, str(pin_num))
                pins[str(pin_num)] = to_tuple(pin_pos)

            self.placed[ref] = {
                'pos': position,
                'pins': pins,
                'rotation': rotation
            }

            # Add hidden properties
            for prop_name in ['mpn', 'manufacturer', 'description']:
                if comp_data.get(prop_name):
                    try:
                        comp.add_property(prop_name.title(), comp_data[prop_name], hidden=True)
                    except:
                        pass

            return True

        except Exception as e:
            print(f"    Warning: Failed to place {ref}: {e}")
            return False

    def place_components_in_flow_order(self, ordered_refs: List[str]) -> None:
        """Place components with connectivity-aware spacing.

        - Uses tight spacing for directly connected pairs (RC snubbers, etc.)
        - Uses normal spacing otherwise
        - Wraps to new row based on max width, not fixed count
        """
        x = START_X
        y = START_Y
        prev_ref = None

        for ref in ordered_refs:
            if ref.startswith('L_'):
                continue

            # Calculate rotation based on component type
            rotation = self._calculate_rotation(ref)

            # Determine spacing from previous component
            if prev_ref is not None:
                # Check if directly connected (2-pin signal net)
                if self._are_directly_connected(prev_ref, ref):
                    spacing = TIGHT_SPACING
                else:
                    spacing = COLUMN_SPACING

                # Check if we need to wrap to new row
                if x + spacing > START_X + MAX_ROW_WIDTH:
                    x = START_X
                    y += ROW_SPACING
                else:
                    x += spacing

            if self.place_component(ref, (x, y), rotation):
                prev_ref = ref

    def _calculate_rotation(self, ref: str) -> int:
        """Calculate optimal rotation for component."""
        comp_data = self.graph.get_component_data(ref)
        if not comp_data:
            return 0

        comp_type = comp_data.get('type', '')

        # ICs, connectors, relays: keep standard orientation
        if comp_type in ('ic', 'connector', 'relay', 'optocoupler'):
            return 0

        # 2-pin passives: could rotate based on signal flow
        # For now, default horizontal
        return 0

    # =========================================================================
    # Wiring
    # =========================================================================

    def draw_wire(self, start: Tuple[float, float],
                  end: Tuple[float, float]) -> bool:
        """Draw a wire segment."""
        try:
            self.sch.wires.add(start=start, end=end)
            return True
        except Exception as e:
            print(f"    Warning: Failed to draw wire: {e}")
            return False

    def draw_wire_stub(self, pin_pos: Tuple[float, float],
                       direction: str, length: float = WIRE_STUB) -> Tuple[float, float]:
        """Draw wire exiting pin, return endpoint."""
        if direction == 'right':
            end = (pin_pos[0] + length, pin_pos[1])
        elif direction == 'left':
            end = (pin_pos[0] - length, pin_pos[1])
        elif direction == 'down':
            end = (pin_pos[0], pin_pos[1] + length)
        else:  # up
            end = (pin_pos[0], pin_pos[1] - length)

        self.draw_wire(pin_pos, end)
        return end

    def get_exit_direction(self, pin_pos: Tuple[float, float],
                           component_center: Tuple[float, float]) -> str:
        """Determine wire exit direction (away from component)."""
        dx = pin_pos[0] - component_center[0]
        dy = pin_pos[1] - component_center[1]

        if abs(dx) > abs(dy):
            return 'right' if dx > 0 else 'left'
        else:
            return 'down' if dy > 0 else 'up'

    def add_junction(self, pos: Tuple[float, float]) -> None:
        """Add a junction at position."""
        try:
            self.sch.junctions.add(position=pos)
        except Exception as e:
            print(f"    Warning: Failed to add junction: {e}")

    def wire_all_nets(self, net_info: Dict[str, NetInfo]) -> None:
        """
        Wire all nets using pragmatic rules:
        1. Power nets: power symbol at each pin
        2. Cross-page signals: global label at each pin
        3. 2-pin signals: direct L-wire
        4. 3+ pin signals: net label at each pin (no wires)
        """
        # Group nets by wiring strategy
        power_nets = []
        signal_2pin = []
        signal_multipin = []
        cross_page_nets = []

        for net_name, info in net_info.items():
            if info.local_count == 0:
                continue

            if info.net_type in ('power', 'ground'):
                power_nets.append(info)
            elif info.needs_global:
                cross_page_nets.append(info)
            elif info.local_count == 2:
                signal_2pin.append(info)
            elif info.local_count >= 3:
                signal_multipin.append(info)

        print(f"    Power nets: {len(power_nets)}, Cross-page: {len(cross_page_nets)}, "
              f"2-pin: {len(signal_2pin)}, Multi-pin: {len(signal_multipin)}")

        # 1. Power nets: power symbol at each pin
        for info in power_nets:
            for ref, pin in info.pins_local:
                self._place_power_symbol_at_pin(ref, pin, info.net_name)

        # 2. Cross-page signals: global label at each pin
        for info in cross_page_nets:
            for ref, pin in info.pins_local:
                self._place_label_at_pin(ref, pin, info.net_name, global_label=True)

        # 3. 2-pin signals: labels pointing AWAY from each other (no wires)
        for info in signal_2pin:
            self._label_two_pin_net(info)

        # 4. Multi-pin signals (3+): net label at each pin (cleaner than trunk wiring)
        for info in signal_multipin:
            for ref, pin in info.pins_local:
                self._place_label_at_pin(ref, pin, info.net_name, global_label=False)

    def _place_power_symbol_at_pin(self, ref: str, pin: str, net_name: str) -> None:
        """Place power symbol directly at component pin (no wire stub)."""
        comp_info = self.placed.get(ref)
        if not comp_info:
            return

        # Get KiCad pin number with semantic matching
        comp_data = self.graph.get_component_data(ref)
        lib_id_comp = self.get_lib_id(comp_data) if comp_data else None

        # Get pinlabel for semantic matching
        pinlabels = comp_data.get('pinlabels', []) if comp_data else []
        yaml_pins = comp_data.get('pins', []) if comp_data else []
        pinlabel = None
        if pinlabels and str(pin) in [str(p) for p in yaml_pins]:
            try:
                pin_idx = [str(p) for p in yaml_pins].index(str(pin))
                if pin_idx < len(pinlabels):
                    pinlabel = pinlabels[pin_idx]
            except ValueError:
                pass

        kicad_pin = self.translate_pin(lib_id_comp, pin, pinlabel, pinlabels) if lib_id_comp else str(pin)

        if kicad_pin not in comp_info['pins']:
            return

        pin_pos = comp_info['pins'][kicad_pin]
        comp_pos = comp_info['pos']
        direction = self.get_exit_direction(pin_pos, comp_pos)

        # Determine power symbol and rotation
        # Power symbols have their connection pin at origin (0,0)
        # Rotation determines which way the symbol body extends
        # KiCad rotation: 0=original, 90=CCW, 180=flip, 270=CW
        label_type = self.graph.get_net_label_type(net_name)
        if label_type == 'ground':
            lib_id = 'power:GND'
            # GND symbol extends DOWN at rotation 0
            # We want it to point AWAY from component (same as pin exit direction)
            gnd_rotation_map = {
                'down': 0,     # Extends down (default)
                'up': 180,     # Extends up (flipped)
                'right': 90,   # Extends right (90° CCW rotates down→right)
                'left': 270,   # Extends left (270° CCW rotates down→left)
            }
            rotation = gnd_rotation_map.get(direction, 0)
        else:
            lib_id = self._get_power_symbol(net_name)
            # Power symbol extends UP at rotation 0
            # We want it to point AWAY from component (same as pin exit direction)
            pwr_rotation_map = {
                'up': 0,       # Extends up (default)
                'down': 180,   # Extends down (flipped)
                'left': 90,    # Extends left (90° CCW rotates up→left)
                'right': 270,  # Extends right (270° CCW rotates up→right)
            }
            rotation = pwr_rotation_map.get(direction, 0)

        SmartDrawer._power_ref_counter += 1
        pwr_ref = f"#PWR{SmartDrawer._power_ref_counter:03d}"

        # Place power symbol directly at pin position (no wire stub)
        # The symbol's pin connects at the placement position
        try:
            self.sch.components.add(
                lib_id=lib_id,
                reference=pwr_ref,
                position=pin_pos,  # Direct placement at pin
                rotation=rotation
            )
        except Exception as e:
            print(f"    Note: Power symbol {lib_id} failed, using label for {net_name}")
            # Fallback: draw wire stub and use global label with proper rotation
            label_rotation = LABEL_ROTATION.get(direction, 0)
            wire_end = self.draw_wire_stub(pin_pos, direction, WIRE_STUB)
            self._queue_global_label(wire_end, net_name, label_rotation)

    def _get_power_symbol(self, net_name: str) -> str:
        """Map net name to KiCad power symbol."""
        upper = net_name.upper()
        if '+36V' in upper or '36V' in upper:
            return 'power:+36V'
        elif '+12V' in upper or '12V' in upper:
            return 'power:+12V'
        elif '+5V' in upper or '5V' in upper:
            return 'power:+5V'
        elif '+3.3V' in upper or '+3V3' in upper or '3V3' in upper:
            return 'power:+3V3'
        elif 'VCC' in upper:
            return 'power:VCC'
        elif 'VDD' in upper:
            return 'power:VDD'
        else:
            return 'power:VCC'

    def _place_label_at_pin(self, ref: str, pin: str, net_name: str, global_label: bool = False) -> None:
        """
        Place net label or global label at a component pin.

        Uses unified rotation rule: label points AWAY from component.
        """
        pin_pos = self._get_pin_position(ref, pin)
        if not pin_pos:
            return

        comp_info = self.placed.get(ref)
        if not comp_info:
            return

        comp_pos = comp_info['pos']
        direction = self.get_exit_direction(pin_pos, comp_pos)
        rotation = LABEL_ROTATION.get(direction, 0)

        # Draw short wire stub pointing away from component
        wire_end = self.draw_wire_stub(pin_pos, direction, WIRE_STUB)

        if global_label:
            self._queue_global_label(wire_end, net_name, rotation)
        else:
            # Add net label with proper rotation
            try:
                self.sch.add_label(net_name, wire_end, rotation=rotation)
            except Exception as e:
                print(f"    Warning: Failed to add label {net_name}: {e}")

    def _queue_global_label(self, position: Tuple[float, float], net_name: str,
                            rotation: int = 0) -> None:
        """Queue global label for post-save injection."""
        self._pending_global_labels.append({
            'text': net_name,
            'position': position,
            'shape': 'input',
            'rotation': rotation
        })

    def _label_two_pin_net(self, info: NetInfo) -> None:
        """
        Place labels on 2-pin net with labels pointing AWAY from each other.

        This avoids label overlap when components are adjacent:
        - Pin on left gets label pointing LEFT
        - Pin on right gets label pointing RIGHT
        - If vertically aligned: top→UP, bottom→DOWN
        """
        if len(info.pins_local) != 2:
            return

        (ref1, pin1), (ref2, pin2) = info.pins_local

        # Get pin positions
        pos1 = self._get_pin_position(ref1, pin1)
        pos2 = self._get_pin_position(ref2, pin2)

        if not pos1 or not pos2:
            return

        # Determine directions so labels point AWAY from each other
        dx = pos2[0] - pos1[0]
        dy = pos2[1] - pos1[1]

        if abs(dx) > abs(dy):
            # Horizontal arrangement: labels go left/right
            if dx > 0:
                # pos1 is LEFT of pos2
                dir1, dir2 = 'left', 'right'
            else:
                # pos1 is RIGHT of pos2
                dir1, dir2 = 'right', 'left'
        else:
            # Vertical arrangement: labels go up/down
            if dy > 0:
                # pos1 is ABOVE pos2 (smaller Y = higher on screen in KiCad)
                dir1, dir2 = 'up', 'down'
            else:
                # pos1 is BELOW pos2
                dir1, dir2 = 'down', 'up'

        # Place labels with determined orientations
        rot1 = LABEL_ROTATION.get(dir1, 0)
        rot2 = LABEL_ROTATION.get(dir2, 0)

        wire_end1 = self.draw_wire_stub(pos1, dir1, WIRE_STUB)
        wire_end2 = self.draw_wire_stub(pos2, dir2, WIRE_STUB)

        try:
            self.sch.add_label(info.net_name, wire_end1, rotation=rot1)
            self.sch.add_label(info.net_name, wire_end2, rotation=rot2)
        except Exception as e:
            print(f"    Warning: Failed to add labels for {info.net_name}: {e}")

    def _wire_two_pins(self, info: NetInfo) -> None:
        """Wire two pins with direct or L-shaped wire."""
        if len(info.pins_local) != 2:
            return

        (ref1, pin1), (ref2, pin2) = info.pins_local

        # Get pin positions
        pos1 = self._get_pin_position(ref1, pin1)
        pos2 = self._get_pin_position(ref2, pin2)

        if not pos1 or not pos2:
            return

        # Draw L-shaped wire (horizontal then vertical)
        mid = (pos2[0], pos1[1])
        self.draw_wire(pos1, mid)
        if abs(mid[1] - pos2[1]) > 0.01:
            self.draw_wire(mid, pos2)

    def _get_pin_position(self, ref: str, pin: str) -> Optional[Tuple[float, float]]:
        """Get actual pin position from placed component."""
        comp_info = self.placed.get(ref)
        if not comp_info:
            return None

        comp_data = self.graph.get_component_data(ref)
        lib_id = self.get_lib_id(comp_data) if comp_data else None

        # Get pinlabel for semantic matching
        pinlabels = comp_data.get('pinlabels', []) if comp_data else []
        yaml_pins = comp_data.get('pins', []) if comp_data else []
        pinlabel = None
        if pinlabels and str(pin) in [str(p) for p in yaml_pins]:
            try:
                pin_idx = [str(p) for p in yaml_pins].index(str(pin))
                if pin_idx < len(pinlabels):
                    pinlabel = pinlabels[pin_idx]
            except ValueError:
                pass

        kicad_pin = self.translate_pin(lib_id, pin, pinlabel, pinlabels) if lib_id else str(pin)

        return comp_info['pins'].get(kicad_pin)

    # =========================================================================
    # Main Entry Point
    # =========================================================================

    def draw_section(self, section_refs: List[str],
                     all_sections: Dict[str, List[str]] = None) -> int:
        """
        Draw entire section with smart placement and wiring.

        Args:
            section_refs: Component refs for this section
            all_sections: All sections dict for cross-page detection

        Returns: Number of components placed
        """
        self.section_refs = set(r for r in section_refs if not r.startswith('L_'))
        self.all_sections = all_sections or {}

        if not self.section_refs:
            return 0

        # Phase 1: Analyze nets
        print(f"    Analyzing nets...")
        net_info = self.analyze_nets(self.section_refs)

        # Phase 2: Order components by signal flow
        print(f"    Ordering by signal flow...")
        ordered_refs = self.order_by_signal_flow(self.section_refs)

        # Phase 3: Place components
        print(f"    Placing {len(ordered_refs)} components...")
        self.place_components_in_flow_order(ordered_refs)

        # Phase 4: Wire all nets
        print(f"    Wiring nets...")
        self.wire_all_nets(net_info)

        return len(self.placed)

    def get_pending_global_labels(self) -> List[dict]:
        """Get queued global labels for post-save injection."""
        return self._pending_global_labels


# =============================================================================
# Global Label Injection (workaround for kicad-sch-api bug)
# =============================================================================

def inject_global_labels(file_path: str, global_labels: List[dict]) -> None:
    """
    Inject global labels into saved KiCad schematic file.

    Workaround for kicad-sch-api bug where global_label not serialized on save.
    """
    if not global_labels:
        return

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Build global_label s-expressions
    labels_sexpr = []
    for gl in global_labels:
        gl_uuid = str(uuid.uuid4())
        x, y = gl['position']
        text = gl['text']
        shape = gl.get('shape', 'input')
        rotation = gl.get('rotation', 0)

        labels_sexpr.append(f'''	(global_label "{text}"
		(shape {shape})
		(at {x} {y} {rotation})
		(effects
			(font
				(size 1.27 1.27)
			)
			(justify left)
		)
		(uuid "{gl_uuid}")
		(property "Intersheetrefs" "${{INTERSHEET_REFS}}"
			(at {x + 5} {y} 0)
			(effects
				(font
					(size 1.27 1.27)
				)
				(justify left)
				(hide yes)
			)
		)
	)''')

    # Insert before (sheet_instances or end of file
    insert_point = content.rfind('(sheet_instances')
    if insert_point == -1:
        insert_point = content.rfind(')')

    labels_str = '\n'.join(labels_sexpr)
    new_content = content[:insert_point] + labels_str + '\n' + content[insert_point:]

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(new_content)


# =============================================================================
# Symbol Instances Injection (fixes "?" references in KiCad)
# =============================================================================

def inject_symbol_instances(file_path: str) -> None:
    """
    Inject symbol_instances section into KiCad schematic file.

    This fixes the "?" reference issue when opening sub-schematics from root.
    KiCad needs symbol_instances to map component UUIDs to reference designators.

    Note: This is for standalone schematics. For hierarchical projects,
    use inject_hierarchical_symbol_instances on the root schematic.
    """
    import re

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Check if symbol_instances already exists
    if '(symbol_instances' in content:
        return

    # Find all symbol UUIDs and their references
    # Pattern: (symbol (lib_id "...") (at...) (uuid "UUID") ... (property "Reference" "REF" ...))
    symbol_pattern = re.compile(
        r'\(symbol\s+\(lib_id\s+"[^"]+"\).*?\(uuid\s+"([^"]+)"\).*?\(property\s+"Reference"\s+"([^"]+)"',
        re.DOTALL
    )

    instances = []
    for match in symbol_pattern.finditer(content):
        sym_uuid = match.group(1)
        ref = match.group(2)
        instances.append((sym_uuid, ref))

    if not instances:
        return

    # Build symbol_instances section
    instance_lines = []
    for sym_uuid, ref in instances:
        instance_lines.append(f'''		(path "/{sym_uuid}"
			(reference "{ref}")
			(unit 1)
		)''')

    instances_section = f'''	(symbol_instances
{chr(10).join(instance_lines)}
	)'''

    # Insert before closing paren of file
    insert_point = content.rfind(')')
    if insert_point == -1:
        return

    # Check if there's a sheet_instances section - insert after it
    sheet_instances_end = content.rfind('(sheet_instances')
    if sheet_instances_end != -1:
        depth = 0
        for i in range(sheet_instances_end, len(content)):
            if content[i] == '(':
                depth += 1
            elif content[i] == ')':
                depth -= 1
                if depth == 0:
                    insert_point = i + 1
                    break

    new_content = content[:insert_point] + '\n' + instances_section + '\n' + content[insert_point:]

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(new_content)


def fix_subsheet_instance_paths(sheet_path: str, sheet_uuid: str, project_name: str = None, root_uuid: str = None) -> None:
    """
    Fix instance paths AND project names in a sub-schematic for hierarchical navigation.

    KiCad requires hierarchical paths in format: /root_uuid/sheet_uuid/symbol_uuid
    (per kicad-sch-api set_hierarchy_context documentation)

    Args:
        sheet_path: Path to the sub-schematic file
        sheet_uuid: The UUID of this sheet from the ROOT schematic
        project_name: The MAIN project name (e.g., "triple_electromagnetic_brake_driver")
        root_uuid: The ROOT schematic's UUID (parent of all sheets)
    """
    import re

    with open(sheet_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # Find each symbol block and extract its UUID, then fix its instances
    result = []
    pos = 0

    # Find all symbol blocks
    symbol_start_pattern = re.compile(r'\(symbol\s*\n?\s*\(lib_id')

    while pos < len(content):
        # Find next symbol start
        match = symbol_start_pattern.search(content, pos)
        if not match:
            # No more symbols, append rest of content
            result.append(content[pos:])
            break

        # Append content before this symbol
        result.append(content[pos:match.start()])

        # Find the end of this symbol block by counting parens
        symbol_start = match.start()
        depth = 0
        symbol_end = symbol_start

        for i in range(symbol_start, len(content)):
            if content[i] == '(':
                depth += 1
            elif content[i] == ')':
                depth -= 1
                if depth == 0:
                    symbol_end = i + 1
                    break

        symbol_block = content[symbol_start:symbol_end]

        # Build correct hierarchical path: /root_uuid/sheet_uuid
        # NOTE: Path is the HIERARCHY path only, NOT including symbol UUID!
        # (per kicad-sch-api set_hierarchy_context behavior)
        if root_uuid:
            correct_path = f"/{root_uuid}/{sheet_uuid}"
        else:
            correct_path = f"/{sheet_uuid}"

        # Replace the path in instances block within this symbol
        fixed_block = re.sub(
            r'(\(instances\s*\(project\s*"[^"]*"\s*\(path\s+)"[^"]+"',
            rf'\1"{correct_path}"',
            symbol_block
        )

        # Also replace the project name if provided
        if project_name:
            fixed_block = re.sub(
                r'(\(instances\s*\(project\s+)"[^"]+"',
                rf'\1"{project_name}"',
                fixed_block
            )

        result.append(fixed_block)

        pos = symbol_end

    new_content = ''.join(result)

    with open(sheet_path, 'w', encoding='utf-8') as f:
        f.write(new_content)


def inject_hierarchical_symbol_instances(root_path: str) -> None:
    """
    Inject symbol_instances into root schematic and fix sub-sheet paths.

    KiCad requires:
    1. ROOT schematic to have symbol_instances with hierarchical paths
    2. Sub-schematics to have instance paths in format: /parent_uuid/sheet_uuid/symbol_uuid
    3. Sub-schematics to reference the MAIN project name (not sheet names)
    """
    import re
    from pathlib import Path

    root_dir = Path(root_path).parent
    root_file = Path(root_path)

    # Get the project name from the root schematic filename (without extension)
    project_name = root_file.stem

    with open(root_path, 'r', encoding='utf-8') as f:
        root_content = f.read()

    # Get the ROOT schematic's UUID (parent UUID for all sub-schematics)
    root_uuid_match = re.search(r'^\s*\(uuid\s+"([^"]+)"\)', root_content, re.MULTILINE)
    if not root_uuid_match:
        print("Warning: Could not find root schematic UUID")
        return
    root_uuid = root_uuid_match.group(1)

    # Find all sheet definitions and their UUIDs
    sheet_pattern = re.compile(
        r'\(sheet\s.*?\(uuid\s+"([^"]+)"\).*?\(property\s+"Sheetfile"\s+"([^"]+)"',
        re.DOTALL
    )

    sheets = []
    for match in sheet_pattern.finditer(root_content):
        sheet_uuid = match.group(1)
        sheet_file = match.group(2)
        sheets.append((sheet_uuid, sheet_file))

    if not sheets:
        return

    # Fix instance paths AND project names in each sub-schematic
    # Paths must be: /root_uuid/sheet_uuid/symbol_uuid (per KiCad hierarchy format)
    for sheet_uuid, sheet_file in sheets:
        sheet_path = root_dir / sheet_file
        if sheet_path.exists():
            fix_subsheet_instance_paths(str(sheet_path), sheet_uuid, project_name, root_uuid)

    # Symbol pattern for sub-schematics
    symbol_pattern = re.compile(
        r'\(symbol\s+\(lib_id\s+"[^"]+"\).*?\(uuid\s+"([^"]+)"\).*?\(property\s+"Reference"\s+"([^"]+)"',
        re.DOTALL
    )

    # Collect all symbol instances from all sub-sheets
    all_instances = []

    for sheet_uuid, sheet_file in sheets:
        sheet_path = root_dir / sheet_file
        if not sheet_path.exists():
            continue

        with open(sheet_path, 'r', encoding='utf-8') as f:
            sheet_content = f.read()

        for match in symbol_pattern.finditer(sheet_content):
            sym_uuid = match.group(1)
            ref = match.group(2)
            # Root symbol_instances path includes symbol UUID for uniqueness
            full_path = f"/{root_uuid}/{sheet_uuid}/{sym_uuid}"
            all_instances.append((full_path, ref))

    if not all_instances:
        return

    # Build symbol_instances section
    instance_lines = []
    for path, ref in all_instances:
        instance_lines.append(f'''		(path "{path}"
			(reference "{ref}")
			(unit 1)
		)''')

    instances_section = f'''	(symbol_instances
{chr(10).join(instance_lines)}
	)'''

    # Also need sheet_instances for each sub-sheet
    sheet_instance_lines = ['''		(path "/"
			(page "1")
		)''']

    for i, (sheet_uuid, sheet_file) in enumerate(sheets, start=2):
        sheet_instance_lines.append(f'''		(path "/{sheet_uuid}"
			(page "{i}")
		)''')

    sheet_instances_section = f'''	(sheet_instances
{chr(10).join(sheet_instance_lines)}
	)'''

    # Remove existing sheet_instances and symbol_instances if present
    root_content = re.sub(r'\s*\(sheet_instances[^)]*(\([^)]*\))*\s*\)', '', root_content)
    root_content = re.sub(r'\s*\(symbol_instances[^)]*(\([^)]*\))*\s*\)', '', root_content)

    # Find insertion point (before final closing paren)
    insert_point = root_content.rfind(')')
    if insert_point == -1:
        return

    # Insert both sections
    new_content = (root_content[:insert_point] +
                   sheet_instances_section + '\n' +
                   instances_section + '\n' +
                   root_content[insert_point:])

    with open(root_path, 'w', encoding='utf-8') as f:
        f.write(new_content)


# =============================================================================
# Project Generation
# =============================================================================

def generate_smart_project(yaml_path: str, output_dir: str = None):
    """
    Generate KiCad project with smart placement and wiring.

    Args:
        yaml_path: Path to YAML circuit file
        output_dir: Output directory

    Returns:
        Path to created project folder
    """
    import json
    import kicad_sch_api as ksa
    from pathlib import Path
    from circuit_graph import CircuitGraph
    from section_detector import detect_sections
    from kicad_symbol_index import SymbolResolver

    # Load circuit
    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)

    # Get project name
    project_name = graph.metadata.get('title', Path(yaml_path).stem)
    project_name = project_name.replace(' ', '_').lower()

    # Create output directory
    if output_dir is None:
        output_dir = Path('output') / project_name
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Generating Smart KiCad project: {output_dir}")
    print(f"  Sections: {list(sections.keys())}")

    # Create resolver
    resolver = SymbolResolver()

    def get_lib_id(comp_data):
        return resolver.resolve(comp_data)

    def translate_pin(lib_id, pin, pinlabel=None, all_pinlabels=None):
        return resolver.translate_pin(lib_id, pin, pinlabel, all_pinlabels)

    # Build all_sections map
    all_sections = {name: set(s.refs) for name, s in sections.items()}

    # Generate each section
    sheet_files = []
    for section_name, section in sections.items():
        real_refs = [r for r in section.refs if not r.startswith('L_')]
        if not real_refs:
            continue

        print(f"  Generating: {section_name} ({len(real_refs)} components)")

        sch = ksa.create_schematic(section.title)
        drawer = SmartDrawer(sch, graph, get_lib_id, translate_pin)
        count = drawer.draw_section(section.refs, all_sections)

        # CRITICAL: Set project name to MAIN project, not section title
        # This ensures embedded instances reference the correct project for hierarchical navigation
        sch._parser.project_name = project_name

        sheet_path = output_dir / f"{section_name}.kicad_sch"
        sch.save(str(sheet_path))

        # Inject global labels post-save
        global_labels = drawer.get_pending_global_labels()
        if global_labels:
            print(f"    Injecting {len(global_labels)} global labels...")
            inject_global_labels(str(sheet_path), global_labels)

        # Note: Don't inject symbol_instances into sub-schematics for hierarchical projects
        # The root schematic will have hierarchical symbol_instances

        sheet_files.append((section_name, section.title, sheet_path.name))

    # Create root schematic
    root_sch_path = output_dir / f"{project_name}.kicad_sch"
    _create_root_schematic(root_sch_path, sheet_files, graph.metadata.get('title', project_name))

    # Inject hierarchical symbol instances into root (fixes "?" references)
    print(f"  Injecting hierarchical symbol instances...")
    inject_hierarchical_symbol_instances(str(root_sch_path))

    # Create project file
    project_path = output_dir / f"{project_name}.kicad_pro"
    _create_project_file(project_path, project_name)

    print(f"\nProject created: {output_dir}")
    print(f"  Open in KiCad: {project_path}")

    return str(output_dir)


def _create_root_schematic(path, sheet_files, title):
    """Create root schematic with sheet symbols."""
    root_uuid = str(uuid.uuid4())

    sheets_content = []
    x, y = 30, 30
    SHEET_WIDTH = 40
    SHEET_HEIGHT = 20
    SHEET_SPACING_X = 50
    SHEET_SPACING_Y = 30
    SHEETS_PER_ROW = 3

    for i, (name, section_title, filename) in enumerate(sheet_files):
        sheet_uuid = str(uuid.uuid4())
        sheets_content.append(f'''	(sheet
		(at {x} {y})
		(size {SHEET_WIDTH} {SHEET_HEIGHT})
		(fields_autoplaced yes)
		(stroke
			(width 0.1524)
			(type solid)
		)
		(fill
			(color 0 0 0 0)
		)
		(uuid "{sheet_uuid}")
		(property "Sheetname" "{section_title}"
			(at {x} {y - 2} 0)
			(effects
				(font
					(size 1.27 1.27)
				)
				(justify left bottom)
			)
		)
		(property "Sheetfile" "{filename}"
			(at {x} {y + SHEET_HEIGHT + 2} 0)
			(effects
				(font
					(size 1.27 1.27)
				)
				(justify left top)
			)
		)
	)''')

        if (i + 1) % SHEETS_PER_ROW == 0:
            x = 30
            y += SHEET_HEIGHT + SHEET_SPACING_Y
        else:
            x += SHEET_WIDTH + SHEET_SPACING_X

    sheets_str = '\n'.join(sheets_content)

    content = f'''(kicad_sch
	(version 20250114)
	(generator "smart_drawer")
	(generator_version "1.0")
	(uuid "{root_uuid}")
	(paper "A4")
	(title_block
		(title "{title}")
	)
	(lib_symbols)
{sheets_str}
	(sheet_instances
		(path "/"
			(page "1")
		)
	)
)
'''

    with open(path, 'w') as f:
        f.write(content)


def _create_project_file(path, project_name):
    """Create minimal KiCad project file."""
    import json

    project = {
        "meta": {
            "filename": f"{project_name}.kicad_pro",
            "version": 1
        },
        "schematic": {
            "drawing": {
                "default_line_thickness": 6.0,
                "default_text_size": 50.0,
                "intersheets_ref_prefix": "",
                "intersheets_ref_short": False,
                "intersheets_ref_show": True,
                "intersheets_ref_suffix": "",
                "junction_size_choice": 3,
                "label_size_ratio": 0.375,
                "pin_symbol_size": 25.0,
                "text_offset_ratio": 0.15
            }
        }
    }

    with open(path, 'w') as f:
        json.dump(project, f, indent=2)


# =============================================================================
# CLI
# =============================================================================

if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python smart_drawer.py <yaml_file>              # Generate smart project")
        print("  python smart_drawer.py <yaml_file> --section X  # Test single section")
        print("\nExample:")
        print("  python smart_drawer.py ../examples/brake_driver_dual_channel.yml")
        sys.exit(1)

    yaml_path = sys.argv[1]

    if '--section' in sys.argv:
        # Test single section
        section_name = sys.argv[sys.argv.index('--section') + 1]

        import kicad_sch_api as ksa
        from circuit_graph import CircuitGraph
        from section_detector import detect_sections
        from kicad_symbol_index import SymbolResolver

        resolver = SymbolResolver()

        graph = CircuitGraph.from_file(yaml_path)
        sections = detect_sections(graph)

        if section_name not in sections:
            print(f"Section '{section_name}' not found. Available: {list(sections.keys())}")
            sys.exit(1)

        section = sections[section_name]
        all_sections = {name: set(s.refs) for name, s in sections.items()}

        print(f"Testing section: {section.title}")

        sch = ksa.create_schematic(section.title)
        drawer = SmartDrawer(
            sch, graph,
            lambda c: resolver.resolve(c),
            lambda l, p, pl=None, apl=None: resolver.translate_pin(l, p, pl, apl)
        )
        count = drawer.draw_section(section.refs, all_sections)

        output_path = f"test_smart_{section_name}.kicad_sch"
        sch.save(output_path)

        # Inject global labels
        global_labels = drawer.get_pending_global_labels()
        if global_labels:
            inject_global_labels(output_path, global_labels)

        # Inject symbol_instances to fix "?" references
        inject_symbol_instances(output_path)

        print(f"\nSaved: {output_path} ({count} components)")
    else:
        # Generate full project
        generate_smart_project(yaml_path)
