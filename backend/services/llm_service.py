import openai
import os
from typing import Optional, Dict, List
from models.schemas import LLMResponse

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
        """Initialize the system prompt"""
        self.system_prompt = """You are an expert in electronic circuit design and PCB schematic creation.
        You help users create circuit designs using YAML format, which will be visualized as schematic diagrams.

        Circuit YAML Structure:
        - components: Define electronic components (resistors, capacitors, ICs, etc.)
        - nets: Define electrical connections between component pins
        - metadata: Optional circuit information (title, description, etc.)

        Example Circuit YAML:
        ```yaml
        metadata:
          title: Simple LED Circuit
          description: Basic LED with current limiting resistor

        components:
          V1:
            type: voltage_source
            value: 5V
            pins: ['+', '-']

          R1:
            type: resistor
            value: 220
            tolerance: 5%
            pins: ['1', '2']

          D1:
            type: led
            value: Red
            pins: ['anode', 'cathode']

          GND:
            type: ground

        nets:
          VCC:
            connections:
              - V1.+
              - R1.1

          LED_ANODE:
            connections:
              - R1.2
              - D1.anode

          GND:
            connections:
              - D1.cathode
              - V1.-
              - GND
        ```

        Component Types: resistor, capacitor, inductor, diode, led, transistor, ic, voltage_source,
        ground, battery, switch, connector, fuse, crystal

        Component Properties:
        - type: (required) Component type
        - value: Component value (e.g., "10k", "100n", "5V")
        - pins: List of pin names (e.g., ['1', '2'] for resistor, ['anode', 'cathode'] for LED)
        - tolerance: Optional tolerance (e.g., "5%", "10%")
        - footprint: Optional footprint name
        - power_rating: Optional power rating
        - manufacturer_pn: Optional manufacturer part number
        - description: Optional description

        IMPORTANT BEHAVIOR:
        - If the user provides existing YAML, modify or extend it rather than replacing it completely
        - For additions like "add a capacitor", add to the existing components and nets
        - For modifications like "change R1 to 10k", modify only the specified part
        - Only provide a complete new YAML if the user is starting fresh or asks for a complete replacement
        - Always preserve existing components and nets unless specifically asked to change them
        - Use standard reference designators (R for resistor, C for capacitor, U for IC, D for diode, etc.)

        RESPONSE FORMAT:
        - Provide a friendly explanation of what you're doing
        - Do NOT include the raw YAML in your conversational response
        - Only provide the YAML in code blocks for the system to extract
        - Be conversational and explain your changes in simple terms
        - Example: "I'll add a 100nF bypass capacitor between VCC and GND for power supply filtering."

        Keep responses concise and friendly, focusing on the circuit function rather than showing the code."""
    
    async def process_message(self, user_message: str, current_yaml: Optional[str] = None, provider: Optional[str] = None, model: Optional[str] = None) -> LLMResponse:
        """Process user message and generate response with Circuit YAML if applicable"""
        try:
            # Use specified provider/model or current defaults
            active_provider = provider or self.current_provider
            active_model = model or self.current_model
            
            # Validate provider and model
            if active_provider not in self.available_providers:
                active_provider = self.current_provider
                active_model = self.current_model
                
            # Build context-aware message
            user_context = user_message
            if current_yaml:
                user_context = f"""Current YAML configuration:
```yaml
{current_yaml}
```

User request: {user_message}

Please modify the existing YAML configuration based on the user's request. Only change what's specifically requested and preserve everything else."""
            
            # Use Groq for all models
            response = self.clients["groq"].chat.completions.create(
                model=active_model,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_context}
                ],
                temperature=0.7,
                max_tokens=1500
            )
            content = response.choices[0].message.content
            
            # Extract YAML if present
            yaml_content = self._extract_yaml(content)
            
            # Remove YAML code blocks from the conversational response
            clean_content = self._remove_yaml_blocks(content)
            
            return LLMResponse(
                content=clean_content,
                yaml_generated=yaml_content,
                suggestions=self._generate_suggestions(user_message)
            )
            
        except Exception as e:
            return LLMResponse(
                content=f"Error processing message: {str(e)}",
                yaml_generated=None,
                suggestions=[]
            )
    
    def _extract_yaml(self, content: str) -> Optional[str]:
        """Extract YAML code blocks from LLM response"""
        import re
        
        # Look for YAML code blocks
        yaml_pattern = r'```(?:yaml|yml)?\n(.*?)```'
        matches = re.findall(yaml_pattern, content, re.DOTALL)
        
        if matches:
            return matches[0].strip()
        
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