#!/usr/bin/env python3
"""
Incremental Drawer for KiCad Schematics

Wire-first sequential drawing approach:
1. Place component → get actual pin positions
2. Draw wires exiting pins (orthogonal, away from component)
3. Next component placed at wire endpoint
4. Repeat in breadth-first order (creates columns)

Usage:
    from incremental_drawer import IncrementalDrawer

    drawer = IncrementalDrawer(sch, graph, components_data)
    drawer.draw_section(section_refs)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Tuple, Optional, Union
from circuit_graph import CircuitGraph


def to_tuple(pos) -> Tuple[float, float]:
    """Convert Point object or tuple to tuple."""
    if hasattr(pos, 'x') and hasattr(pos, 'y'):
        return (pos.x, pos.y)
    return tuple(pos)


# Layout constants (in mm)
GRID = 2.54              # KiCad grid unit
START_X = 30.0           # Left margin
START_Y = 40.0           # Top margin
COLUMN_SPACING = 40.0    # Horizontal spacing between columns
ROW_SPACING = 25.0       # Vertical spacing between components
WIRE_LENGTH = 15.0       # Length of exit wires
LABEL_STUB = 5.0         # Short wire stub for labels
LABEL_OFFSET = 2.0       # Offset from wire end to label


@dataclass
class PendingWire:
    """A wire waiting for a component to connect."""
    net_name: str
    endpoint: Tuple[float, float]
    direction: str  # 'up', 'down', 'left', 'right'
    from_ref: str
    from_pin: str
    target_refs: List[str]


class IncrementalDrawer:
    """
    Draws schematic incrementally, one component at a time.

    Uses breadth-first traversal to create natural column layout.
    """

    # Class-level counter for power symbol references
    _power_ref_counter = 0

    def __init__(self, sch, graph: CircuitGraph, lib_id_func, translate_pin_func):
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

        # Tracking state
        self.placed: Dict[str, dict] = {}  # ref -> {'pos': (x,y), 'pins': {pin: (x,y)}}
        self.pending_wires: List[PendingWire] = []
        self.remaining: Set[str] = set()
        self.section_refs: Set[str] = set()

        # Layout state
        self.current_column_x = START_X
        self.current_row_y = START_Y

        # Reset power ref counter for each new drawer
        IncrementalDrawer._power_ref_counter = 0

    def place_component(self, ref: str, position: Tuple[float, float]) -> bool:
        """
        Place a component and record its actual pin positions.

        Returns True if successful.
        """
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
                footprint=footprint
            )

            # Get actual pin positions
            pins = {}
            for pin_info in self.sch.list_component_pins(ref):
                pin_num = pin_info[0] if isinstance(pin_info, tuple) else pin_info.number
                pin_pos = self.sch.get_component_pin_position(ref, str(pin_num))
                pins[str(pin_num)] = to_tuple(pin_pos)

            self.placed[ref] = {
                'pos': position,
                'pins': pins
            }

            # Add hidden properties using add_property with hidden=True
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

    def get_exit_direction(self, pin_pos: Tuple[float, float],
                           component_center: Tuple[float, float]) -> str:
        """Determine wire exit direction (away from component center)."""
        dx = pin_pos[0] - component_center[0]
        dy = pin_pos[1] - component_center[1]

        # Choose dominant direction
        if abs(dx) > abs(dy):
            return 'right' if dx > 0 else 'left'
        else:
            return 'down' if dy > 0 else 'up'

    def draw_wire(self, start: Tuple[float, float],
                  end: Tuple[float, float]) -> bool:
        """Draw a wire segment."""
        try:
            self.sch.wires.add(start=start, end=end)
            return True
        except Exception as e:
            print(f"    Warning: Failed to draw wire: {e}")
            return False

    def draw_exit_wire(self, pin_pos: Tuple[float, float],
                       direction: str, length: float = WIRE_LENGTH) -> Tuple[float, float]:
        """Draw orthogonal wire exiting pin, return endpoint."""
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

    def draw_l_wire(self, start: Tuple[float, float],
                    end: Tuple[float, float]) -> None:
        """Draw L-shaped orthogonal wire between two points."""
        # Horizontal first, then vertical
        mid = (end[0], start[1])
        self.draw_wire(start, mid)
        if abs(mid[1] - end[1]) > 0.01:  # Only if vertical segment needed
            self.draw_wire(mid, end)

    def add_label_with_wire(self, pin_pos: Tuple[float, float],
                            direction: str, net_name: str) -> None:
        """Add label connected via short wire stub."""
        # Draw short wire stub
        wire_end = self.draw_exit_wire(pin_pos, direction, LABEL_STUB)

        # Calculate label position (offset from wire end)
        if direction == 'right':
            label_pos = (wire_end[0] + LABEL_OFFSET, wire_end[1])
            rotation = 0
        elif direction == 'left':
            label_pos = (wire_end[0] - LABEL_OFFSET, wire_end[1])
            rotation = 0
        elif direction == 'down':
            label_pos = (wire_end[0], wire_end[1] + LABEL_OFFSET)
            rotation = 270
        else:  # up
            label_pos = (wire_end[0], wire_end[1] - LABEL_OFFSET)
            rotation = 90

        # Add label
        try:
            self.sch.add_label(net_name, position=label_pos)
        except Exception as e:
            print(f"    Warning: Failed to add label {net_name}: {e}")

    def add_power_or_label(self, pin_pos: Tuple[float, float],
                           direction: str, net_name: str) -> None:
        """Place appropriate symbol: power symbol, global label, or net label."""
        label_type = self.graph.get_net_label_type(net_name)

        if label_type == 'ground':
            self._place_power_symbol(pin_pos, direction, 'power:GND', net_name)
        elif label_type == 'power':
            symbol = self._get_power_symbol(net_name)
            self._place_power_symbol(pin_pos, direction, symbol, net_name)
        else:
            # Signal - use global label for cross-sheet connectivity
            self._place_global_label(pin_pos, direction, net_name)

    def _get_power_symbol(self, net_name: str) -> str:
        """Map net name to KiCad power symbol."""
        upper = net_name.upper()
        # Direct mappings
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

    def _place_power_symbol(self, pin_pos: Tuple[float, float],
                            direction: str, lib_id: str, net_name: str) -> None:
        """Place a power symbol near pin with correct rotation."""
        offset = 5.0  # mm from pin

        # Calculate position and rotation based on wire direction
        if direction == 'down':
            pos = (pin_pos[0], pin_pos[1] + offset)
            rotation = 0
        elif direction == 'up':
            pos = (pin_pos[0], pin_pos[1] - offset)
            rotation = 180
        elif direction == 'left':
            pos = (pin_pos[0] - offset, pin_pos[1])
            rotation = 90
        else:  # right
            pos = (pin_pos[0] + offset, pin_pos[1])
            rotation = 270

        # Draw wire stub to power symbol
        self.draw_wire(pin_pos, pos)

        # Generate unique power reference
        IncrementalDrawer._power_ref_counter += 1
        pwr_ref = f"#PWR{IncrementalDrawer._power_ref_counter:03d}"

        # Add power symbol with unique reference
        try:
            self.sch.components.add(
                lib_id=lib_id,
                reference=pwr_ref,
                position=pos,
                rotation=rotation
            )
        except Exception as e:
            # Fallback: use global label if power symbol fails
            print(f"    Note: Power symbol {lib_id} not found, using global label for {net_name}")
            self._place_global_label(pin_pos, direction, net_name)

    def _place_global_label(self, pin_pos: Tuple[float, float],
                            direction: str, net_name: str) -> None:
        """Place a label for cross-sheet connectivity."""
        wire_end = self.draw_exit_wire(pin_pos, direction, LABEL_STUB)

        # Note: Using regular labels for now due to kicad-sch-api bug
        # where global_label data is not serialized to file.
        # Regular labels work and user can promote to global in KiCad if needed.
        try:
            self.sch.add_label(net_name, position=wire_end)
        except Exception as e:
            print(f"    Warning: Failed to add label {net_name}: {e}")

    def get_targets_in_section(self, net_name: str) -> List[str]:
        """Get components in this section that connect to this net."""
        all_components = self.graph.get_components_in_net(net_name)
        return [ref for ref in all_components if ref in self.section_refs]

    def process_component_pins(self, ref: str, exclude_pin: str = None) -> None:
        """
        Process all pins of a placed component.
        Creates pending wires for local signals, labels for power/cross-sheet.
        """
        comp_info = self.placed[ref]
        comp_pos = comp_info['pos']

        for pin, net_name in self.graph.get_pins_for_component(ref):
            if pin == exclude_pin:
                continue

            pin_str = str(pin)
            # Translate pin number for KiCad
            comp_data = self.graph.get_component_data(ref)
            lib_id = self.get_lib_id(comp_data) if comp_data else None
            kicad_pin = self.translate_pin(lib_id, pin) if lib_id else pin_str

            if kicad_pin not in comp_info['pins']:
                continue

            pin_pos = comp_info['pins'][kicad_pin]
            direction = self.get_exit_direction(pin_pos, comp_pos)

            # Decide: wire or label?
            if self.graph.is_power_net(net_name):
                # Power/GND: label with wire stub
                self.add_label_with_wire(pin_pos, direction, net_name)
                continue

            # Get targets in this section
            targets = self.get_targets_in_section(net_name)
            unplaced = [t for t in targets if t in self.remaining and t != ref]

            if not unplaced:
                # All targets placed or external: add label
                self.add_label_with_wire(pin_pos, direction, net_name)
                continue

            # Local signal with unplaced targets: draw wire and track
            wire_end = self.draw_exit_wire(pin_pos, direction, WIRE_LENGTH)
            self.pending_wires.append(PendingWire(
                net_name=net_name,
                endpoint=wire_end,
                direction=direction,
                from_ref=ref,
                from_pin=pin_str,
                target_refs=unplaced
            ))

    def find_starting_component(self) -> Optional[str]:
        """Find the best component to start with (usually an input connector)."""
        # Prefer connectors (input signals)
        for ref in self.remaining:
            comp_data = self.graph.get_component_data(ref)
            if comp_data and comp_data.get('type') == 'connector':
                return ref

        # Otherwise, pick component with most connections
        best_ref = None
        best_connections = -1
        for ref in self.remaining:
            connections = self.graph.get_connection_degree(ref)
            if connections > best_connections:
                best_connections = connections
                best_ref = ref

        return best_ref

    def calculate_aligned_position(self, target_pin: str, wire_end: Tuple[float, float],
                                    direction: str, ref: str) -> Tuple[float, float]:
        """
        Calculate position for component so its pin aligns with wire endpoint.
        This is approximate - actual pin offset depends on symbol.
        """
        # Estimate pin offset from component center (typical for passives)
        PIN_OFFSET = 3.81  # Typical offset for 2-pin components

        if direction == 'right':
            # Wire goes right, so component's left pin should meet it
            return (wire_end[0] + PIN_OFFSET, wire_end[1])
        elif direction == 'left':
            return (wire_end[0] - PIN_OFFSET, wire_end[1])
        elif direction == 'down':
            return (wire_end[0], wire_end[1] + PIN_OFFSET)
        else:  # up
            return (wire_end[0], wire_end[1] - PIN_OFFSET)

    def connect_pin_to_wire(self, ref: str, pin: str, wire_end: Tuple[float, float]) -> None:
        """Connect a component's pin to an existing wire endpoint."""
        comp_info = self.placed.get(ref)
        if not comp_info:
            return

        # Get actual pin position
        comp_data = self.graph.get_component_data(ref)
        lib_id = self.get_lib_id(comp_data) if comp_data else None
        kicad_pin = self.translate_pin(lib_id, pin) if lib_id else pin

        if kicad_pin not in comp_info['pins']:
            return

        pin_pos = comp_info['pins'][kicad_pin]

        # Draw L-shaped wire from wire_end to pin
        self.draw_l_wire(wire_end, pin_pos)

    def draw_section(self, section_refs: List[str], skip_wires: bool = False) -> int:
        """
        Draw entire section using breadth-first wire-first approach.

        Args:
            section_refs: List of component references to place
            skip_wires: If True, only place components (no wires or labels)

        Returns number of components placed.
        """
        self.section_refs = set(section_refs)
        self.remaining = set(section_refs)
        self.placed = {}
        self.pending_wires = []
        self.current_column_x = START_X
        self.current_row_y = START_Y

        if not self.remaining:
            return 0

        # === COMPONENTS ONLY MODE ===
        if skip_wires:
            return self._place_components_only(section_refs)

        # === LAYER 0: Place starting component ===
        first_ref = self.find_starting_component()
        if not first_ref:
            return 0

        print(f"    Starting with: {first_ref}")
        if not self.place_component(first_ref, (self.current_column_x, self.current_row_y)):
            return 0

        self.remaining.remove(first_ref)
        self.process_component_pins(first_ref)

        # === LAYERS 1..N: Process pending wires ===
        layer = 1
        max_layers = len(self.section_refs) + 5  # Reasonable limit
        while self.remaining and self.pending_wires and layer < max_layers:
            print(f"    Layer {layer}: {len(self.pending_wires)} pending wires, {len(self.remaining)} remaining")

            # Move to next column
            self.current_column_x += COLUMN_SPACING
            self.current_row_y = START_Y

            # Sort pending by Y position for orderly placement
            self.pending_wires.sort(key=lambda w: w.endpoint[1])

            next_layer_wires = []
            placed_this_layer = set()

            for pending in self.pending_wires:
                # Find a target that's still remaining
                target_ref = None
                for t in pending.target_refs:
                    if t in self.remaining:
                        target_ref = t
                        break

                if not target_ref:
                    # All targets placed, convert to label
                    # (wire already drawn, add label at endpoint)
                    try:
                        self.sch.add_label(pending.net_name, position=pending.endpoint)
                    except:
                        pass
                    continue

                if target_ref in placed_this_layer:
                    # Already placed this layer, just connect
                    self.connect_pin_to_wire(target_ref,
                                             self.get_connecting_pin(target_ref, pending.net_name),
                                             pending.endpoint)
                    continue

                # Calculate position aligned with wire
                target_pin = self.get_connecting_pin(target_ref, pending.net_name)
                pos = (self.current_column_x, self.current_row_y)

                # Place component
                if self.place_component(target_ref, pos):
                    self.remaining.remove(target_ref)
                    placed_this_layer.add(target_ref)

                    # Connect to wire
                    self.connect_pin_to_wire(target_ref, target_pin, pending.endpoint)

                    # Process this component's other pins
                    self.process_component_pins(target_ref, exclude_pin=target_pin)

                    self.current_row_y += ROW_SPACING

            # Collect new pending wires for next layer
            self.pending_wires = [pw for pw in self.pending_wires
                                  if any(t in self.remaining for t in pw.target_refs)]

            layer += 1

        # === Handle orphan components ===
        if self.remaining:
            print(f"    Orphans: {self.remaining}")
            self.current_column_x += COLUMN_SPACING
            self.current_row_y = START_Y

            for ref in list(self.remaining):
                if self.place_component(ref, (self.current_column_x, self.current_row_y)):
                    self.remaining.remove(ref)
                    # All pins get labels (no wire connections)
                    self.process_component_pins(ref)
                    self.current_row_y += ROW_SPACING

        return len(self.placed)

    def _place_components_only(self, section_refs: List[str]) -> int:
        """
        Place components in a grid layout with power symbols and global labels.
        Power pins get power symbols (GND, +12V, etc.).
        Signal pins get global labels (for cross-sheet connectivity).
        """
        # Filter out label refs
        real_refs = [r for r in section_refs if not r.startswith('L_')]

        # Place in grid: 4 components per row
        COMPONENTS_PER_ROW = 4
        x = START_X
        y = START_Y

        for i, ref in enumerate(real_refs):
            if self.place_component(ref, (x, y)):
                self.remaining.discard(ref)

                # Add power symbols and global labels at pins
                self._add_pin_labels(ref)

            # Move to next position
            if (i + 1) % COMPONENTS_PER_ROW == 0:
                # New row
                x = START_X
                y += ROW_SPACING
            else:
                # Next column
                x += COLUMN_SPACING

        return len(self.placed)

    def _add_pin_labels(self, ref: str) -> None:
        """Add power symbols or global labels to all pins of a component."""
        comp_info = self.placed.get(ref)
        if not comp_info:
            return

        comp_pos = comp_info['pos']

        for pin, net_name in self.graph.get_pins_for_component(ref):
            pin_str = str(pin)

            # Translate pin for KiCad
            comp_data = self.graph.get_component_data(ref)
            lib_id = self.get_lib_id(comp_data) if comp_data else None
            kicad_pin = self.translate_pin(lib_id, pin) if lib_id else pin_str

            if kicad_pin not in comp_info['pins']:
                continue

            pin_pos = comp_info['pins'][kicad_pin]
            direction = self.get_exit_direction(pin_pos, comp_pos)

            # Add power symbol or global label
            self.add_power_or_label(pin_pos, direction, net_name)

    def get_connecting_pin(self, ref: str, net_name: str) -> str:
        """Get the pin of ref that connects to net_name."""
        for pin, net in self.graph.get_pins_for_component(ref):
            if net == net_name:
                return str(pin)
        return "1"  # Fallback


