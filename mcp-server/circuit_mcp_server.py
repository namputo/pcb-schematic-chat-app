#!/usr/bin/env python3
"""
Circuit Diagram MCP Server

An MCP server that generates circuit diagrams from YAML using WireViz-schematic.
Use this with Claude Code to design circuits conversationally.
"""

import sys
import os
import json
import tempfile
import base64
from pathlib import Path

# Add parent directory to path for wireviz-schematic imports
sys.path.insert(0, str(Path(__file__).parent.parent / "wireviz-schematic" / "src"))
# Add tools directory to path for KiCad generation
sys.path.insert(0, str(Path(__file__).parent.parent / "tools"))

from mcp.server.fastmcp import FastMCP

# Initialize MCP server
mcp = FastMCP("Circuit Diagram Generator")


def get_wireviz_schematic():
    """Import wireviz_schematic module."""
    try:
        from wireviz_schematic import converter, parser, components
        return converter, parser, components
    except ImportError as e:
        raise ImportError(
            f"wireviz-schematic not found. Make sure it's installed: {e}"
        )


@mcp.tool()
def generate_circuit_diagram(yaml_content: str, output_format: str = "svg") -> str:
    """
    Generate a circuit diagram from YAML content.

    Args:
        yaml_content: The circuit YAML definition with components and nets
        output_format: Output format - 'svg' (default) or 'png'

    Returns:
        For SVG: The SVG content as a string
        For PNG: Base64-encoded PNG data

    Example YAML:
        metadata:
          title: Simple LED Circuit
        components:
          VCC:
            type: label
            value: "+5V"
          GND:
            type: label
          R1:
            type: resistor
            value: 330
            pins: [1, 2]
          D1:
            type: led
            value: Red
            pins: [1, 2]
        nets:
          power:
            connections: [VCC, R1.1]
          resistor_to_led:
            connections: [R1.2, D1.1]
          ground:
            connections: [D1.2, GND]
    """
    converter, parser, components = get_wireviz_schematic()

    # Create temp directory for output
    with tempfile.TemporaryDirectory(prefix='circuit_mcp_') as temp_dir:
        output_path = os.path.join(temp_dir, 'circuit')

        # Generate diagram
        result = converter.generate_diagram(
            yaml_content,
            output_path=output_path,
            output_formats=[output_format]
        )

        if 'error' in result:
            return f"Error generating diagram: {result['error']}"

        if output_format == 'svg' and 'svg' in result:
            return result['svg']
        elif output_format == 'png' and 'png' in result:
            # Return base64-encoded PNG
            return base64.b64encode(result['png']).decode('utf-8')
        else:
            return f"Diagram generated. Files: {result.get('output_files', [])}"


@mcp.tool()
def validate_circuit_yaml(yaml_content: str) -> str:
    """
    Validate circuit YAML without generating a diagram.

    Checks for:
    - Valid YAML syntax
    - Required sections (components, nets)
    - Valid component types
    - Net connection references

    Args:
        yaml_content: The circuit YAML to validate

    Returns:
        Validation result with any errors or warnings
    """
    converter, parser, components = get_wireviz_schematic()

    result = converter.validate_yaml(yaml_content)

    output = []
    if result['valid']:
        output.append("✓ YAML is valid")
        output.append(f"  Components: {result.get('component_count', 0)}")
        output.append(f"  Nets: {result.get('net_count', 0)}")
        output.append(f"  Labels: {result.get('label_count', 0)}")
    else:
        output.append("✗ YAML validation failed")
        for error in result.get('errors', []):
            output.append(f"  Error: {error}")

    if result.get('warnings'):
        output.append("Warnings:")
        for warning in result['warnings']:
            output.append(f"  - {warning}")

    return "\n".join(output)


@mcp.tool()
def get_component_types() -> str:
    """
    Get a list of all available component types for circuit diagrams.

    Returns:
        Formatted list of component types with their pin configurations
    """
    converter, parser, components = get_wireviz_schematic()

    output = ["Available Component Types:", ""]

    # Group by category
    categories = {
        "Passive": ["resistor", "capacitor", "capacitor_polarized", "inductor", "crystal"],
        "Semiconductor": ["diode", "led", "zener", "transistor_npn", "transistor_pnp", "nmos", "pmos"],
        "Power": ["battery", "voltage_source", "current_source"],
        "ICs": ["ic", "opamp", "555", "vreg"],
        "Connectors": ["connector"],
        "Special": ["label"],
        "Other": ["switch", "fuse", "relay"]
    }

    for category, types in categories.items():
        output.append(f"## {category}")
        for comp_type in types:
            info = components.get_component_info(comp_type)
            if info:
                pins = info.default_pins if hasattr(info, 'default_pins') else [1, 2]
                output.append(f"  - {comp_type}: pins {pins}")
            else:
                output.append(f"  - {comp_type}")
        output.append("")

    output.append("## Pin Conventions")
    output.append("  - 2-pin components: [1, 2]")
    output.append("  - Diodes/LEDs: 1=anode, 2=cathode")
    output.append("  - Transistors (NPN/PNP): [1, 2, 3] = [B, C, E]")
    output.append("  - MOSFETs: [1, 2, 3] = [G, D, S]")
    output.append("  - Labels: Single connection point (no pins needed)")

    return "\n".join(output)


