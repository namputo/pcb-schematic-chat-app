"""
WireViz Schematic Service for PCB Schematic Chat App.

This service uses the wireviz-schematic package to generate circuit diagrams
with proper electrical schematic symbols and correct pin connections.
"""

import os
import sys
import tempfile
import base64
from pathlib import Path
from typing import Optional, Tuple
import yaml

from models.schemas import CircuitResponse, DiagramFormat

# Add wireviz-schematic package to path
PACKAGE_PATH = Path(__file__).parent.parent.parent / "wireviz-schematic" / "src"
if str(PACKAGE_PATH) not in sys.path:
    sys.path.insert(0, str(PACKAGE_PATH))

try:
    from wireviz_schematic.converter import convert_to_wireviz, generate_bom, validate_yaml
    from wireviz_schematic.parser import parse_schematic_yaml
    from wireviz_schematic.image_gen import set_cache_dir, cleanup_cache
    WIREVIZ_SCHEMATIC_AVAILABLE = True
except ImportError as e:
    WIREVIZ_SCHEMATIC_AVAILABLE = False
    print(f"Warning: wireviz-schematic not available: {e}")

try:
    from wireviz.wireviz import parse as wireviz_parse
    WIREVIZ_AVAILABLE = True
except ImportError:
    WIREVIZ_AVAILABLE = False
    wireviz_parse = None
    print("Warning: WireViz not installed. Install with: pip install wireviz")


