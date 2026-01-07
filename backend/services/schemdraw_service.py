import tempfile
import os
import asyncio
from pathlib import Path
import base64
import yaml
from typing import Dict, List, Optional, Tuple, TYPE_CHECKING, Any
from models.schemas import CircuitResponse, DiagramFormat

try:
    import schemdraw
    import schemdraw.elements as elm
    SCHEMDRAW_AVAILABLE = True
except ImportError:
    SCHEMDRAW_AVAILABLE = False
    schemdraw = None
    elm = None
    print("Warning: schemdraw not available. Install with: pip install schemdraw")


class SchemdrawService:
    """Service for generating circuit diagrams from YAML using schemdraw"""

    def __init__(self):
        if not SCHEMDRAW_AVAILABLE:
            raise ImportError("schemdraw is required. Install with: pip install schemdraw")
        self.temp_dir = tempfile.mkdtemp()

    async def _generate_component_images(self, components: Dict) -> Dict[str, str]:
        """
        Generate schemdraw images for all regular components (not labels).

        Returns: dict mapping component ref → PNG file path
        """
        image_paths = {}
        print(f"DEBUG: Generating images for {len(components)} components")

        for ref, comp_data in components.items():
            comp_type = comp_data.get('type', '').lower()
            value = comp_data.get('value', '')

            # Skip labels - they're handled separately in DOT generation
            if comp_type == 'label':
                print(f"DEBUG: Skipping label component: {ref}")
                continue

            print(f"DEBUG: Creating image for {ref} (type: {comp_type}, value: {value})")

            # Create schemdraw drawing for this component with matplotlib backend
            d = schemdraw.Drawing(show=False, backend='matplotlib')
            d.config(fontsize=10, font='sans-serif')

            # Map component type to schemdraw element
            if comp_type == 'battery':
                d += elm.Battery().label(f"{ref}\n{value}")
            elif comp_type == 'resistor':
                d += elm.Resistor().label(f"{ref}\n{value}")
            elif comp_type == 'capacitor':
                d += elm.Capacitor().label(f"{ref}\n{value}")
            elif comp_type == 'inductor':
                d += elm.Inductor().label(f"{ref}\n{value}")
            elif comp_type == 'diode':
                d += elm.Diode().label(f"{ref}\n{value}")
            elif comp_type == 'led':
                d += elm.LED().label(f"{ref}\n{value}")
            elif comp_type == 'ic':
                pins = comp_data.get('pins', [])
                desc = comp_data.get('description', '')
                d += elm.Ic(pins=len(pins)).label(f"{ref}\n{desc}")
            elif comp_type == 'transistor':
                d += elm.BjtNpn().label(f"{ref}\n{value}")
            elif comp_type == 'voltage_source':
                d += elm.SourceV().label(f"{ref}\n{value}")
            elif comp_type == 'current_source':
                d += elm.SourceI().label(f"{ref}\n{value}")
            elif comp_type == 'switch':
                d += elm.Switch().label(f"{ref}\n{value}")
            elif comp_type == 'fuse':
                d += elm.Fuse().label(f"{ref}\n{value}")
            else:
                # Default: generic box
                d += elm.Gap().label(f"{ref}\n{value}")

            # Save as PNG with transparent background
            image_path = os.path.join(self.temp_dir, f"{ref}.png")
            try:
                d.save(image_path, transparent=True, dpi=150)
                if os.path.exists(image_path):
                    file_size = os.path.getsize(image_path)
                    print(f"DEBUG: Saved {ref}.png ({file_size} bytes) at {image_path}")
                    image_paths[ref] = image_path
                else:
                    print(f"ERROR: Failed to create {image_path}")
            except Exception as e:
                print(f"ERROR: Exception saving {ref}.png: {e}")

        print(f"DEBUG: Generated {len(image_paths)} component images")
        print(f"DEBUG: image_paths dict: {list(image_paths.keys())}")
        return image_paths

    def _generate_label_image(self, label_name: str, label_value: str = None) -> str:
        """
        Generate schemdraw image for a label component.

        Label rendering:
        - Text showing label name/value
        - Terminal indicator (dot)
        - Transparent background

        Returns: path to PNG file
        """
        d = schemdraw.Drawing(show=False, backend='matplotlib')
        d.config(fontsize=10, font='sans-serif')

        # Use label value if provided, otherwise use name
        display_text = label_value or label_name

        # Render as dot with label text
        d += elm.Dot().label(display_text)

        # Save as PNG
        image_path = os.path.join(self.temp_dir, f"label_{label_name}_{id(d)}.png")
        d.save(image_path, transparent=True, dpi=150)
        return image_path

    def _get_pin_port(self, component_ref: str, pin_name: str, components: Dict) -> str:
        """
        Map a component pin to a GraphViz port direction.

        For horizontal two-terminal components:
        - First pin (index 0) → west (:w) - left side
        - Second pin (index 1) → east (:e) - right side

        Returns: port string like ':w' or ':e', or empty string if unknown
        """
        if component_ref not in components:
            return ''

        comp_data = components[component_ref]
        comp_type = comp_data.get('type', '').lower()
        pins = comp_data.get('pins', [])

        # Labels don't have directional ports
        if comp_type == 'label':
            return ''

        if not pins or not pin_name:
            return ''

        # Find pin index
        pin_index = -1
        for i, p in enumerate(pins):
            if str(p).lower() == str(pin_name).lower():
                pin_index = i
                break

        if pin_index == -1:
            # Pin not found in list, try to infer from common names
            pin_lower = str(pin_name).lower()
            # First pin indicators (left side)
            if pin_lower in ['1', '+', 'positive', 'anode', 'in', 'input', 'a', 'p', 'vcc', 'vin']:
                return ':w'
            # Second pin indicators (right side)
            elif pin_lower in ['2', '-', 'negative', 'cathode', 'out', 'output', 'b', 'n', 'gnd', 'vout']:
                return ':e'
            return ''

        # Map pin index to port
        if len(pins) == 2:
            # Two-terminal component: first pin = west, second pin = east
            return ':w' if pin_index == 0 else ':e'
        elif len(pins) > 2:
            # Multi-pin components: distribute around the perimeter
            # For now, use compass directions based on position
            if pin_index == 0:
                return ':w'
            elif pin_index == len(pins) - 1:
                return ':e'
            elif pin_index < len(pins) / 2:
                return ':n'
            else:
                return ':s'

        return ''

    def _build_graphviz_dot(self, components: Dict, nets: Dict, image_paths: Dict) -> str:
        """
        Build GraphViz DOT file from YAML components and nets.

        Strategy:
        1. Add nodes for regular components (using schemdraw images)
        2. Process nets to create label instances and edges
        3. Labels appear multiple times (one node per usage)
        4. Regular components appear once
        5. Use ports to connect wires to correct component terminals

        Returns: DOT file content as string
        """
        print(f"DEBUG: Building DOT file with {len(components)} components, {len(nets)} nets, {len(image_paths)} images")

        dot_lines = [
            'graph circuit {',  # Undirected graph
            '  graph [rankdir=LR, ranksep=1.5, nodesep=1.0, splines=ortho];',
            '  node [shape=none, fixedsize=false];',
            ''
        ]

        # Track label instances (labels can appear multiple times)
        label_instance_counter = {}

        # Add regular component nodes (appear once)
        print("DEBUG: Adding component nodes to DOT...")
        component_nodes_added = 0
        for ref, comp_data in components.items():
            comp_type = comp_data.get('type', '').lower()

            if comp_type == 'label':
                # Labels handled during net processing
                print(f"DEBUG: Skipping label {ref} (will be handled in net processing)")
                continue

            # Add component node with schemdraw image
            image_path = image_paths.get(ref)
            if image_path:
                # Convert Windows path to forward slashes for DOT
                image_path_dot = image_path.replace('\\', '/')
                node_declaration = f'  {ref} [image="{image_path_dot}"];'
                dot_lines.append(node_declaration)
                print(f"DEBUG: Added node: {node_declaration}")
                component_nodes_added += 1
            else:
                print(f"WARNING: No image path found for component {ref}")

        print(f"DEBUG: Added {component_nodes_added} component nodes to DOT")
        dot_lines.append('')

        # Process nets to create edges and label instances
        for net_name, net_data in nets.items():
            connections = net_data.get('connections', [])

            if len(connections) < 2:
                continue  # Need at least 2 connections

            # Connect consecutive pairs in the net
            for i in range(len(connections) - 1):
                from_conn = connections[i]
                to_conn = connections[i + 1]

                # Parse connection (format: "component.pin" or "component")
                from_parts = from_conn.split('.')
                to_parts = to_conn.split('.')

                from_ref = from_parts[0]
                from_pin = from_parts[1] if len(from_parts) > 1 else ''
                to_ref = to_parts[0]
                to_pin = to_parts[1] if len(to_parts) > 1 else ''

                # Handle labels (create instance nodes)
                if from_ref in components and components[from_ref].get('type', '').lower() == 'label':
                    # Create unique label instance
                    instance_id = label_instance_counter.get(from_ref, 0)
                    label_instance_counter[from_ref] = instance_id + 1

                    from_node = f"{from_ref}_{instance_id}"
                    label_value = components[from_ref].get('value', from_ref)

                    # Generate label image for this instance
                    label_image = self._generate_label_image(from_ref, label_value)
                    label_image_dot = label_image.replace('\\', '/')

                    dot_lines.append(f'  {from_node} [image="{label_image_dot}"];')
                    from_port = ''  # Labels don't use ports
                else:
                    from_node = from_ref
                    from_port = self._get_pin_port(from_ref, from_pin, components)

                if to_ref in components and components[to_ref].get('type', '').lower() == 'label':
                    # Create unique label instance
                    instance_id = label_instance_counter.get(to_ref, 0)
                    label_instance_counter[to_ref] = instance_id + 1

                    to_node = f"{to_ref}_{instance_id}"
                    label_value = components[to_ref].get('value', to_ref)

                    # Generate label image for this instance
                    label_image = self._generate_label_image(to_ref, label_value)
                    label_image_dot = label_image.replace('\\', '/')

                    dot_lines.append(f'  {to_node} [image="{label_image_dot}"];')
                    to_port = ''  # Labels don't use ports
                else:
                    to_node = to_ref
                    to_port = self._get_pin_port(to_ref, to_pin, components)

                # Add edge with ports for proper terminal connections
                edge = f'  {from_node}{from_port} -- {to_node}{to_port};'
                dot_lines.append(edge)
                print(f"DEBUG: Added edge: {edge}")

        dot_lines.append('}')
        return '\n'.join(dot_lines)

    def _embed_images_in_svg(self, svg_content: str) -> str:
        """
        Replace file path references in SVG with base64-embedded data URIs.

        GraphViz generates SVGs with <image xlink:href="file:///path/to/image.png">
        which browsers cannot access. This converts them to inline base64 data.

        Returns: SVG with embedded images
        """
        import re

        # Pattern to match image href attributes (handles both xlink:href and href)
        pattern = r'(xlink:href|href)="([^"]+\.png)"'

        def replace_with_base64(match):
            attr_name = match.group(1)
            image_path = match.group(2)

            # Handle file:// URLs
            if image_path.startswith('file:///'):
                image_path = image_path[8:]  # Remove 'file:///'
            elif image_path.startswith('file://'):
                image_path = image_path[7:]  # Remove 'file://'

            # On Windows, paths might have an extra slash before drive letter
            if image_path.startswith('/') and len(image_path) > 2 and image_path[2] == ':':
                image_path = image_path[1:]  # Remove leading slash before C:

            print(f"DEBUG: Embedding image: {image_path}")

            try:
                if os.path.exists(image_path):
                    with open(image_path, 'rb') as img_file:
                        img_data = base64.b64encode(img_file.read()).decode('utf-8')
                    data_uri = f'data:image/png;base64,{img_data}'
                    print(f"DEBUG: Successfully embedded {os.path.basename(image_path)} ({len(img_data)} chars)")
                    return f'{attr_name}="{data_uri}"'
                else:
                    print(f"WARNING: Image file not found: {image_path}")
                    return match.group(0)
            except Exception as e:
                print(f"ERROR: Failed to embed image {image_path}: {e}")
                return match.group(0)

        embedded_svg = re.sub(pattern, replace_with_base64, svg_content)
        return embedded_svg

    async def _render_with_graphviz(self, dot_content: str, output_format: str = 'svg') -> str:
        """
        Execute GraphViz to render circuit diagram from DOT file.

        GraphViz handles:
        - Optimal component positioning
        - Orthogonal wire routing (splines=ortho)
        - Overlap avoidance
        - Graph layout optimization

        Args:
            dot_content: DOT file content
            output_format: 'svg' or 'png'

        Returns:
            For SVG: SVG content as string with embedded images
            For PNG: base64-encoded PNG data
        """
        import subprocess

        # Write DOT file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.dot', delete=False) as f:
            dot_file = f.name
            f.write(dot_content)

        # Output file
        output_ext = output_format.lower()
        output_file = dot_file.replace('.dot', f'.{output_ext}')

        # Run GraphViz dot command
        try:
            result = await asyncio.create_subprocess_exec(
                'dot',
                f'-T{output_ext}',
                dot_file,
                '-o', output_file,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            stdout, stderr = await result.communicate()

            if result.returncode != 0:
                error_msg = stderr.decode() if stderr else "Unknown error"
                print(f"ERROR: GraphViz failed with code {result.returncode}")
                print(f"ERROR: stderr: {error_msg}")
                raise Exception(f"GraphViz rendering failed: {error_msg}")

            if output_format.lower() == 'png':
                # Read PNG as binary and encode to base64
                with open(output_file, 'rb') as f:
                    png_data = f.read()
                print(f"DEBUG: PNG file size: {len(png_data)} bytes")
                return base64.b64encode(png_data).decode('utf-8')
            else:
                # Read SVG output
                with open(output_file, 'r') as f:
                    svg_content = f.read()

                print(f"DEBUG: SVG file size before embedding: {len(svg_content)} bytes")

                # Embed images as base64 data URIs
                svg_content = self._embed_images_in_svg(svg_content)

                print(f"DEBUG: SVG file size after embedding: {len(svg_content)} bytes")

                return svg_content

        finally:
            # Cleanup temporary files
            if os.path.exists(dot_file):
                os.remove(dot_file)
            if os.path.exists(output_file):
                os.remove(output_file)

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

            # Determine output format for GraphViz
            if format == DiagramFormat.PNG:
                gv_format = 'png'
            else:
                gv_format = 'svg'  # SVG and HTML both use SVG base

            # Generate circuit diagram
            diagram_content, bom_data = await self._create_circuit_diagram(circuit_data, gv_format)

            if diagram_content is None:
                return CircuitResponse(
                    success=False,
                    error="Failed to create circuit diagram",
                    format=format
                )

            # Handle different output formats
            if format == DiagramFormat.SVG:
                diagram_data = diagram_content
            elif format == DiagramFormat.PNG:
                # diagram_content is already base64-encoded PNG
                diagram_data = diagram_content
            else:  # HTML
                # Wrap SVG in HTML
                diagram_data = f"""<!DOCTYPE html>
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
        {diagram_content}
    </div>
</body>
</html>"""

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

    async def _create_circuit_diagram(self, circuit_data: Dict, output_format: str = 'svg') -> Tuple[Optional[str], Optional[str]]:
        """
        HYBRID ARCHITECTURE:
        1. Generate component images with schemdraw
        2. Build GraphViz DOT from YAML nets
        3. Render with GraphViz for intelligent layout/routing
        4. Generate BOM

        Args:
            circuit_data: Parsed YAML circuit data
            output_format: 'svg' or 'png'

        Returns: (diagram_content, bom_data)
        """
        try:
            components = circuit_data.get('components', {})
            nets = circuit_data.get('nets', {})

            if not components:
                return None, None

            # Phase 1: Generate schemdraw images for components
            image_paths = await self._generate_component_images(components)

            # Phase 2: Build GraphViz DOT file from nets
            dot_content = self._build_graphviz_dot(components, nets, image_paths)

            # Debug: save DOT file for inspection
            debug_dot_path = os.path.join(self.temp_dir, 'debug.dot')
            with open(debug_dot_path, 'w') as f:
                f.write(dot_content)
            print(f"DEBUG: DOT file saved to {debug_dot_path}")
            print(f"DEBUG: DOT content:\n{dot_content}")

            # Phase 3: Render with GraphViz (format-aware)
            diagram_content = await self._render_with_graphviz(dot_content, output_format)

            # Phase 4: Generate BOM
            bom_data = self._generate_bom(components)

            # Cleanup component images
            for image_path in image_paths.values():
                if os.path.exists(image_path):
                    os.remove(image_path)

            return diagram_content, bom_data

        except Exception as e:
            print(f"Error creating circuit diagram: {str(e)}")
            import traceback
            traceback.print_exc()
            return None, None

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

    async def _save_diagram(self, diagram: Any, format: DiagramFormat) -> str:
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