@mcp.tool()
def get_example_circuit(circuit_type: str = "led") -> str:
    """
    Get an example circuit YAML template.

    Args:
        circuit_type: Type of example - 'led', 'relay', 'mosfet_driver', 'power_supply'

    Returns:
        Example YAML that can be modified
    """
    examples = {
        "led": '''metadata:
  title: Simple LED Circuit
  description: LED with current limiting resistor

components:
  VCC:
    type: label
    value: "+5V"
  GND:
    type: label
  R1:
    type: resistor
    value: 330
    pins: [1, 2]
  D1:
    type: led
    value: Red
    pins: [1, 2]

nets:
  power:
    connections: [VCC, R1.1]
  resistor_to_led:
    connections: [R1.2, D1.1]
  ground:
    connections: [D1.2, GND]''',

        "relay": '''metadata:
  title: Relay Driver
  description: NPN transistor driving a relay with flyback diode

components:
  VCC:
    type: label
    value: "+12V"
  GND:
    type: label
  CTRL:
    type: label
    value: "Control"
  Q1:
    type: transistor_npn
    value: 2N2222
    pins: [1, 2, 3]
    pinlabels: [B, C, E]
  R1:
    type: resistor
    value: 1k
    pins: [1, 2]
  D1:
    type: diode
    value: 1N4007
    pins: [1, 2]
  K1:
    type: connector
    value: "Relay Coil"
    pins: [1, 2]
    pinlabels: [Coil+, Coil-]

nets:
  control_in:
    connections: [CTRL, R1.1]
  base_drive:
    connections: [R1.2, Q1.1]
  emitter_gnd:
    connections: [Q1.3, GND]
  relay_power:
    connections: [VCC, K1.1, D1.2]
  relay_drive:
    connections: [K1.2, D1.1, Q1.2]''',

        "mosfet_driver": '''metadata:
  title: MOSFET Low-Side Driver
  description: N-channel MOSFET with gate resistor and pull-down

components:
  VCC:
    type: label
    value: "+12V"
  GND:
    type: label
  PWM:
    type: label
    value: "PWM Input"
  Q1:
    type: nmos
    value: IRF540N
    pins: [1, 2, 3]
    pinlabels: [G, D, S]
  R1:
    type: resistor
    value: 100
    pins: [1, 2]
  R2:
    type: resistor
    value: 10k
    pins: [1, 2]
  LOAD:
    type: connector
    value: "Load"
    pins: [1, 2]
    pinlabels: ["+", "-"]

nets:
  pwm_input:
    connections: [PWM, R1.1]
  gate_node:
    connections: [R1.2, R2.1, Q1.1]
  gate_pulldown:
    connections: [R2.2, GND]
  load_power:
    connections: [VCC, LOAD.1]
  load_return:
    connections: [LOAD.2, Q1.2]
  source_gnd:
    connections: [Q1.3, GND]''',

        "power_supply": '''metadata:
  title: Linear Regulator Circuit
  description: 7805 voltage regulator with filter capacitors

components:
  VIN:
    type: label
    value: "+9-12V"
  VOUT:
    type: label
    value: "+5V"
  GND:
    type: label
  U1:
    type: vreg
    value: 7805
    pins: [1, 2, 3]
    pinlabels: [IN, GND, OUT]
  C1:
    type: capacitor
    value: 100u
    pins: [1, 2]
  C2:
    type: capacitor
    value: 100n
    pins: [1, 2]
  C3:
    type: capacitor
    value: 100u
    pins: [1, 2]
  C4:
    type: capacitor
    value: 100n
    pins: [1, 2]

nets:
  input_rail:
    connections: [VIN, C1.1, C2.1, U1.1]
  input_gnd:
    connections: [C1.2, C2.2, GND]
  reg_gnd:
    connections: [U1.2, GND]
  output_rail:
    connections: [U1.3, C3.1, C4.1, VOUT]
  output_gnd:
    connections: [C3.2, C4.2, GND]'''
    }

    if circuit_type in examples:
        return examples[circuit_type]
    else:
        available = ", ".join(examples.keys())
        return f"Unknown circuit type '{circuit_type}'. Available: {available}"


