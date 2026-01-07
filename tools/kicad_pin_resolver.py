#!/usr/bin/env python3
"""
KiCad Pin Resolver - Dynamic pin matching for any KiCad symbol.

This module provides scalable pin resolution by:
1. Parsing KiCad symbol files to extract pin names and numbers
2. Matching YAML pinlabels to KiCad pin names semantically
3. Caching parsed symbols for performance

Usage:
    from kicad_pin_resolver import KiCadPinResolver

    resolver = KiCadPinResolver()
    kicad_pin = resolver.resolve_pin(
        lib_id="Regulator_Linear:AMS1117-3.3",
        yaml_pin=1,
        yaml_pinlabel="IN"
    )
    # Returns "3" (KiCad pin number for VI/VIN input)
"""

import os
import re
import glob
from pathlib import Path
from typing import Dict, Optional, List, Tuple


# Default KiCad installation paths
KICAD_PATHS = [
    "C:/Program Files/KiCad/9.0/share/kicad/symbols",
    "C:/Program Files/KiCad/8.0/share/kicad/symbols",
    "/usr/share/kicad/symbols",
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
]


class KiCadPinResolver:
    """
    Resolves YAML pins to KiCad pins by matching pinlabels to symbol pin names.

    This provides scalable pin resolution that works with ANY KiCad symbol
    without hardcoding pin translations.
    """

    # Semantic pin name aliases - grouped by function
    # Each group contains variations that mean the same thing
    PIN_ALIASES = {
        # Power input
        'input': ['IN', 'VIN', 'VI', 'INPUT', 'V+', 'VCC', 'VDD', 'VS+', 'V_IN'],

        # Power output
        'output': ['OUT', 'VOUT', 'VO', 'OUTPUT', 'VS-', 'V_OUT'],

        # Ground
        'ground': ['GND', 'VSS', 'GROUND', 'GND/ADJ', 'ADJ', 'AGND', 'DGND', 'PGND', 'COM'],

        # Diode terminals
        'anode': ['A', 'ANODE', '+', 'POS', 'POSITIVE'],
        'cathode': ['K', 'CATHODE', '-', 'NEG', 'NEGATIVE'],

        # MOSFET terminals
        'gate': ['G', 'GATE'],
        'drain': ['D', 'DRAIN'],
        'source': ['S', 'SOURCE'],

        # BJT terminals
        'base': ['B', 'BASE'],
        'collector': ['C', 'COLLECTOR'],
        'emitter': ['E', 'EMITTER'],

        # Optocoupler (LED side)
        'opto_anode': ['A', 'ANODE', '1', 'LED+'],
        'opto_cathode': ['K', 'CATHODE', '2', 'LED-'],

        # Optocoupler (transistor side)
        'opto_emitter': ['E', 'EMITTER', '3'],
        'opto_collector': ['C', 'COLLECTOR', '4'],

        # Relay coil (A1/A2 are EN50005 standard)
        'coil_plus': ['A1', 'COIL+', 'COIL1', '+', 'COIL+'],
        'coil_minus': ['A2', 'COIL-', 'COIL2', '-', 'COIL-'],

        # Relay contacts (EN50005 standard: 11=COM, 12=NC, 14=NO)
        'relay_com': ['11', 'COM', 'COMMON', 'C', '5'],  # 5 is YAML convention for COM
        'relay_nc': ['12', 'NC', 'NORMALLY_CLOSED', '3'],  # 3 is YAML convention for NC
        'relay_no': ['14', 'NO', 'NORMALLY_OPEN', '4'],  # 4 is YAML convention for NO

        # Generic numbered pins (fallback)
        'pin1': ['1', 'P1', 'PIN1'],
        'pin2': ['2', 'P2', 'PIN2'],
        'pin3': ['3', 'P3', 'PIN3'],
        'pin4': ['4', 'P4', 'PIN4'],
        'pin5': ['5', 'P5', 'PIN5'],
    }

    def __init__(self, kicad_path: str = None):
        """
        Initialize the pin resolver.

        Args:
            kicad_path: Path to KiCad symbols directory. Auto-detected if None.
        """
        self.kicad_path = kicad_path or self._find_kicad_path()

        # Cache: lib_id -> {pin_name: pin_number}
        self._symbol_pins_cache: Dict[str, Dict[str, str]] = {}

        # Build reverse alias map: normalized_name -> [variations]
        self._build_alias_map()

    def _find_kicad_path(self) -> Optional[str]:
        """Find the KiCad symbols directory."""
        for path in KICAD_PATHS:
            if os.path.isdir(path):
                return path
        return None

    def _build_alias_map(self) -> None:
        """Build reverse mapping from any alias to its group."""
        self._alias_groups: Dict[str, str] = {}  # alias -> group_name

        for group_name, aliases in self.PIN_ALIASES.items():
            for alias in aliases:
                self._alias_groups[alias.upper()] = group_name

    def _get_alias_group(self, name: str) -> Optional[str]:
        """Get the semantic group for a pin name."""
        return self._alias_groups.get(name.upper())

    def _parse_symbol_pins(self, lib_id: str) -> Dict[str, str]:
        """
        Parse KiCad symbol file to extract pin name -> pin number mapping.

        Args:
            lib_id: KiCad library ID (e.g., "Regulator_Linear:AMS1117-3.3")

        Returns:
            Dict mapping pin names to pin numbers
        """
        # Check cache
        if lib_id in self._symbol_pins_cache:
            return self._symbol_pins_cache[lib_id]

        pins = {}

        if not self.kicad_path:
            return pins

        # Parse lib_id
        if ':' not in lib_id:
            return pins

        lib_name, symbol_name = lib_id.split(':', 1)
        lib_file = os.path.join(self.kicad_path, f"{lib_name}.kicad_sym")

        if not os.path.exists(lib_file):
            return pins

        try:
            with open(lib_file, 'r', encoding='utf-8') as f:
                content = f.read()

            # Find the symbol definition - need to handle nested sub-symbols
            # First, find where our symbol starts
            symbol_start = content.find(f'(symbol "{symbol_name}"')
            if symbol_start < 0:
                # Try partial match
                pattern = rf'\(symbol\s+"[^"]*{re.escape(symbol_name)}[^"]*"'
                match = re.search(pattern, content)
                if match:
                    symbol_start = match.start()

            if symbol_start >= 0:
                # Find matching closing paren by counting depth
                depth = 0
                symbol_end = symbol_start
                for i, c in enumerate(content[symbol_start:]):
                    if c == '(':
                        depth += 1
                    elif c == ')':
                        depth -= 1
                        if depth == 0:
                            symbol_end = symbol_start + i + 1
                            break

                symbol_content = content[symbol_start:symbol_end]

                # Check if symbol extends another - if so, get pins from parent
                extends_match = re.search(r'\(extends\s+"([^"]+)"', symbol_content)
                if extends_match:
                    parent_symbol = extends_match.group(1)
                    # Recursively get pins from parent (same library)
                    parent_pins = self._parse_symbol_pins(f"{lib_name}:{parent_symbol}")
                    pins.update(parent_pins)

                # Method 1: Try to get pins from Sim.Pins property
                # Format: (property "Sim.Pins" "1=K 2=A" ...)
                sim_pins_match = re.search(r'property\s+"Sim\.Pins"\s+"([^"]+)"', symbol_content)
                if sim_pins_match:
                    sim_pins_str = sim_pins_match.group(1)
                    # Parse "1=K 2=A" format
                    for pair in sim_pins_str.split():
                        if '=' in pair:
                            pin_num, pin_name = pair.split('=', 1)
                            pins[pin_name.upper()] = pin_num

                # Method 2: Parse actual pin definitions in sub-symbols
                # Need to handle each (pin ...) block separately
                pin_starts = [m.start() for m in re.finditer(r'\(pin\s+\w+\s+\w+', symbol_content)]

                for pin_start in pin_starts:
                    # Find the closing ) for this pin definition
                    pin_depth = 0
                    pin_end = pin_start
                    for i, c in enumerate(symbol_content[pin_start:]):
                        if c == '(':
                            pin_depth += 1
                        elif c == ')':
                            pin_depth -= 1
                            if pin_depth == 0:
                                pin_end = pin_start + i + 1
                                break

                    pin_content = symbol_content[pin_start:pin_end]

                    name_match = re.search(r'\(name\s+"([^"]+)"', pin_content)
                    number_match = re.search(r'\(number\s+"([^"]+)"', pin_content)

                    if name_match and number_match:
                        pin_name = name_match.group(1)
                        pin_number = number_match.group(1)

                        # If pin name is meaningful (not ~ or empty), use it
                        if pin_name and pin_name != '~':
                            if pin_name.upper() not in pins:
                                pins[pin_name.upper()] = pin_number
                        else:
                            # Pin name is hidden - use pin NUMBER as the identifier
                            # This handles relays with A1, A2, 11, 12, 14 numbering
                            if pin_number.upper() not in pins:
                                pins[pin_number.upper()] = pin_number

        except Exception as e:
            print(f"Warning: Failed to parse symbol {lib_id}: {e}")

        # Cache result
        self._symbol_pins_cache[lib_id] = pins
        return pins

    def _match_pin_name(self, yaml_pinlabel: str, symbol_pins: Dict[str, str]) -> Optional[str]:
        """
        Match a YAML pinlabel to a KiCad pin number.

        Args:
            yaml_pinlabel: Pin label from YAML (e.g., "IN", "GND", "OUT")
            symbol_pins: Dict of KiCad pin names to numbers

        Returns:
            KiCad pin number if matched, None otherwise
        """
        yaml_upper = yaml_pinlabel.upper()

        # 1. Try exact match
        if yaml_upper in symbol_pins:
            return symbol_pins[yaml_upper]

        # 2. Try semantic group matching
        yaml_group = self._get_alias_group(yaml_upper)

        if yaml_group:
            # Find any symbol pin in the same semantic group
            for pin_name, pin_num in symbol_pins.items():
                pin_group = self._get_alias_group(pin_name)
                if pin_group == yaml_group:
                    return pin_num

        # 3. Try substring matching (e.g., "IN" matches "VIN")
        for pin_name, pin_num in symbol_pins.items():
            if yaml_upper in pin_name or pin_name in yaml_upper:
                return pin_num

        return None

    def resolve_pin(self, lib_id: str, yaml_pin, yaml_pinlabel: str = None,
                    all_pinlabels: List[str] = None) -> str:
        """
        Resolve a YAML pin to its KiCad pin number.

        Args:
            lib_id: KiCad library ID (e.g., "Device:D", "Relay:Relay_SPDT")
            yaml_pin: Pin number from YAML (1-indexed, can be int or str)
            yaml_pinlabel: Optional pin label from YAML (e.g., "A", "K", "IN")
            all_pinlabels: Optional list of all pinlabels for the component

        Returns:
            KiCad pin number as string
        """
        # Ensure yaml_pin is an int for comparisons
        try:
            yaml_pin_int = int(yaml_pin)
        except (ValueError, TypeError):
            yaml_pin_int = 0

        # Parse symbol to get pin mapping
        symbol_pins = self._parse_symbol_pins(lib_id)

        # If we have a pinlabel, try to match by name
        if yaml_pinlabel:
            matched_pin = self._match_pin_name(yaml_pinlabel, symbol_pins)
            if matched_pin:
                return matched_pin

        # If we have all pinlabels, try matching by position
        if all_pinlabels and yaml_pin_int > 0 and len(all_pinlabels) >= yaml_pin_int:
            label = all_pinlabels[yaml_pin_int - 1]  # 0-indexed
            matched_pin = self._match_pin_name(label, symbol_pins)
            if matched_pin:
                return matched_pin

        # Fallback: use pin number directly
        return str(yaml_pin)

    def get_pin_mapping(self, lib_id: str, yaml_pins: List[int],
                        yaml_pinlabels: List[str] = None) -> Dict[str, str]:
        """
        Get complete pin mapping for a component.

        Args:
            lib_id: KiCad library ID
            yaml_pins: List of YAML pin numbers
            yaml_pinlabels: Optional list of pin labels

        Returns:
            Dict mapping YAML pin numbers (as strings) to KiCad pin numbers
        """
        mapping = {}

        for i, yaml_pin in enumerate(yaml_pins):
            pinlabel = yaml_pinlabels[i] if yaml_pinlabels and i < len(yaml_pinlabels) else None
            kicad_pin = self.resolve_pin(lib_id, yaml_pin, pinlabel, yaml_pinlabels)
            mapping[str(yaml_pin)] = kicad_pin

        return mapping


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("KiCad Pin Resolver Test")
    print("=" * 60)

    resolver = KiCadPinResolver()

    # Test cases - using actual KiCad library names
    test_cases = [
        # (lib_id, yaml_pins, yaml_pinlabels, description, expected_mapping)
        ("Regulator_Linear:AMS1117-3.3", [1, 2, 3], ["IN", "GND", "OUT"], "Voltage Regulator",
         {"1": "3", "2": "1", "3": "2"}),  # IN→VI(3), GND→GND(1), OUT→VO(2)
        ("Device:D", [1, 2], ["A", "K"], "Diode",
         {"1": "2", "2": "1"}),  # A→2, K→1 (KiCad has K=1, A=2)
        ("Device:LED", [1, 2], ["A", "K"], "LED",
         {"1": "2", "2": "1"}),  # Same as diode
        ("Relay:Relay_SPDT", [1, 2, 3, 4, 5], ["Coil+", "Coil-", "NC", "NO", "COM"], "Relay",
         {"1": "A1", "2": "A2", "3": "12", "4": "14", "5": "11"}),  # EN50005 standard
        ("Transistor_FET:Q_NMOS_GDS", [1, 2, 3], ["G", "D", "S"], "NMOS FET",
         {"1": "1", "2": "2", "3": "3"}),  # Direct 1:1
        ("Isolator:PC817", [1, 2, 3, 4], ["Anode", "Cathode", "Emitter", "Collector"], "Optocoupler",
         {"1": "1", "2": "2", "3": "3", "4": "4"}),  # Direct 1:1
    ]

    passed = 0
    failed = 0

    for lib_id, yaml_pins, yaml_pinlabels, description, expected in test_cases:
        print(f"\n{description}: {lib_id}")
        print(f"  YAML pins: {yaml_pins}")
        print(f"  YAML labels: {yaml_pinlabels}")

        mapping = resolver.get_pin_mapping(lib_id, yaml_pins, yaml_pinlabels)
        print(f"  KiCad mapping: {mapping}")
        print(f"  Expected:      {expected}")

        # Validate against expected
        if mapping == expected:
            print(f"  [PASS]")
            passed += 1
        else:
            print(f"  [FAIL]")
            for key in expected:
                if mapping.get(key) != expected[key]:
                    print(f"    Mismatch: pin {key} got {mapping.get(key)}, expected {expected[key]}")
            failed += 1

        # Show individual resolution
        for i, yaml_pin in enumerate(yaml_pins):
            label = yaml_pinlabels[i] if yaml_pinlabels else None
            kicad_pin = resolver.resolve_pin(lib_id, yaml_pin, label, yaml_pinlabels)
            print(f"    YAML {yaml_pin} ({label}) -> KiCad {kicad_pin}")

    print("\n" + "=" * 60)
    print(f"Test complete! {passed} passed, {failed} failed")
    print("=" * 60)