# =============================================================================
# Project Generation
# =============================================================================

def generate_project(yaml_path: str, output_dir: str = None, skip_wires: bool = True):
    """
    Generate a complete KiCad project from YAML circuit definition.

    Args:
        yaml_path: Path to YAML circuit file
        output_dir: Output directory (default: output/<project_name>/)
        skip_wires: If True, only place components (user wires manually)

    Returns:
        Path to created project folder
    """
    import os
    import json
    import kicad_sch_api as ksa
    from pathlib import Path
    from circuit_graph import CircuitGraph
    from section_detector import detect_sections
    from kicad_symbol_index import SymbolResolver

    # Load circuit
    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)

    # Get project name from YAML metadata or filename
    project_name = graph.metadata.get('title', Path(yaml_path).stem)
    project_name = project_name.replace(' ', '_').lower()

    # Create output directory
    if output_dir is None:
        output_dir = Path('output') / project_name
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Generating KiCad project: {output_dir}")
    print(f"  Sections: {list(sections.keys())}")

    # Create resolver
    resolver = SymbolResolver()

    def get_lib_id(comp_data):
        return resolver.resolve(comp_data)

    def translate_pin(lib_id, pin):
        return resolver.translate_pin(lib_id, pin)

    # Generate each section as a separate schematic sheet
    sheet_files = []
    for section_name, section in sections.items():
        real_refs = [r for r in section.refs if not r.startswith('L_')]
        if not real_refs:
            continue

        print(f"  Generating: {section_name} ({len(real_refs)} components)")

        sch = ksa.create_schematic(section.title)
        drawer = IncrementalDrawer(sch, graph, get_lib_id, translate_pin)
        count = drawer.draw_section(section.refs, skip_wires=skip_wires)

        sheet_path = output_dir / f"{section_name}.kicad_sch"
        sch.save(str(sheet_path))
        sheet_files.append((section_name, section.title, sheet_path.name))

    # Create root schematic with sheet references
    root_sch_path = output_dir / f"{project_name}.kicad_sch"
    _create_root_schematic(root_sch_path, sheet_files, graph.metadata.get('title', project_name))

    # Create project file
    project_path = output_dir / f"{project_name}.kicad_pro"
    _create_project_file(project_path, project_name)

    # Generate wiring guide
    wiring_guide_path = output_dir / "WIRING_GUIDE.md"
    generate_wiring_guide(yaml_path, str(wiring_guide_path))

    print(f"\nProject created: {output_dir}")
    print(f"  Open in KiCad: {project_path}")
    print(f"  Wiring guide: {wiring_guide_path}")

    return str(output_dir)