def get_kicad_generator():
    """Import KiCad generator module."""
    try:
        from smart_drawer import generate_smart_project
        return generate_smart_project
    except ImportError as e:
        raise ImportError(
            f"KiCad generator not found. Make sure tools directory is in path: {e}"
        )


@mcp.tool()
def generate_kicad_schematic(yaml_content: str, output_dir: str = None) -> str:
    """
    Generate KiCad schematic project from YAML circuit definition.

    This generates production-ready KiCad 9 schematics with:
    - Multi-sheet hierarchical design (auto-detected sections)
    - Proper pin mapping for all symbols (semantic matching)
    - Power symbols and global labels for cross-sheet connections
    - Symbol instances for correct reference designators

    Args:
        yaml_content: The circuit YAML definition with components and nets
        output_dir: Optional output directory. If not provided, creates in temp directory

    Returns:
        Path to generated KiCad project and list of generated files

    Example YAML:
        metadata:
          title: LED Driver
          sections:
            power: Power Supply
            driver: LED Driver
        components:
          VCC:
            type: label
            value: "+12V"
          GND:
            type: label
          U1:
            type: vreg
            value: AMS1117-3.3
            pins: [1, 2, 3]
            pinlabels: [IN, GND, OUT]
            section: power
          R1:
            type: resistor
            value: 330
            pins: [1, 2]
            section: driver
          D1:
            type: led
            value: Red
            pins: [1, 2]
            pinlabels: [A, K]
            section: driver
        nets:
          power_in:
            connections: [VCC, U1.1]
          reg_gnd:
            connections: [U1.2, GND]
          output:
            connections: [U1.3, R1.1]
          led_drive:
            connections: [R1.2, D1.1]
          led_gnd:
            connections: [D1.2, GND]
    """
    import yaml

    generate_smart_project = get_kicad_generator()

    # Parse YAML to get title for output dir naming
    try:
        data = yaml.safe_load(yaml_content)
        title = data.get('metadata', {}).get('title', 'circuit')
        project_name = title.replace(' ', '_').lower()
    except:
        project_name = 'circuit'

    # Create temp directory if not specified
    if output_dir is None:
        output_dir = tempfile.mkdtemp(prefix='kicad_circuit_')

    # Write YAML to temp file for processing
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
        f.write(yaml_content)
        yaml_path = f.name

    try:
        # Generate KiCad project
        result_dir = generate_smart_project(yaml_path, output_dir)

        # List generated files
        generated_files = list(Path(result_dir).glob('*.kicad_sch'))
        generated_files.extend(Path(result_dir).glob('*.kicad_pro'))

        output_lines = [
            f"KiCad project generated successfully!",
            f"",
            f"Project directory: {result_dir}",
            f"",
            f"Generated files:",
        ]
        for f in sorted(generated_files):
            output_lines.append(f"  - {f.name}")

        output_lines.extend([
            f"",
            f"To open in KiCad:",
            f"  1. Open KiCad",
            f"  2. File -> Open Project",
            f"  3. Navigate to: {result_dir}",
            f"  4. Select the .kicad_pro file",
        ])

        return "\n".join(output_lines)

    except Exception as e:
        return f"Error generating KiCad schematic: {str(e)}"
    finally:
        # Clean up temp YAML file
        try:
            os.unlink(yaml_path)
        except:
            pass


@mcp.tool()
def list_kicad_symbols(search_term: str = None) -> str:
    """
    Search available KiCad symbols.

    Useful for finding the correct symbol for a component.
    Searches the KiCad symbol library index.

    Args:
        search_term: Optional search term to filter symbols (e.g., "555", "LM7805", "relay")

    Returns:
        List of matching symbols with their library:symbol IDs
    """
    try:
        from kicad_symbol_index import KiCadSymbolIndex

        index = KiCadSymbolIndex()

        if search_term:
            matches = index.find_all(search_term)
            if matches:
                output = [f"Symbols matching '{search_term}':", ""]
                for lib_id in sorted(matches)[:50]:  # Limit to 50 results
                    output.append(f"  - {lib_id}")
                if len(matches) > 50:
                    output.append(f"  ... and {len(matches) - 50} more")
                return "\n".join(output)
            else:
                return f"No symbols found matching '{search_term}'"
        else:
            # Return some example symbol categories
            output = [
                "KiCad Symbol Library loaded.",
                f"Total symbols indexed: {len(index.symbols)}",
                "",
                "Search for specific symbols with a search term.",
                "Examples:",
                "  - '555' for timer ICs",
                "  - 'LM7805' for voltage regulators",
                "  - 'relay' for relay symbols",
                "  - 'ATmega' for microcontrollers",
            ]
            return "\n".join(output)

    except Exception as e:
        return f"Error loading symbol index: {str(e)}"


