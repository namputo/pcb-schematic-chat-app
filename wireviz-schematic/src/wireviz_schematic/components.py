"""
Electrical component definitions for WireViz-Schematic.

This module defines all supported electrical component types, their default pins,
pin labels, and alias mappings.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any


@dataclass
class ComponentDefinition:
    """Definition of an electrical component type."""

    # Component type identifier
    type_name: str

    # Default pin numbers (as used in connections)
    default_pins: List[int]

    # Default pin labels (for display in WireViz)
    default_pinlabels: List[str]

    # Schemdraw element class name
    schemdraw_element: str

    # Pin aliases: maps user-friendly names to pin numbers
    pin_aliases: Dict[str, int] = field(default_factory=dict)

    # Whether this is a special component (label, ground, etc.)
    is_special: bool = False

    # Whether component can appear multiple times (labels)
    multi_instance: bool = False

    # Additional schemdraw kwargs
    schemdraw_kwargs: Dict[str, Any] = field(default_factory=dict)

    # Category for organization
    category: str = "passive"


# Two-Terminal Components
TWO_TERMINAL_COMPONENTS = {
    "resistor": ComponentDefinition(
        type_name="resistor",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Resistor",
        pin_aliases={},
        category="passive",
    ),
    "capacitor": ComponentDefinition(
        type_name="capacitor",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Capacitor",
        pin_aliases={"+": 1, "-": 2, "positive": 1, "negative": 2},
        category="passive",
    ),
    "capacitor_polarized": ComponentDefinition(
        type_name="capacitor_polarized",
        default_pins=[1, 2],
        default_pinlabels=["+", "-"],
        schemdraw_element="Capacitor",
        schemdraw_kwargs={"polar": True},
        pin_aliases={"+": 1, "-": 2, "positive": 1, "negative": 2},
        category="passive",
    ),
    "inductor": ComponentDefinition(
        type_name="inductor",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Inductor",
        pin_aliases={},
        category="passive",
    ),
    "diode": ComponentDefinition(
        type_name="diode",
        default_pins=[1, 2],
        default_pinlabels=["A", "K"],
        schemdraw_element="Diode",
        pin_aliases={"anode": 1, "cathode": 2, "A": 1, "K": 2, "a": 1, "k": 2},
        category="semiconductor",
    ),
    "led": ComponentDefinition(
        type_name="led",
        default_pins=[1, 2],
        default_pinlabels=["A", "K"],
        schemdraw_element="LED",
        pin_aliases={"anode": 1, "cathode": 2, "A": 1, "K": 2, "a": 1, "k": 2},
        category="semiconductor",
    ),
    "zener": ComponentDefinition(
        type_name="zener",
        default_pins=[1, 2],
        default_pinlabels=["A", "K"],
        schemdraw_element="Zener",
        pin_aliases={"anode": 1, "cathode": 2, "A": 1, "K": 2},
        category="semiconductor",
    ),
    "schottky": ComponentDefinition(
        type_name="schottky",
        default_pins=[1, 2],
        default_pinlabels=["A", "K"],
        schemdraw_element="Schottky",
        pin_aliases={"anode": 1, "cathode": 2, "A": 1, "K": 2},
        category="semiconductor",
    ),
    "switch": ComponentDefinition(
        type_name="switch",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Switch",
        pin_aliases={},
        category="electromechanical",
    ),
    "fuse": ComponentDefinition(
        type_name="fuse",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Fuse",
        pin_aliases={},
        category="protection",
    ),
    "battery": ComponentDefinition(
        type_name="battery",
        default_pins=[1, 2],
        default_pinlabels=["+", "-"],
        schemdraw_element="Battery",
        pin_aliases={"+": 1, "-": 2, "positive": 1, "negative": 2, "pos": 1, "neg": 2},
        category="power",
    ),
    "voltage_source": ComponentDefinition(
        type_name="voltage_source",
        default_pins=[1, 2],
        default_pinlabels=["+", "-"],
        schemdraw_element="SourceV",
        pin_aliases={"+": 1, "-": 2, "positive": 1, "negative": 2, "pos": 1, "neg": 2},
        category="power",
    ),
    "current_source": ComponentDefinition(
        type_name="current_source",
        default_pins=[1, 2],
        default_pinlabels=["+", "-"],
        schemdraw_element="SourceI",
        pin_aliases={"+": 1, "-": 2, "positive": 1, "negative": 2},
        category="power",
    ),
    "crystal": ComponentDefinition(
        type_name="crystal",
        default_pins=[1, 2],
        default_pinlabels=["1", "2"],
        schemdraw_element="Crystal",
        pin_aliases={},
        category="passive",
    ),
}

# Three-Terminal Components
THREE_TERMINAL_COMPONENTS = {
    "transistor_npn": ComponentDefinition(
        type_name="transistor_npn",
        default_pins=[1, 2, 3],
        default_pinlabels=["B", "C", "E"],
        schemdraw_element="BjtNpn",
        pin_aliases={
            "B": 1, "C": 2, "E": 3,
            "base": 1, "collector": 2, "emitter": 3,
            "b": 1, "c": 2, "e": 3,
        },
        category="semiconductor",
    ),
    "transistor_pnp": ComponentDefinition(
        type_name="transistor_pnp",
        default_pins=[1, 2, 3],
        default_pinlabels=["B", "C", "E"],
        schemdraw_element="BjtPnp",
        pin_aliases={
            "B": 1, "C": 2, "E": 3,
            "base": 1, "collector": 2, "emitter": 3,
            "b": 1, "c": 2, "e": 3,
        },
        category="semiconductor",
    ),
    "nmos": ComponentDefinition(
        type_name="nmos",
        default_pins=[1, 2, 3],
        default_pinlabels=["G", "D", "S"],
        schemdraw_element="NFet",
        pin_aliases={
            "G": 1, "D": 2, "S": 3,
            "gate": 1, "drain": 2, "source": 3,
            "g": 1, "d": 2, "s": 3,
        },
        category="semiconductor",
    ),
    "pmos": ComponentDefinition(
        type_name="pmos",
        default_pins=[1, 2, 3],
        default_pinlabels=["G", "D", "S"],
        schemdraw_element="PFet",
        pin_aliases={
            "G": 1, "D": 2, "S": 3,
            "gate": 1, "drain": 2, "source": 3,
            "g": 1, "d": 2, "s": 3,
        },
        category="semiconductor",
    ),
    "vreg": ComponentDefinition(
        type_name="vreg",
        default_pins=[1, 2, 3],
        default_pinlabels=["IN", "GND", "OUT"],
        schemdraw_element="Ic",
        schemdraw_kwargs={"pins": 3},
        pin_aliases={
            "IN": 1, "GND": 2, "OUT": 3,
            "in": 1, "gnd": 2, "out": 3,
            "input": 1, "ground": 2, "output": 3,
        },
        category="ic",
    ),
}

# Op-Amp (5 pins)
OPAMP_COMPONENTS = {
    "opamp": ComponentDefinition(
        type_name="opamp",
        default_pins=[1, 2, 3, 4, 5],
        default_pinlabels=["OUT", "IN-", "IN+", "V-", "V+"],
        schemdraw_element="Opamp",
        pin_aliases={
            "OUT": 1, "IN-": 2, "IN+": 3, "V-": 4, "V+": 5,
            "out": 1, "in-": 2, "in+": 3, "v-": 4, "v+": 5,
            "output": 1, "inverting": 2, "noninverting": 3,
        },
        category="ic",
    ),
}

# Common ICs with predefined pinouts
IC_COMPONENTS = {
    "555": ComponentDefinition(
        type_name="555",
        default_pins=[1, 2, 3, 4, 5, 6, 7, 8],
        default_pinlabels=["GND", "TRIG", "OUT", "RESET", "CTRL", "THR", "DIS", "VCC"],
        schemdraw_element="Ic",
        schemdraw_kwargs={"pins": 8},
        pin_aliases={
            "GND": 1, "TRIG": 2, "OUT": 3, "RESET": 4,
            "CTRL": 5, "THR": 6, "DIS": 7, "VCC": 8,
            "gnd": 1, "trig": 2, "out": 3, "reset": 4,
            "ctrl": 5, "thr": 6, "dis": 7, "vcc": 8,
        },
        category="ic",
    ),
    "ic": ComponentDefinition(
        type_name="ic",
        default_pins=[],  # User must define pins
        default_pinlabels=[],
        schemdraw_element="Ic",
        pin_aliases={},
        category="ic",
    ),
}

# Special Components (Labels, Ground, etc.)
SPECIAL_COMPONENTS = {
    "label": ComponentDefinition(
        type_name="label",
        default_pins=[1],  # Single connection point
        default_pinlabels=[""],  # Will be set to value
        schemdraw_element="Tag",
        is_special=True,
        multi_instance=True,
        category="special",
    ),
    "ground": ComponentDefinition(
        type_name="ground",
        default_pins=[1],
        default_pinlabels=["GND"],
        schemdraw_element="Ground",
        is_special=True,
        multi_instance=True,
        category="special",
    ),
    "vcc": ComponentDefinition(
        type_name="vcc",
        default_pins=[1],
        default_pinlabels=["VCC"],
        schemdraw_element="Vdd",
        is_special=True,
        multi_instance=True,
        category="special",
    ),
    "testpoint": ComponentDefinition(
        type_name="testpoint",
        default_pins=[1],
        default_pinlabels=["TP"],
        schemdraw_element="Dot",
        is_special=True,
        category="special",
    ),
}

# Connector Components
CONNECTOR_COMPONENTS = {
    "connector": ComponentDefinition(
        type_name="connector",
        default_pins=[],  # User must define
        default_pinlabels=[],
        schemdraw_element=None,  # No schemdraw element, use WireViz native
        category="connector",
    ),
}

# Combine all component types
COMPONENT_TYPES: Dict[str, ComponentDefinition] = {
    **TWO_TERMINAL_COMPONENTS,
    **THREE_TERMINAL_COMPONENTS,
    **OPAMP_COMPONENTS,
    **IC_COMPONENTS,
    **SPECIAL_COMPONENTS,
    **CONNECTOR_COMPONENTS,
}


def get_component_info(component_type: str) -> Optional[ComponentDefinition]:
    """
    Get component definition by type name.

    Args:
        component_type: Component type string (e.g., 'resistor', 'led', '555')

    Returns:
        ComponentDefinition if found, None otherwise
    """
    return COMPONENT_TYPES.get(component_type.lower())


def resolve_pin(component_type: str, pin_ref: str) -> int:
    """
    Resolve a pin reference to its numeric pin number.

    Handles both numeric pins and aliases (e.g., 'anode' -> 1 for diodes).

    Args:
        component_type: Component type string
        pin_ref: Pin reference (number or alias)

    Returns:
        Numeric pin number

    Raises:
        ValueError: If pin reference cannot be resolved
    """
    # If already a number, return it
    try:
        return int(pin_ref)
    except (ValueError, TypeError):
        pass

    # Look up component definition
    comp_def = get_component_info(component_type)
    if comp_def is None:
        raise ValueError(f"Unknown component type: {component_type}")

    # Check aliases
    pin_str = str(pin_ref)
    if pin_str in comp_def.pin_aliases:
        return comp_def.pin_aliases[pin_str]

    # Check if it matches a pinlabel (case-insensitive)
    for i, label in enumerate(comp_def.default_pinlabels):
        if label.lower() == pin_str.lower():
            return comp_def.default_pins[i]

    raise ValueError(f"Cannot resolve pin '{pin_ref}' for component type '{component_type}'")


def get_default_pins(component_type: str) -> List[int]:
    """
    Get the default pin numbers for a component type.

    Args:
        component_type: Component type string

    Returns:
        List of default pin numbers
    """
    comp_def = get_component_info(component_type)
    if comp_def:
        return comp_def.default_pins.copy()
    return [1, 2]  # Default to 2-pin component


def get_default_pinlabels(component_type: str) -> List[str]:
    """
    Get the default pin labels for a component type.

    Args:
        component_type: Component type string

    Returns:
        List of default pin label strings
    """
    comp_def = get_component_info(component_type)
    if comp_def:
        return comp_def.default_pinlabels.copy()
    return ["1", "2"]  # Default to numeric labels


def is_label_component(component_type: str) -> bool:
    """
    Check if a component type is a label (can appear multiple times).

    Args:
        component_type: Component type string

    Returns:
        True if component is a label type
    """
    comp_def = get_component_info(component_type)
    return comp_def is not None and comp_def.multi_instance


def is_special_component(component_type: str) -> bool:
    """
    Check if a component type is special (label, ground, vcc, etc.).

    Args:
        component_type: Component type string

    Returns:
        True if component is special
    """
    comp_def = get_component_info(component_type)
    return comp_def is not None and comp_def.is_special


def get_schemdraw_element(component_type: str) -> Optional[str]:
    """
    Get the Schemdraw element class name for a component type.

    Args:
        component_type: Component type string

    Returns:
        Schemdraw element class name or None
    """
    comp_def = get_component_info(component_type)
    if comp_def:
        return comp_def.schemdraw_element
    return None


def get_schemdraw_kwargs(component_type: str) -> Dict[str, Any]:
    """
    Get additional Schemdraw kwargs for a component type.

    Args:
        component_type: Component type string

    Returns:
        Dictionary of additional kwargs
    """
    comp_def = get_component_info(component_type)
    if comp_def:
        return comp_def.schemdraw_kwargs.copy()
    return {}


# Export component categories for UI/filtering
COMPONENT_CATEGORIES = {
    "passive": ["resistor", "capacitor", "capacitor_polarized", "inductor", "crystal"],
    "semiconductor": ["diode", "led", "zener", "schottky", "transistor_npn", "transistor_pnp", "nmos", "pmos"],
    "power": ["battery", "voltage_source", "current_source"],
    "ic": ["opamp", "555", "ic", "vreg"],
    "electromechanical": ["switch"],
    "protection": ["fuse"],
    "special": ["label", "ground", "vcc", "testpoint"],
    "connector": ["connector"],
}