def _create_root_schematic(path, sheet_files, title):
    """Create root schematic with sheet symbols for each section."""
    import uuid

    root_uuid = str(uuid.uuid4())

    # Build sheet entries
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

        # Move to next position
        if (i + 1) % SHEETS_PER_ROW == 0:
            x = 30
            y += SHEET_HEIGHT + SHEET_SPACING_Y
        else:
            x += SHEET_WIDTH + SHEET_SPACING_X

    sheets_str = '\n'.join(sheets_content)

    content = f'''(kicad_sch
	(version 20250114)
	(generator "yaml_to_kicad")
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
                "intersheets_ref_show": False,
                "intersheets_ref_suffix": "",
                "junction_size_choice": 3,
                "label_size_ratio": 0.375,
                "operating_point_overlay_i_precision": 3,
                "operating_point_overlay_i_range": "~A",
                "operating_point_overlay_v_precision": 3,
                "operating_point_overlay_v_range": "~V",
                "pin_symbol_size": 25.0,
                "text_offset_ratio": 0.15
            },
            "page_layout_descr_file": ""
        }
    }

    with open(path, 'w') as f:
        json.dump(project, f, indent=2)


def generate_wiring_guide(yaml_path: str, output_path: str = None) -> str:
    """
    Generate a wiring guide markdown file from YAML circuit definition.

    Args:
        yaml_path: Path to YAML circuit file
        output_path: Output file path (default: WIRING_GUIDE.md in same dir as yaml)

    Returns:
        The wiring guide content as string
    """
    from pathlib import Path
    from circuit_graph import CircuitGraph
    from section_detector import detect_sections

    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)

    lines = ["# WIRING GUIDE", ""]
    lines.append("Use this to manually wire components in KiCad.")
    lines.append("Power symbols (GND, +12V, etc.) are auto-placed at power pins.")
    lines.append("Signal nets shown below need manual wiring.")
    lines.append("")

    for section_name, section in sections.items():
        real_refs = [r for r in section.refs if not r.startswith('L_')]
        if not real_refs:
            continue

        lines.append(f"## {section.title}")
        lines.append("")

        # Collect signal nets (non-power) that need manual wiring
        signal_nets = {}  # net_name -> [(ref, pin), ...]

        for ref in real_refs:
            for pin, net_name in graph.get_pins_for_component(ref):
                label_type = graph.get_net_label_type(net_name)
                if label_type == 'signal':
                    if net_name not in signal_nets:
                        signal_nets[net_name] = []
                    signal_nets[net_name].append(f"{ref}.{pin}")

        if signal_nets:
            lines.append("### Signal Connections (wire these)")
            lines.append("")

            for net_name, pins in sorted(signal_nets.items()):
                if len(pins) >= 2:  # Only show nets with 2+ connections
                    lines.append(f"**{net_name}:**")
                    for i, pin in enumerate(pins):
                        prefix = "└──" if i == len(pins) - 1 else "├──"
                        lines.append(f"  {prefix} {pin}")
                    lines.append("")
        else:
            lines.append("_No signal connections in this section._")
            lines.append("")

    guide = '\n'.join(lines)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(guide)

    return guide


# =============================================================================
# CLI
# =============================================================================

if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage:")
        print("  python incremental_drawer.py <yaml_file> --project    # Generate full project (components only)")
        print("  python incremental_drawer.py <yaml_file> [section]    # Test single section with wires")
        print("\nExamples:")
        print("  python incremental_drawer.py circuit.yml --project")
        print("  python incremental_drawer.py circuit.yml channel1")
        sys.exit(1)

    yaml_path = sys.argv[1]

    # Check for --project flag
    if '--project' in sys.argv:
        # Generate full project with all sections (components only)
        generate_project(yaml_path, skip_wires=True)
    else:
        # Original test mode: single section with wires
        import kicad_sch_api as ksa
        from circuit_graph import CircuitGraph
        from section_detector import detect_sections
        from kicad_symbol_index import SymbolResolver

        resolver = SymbolResolver()

        def get_lib_id(comp_data):
            return resolver.resolve(comp_data)

        def translate_pin(lib_id, pin):
            return resolver.translate_pin(lib_id, pin)

        target_section = sys.argv[2] if len(sys.argv) > 2 else None

        print(f"Loading: {yaml_path}")

        graph = CircuitGraph.from_file(yaml_path)
        sections = detect_sections(graph)

        print(f"\nAvailable sections:")
        for name, section in sections.items():
            real_refs = [r for r in section.refs if not r.startswith('L_')]
            print(f"  {name}: {section.title} ({len(real_refs)} components)")

        if target_section:
            if target_section not in sections:
                print(f"\nError: Section '{target_section}' not found")
                sys.exit(1)
            section = sections[target_section]
        else:
            # Default to first section with multiple components
            for name, section in sections.items():
                real_refs = [r for r in section.refs if not r.startswith('L_')]
                if len(real_refs) >= 2:
                    target_section = name
                    break
            if not target_section:
                target_section = list(sections.keys())[0]
            section = sections[target_section]

        print(f"\nDrawing section: {section.title}")
        real_refs = [r for r in section.refs if not r.startswith('L_')]
        print(f"  Components: {real_refs}")

        sch = ksa.create_schematic(section.title)
        drawer = IncrementalDrawer(sch, graph, get_lib_id, translate_pin)
        count = drawer.draw_section(section.refs, skip_wires=False)

        output_path = f"test_{target_section}.kicad_sch"
        sch.save(output_path)
        print(f"\nSaved: {output_path} ({count} components)")
        print("Open in KiCad to verify!")