@mcp.tool()
def save_circuit_yaml(yaml_content: str, filename: str, output_dir: str = None) -> str:
    """
    Save circuit YAML to a file for later use or sharing.

    Args:
        yaml_content: The circuit YAML content to save
        filename: Name for the file (without extension)
        output_dir: Optional directory path. Defaults to 'examples' folder.

    Returns:
        Path to saved file
    """
    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "examples"
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    # Ensure .yml extension
    if not filename.endswith('.yml') and not filename.endswith('.yaml'):
        filename = f"{filename}.yml"

    file_path = output_dir / filename

    with open(file_path, 'w', encoding='utf-8') as f:
        f.write(yaml_content)

    return f"Circuit YAML saved to: {file_path}"


@mcp.tool()
def load_circuit_yaml(filename: str, search_dir: str = None) -> str:
    """
    Load a circuit YAML file.

    Args:
        filename: Name of the YAML file to load
        search_dir: Optional directory to search in. Defaults to 'examples' folder.

    Returns:
        The YAML content as a string
    """
    if search_dir is None:
        search_dir = Path(__file__).parent.parent / "examples"
    else:
        search_dir = Path(search_dir)

    # Try exact path first
    file_path = search_dir / filename

    if not file_path.exists():
        # Try adding extension
        if not filename.endswith('.yml') and not filename.endswith('.yaml'):
            file_path = search_dir / f"{filename}.yml"

    if not file_path.exists():
        # List available files
        available = list(search_dir.glob('*.yml')) + list(search_dir.glob('*.yaml'))
        available_names = [f.name for f in available]
        return f"File not found: {filename}\nAvailable files: {', '.join(available_names)}"

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()

    return content


