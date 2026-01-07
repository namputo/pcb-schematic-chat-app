#!/usr/bin/env python3
"""
KiCad Symbol Index - Scans KiCad libraries and provides symbol lookup.

This module solves the problem of finding the correct KiCad library:symbol
for a component value like "ULN2003A" -> "Transistor_Array:ULN2003A".

Usage:
    from kicad_symbol_index import SymbolResolver

    resolver = SymbolResolver()
    lib_id = resolver.resolve({"type": "ic", "value": "ULN2003A"})
    # Returns: "Transistor_Array:ULN2003A"
"""

import os
import re
import json
import glob
from pathlib import Path
from typing import Dict, Optional, List

from kicad_pin_resolver import KiCadPinResolver


# Default KiCad installation paths
KICAD_PATHS = [
    "C:/Program Files/KiCad/9.0/share/kicad/symbols",
    "C:/Program Files/KiCad/8.0/share/kicad/symbols",
    "/usr/share/kicad/symbols",
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
]

CACHE_FILE = Path(__file__).parent / ".kicad_symbol_cache.json"


class KiCadSymbolIndex:
    """
    Scans KiCad symbol libraries and builds a searchable index.

    Symbols are stored as: symbol_name -> "Library:symbol_name"
    """

    def __init__(self, kicad_path: str = None, use_cache: bool = True):
        """
        Initialize the symbol index.

        Args:
            kicad_path: Path to KiCad symbols directory. Auto-detected if None.
            use_cache: Whether to use cached index (faster startup).
        """
        self.symbols: Dict[str, str] = {}  # symbol_name -> full_lib_id
        self.kicad_path = kicad_path or self._find_kicad_path()

        if not self.kicad_path:
            print("Warning: KiCad symbols directory not found")
            return

        if use_cache and self._load_cache():
            return

        self._build_index()

        if use_cache:
            self._save_cache()

    def _find_kicad_path(self) -> Optional[str]:
        """Find the KiCad symbols directory."""
        for path in KICAD_PATHS:
            if os.path.isdir(path):
                return path
        return None

    def _load_cache(self) -> bool:
        """Load symbol index from cache file."""
        if not CACHE_FILE.exists():
            return False

        try:
            with open(CACHE_FILE, 'r') as f:
                data = json.load(f)

            # Verify cache is for same KiCad path
            if data.get('kicad_path') != self.kicad_path:
                return False

            self.symbols = data.get('symbols', {})
            print(f"Loaded {len(self.symbols)} symbols from cache")
            return True

        except Exception as e:
            print(f"Failed to load cache: {e}")
            return False

    def _save_cache(self) -> None:
        """Save symbol index to cache file."""
        try:
            with open(CACHE_FILE, 'w') as f:
                json.dump({
                    'kicad_path': self.kicad_path,
                    'symbols': self.symbols,
                }, f, indent=2)
            print(f"Cached {len(self.symbols)} symbols to {CACHE_FILE}")
        except Exception as e:
            print(f"Failed to save cache: {e}")

    def _build_index(self) -> None:
        """Scan all .kicad_sym files and extract symbol names."""
        print(f"Scanning KiCad symbols in: {self.kicad_path}")

        sym_files = glob.glob(os.path.join(self.kicad_path, "*.kicad_sym"))
        print(f"Found {len(sym_files)} library files")

        # Regex to match top-level symbol definitions
        # Format: (symbol "SYMBOL_NAME" ...)
        symbol_pattern = re.compile(r'^\s*\(symbol "([^"]+)"', re.MULTILINE)

        for sym_file in sym_files:
            lib_name = Path(sym_file).stem  # e.g., "Transistor_Array"

            try:
                with open(sym_file, 'r', encoding='utf-8') as f:
                    content = f.read()

                for match in symbol_pattern.finditer(content):
                    symbol = match.group(1)

                    # Skip sub-unit symbols (e.g., "ULN2003_0_1", "ULN2003_1_1")
                    if re.search(r'_\d+_\d+$', symbol):
                        continue

                    self.symbols[symbol] = f"{lib_name}:{symbol}"

            except Exception as e:
                print(f"Error reading {sym_file}: {e}")

        print(f"Indexed {len(self.symbols)} symbols")

    def find(self, name: str) -> Optional[str]:
        """
        Find a symbol by name.

        Args:
            name: Symbol name to find (e.g., "ULN2003A", "PC817")

        Returns:
            Full library ID (e.g., "Transistor_Array:ULN2003A") or None
        """
        # Exact match
        if name in self.symbols:
            return self.symbols[name]

        # Partial match (name contained in symbol)
        for sym, lib_id in self.symbols.items():
            if name in sym:
                return lib_id

        # Case-insensitive match
        name_lower = name.lower()
        for sym, lib_id in self.symbols.items():
            if name_lower == sym.lower():
                return lib_id

        return None

    def find_all(self, name: str) -> List[str]:
        """Find all symbols matching a name (for debugging)."""
        matches = []
        name_lower = name.lower()

        for sym, lib_id in self.symbols.items():
            if name_lower in sym.lower():
                matches.append(lib_id)

        return matches