class WireVizSchematicService:
    """Service for generating circuit diagrams using WireViz with Schemdraw symbols."""

    def __init__(self):
        self.temp_dir = tempfile.mkdtemp(prefix='wireviz_schematic_')
        if WIREVIZ_SCHEMATIC_AVAILABLE:
            set_cache_dir(os.path.join(self.temp_dir, 'images'))

    async def generate_diagram(
        self,
        yaml_content: str,
        format: DiagramFormat = DiagramFormat.SVG
    ) -> CircuitResponse:
        """
        Generate circuit diagram from extended schematic YAML.

        Args:
            yaml_content: Extended schematic YAML content
            format: Output format (SVG, PNG, or HTML)

        Returns:
            CircuitResponse with diagram data and BOM
        """
        if not WIREVIZ_SCHEMATIC_AVAILABLE:
            return CircuitResponse(
                success=False,
                error="wireviz-schematic package not available",
                format=format
            )

        if not WIREVIZ_AVAILABLE:
            return CircuitResponse(
                success=False,
                error="WireViz not installed. Install with: pip install wireviz",
                format=format
            )

        try:
            # Validate YAML first
            validation = validate_yaml(yaml_content)
            if not validation['valid']:
                return CircuitResponse(
                    success=False,
                    error=f"Invalid YAML: {'; '.join(validation['errors'])}",
                    format=format
                )

            # Convert to WireViz format and generate images
            wireviz_data = convert_to_wireviz(yaml_content, generate_images=True)

            # Debug: Print the WireViz config to see what's being generated
            print("=== WireViz Config ===")
            for conn_name, conn_config in wireviz_data.get('connectors', {}).items():
                print(f"{conn_name}: {conn_config}")
            print("=== End Config ===")

            # Generate WireViz YAML
            wireviz_yaml = yaml.dump(wireviz_data, default_flow_style=False, allow_unicode=True)

            # Generate diagram using WireViz
            base_path = os.path.join(self.temp_dir, 'schematic')
            output_name = 'schematic'

            try:
                # Use wireviz_parse with the data dict directly
                wireviz_parse(
                    wireviz_data,
                    output_formats=('svg', 'png', 'tsv'),
                    output_dir=self.temp_dir,
                    output_name=output_name,
                )
            except Exception as e:
                import traceback
                traceback.print_exc()
                return CircuitResponse(
                    success=False,
                    error=f"WireViz generation failed: {str(e)}",
                    format=format
                )

            # Read generated output files
            svg_path = os.path.join(self.temp_dir, f"{output_name}.svg")
            png_path = os.path.join(self.temp_dir, f"{output_name}.png")
            bom_path = os.path.join(self.temp_dir, f"{output_name}.bom.tsv")

            # Get diagram data based on format
            diagram_data = None

            if format == DiagramFormat.SVG:
                if os.path.exists(svg_path):
                    with open(svg_path, 'r', encoding='utf-8') as f:
                        diagram_data = f.read()
                else:
                    return CircuitResponse(
                        success=False,
                        error="SVG output not generated",
                        format=format
                    )

            elif format == DiagramFormat.PNG:
                if os.path.exists(png_path):
                    with open(png_path, 'rb') as f:
                        diagram_data = base64.b64encode(f.read()).decode('utf-8')
                else:
                    return CircuitResponse(
                        success=False,
                        error="PNG output not generated",
                        format=format
                    )

            else:  # HTML
                if os.path.exists(svg_path):
                    with open(svg_path, 'r', encoding='utf-8') as f:
                        svg_content = f.read()
                    diagram_data = f"""<!DOCTYPE html>
<html>
<head>
    <title>Circuit Diagram</title>
    <style>
        body {{ margin: 0; padding: 20px; font-family: sans-serif; background: #f5f5f5; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        h1 {{ color: #333; }}
        .diagram {{ background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
        .diagram svg {{ max-width: 100%; height: auto; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Circuit Diagram</h1>
        <div class="diagram">
            {svg_content}
        </div>
    </div>
</body>
</html>"""
                else:
                    return CircuitResponse(
                        success=False,
                        error="SVG output not generated for HTML conversion",
                        format=format
                    )

            # Get BOM data
            bom_data = None
            if os.path.exists(bom_path):
                with open(bom_path, 'r', encoding='utf-8') as f:
                    bom_data = f.read()
            else:
                # Generate BOM from our parser
                bom_data = generate_bom(yaml_content)

            # Cleanup generated files
            self._cleanup_files(os.path.join(self.temp_dir, output_name))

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
            import traceback
            traceback.print_exc()
            return CircuitResponse(
                success=False,
                error=f"Error generating diagram: {str(e)}",
                format=format
            )

    def _cleanup_files(self, base_path: str) -> None:
        """Remove generated temporary files."""
        extensions = ['.yml', '.svg', '.png', '.bom.tsv', '.html', '.gv']
        for ext in extensions:
            path = f"{base_path}{ext}"
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass

    def validate_yaml(self, yaml_content: str) -> Tuple[bool, Optional[str]]:
        """
        Validate extended schematic YAML.

        Args:
            yaml_content: YAML string to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        if not WIREVIZ_SCHEMATIC_AVAILABLE:
            return False, "wireviz-schematic package not available"

        try:
            result = validate_yaml(yaml_content)
            if result['valid']:
                return True, None
            else:
                errors = '; '.join(result['errors'])
                return False, errors
        except Exception as e:
            return False, str(e)

    def get_wireviz_yaml(self, yaml_content: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Convert extended schematic YAML to WireViz format.

        Useful for debugging or manual WireViz usage.

        Args:
            yaml_content: Extended schematic YAML

        Returns:
            Tuple of (wireviz_yaml, error_message)
        """
        if not WIREVIZ_SCHEMATIC_AVAILABLE:
            return None, "wireviz-schematic package not available"

        try:
            wireviz_data = convert_to_wireviz(yaml_content, generate_images=False)
            wireviz_yaml = yaml.dump(wireviz_data, default_flow_style=False, allow_unicode=True)
            return wireviz_yaml, None
        except Exception as e:
            return None, str(e)

    def cleanup(self) -> None:
        """Clean up temporary files and caches."""
        if WIREVIZ_SCHEMATIC_AVAILABLE:
            cleanup_cache()

        # Remove temp directory contents
        import shutil
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)
