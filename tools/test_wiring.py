#!/usr/bin/env python3
"""
Test kicad-sch-api pin positions and wiring methods.

This script verifies that we can:
1. Get actual pin positions after placing a component
2. Wire between pins using the API

Run: python tools/test_wiring.py
Output: test_wiring.kicad_sch (open in KiCad to verify)
"""

import sys

try:
    import kicad_sch_api as ksa
except ImportError:
    print("Error: kicad-sch-api not installed. Run: pip install kicad-sch-api")
    sys.exit(1)


def test_pin_positions():
    """Test getting actual pin positions from placed components."""
    print("\n=== Test 1: Pin Positions ===\n")

    sch = ksa.create_schematic("Pin Position Test")

    # Place a resistor
    r1 = sch.components.add("Device:R", reference="R1", value="1k", position=(50, 50))
    print(f"Placed R1 at (50, 50)")

    # Try to get pin positions
    print("\nAttempting to get R1 pin positions...")

    # Method 1: list_component_pins
    try:
        pins = list(sch.list_component_pins("R1"))
        print(f"  list_component_pins returned: {pins}")
        for pin_info in pins:
            print(f"    Pin: {pin_info}")
    except AttributeError as e:
        print(f"  list_component_pins not available: {e}")

    # Method 2: get_component_pin_position
    try:
        pos1 = sch.get_component_pin_position("R1", "1")
        pos2 = sch.get_component_pin_position("R1", "2")
        print(f"  get_component_pin_position('R1', '1') = {pos1}")
        print(f"  get_component_pin_position('R1', '2') = {pos2}")
    except AttributeError as e:
        print(f"  get_component_pin_position not available: {e}")

    # Method 3: Check component object
    try:
        print(f"\nComponent object attributes: {dir(r1)}")
        if hasattr(r1, 'pins'):
            print(f"  r1.pins = {r1.pins}")
        if hasattr(r1, 'get_pin'):
            print(f"  r1.get_pin('1') = {r1.get_pin('1')}")
        if hasattr(r1, 'get_pin_position'):
            print(f"  r1.get_pin_position('1') = {r1.get_pin_position('1')}")
    except Exception as e:
        print(f"  Component introspection error: {e}")

    return sch


def test_wiring():
    """Test wiring between component pins."""
    print("\n=== Test 2: Wiring ===\n")

    sch = ksa.create_schematic("Wiring Test")

    # Place two resistors
    r1 = sch.components.add("Device:R", reference="R1", value="1k", position=(50, 50))
    r2 = sch.components.add("Device:R", reference="R2", value="2k", position=(80, 50))
    print(f"Placed R1 at (50, 50), R2 at (80, 50)")

    # Method 1: add_wire_between_pins
    print("\nAttempting add_wire_between_pins('R1', '2', 'R2', '1')...")
    try:
        sch.add_wire_between_pins("R1", "2", "R2", "1")
        print("  SUCCESS: add_wire_between_pins() worked!")
    except AttributeError as e:
        print(f"  Method not available: {e}")
    except Exception as e:
        print(f"  Failed: {e}")

    # Method 2: add_wire_to_pin
    print("\nAttempting add_wire_to_pin((60, 50), 'R1', '2')...")
    try:
        sch.add_wire_to_pin((60, 50), "R1", "2")
        print("  SUCCESS: add_wire_to_pin() worked!")
    except AttributeError as e:
        print(f"  Method not available: {e}")
    except Exception as e:
        print(f"  Failed: {e}")

    # Method 3: Manual wire with wires.add
    print("\nAttempting manual wire: sch.wires.add(start=(55, 50), end=(75, 50))...")
    try:
        sch.wires.add(start=(55.08, 50), end=(74.92, 50))
        print("  SUCCESS: wires.add() worked!")
    except Exception as e:
        print(f"  Failed: {e}")

    # Save
    output_path = "test_wiring.kicad_sch"
    sch.save(output_path)
    print(f"\nSaved: {output_path}")
    print("Open in KiCad to verify wires connect to pins!")

    return sch


def explore_schematic_api():
    """Explore what methods are available on the schematic object."""
    print("\n=== Exploring Schematic API ===\n")

    sch = ksa.create_schematic("API Exploration")

    print("Schematic object methods:")
    for attr in sorted(dir(sch)):
        if not attr.startswith('_'):
            obj = getattr(sch, attr)
            if callable(obj):
                print(f"  {attr}()")
            else:
                print(f"  {attr} = {type(obj).__name__}")

    # Check components sub-object
    print("\nsch.components methods:")
    for attr in sorted(dir(sch.components)):
        if not attr.startswith('_'):
            print(f"  {attr}")

    # Check wires sub-object
    print("\nsch.wires methods:")
    for attr in sorted(dir(sch.wires)):
        if not attr.startswith('_'):
            print(f"  {attr}")


if __name__ == "__main__":
    print("=" * 60)
    print("kicad-sch-api Wiring Test")
    print("=" * 60)

    # Explore API first
    explore_schematic_api()

    # Test pin positions
    test_pin_positions()

    # Test wiring
    test_wiring()

    print("\n" + "=" * 60)
    print("Tests complete!")
    print("=" * 60)