@mcp.tool()
def save_diagram_to_file(yaml_content: str, filename: str, output_dir: str = None) -> str:
    """
    Generate and save a circuit diagram to a file that can be viewed.

    Args:
        yaml_content: The circuit YAML definition
        filename: Name for the output file (without extension)
        output_dir: Optional directory path. Defaults to 'output' folder.

    Returns:
        Path to saved SVG and PNG files
    """
    converter, parser, components = get_wireviz_schematic()

    if output_dir is None:
        output_dir = Path(__file__).parent.parent / "tools" / "output" / "diagrams"
    else:
        output_dir = Path(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = str(output_dir / filename)

    result = converter.generate_diagram(
        yaml_content,
        output_path=output_path,
        output_formats=['svg', 'png']
    )

    if 'error' in result:
        return f"Error generating diagram: {result['error']}"

    output_files = result.get('output_files', [])
    return f"Diagram saved:\n" + "\n".join([f"  - {f}" for f in output_files])


@mcp.tool()
def get_footprint_suggestions(component_type: str, value: str = None, package: str = "0805") -> str:
    """
    Get footprint suggestions for a component.

    Args:
        component_type: Type of component (resistor, capacitor, led, diode, etc.)
        value: Optional component value for context
        package: Preferred package size (0402, 0603, 0805, 1206 for SMD, or THT)

    Returns:
        Suggested footprint strings for KiCad
    """
    footprints = {
        "resistor": {
            "0402": "Resistor_SMD:R_0402_1005Metric",
            "0603": "Resistor_SMD:R_0603_1608Metric",
            "0805": "Resistor_SMD:R_0805_2012Metric",
            "1206": "Resistor_SMD:R_1206_3216Metric",
            "THT": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
        },
        "capacitor": {
            "0402": "Capacitor_SMD:C_0402_1005Metric",
            "0603": "Capacitor_SMD:C_0603_1608Metric",
            "0805": "Capacitor_SMD:C_0805_2012Metric",
            "1206": "Capacitor_SMD:C_1206_3216Metric",
            "THT": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm",
        },
        "capacitor_polarized": {
            "SMD": "Capacitor_SMD:CP_Elec_6.3x5.4",
            "THT": "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm",
        },
        "led": {
            "0603": "LED_SMD:LED_0603_1608Metric",
            "0805": "LED_SMD:LED_0805_2012Metric",
            "1206": "LED_SMD:LED_1206_3216Metric",
            "THT": "LED_THT:LED_D3.0mm",
        },
        "diode": {
            "SOD-123": "Diode_SMD:D_SOD-123",
            "SOD-323": "Diode_SMD:D_SOD-323",
            "SMA": "Diode_SMD:D_SMA",
            "THT": "Diode_THT:D_DO-41_SOD81_P7.62mm_Horizontal",
        },
        "nmos": {
            "SOT-23": "Package_TO_SOT_SMD:SOT-23",
            "TO-220": "Package_TO_SOT_THT:TO-220-3_Vertical",
            "TO-252": "Package_TO_SOT_SMD:TO-252-2",
        },
        "pmos": {
            "SOT-23": "Package_TO_SOT_SMD:SOT-23",
            "TO-220": "Package_TO_SOT_THT:TO-220-3_Vertical",
        },
        "vreg": {
            "SOT-223": "Package_TO_SOT_SMD:SOT-223-3_TabPin2",
            "TO-220": "Package_TO_SOT_THT:TO-220-3_Vertical",
            "TO-252": "Package_TO_SOT_SMD:TO-252-2",
        },
        "relay": {
            "G5LE": "Relay_THT:Relay_SPDT_Omron-G5LE-1",
            "generic": "Relay_THT:Relay_SPDT_SANYOU_SRD_Series_Form_C",
        },
        "optocoupler": {
            "DIP-4": "Package_DIP:DIP-4_W7.62mm",
            "SMD": "Package_SO:SOP-4_4.4x2.6mm_P1.27mm",
        },
        "ic": {
            "DIP-8": "Package_DIP:DIP-8_W7.62mm",
            "DIP-14": "Package_DIP:DIP-14_W7.62mm",
            "DIP-16": "Package_DIP:DIP-16_W7.62mm",
            "SOIC-8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
            "SOIC-14": "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm",
            "SOIC-16": "Package_SO:SOIC-16_3.9x9.9mm_P1.27mm",
        },
        "connector": {
            "1x02": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
            "1x03": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
            "1x04": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
            "1x06": "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
            "screw_2": "TerminalBlock:TerminalBlock_bornier-2_P5.08mm",
            "screw_3": "TerminalBlock:TerminalBlock_bornier-3_P5.08mm",
        },
    }

    if component_type not in footprints:
        available = ", ".join(footprints.keys())
        return f"Unknown component type '{component_type}'. Available: {available}"

    options = footprints[component_type]

    output = [f"Footprint suggestions for {component_type}:", ""]

    if package in options:
        output.append(f"Recommended ({package}):")
        output.append(f"  footprint: \"{options[package]}\"")
        output.append("")

    output.append("All options:")
    for pkg, fp in options.items():
        marker = " ← recommended" if pkg == package else ""
        output.append(f"  {pkg}: \"{fp}\"{marker}")

    return "\n".join(output)


@mcp.tool()
def generate_bom(yaml_content: str) -> str:
    """
    Generate a Bill of Materials (BOM) from circuit YAML.

    Args:
        yaml_content: The circuit YAML definition

    Returns:
        Formatted BOM with component counts and values
    """
    import yaml
    from collections import defaultdict

    try:
        data = yaml.safe_load(yaml_content)
    except Exception as e:
        return f"Error parsing YAML: {e}"

    components = data.get('components', {})
    if not components:
        return "No components found in YAML"

    # Group by type and value
    bom = defaultdict(list)
    for ref, comp_data in components.items():
        comp_type = comp_data.get('type', 'unknown')
        if comp_type == 'label':
            continue  # Skip labels

        value = comp_data.get('value', 'N/A')
        footprint = comp_data.get('footprint', 'Not specified')
        mpn = comp_data.get('mpn', '')

        key = (comp_type, value, footprint)
        bom[key].append((ref, mpn))

    # Format output
    output = ["Bill of Materials", "=" * 50, ""]

    total_count = 0
    for (comp_type, value, footprint), refs in sorted(bom.items()):
        count = len(refs)
        total_count += count
        ref_list = ", ".join([r[0] for r in refs])
        mpn = refs[0][1] if refs[0][1] else "N/A"

        output.append(f"{comp_type.upper()} - {value}")
        output.append(f"  Qty: {count}")
        output.append(f"  Refs: {ref_list}")
        output.append(f"  Footprint: {footprint}")
        if mpn != "N/A":
            output.append(f"  MPN: {mpn}")
        output.append("")

    output.append("=" * 50)
    output.append(f"Total components: {total_count}")

    return "\n".join(output)


if __name__ == "__main__":
    mcp.run()
