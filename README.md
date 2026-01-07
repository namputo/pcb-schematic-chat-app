# PCB Schematic Chat App

An AI-powered tool for designing electronic circuits through natural language conversation. Generates both quick visual previews (WireViz/schemdraw) and production-ready KiCad schematics from YAML definitions.

## Features

- **Conversational Circuit Design**: Describe your circuit in natural language; AI generates YAML specification
- **Quick Visual Preview**: Instant WireViz/schemdraw diagrams for rapid iteration
- **KiCad Schematic Generation**: Production-ready hierarchical `.kicad_sch` files with proper symbols
- **MCP Server Integration**: Use with Claude Desktop or any MCP-compatible client
- **Generic & Extensible**: No hardcoded component references - works with any circuit design
- **YAML-Driven Sections**: Organize circuits into logical sections (power, control, channels, etc.)
- **Bill of Materials**: Auto-generate BOM from circuit definitions
- **ERC Validation**: Generated schematics pass KiCad Electrical Rules Check

## Architecture

```
User <-> LLM (Claude/Groq) <-> MCP Server <-> Tools
                                    |
                    +---------------+---------------+
                    |               |               |
              WireViz           KiCad Gen       BOM Gen
             (preview)        (production)     (export)
```

## Quick Start

### Option 1: MCP Server (Recommended for Claude)

1. **Install dependencies**:
   ```bash
   cd mcp-server
   pip install -r requirements.txt
   ```

2. **Configure Claude Desktop** (`%APPDATA%\Claude\claude_desktop_config.json`):
   ```json
   {
     "mcpServers": {
       "circuit-diagram": {
         "command": "python",
         "args": ["C:/path/to/pcb-schematic-chat-app/mcp-server/circuit_mcp_server.py"]
       }
     }
   }
   ```

3. **Restart Claude Desktop** and start designing circuits!

### Option 2: Web Interface (Experimental)

> **Note:** The web interface has not been fully tested. Use the MCP server for a more reliable experience.

1. **Backend**:
   ```bash
   cd backend
   python -m venv venv
   venv\Scripts\activate  # Windows
   pip install -r requirements.txt
   echo GROQ_API_KEY=your_key > .env
   python main.py
   ```

2. **Frontend**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open http://localhost:3000

### Option 3: CLI Tools

```bash
cd tools
python smart_drawer.py ../examples/my_circuit.yml -o ../output/my_circuit/
```

## MCP Server Tools

| Tool | Description |
|------|-------------|
| `generate_circuit_diagram` | Create WireViz preview from YAML |
| `generate_kicad_schematic` | Generate production KiCad `.kicad_sch` |
| `save_circuit_yaml` | Save YAML to file for later use |
| `load_circuit_yaml` | Load previously saved YAML |
| `save_diagram_to_file` | Export diagram as SVG/PNG |
| `get_footprint_suggestions` | Lookup KiCad footprint strings |
| `generate_bom` | Generate bill of materials |
| `validate_circuit_yaml` | Check YAML syntax and structure |
| `list_component_types` | Show supported component types |
| `get_example_circuits` | Get example YAML templates |

## YAML Format

```yaml
metadata:
  title: "My Circuit"
  description: "Circuit description"
  sections:
    power: "Power Supply"
    control: "Control Logic"
    output: "Output Stage"

components:
  # Connector
  J1:
    type: connector
    value: "12V Input"
    pins: [1, 2]
    pinlabels: ["+12V", "GND"]
    section: power
    footprint: "Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"

  # Resistor
  R1:
    type: resistor
    value: "10k"
    footprint: "Resistor_SMD:R_0805_2012Metric"
    section: control
    description: "Pull-up resistor"

  # Capacitor
  C1:
    type: capacitor
    value: "100nF"
    footprint: "Capacitor_SMD:C_0805_2012Metric"
    section: power

  # IC
  U1:
    type: ic
    value: "ULN2003A"
    pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    pinlabels: ["1B", "2B", "3B", "4B", "5B", "6B", "7B", "GND", "8C", "7C", "6C", "5C", "4C", "3C", "2C", "1C"]
    footprint: "Package_DIP:DIP-16_W7.62mm"
    section: control

  # Labels (for cross-sheet connections)
  L_VCC:
    type: label
    value: "+12V"
  L_GND:
    type: label
    value: "GND"

nets:
  power_in:
    connections: [J1.1, L_VCC, C1.1]
  ground:
    connections: [J1.2, L_GND, C1.2]
  signal:
    connections: [R1.1, U1.1]
```

## Supported Component Types