class SymbolResolver:
    """
    Resolves component data to KiCad library IDs.

    Resolution priority:
    1. Explicit kicad_symbol field in component data
    2. Search by value in KiCad symbol index
    3. Connector by pin count
    4. Type fallback mapping

    Also handles pin translation between YAML pins and KiCad pins.
    """

    def __init__(self, kicad_path: str = None):
        """Initialize resolver with symbol index and pin resolver."""
        self.index = KiCadSymbolIndex(kicad_path)
        self.pin_resolver = KiCadPinResolver(kicad_path)

        # Fallback mappings for common types
        self.type_fallback = {
            "resistor": "Device:R",
            "capacitor": "Device:C",
            "capacitor_polarized": "Device:C_Polarized",
            "diode": "Device:D",
            "led": "Device:LED",
            "tvs": "Device:D_TVS",
            "zener": "Device:D_Zener",
            "nmos": "Device:Q_NMOS_GDS",
            "pmos": "Device:Q_PMOS_GDS",
            "npn": "Device:Q_NPN_BCE",
            "pnp": "Device:Q_PNP_BCE",
            "inductor": "Device:L",
            "fuse": "Device:Fuse",
            "crystal": "Device:Crystal",
            "transformer": "Device:Transformer",
            "relay": "Relay:Relay_SPDT",
            "vreg": "Regulator_Linear:LM7805_TO220",
            "ic": "Device:R",  # Generic fallback, should be resolved by value
        }

    # Generic types where value is NOT a part number (e.g., "100" = 100 ohms)
    # These should use type mapping directly, NOT search by value
    GENERIC_TYPES = {
        "resistor", "capacitor", "capacitor_polarized",
        "diode", "led", "inductor", "fuse", "tvs", "zener"
    }

    def resolve(self, comp_data: dict) -> Optional[str]:
        """
        Resolve component data to KiCad library ID.

        Resolution order:
        1. Explicit kicad_symbol field
        2. Generic types (R, C, LED) → type mapping (no value search)
        3. Connector → by pin count
        4. Specific ICs → search by value/MPN
        5. Final fallback by type

        Args:
            comp_data: Component data dict with keys like:
                - type: component type (resistor, capacitor, ic, etc.)
                - value: component value (ULN2003A, PC817, etc.)
                - kicad_symbol: explicit override (optional)
                - pins: list of pin numbers

        Returns:
            KiCad library ID (e.g., "Transistor_Array:ULN2003A") or None
        """
        # Skip label type components
        if comp_data.get('type') == 'label':
            return None

        comp_type = comp_data.get('type', '')

        # 1. Explicit override in YAML
        if 'kicad_symbol' in comp_data:
            return comp_data['kicad_symbol']

        # 2. Generic types → use type mapping DIRECTLY (no value search!)
        #    For these, "value" is a rating (100 ohms), not a part number
        if comp_type in self.GENERIC_TYPES:
            return self.type_fallback.get(comp_type)

        # 3. Connector by pin count
        if comp_type == 'connector':
            pins = comp_data.get('pins', [1, 2])
            return f"Connector_Generic:Conn_01x{len(pins):02d}"

        # 4. Specific ICs/parts → search by value (MPN)
        #    For these, "value" IS the part number (ULN2003A, PC817, etc.)
        value = comp_data.get('value', '')
        if value:
            found = self.index.find(value)
            if found:
                return found

        # 5. Final fallback by type
        if comp_type in self.type_fallback:
            return self.type_fallback[comp_type]

        # Unknown - return None (caller should handle)
        return None

    def translate_pin(self, lib_id: str, yaml_pin, pinlabel: str = None,
                      all_pinlabels: List[str] = None) -> str:
        """
        Translate a YAML pin number to KiCad pin number using semantic matching.

        This method uses KiCadPinResolver to match YAML pinlabels to actual
        KiCad symbol pin names, providing scalable pin resolution for ANY symbol.

        Args:
            lib_id: KiCad library ID (e.g., "Relay:Relay_SPDT")
            yaml_pin: Pin number from YAML (1-indexed)
            pinlabel: Optional pin label from YAML (e.g., "IN", "GND", "OUT")
            all_pinlabels: Optional list of all pinlabels for context

        Returns:
            KiCad pin number
        """
        return self.pin_resolver.resolve_pin(lib_id, yaml_pin, pinlabel, all_pinlabels)


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("KiCad Symbol Index Test")
    print("=" * 60)

    # Test index
    index = KiCadSymbolIndex(use_cache=False)  # Force rebuild for test

    test_symbols = [
        "ULN2003A",
        "PC817",
        "IRF540N",
        "AMS1117-3.3",
        "LM7805",
        "NE555",
        "ATmega328P",
    ]

    print("\n=== Symbol Lookup Test ===")
    for sym in test_symbols:
        result = index.find(sym)
        status = "OK" if result else "NOT FOUND"
        print(f"  {sym:20} -> {result or 'None':40} [{status}]")

    # Test resolver
    print("\n=== Resolver Test ===")
    resolver = SymbolResolver()

    test_components = [
        {"type": "ic", "value": "ULN2003A"},
        {"type": "ic", "value": "PC817"},
        {"type": "nmos", "value": "IRF540N"},
        {"type": "resistor", "value": "1k"},
        {"type": "connector", "pins": [1, 2, 3, 4, 5, 6]},
        {"type": "capacitor_polarized", "value": "10uF"},
        {"type": "ic", "value": "CustomChip", "kicad_symbol": "MyLib:CustomChip"},
    ]

    for comp in test_components:
        result = resolver.resolve(comp)
        print(f"  {comp.get('value', comp.get('type')):20} -> {result or 'None'}")

    print("\n" + "=" * 60)
    print("Test complete!")
    print("=" * 60)
