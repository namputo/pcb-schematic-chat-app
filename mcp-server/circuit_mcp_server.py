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


if __name__ == "__main__":
    mcp.run()
