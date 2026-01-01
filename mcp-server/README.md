# Circuit Diagram MCP Server

An MCP (Model Context Protocol) server that generates circuit diagrams from YAML using WireViz-schematic.

## Features

- **generate_circuit_diagram**: Generate SVG/PNG circuit diagrams from YAML
- **validate_circuit_yaml**: Validate YAML syntax and circuit structure
- **get_component_types**: List all available component types
- **get_example_circuit**: Get example YAML templates

## Installation

1. Install dependencies:
```bash
cd mcp-server
pip install -r requirements.txt
```

2. Install wireviz-schematic (from parent directory):
```bash
cd ../wireviz-schematic
pip install -e .
```

## Claude Code Configuration

Add to your Claude Code MCP settings (`~/.claude/claude_desktop_config.json` or project `.claude/settings.json`):

```json
{
  "mcpServers": {
    "circuit-diagram": {
      "command": "python",
      "args": ["path/to/mcp-server/circuit_mcp_server.py"]
    }
  }
}
```

## Usage

Once configured, you can ask Claude Code to:

1. **Generate diagrams**:
   "Generate a circuit diagram for this YAML: ..."

2. **Validate YAML**:
   "Validate this circuit YAML for errors"

3. **Get examples**:
   "Show me an example relay driver circuit"

4. **List components**:
   "What component types are available?"

## Workflow

1. Describe your circuit requirements to Claude
2. Claude generates the YAML
3. Claude calls `generate_circuit_diagram` to render it
4. You review the diagram and provide feedback
5. Iterate until the circuit is correct

## Example Conversation

```
You: I need a MOSFET driver for a 12V solenoid with PWM control

Claude: [Generates YAML and calls generate_circuit_diagram]
Here's the circuit diagram. It includes:
- N-channel MOSFET (IRF540N)
- Gate resistor (100Ω)
- Pull-down resistor (10k)
- Flyback diode across the solenoid

You: Add an LED indicator for when the solenoid is active

Claude: [Updates YAML and regenerates diagram]
Added a green LED with 1k current limiting resistor...
```
