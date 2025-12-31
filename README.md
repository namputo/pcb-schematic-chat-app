# PCB Schematic Chat App

An interactive AI-powered chatbot for creating and visualizing electronic circuit schematics using YAML. This application helps electrical engineers and hobbyists design circuits through natural language conversation, automatically generating schematic diagrams that can be used as reference for KiCad designs.

## Features

- **Conversational Circuit Design**: Describe your circuit in natural language and let AI generate the YAML specification
- **Real-time Visualization**: Instantly see your circuit rendered as a schematic diagram using schemdraw
- **YAML-based Circuit Definition**: Define circuits with a simple, human-readable YAML format
- **Live Editing**: Edit YAML directly with syntax highlighting and see changes reflected immediately
- **Bill of Materials**: Automatically generate BOM from your circuit design
- **Multiple LLM Support**: Choose from various AI models via Groq API
- **Export Options**: Generate diagrams in SVG, PNG, or HTML formats
- **Component Library**: Support for resistors, capacitors, inductors, diodes, LEDs, transistors, ICs, and more

## Getting Started

### Prerequisites

- Python 3.9+
- Node.js 18+
- Groq API key

### Installation & Running

1. **Backend setup**:
   ```bash
   cd backend
   python -m venv venv
   venv\Scriptsctivate  # Windows
   pip install -r requirements.txt
   # Create .env with your GROQ_API_KEY
   python main.py
   ```

2. **Frontend setup**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open http://localhost:3000

## Usage

See [CIRCUIT_SCHEMA.md](CIRCUIT_SCHEMA.md) for complete YAML documentation.

**Example circuits** in `/examples` directory show how to define:
- LED circuits
- Voltage dividers
- RC filters

## Using with KiCad

This tool helps you **plan and visualize** circuits before KiCad implementation. Use the generated YAML and schematic diagrams as reference when creating your KiCad design.

## License

MIT License

## Acknowledgments

Forked from wireviz-chat-app and adapted for PCB schematic design using schemdraw.
