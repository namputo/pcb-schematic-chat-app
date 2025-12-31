import tempfile
import os
import asyncio
from pathlib import Path
import base64
import yaml
from typing import Dict, List, Optional, Tuple
from models.schemas import CircuitResponse, DiagramFormat

try:
    import schemdraw
    import schemdraw.elements as elm
    SCHEMDRAW_AVAILABLE = True
except ImportError:
    SCHEMDRAW_AVAILABLE = False
    print("Warning: schemdraw not available. Install with: pip install schemdraw")


class SchemdrawService:
    """Service for generating circuit diagrams from YAML using schemdraw"""

    def __init__(self):
        if not SCHEMDRAW_AVAILABLE:
            raise ImportError("schemdraw is required. Install with: pip install schemdraw")
        self.temp_dir = tempfile.mkdtemp()

    async def generate_diagram(self, yaml_content: str, format: DiagramFormat = DiagramFormat.SVG) -> CircuitResponse:
        """Generate circuit diagram from YAML content"""
        try:
            # Parse YAML
            circuit_data = yaml.safe_load(yaml_content)

            if not circuit_data:
                return CircuitResponse(
                    success=False,
                    error="Empty or invalid YAML content",
                    format=format
                )

            # Validate required sections
            if 'components' not in circuit_data:
                return CircuitResponse(
                    success=False,
                    error="YAML must contain 'components' section",
                    format=format
                )

            # Generate circuit diagram
            diagram, bom_data = await self._create_circuit_diagram(circuit_data)

            if diagram is None:
                return CircuitResponse(
                    success=False,
                    error="Failed to create circuit diagram",
                    format=format
                )

            # Save diagram to file
            diagram_data = await self._save_diagram(diagram, format)

            return CircuitResponse(
                success=True,
                diagram_data=diagram_data,
                bom_data=bom_data,
                format=format
            )

        except yaml.YAMLError as e:
            return CircuitResponse(
                success=False,
                error=f"YAML parsing error: {str(e)}",
                format=format
            )
        except Exception as e:
            return CircuitResponse(
                success=False,
                error=f"Error generating diagram: {str(e)}",
                format=format
            )

    async def _create_circuit_diagram(self, circuit_data: Dict) -> Tuple[Optional[schemdraw.Drawing], Optional[str]]:
        """Create schemdraw circuit diagram from parsed YAML"""
        try:
            # Create drawing
            with schemdraw.Drawing() as d:
                # Configure drawing
                d.config(fontsize=12, font='sans-serif')

                components = circuit_data.get('components', {})
                nets = circuit_data.get('nets', {})
                metadata = circuit_data.get('metadata', {})

                # Add title if present
                if 'title' in metadata:
                    d.add(elm.Label().label(metadata['title']).at((0, 0.5)))

                # Track component positions for connections
                component_elements = {}
                current_y = 0

                # Create components
                for ref_designator, comp_data in components.items():
                    element = self._create_component(d, ref_designator, comp_data, current_y)
                    if element:
                        component_elements[ref_designator] = element
                        current_y -= 2  # Move down for next component

                # Note: schemdraw connections are handled during component creation
                # For now, we're creating a simple vertical layout

                # Generate BOM
                bom_data = self._generate_bom(components)

                return d, bom_data

        except Exception as e:
            print(f"Error creating circuit diagram: {str(e)}")
            return None, None

    def _create_component(self, d: schemdraw.Drawing, ref: str, comp_data: Dict, y_pos: float):
        """Create a component element in schemdraw"""
        comp_type = comp_data.get('type', '').lower()
        value = comp_data.get('value', '')
        label = f"{ref}\n{value}" if value else ref

        # Map component types to schemdraw elements
        component_map = {
            'resistor': elm.Resistor,
            'capacitor': elm.Capacitor,
            'inductor': elm.Inductor,
            'diode': elm.Diode,
            'led': elm.LED,
            'voltage_source': elm.SourceV,
            'current_source': elm.SourceI,
            'ground': elm.Ground,
            'battery': elm.Battery,
            'fuse': elm.Fuse,
            'switch': elm.Switch,
        }

        # Special handling for different component types
        if comp_type in component_map:
            ElementClass = component_map[comp_type]
            if comp_type == 'ground':
                element = d.add(ElementClass())
            else:
                element = d.add(ElementClass().label(label))
            return element

        elif comp_type == 'transistor':
            # BJT transistor
            element = d.add(elm.BjtNpn().label(label))
            return element

        elif comp_type == 'ic':
            # For ICs, use a box with labels
            pins = comp_data.get('pins', [])
            description = comp_data.get('description', '')
            box_label = f"{ref}\n{description}" if description else ref
            element = d.add(elm.Ic(pins=len(pins)).label(box_label))
            return element

        elif comp_type == 'connector':
            # Connector/header
            pins = comp_data.get('pins', [])
            element = d.add(elm.Header(rows=len(pins)).label(label))
            return element

        else:
            # Default: create a generic box
            element = d.add(elm.Gap().label(label))
            return element

    def _generate_bom(self, components: Dict) -> str:
        """Generate Bill of Materials from components"""
        bom_lines = ["Reference\tType\tValue\tDescription\tFootprint\tManufacturer PN"]

        for ref, comp_data in components.items():
            comp_type = comp_data.get('type', '')
            value = comp_data.get('value', '')
            description = comp_data.get('description', '')
            footprint = comp_data.get('footprint', '')
            manufacturer_pn = comp_data.get('manufacturer_pn', '')

            bom_lines.append(f"{ref}\t{comp_type}\t{value}\t{description}\t{footprint}\t{manufacturer_pn}")

        return "\n".join(bom_lines)

    async def _save_diagram(self, diagram: schemdraw.Drawing, format: DiagramFormat) -> str:
        """Save schemdraw diagram to file and return data"""
        try:
            # Create temporary file
            with tempfile.NamedTemporaryFile(mode='w', suffix=f'.{format.value}', delete=False) as f:
                temp_file = f.name

            # Save diagram
            if format == DiagramFormat.SVG:
                diagram.save(temp_file, transparent=True)
                with open(temp_file, 'r') as f:
                    data = f.read()

            elif format == DiagramFormat.PNG:
                diagram.save(temp_file, transparent=True, dpi=300)
                with open(temp_file, 'rb') as f:
                    data = base64.b64encode(f.read()).decode()

            else:  # HTML - convert SVG to HTML
                svg_file = temp_file.replace('.html', '.svg')
                diagram.save(svg_file, transparent=True)
                with open(svg_file, 'r') as f:
                    svg_content = f.read()
                data = f"""<!DOCTYPE html>
<html>
<head>
    <title>Circuit Diagram</title>
    <style>
        body {{ margin: 0; padding: 20px; font-family: sans-serif; }}
        .diagram {{ max-width: 100%; height: auto; }}
    </style>
</head>
<body>
    <h1>Circuit Diagram</h1>
    <div class="diagram">
        {svg_content}
    </div>
</body>
</html>"""
                os.remove(svg_file)

            # Cleanup
            if os.path.exists(temp_file):
                os.remove(temp_file)

            return data

        except Exception as e:
            print(f"Error saving diagram: {str(e)}")
            return ""

    def validate_yaml(self, yaml_content: str) -> Tuple[bool, Optional[str]]:
        """Validate YAML structure"""
        try:
            circuit_data = yaml.safe_load(yaml_content)

            if not circuit_data:
                return False, "Empty YAML content"

            if 'components' not in circuit_data:
                return False, "Missing 'components' section"

            components = circuit_data.get('components', {})
            if not components:
                return False, "No components defined"

            # Validate component structure
            for ref, comp_data in components.items():
                if 'type' not in comp_data:
                    return False, f"Component '{ref}' missing 'type' field"

            # Validate nets if present
            if 'nets' in circuit_data:
                nets = circuit_data['nets']
                for net_name, net_data in nets.items():
                    if 'connections' not in net_data:
                        return False, f"Net '{net_name}' missing 'connections' field"

                    # Validate connection references
                    for connection in net_data['connections']:
                        if '.' in connection:
                            comp_ref = connection.split('.')[0]
                            if comp_ref not in components:
                                return False, f"Unknown component '{comp_ref}' in net '{net_name}'"

            return True, None

        except yaml.YAMLError as e:
            return False, f"YAML syntax error: {str(e)}"
        except Exception as e:
            return False, f"Validation error: {str(e)}"