| Type | KiCad Symbol | Description |
|------|--------------|-------------|
| `resistor` | R | Standard resistor |
| `capacitor` | C | Non-polarized capacitor |
| `capacitor_polarized` | CP | Electrolytic capacitor |
| `inductor` | L | Inductor |
| `diode` | D | Standard diode |
| `led` | LED | Light emitting diode |
| `zener` | D_Zener | Zener diode |
| `nmos` | Q_NMOS_GSD | N-channel MOSFET |
| `pmos` | Q_PMOS_GSD | P-channel MOSFET |
| `npn` | Q_NPN_BCE | NPN transistor |
| `pnp` | Q_PNP_BCE | PNP transistor |
| `ic` | Custom | Integrated circuit |
| `connector` | Conn_01xNN | Connectors (any pin count) |
| `relay` | Relay_SPDT | Relay |
| `vreg` | Custom | Voltage regulator |
| `label` | Global Label | Cross-sheet connection |

## Section Organization

Components are organized into sheets based on the `section:` field:

```yaml
metadata:
  sections:
    power: "Power Supply"      # Sheet 1
    control: "Control Logic"   # Sheet 2
    output: "Output Stage"     # Sheet 3

components:
  J1:
    section: power    # Goes to Power Supply sheet
  U1:
    section: control  # Goes to Control Logic sheet
  Q1:
    section: output   # Goes to Output Stage sheet
```

Components without a `section:` field go to a "Miscellaneous" sheet.

## Project Structure

```
pcb-schematic-chat-app/
├── mcp-server/           # MCP server for Claude integration
│   └── circuit_mcp_server.py
├── tools/                # CLI tools
│   ├── smart_drawer.py         # Main schematic generator
│   ├── yaml_to_kicad_sch.py    # KiCad schematic writer
│   ├── section_detector.py     # YAML-driven section detection
│   ├── circuit_graph.py        # Circuit graph representation
│   └── wire_router.py          # Wire routing engine
├── backend/              # Web API server
├── frontend/             # React web interface
├── examples/             # Example YAML circuits
│   ├── brake_driver_improved_gate.yml
│   ├── test_battery_led.yml
│   ├── test_gate_driver.yml
│   ├── test_ldo.yml
│   └── test_rc_snubber.yml
└── output/               # Generated schematics
```

## Example Workflow

1. **Start with conversation**: "I need a 12V to 5V LDO circuit with input/output filtering"

2. **AI generates YAML** with proper sections and footprints

3. **Generate preview**: Quick WireViz diagram to verify connections

4. **Iterate**: Adjust component values, add protection circuits

5. **Generate KiCad schematic**: Production-ready hierarchical schematic

6. **Validate**: Run KiCad ERC to check for errors

7. **Export**: Generate BOM, proceed to PCB layout

## CLI Usage

```bash
# Generate KiCad schematic from YAML
cd tools
python smart_drawer.py ../examples/my_circuit.yml -o ../output/my_circuit/

# Run ERC check (requires KiCad 9.0+)
& 'C:\Program Files\KiCad\9.0\bin\kicad-cli.exe' sch erc output/my_circuit/my_circuit.kicad_sch
```

## Requirements

- Python 3.9+
- KiCad 9.0+ (for ERC validation)
- Node.js 18+ (for web interface)
- Claude Desktop (for MCP integration)
- **Graphviz** (system install required for WireViz diagrams)

### System Dependencies

**Graphviz** (required for WireViz diagram generation):
```bash
# Windows (via Chocolatey)
choco install graphviz

# Windows (via winget)
winget install graphviz

# macOS
brew install graphviz

# Ubuntu/Debian
sudo apt install graphviz
```

### Environment Variables

For the **web interface**, create a `.env` file in `backend/`:
```bash
GROQ_API_KEY=your_groq_api_key_here
```

Get a free API key from [Groq Console](https://console.groq.com/).

**Note:** The MCP server does NOT require an API key - it uses Claude directly.

### Python Dependencies

```
pyyaml
schemdraw
fastmcp
uvicorn
wireviz
groq  # Only for web interface
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Add tests for new component types in `examples/`
4. Run ERC validation on generated schematics
5. Submit a pull request

## License

MIT License

## Acknowledgments

- [WireViz](https://github.com/wireviz/WireViz) - Wire harness documentation
- [schemdraw](https://schemdraw.readthedocs.io/) - Circuit diagram drawing
- [KiCad](https://www.kicad.org/) - Open source EDA
- [FastMCP](https://github.com/jlowin/fastmcp) - MCP server framework
