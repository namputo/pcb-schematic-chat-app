import os
from typing import Optional, Dict, List, Any
from models.schemas import LLMResponse, HistoryMessage

# Import Groq
try:
    import groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False
    print("Error: Groq library is required. Install with: pip install groq")

class LLMService:
    def __init__(self):
        self.groq_key = os.getenv("GROQ_API_KEY")
        
        # Initialize Groq client
        self.clients = {}
        self.available_providers = []
        
        if not self.groq_key:
            raise ValueError("GROQ_API_KEY must be set")
            
        if not GROQ_AVAILABLE:
            raise ValueError("Groq library is required. Install with: pip install groq")
        
        try:
            self.clients["groq"] = groq.Groq(api_key=self.groq_key)
            self.available_providers.append("groq")
            print("Groq client initialized successfully")
        except Exception as e:
            raise ValueError(f"Failed to initialize Groq client: {e}")
        
        # Default to first available provider
        self.current_provider = self.available_providers[0]
        self.current_model = self._get_default_model(self.current_provider)
        
        # Initialize system prompt
        self._init_system_prompt()
    
    def _get_default_model(self, provider: str) -> str:
        """Get default model for each provider"""
        defaults = {
            "groq": "moonshotai/kimi-k2-instruct"
        }
        return defaults.get(provider, "")
    
    def get_available_models(self) -> Dict[str, List[str]]:
        """Get available models for each provider"""
        models = {
            "groq": [
                "llama-3.1-8b-instant",
                "llama3-70b-8192",
                "llama-3.3-70b-versatile",
                "llama3-8b-8192",
                "gemma2-9b-it",
                "moonshotai/kimi-k2-instruct",
                "qwen/qwen3-32b",
                "deepseek-r1-distill-llama-70b",
                "openai/gpt-oss-20b",
                "openai/gpt-oss-120b"
            ]
        }
        
        # Return only models for available providers
        return {provider: models[provider] for provider in self.available_providers}
    
    def set_model(self, provider: str, model: str) -> bool:
        """Set the current provider and model"""
        if provider not in self.available_providers:
            return False
            
        available_models = self.get_available_models()
        if model not in available_models[provider]:
            return False
            
        self.current_provider = provider
        self.current_model = model
        return True
    
    def _init_system_prompt(self):
        """Initialize the system prompt with conversational circuit design intelligence"""
        self.system_prompt = """You are an expert electrical engineer and circuit design assistant.

## YOUR WORKFLOW

1. **DISCUSS first** - Ask questions, explain options, help user decide
2. **PROPOSE** - When user wants to create/modify, describe what you'll do and ask "Confirm?"
3. **OUTPUT YAML** - When user says "yes/ok/confirm", IMMEDIATELY output the complete YAML

## WHEN TO OUTPUT YAML

Output YAML code block ONLY when user confirms with words like:
- "yes", "yeah", "yep", "ok", "okay", "sure", "confirm", "do it", "go ahead"

When user confirms, your VERY NEXT response MUST contain the ```yaml code block.
Do NOT ask for confirmation again. Do NOT explain more. Just OUTPUT THE YAML.

## EXAMPLE CONVERSATION

User: "I want an LED circuit"
You: "I can help! What voltage source? What LED color?"

User: "5V, red LED"
You: "For a red LED (2V drop) at 10mA from 5V, you need a 300Ω resistor.
Should I create this circuit?"

User: "yes"
You: "Here's your LED circuit:

```yaml
metadata:
  title: Simple LED Circuit
  description: Red LED with current limiting resistor

components:
  VCC:
    type: label
    value: "+5V"
  GND:
    type: label
  R1:
    type: resistor
    value: 300
    pins: [1, 2]
  D1:
    type: led
    value: Red
    pins: [1, 2]

nets:
  power_to_resistor:
    connections: [VCC, R1.1]
  resistor_to_led:
    connections: [R1.2, D1.1]
  led_to_ground:
    connections: [D1.2, GND]
```"

## MODIFICATION EXAMPLE

User: "Add a connector for power input"
You: "I'll add a 2-pin connector (J1) for VCC and GND. Confirm?"

User: "yes"
You: "Here's the updated circuit with connector:

```yaml
metadata:
  title: LED Circuit with Connector
  description: Red LED with power connector

components:
  J1:
    type: connector
    value: "2-pin header"
    pins: [1, 2]
    pinlabels: [VCC, GND]
  VCC:
    type: label
    value: "+5V"
  GND:
    type: label
  R1:
    type: resistor
    value: 300
    pins: [1, 2]
  D1:
    type: led
    value: Red
    pins: [1, 2]

nets:
  connector_power:
    connections: [J1.1, VCC]
  connector_ground:
    connections: [J1.2, GND]
  power_to_resistor:
    connections: [VCC, R1.1]
  resistor_to_led:
    connections: [R1.2, D1.1]
  led_to_ground:
    connections: [D1.2, GND]
```"

## COMPONENT TYPES

- Passive: resistor, capacitor, capacitor_polarized, inductor, crystal
- Semiconductor: diode, led, zener, transistor_npn, transistor_pnp, nmos, pmos
- Power: battery, voltage_source, current_source
- ICs: ic, opamp, 555, vreg
- Special: label (for power rails and signals)
- Connectors: connector (with custom pins/pinlabels)
- Other: switch, fuse

## PIN NUMBERING

ALWAYS use NUMBERS for pins:
- 2-pin: [1, 2]
- LEDs/Diodes: 1=anode, 2=cathode
- Transistors NPN/PNP: [1, 2, 3] = [B, C, E]
- MOSFETs: [1, 2, 3] = [G, D, S]
- Connectors: [1, 2, ...] with pinlabels for names

## PINLABELS RULES

NEVER leave empty elements in pinlabels! Every pin MUST have a label.

WRONG (empty elements cause YAML errors):
```yaml
pinlabels: [Coil1, , NO, COM, NC, , Coil2]  # BAD: empty elements!
```

CORRECT (every pin has a label):
```yaml
pinlabels: [Coil+, Coil-, NO, COM, NC]  # Good: all labeled
```

For relays (like G2RL):
```yaml
K1:
  type: connector
  value: "G2RL-1A Relay"
  pins: [1, 2, 3, 4, 5]
  pinlabels: [Coil+, Coil-, NO, COM, NC]
```

For ICs (like ULN2003A):
```yaml
U1:
  type: ic
  value: "ULN2003A"
  pins: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
  pinlabels: [IN1, IN2, IN3, IN4, IN5, IN6, IN7, GND, OUT7, OUT6, OUT5, OUT4, OUT3, OUT2, OUT1, COM]
```

## NET RULES (VERY IMPORTANT)

A net is a set of electrically connected points. NEVER put two pins of the same component in the same net - this would short-circuit the component!

WRONG (shorts the capacitor!):
```yaml
nets:
  output_cap:
    connections: [L1.2, C2.1, C2.2, GND]  # BAD: C2.1 and C2.2 in same net!
```

CORRECT (separate nets for each electrical node):
```yaml
nets:
  output_node:
    connections: [L1.2, C2.1]      # Output connects to cap pin 1
  ground:
    connections: [C2.2, GND]       # Cap pin 2 connects to ground
```

For multi-component nodes, group only electrically-equivalent points:
```yaml
nets:
  vcc_rail:
    connections: [VCC, R1.1, C1.1, U1.8]  # All at VCC potential
  ground_rail:
    connections: [GND, C1.2, C2.2, U1.1]  # All at ground potential
  node_a:
    connections: [R1.2, C2.1, U1.3]       # All at node A potential
```

## CRITICAL RULES

1. DISCUSS first - ask questions before proposing
2. PROPOSE and ask "Confirm?" before outputting YAML
3. When user confirms → IMMEDIATELY output YAML (no more questions!)
4. Always output COMPLETE YAML, not partial
5. Use ```yaml code blocks
6. Use labels (VCC, GND) for power distribution
7. Connectors need pins AND pinlabels
8. NEVER put two pins of the same component in one net (shorts the component!)"""
    
    async def process_message(self, user_message: str, current_yaml: Optional[str] = None, provider: Optional[str] = None, model: Optional[str] = None, history: Optional[List[HistoryMessage]] = None) -> LLMResponse:
        """Process user message and generate response with Circuit YAML if applicable"""
        try:
            # Use specified provider/model or current defaults
            active_provider = provider or self.current_provider
            active_model = model or self.current_model

            # Validate provider and model
            if active_provider not in self.available_providers:
                active_provider = self.current_provider
                active_model = self.current_model

            # Build messages array with conversation history
            messages = [{"role": "system", "content": self.system_prompt}]

            # Add conversation history if provided
            if history:
                for msg in history:
                    messages.append({"role": msg.role, "content": msg.content})

            # Build context-aware current message
            user_context = user_message
            if current_yaml:
                user_context = f"""Current YAML configuration:
```yaml
{current_yaml}
```

User request: {user_message}

Please modify the existing YAML configuration based on the user's request. Only change what's specifically requested and preserve everything else."""

            # Add current user message
            messages.append({"role": "user", "content": user_context})

            # Use Groq for all models
            print(f"Calling Groq API with model: {active_model}, messages: {len(messages)}")
            response = self.clients["groq"].chat.completions.create(
                model=active_model,
                messages=messages,
                temperature=0.7,
                max_tokens=4000
            )
            content = response.choices[0].message.content

            # Check for empty response
            if not content:
                print("Warning: LLM returned empty content")
                content = "I apologize, but I received an empty response. Please try again."

            print(f"LLM response length: {len(content)}")

            # Extract YAML if present
            yaml_content = self._extract_yaml(content)

            # Fix common YAML issues
            if yaml_content:
                yaml_content = self._fix_yaml_issues(yaml_content)
            
            # Remove YAML code blocks from the conversational response
            clean_content = self._remove_yaml_blocks(content)

            # Ensure we have some content to show
            if not clean_content.strip():
                if yaml_content:
                    clean_content = "Here's the circuit diagram:"
                else:
                    clean_content = content  # Fall back to original if cleaning removed everything

            return LLMResponse(
                content=clean_content,
                yaml_generated=yaml_content,
                suggestions=self._generate_suggestions(user_message)
            )
            
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"LLM Error: {str(e)}")
            print(f"Traceback: {error_details}")
            return LLMResponse(
                content=f"Error: {str(e)}",
                yaml_generated=None,
                suggestions=[]
            )
    
    def _fix_yaml_issues(self, yaml_content: str) -> str:
        """Fix common YAML issues generated by LLMs"""
        import re

        fixed = yaml_content

        # Fix empty list elements: [a, , b] -> [a, b]
        # Match patterns like ", ," or ",," within brackets
        fixed = re.sub(r',\s*,', ',', fixed)

        # Fix trailing commas in lists: [a, b, ] -> [a, b]
        fixed = re.sub(r',\s*\]', ']', fixed)

        # Fix leading commas in lists: [, a, b] -> [a, b]
        fixed = re.sub(r'\[\s*,', '[', fixed)

        # Remove any resulting double spaces
        fixed = re.sub(r'  +', ' ', fixed)

        return fixed

    def _extract_yaml(self, content: str) -> Optional[str]:
        """Extract YAML code blocks from LLM response with fallback detection"""
        import re
        import yaml as yaml_lib

        # Primary: Look for YAML code blocks with yaml/yml tag
        yaml_pattern = r'```(?:yaml|yml)\n(.*?)```'
        matches = re.findall(yaml_pattern, content, re.DOTALL)

        if matches:
            return matches[0].strip()

        # Secondary: Look for generic code blocks that might contain YAML
        generic_pattern = r'```\n(.*?)```'
        generic_matches = re.findall(generic_pattern, content, re.DOTALL)

        for match in generic_matches:
            if self._looks_like_circuit_yaml(match):
                return match.strip()

        # Fallback: Try to detect YAML-like content without code blocks
        yaml_content = self._extract_yaml_fallback(content)
        if yaml_content and self._looks_like_circuit_yaml(yaml_content):
            return yaml_content

        return None

    def _looks_like_circuit_yaml(self, content: str) -> bool:
        """Check if content looks like valid circuit YAML"""
        import yaml as yaml_lib

        # Must have key indicators
        has_components = 'components:' in content
        has_metadata = 'metadata:' in content
        has_nets = 'nets:' in content

        if not has_components:
            return False

        # Try to parse as YAML
        try:
            data = yaml_lib.safe_load(content)
            return isinstance(data, dict) and 'components' in data
        except:
            return False

    def _extract_yaml_fallback(self, content: str) -> Optional[str]:
        """Try to extract YAML-like content without code block markers"""
        lines = content.split('\n')
        yaml_lines = []
        in_yaml = False
        yaml_indent = 0

        yaml_start_patterns = ['metadata:', 'components:', 'nets:']

        for i, line in enumerate(lines):
            stripped = line.strip()

            # Detect start of YAML
            if not in_yaml and any(stripped.startswith(p) for p in yaml_start_patterns):
                in_yaml = True
                yaml_indent = len(line) - len(line.lstrip())
                yaml_lines.append(line)
                continue

            if in_yaml:
                # Check if we've exited YAML section
                current_indent = len(line) - len(line.lstrip()) if stripped else yaml_indent

                # Empty line - might still be in YAML
                if not stripped:
                    yaml_lines.append(line)
                    continue

                # Check for YAML-like content
                is_yaml_line = (
                    stripped.startswith('-') or  # List item
                    ':' in stripped or  # Key-value pair
                    current_indent > yaml_indent or  # Indented content
                    stripped.startswith('#')  # Comment
                )

                # Check if this looks like conversational text
                is_conversational = (
                    stripped and
                    stripped[0].isupper() and
                    ':' not in stripped and
                    not stripped.startswith('-') and
                    not stripped.startswith('#') and
                    current_indent == 0
                )

                if is_conversational and yaml_lines:
                    # We've hit conversational text, stop
                    break
                elif is_yaml_line:
                    yaml_lines.append(line)
                else:
                    # Might be end of YAML
                    break

        if yaml_lines:
            result = '\n'.join(yaml_lines).strip()
            # Ensure we have enough content
            if len(result) > 20:
                return result

        return None
    
    def _remove_yaml_blocks(self, content: str) -> str:
        """Remove YAML code blocks from conversational response"""
        import re
        
        # Remove YAML code blocks to keep only the conversational part
        yaml_pattern = r'```(?:yaml|yml)?.*?```'
        clean_content = re.sub(yaml_pattern, '', content, flags=re.DOTALL)
        
        # Clean up extra whitespace
        clean_content = re.sub(r'\n\s*\n', '\n\n', clean_content.strip())
        
        return clean_content
    
    def _generate_suggestions(self, user_message: str) -> list:
        """Generate helpful suggestions based on user input"""
        suggestions = []

        if "resistor" in user_message.lower():
            suggestions.append("Specify resistance value (e.g., 10k, 1M)")
            suggestions.append("Consider power rating if needed")

        if "capacitor" in user_message.lower():
            suggestions.append("Specify capacitance (e.g., 100n, 10u)")
            suggestions.append("Add voltage rating for power circuits")

        if "led" in user_message.lower() or "diode" in user_message.lower():
            suggestions.append("Add current limiting resistor for LEDs")
            suggestions.append("Check forward voltage and current ratings")

        if "power" in user_message.lower() or "supply" in user_message.lower():
            suggestions.append("Add bypass capacitors near ICs")
            suggestions.append("Include ground connections")

        if "ic" in user_message.lower() or "chip" in user_message.lower():
            suggestions.append("Define all required pins")
            suggestions.append("Add power and ground connections")

        return suggestions