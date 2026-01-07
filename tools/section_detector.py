"""
Section Detector

Detects schematic sections from YAML component `section:` field.
Used to partition circuits into multiple sheets for hierarchical schematics.

This module is YAML-driven - it uses the `section:` field on each component
and `metadata.sections` for section titles. No hardcoded reference designators.

Usage:
    from section_detector import detect_sections, Section

    sections = detect_sections(graph)
    for section in sections:
        print(f"{section.name}: {section.refs}")
"""

from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional
from circuit_graph import CircuitGraph


@dataclass
class Section:
    """Represents a schematic section/sheet."""
    name: str
    title: str
    refs: List[str] = field(default_factory=list)
    cross_sheet_nets: Set[str] = field(default_factory=set)

    def add_component(self, ref: str):
        if ref not in self.refs:
            self.refs.append(ref)

    def add_cross_sheet_net(self, net_name: str):
        self.cross_sheet_nets.add(net_name)


def classify_component(ref: str, comp_data: dict) -> Optional[str]:
    """
    Classify a component into a section based on its YAML `section:` field.

    This is purely YAML-driven - no hardcoded reference designators.

    Args:
        ref: Component reference (e.g., 'R1', 'U2')
        comp_data: Component data from YAML

    Returns:
        Section name from YAML, or 'misc' for components without section,
        or None for labels.
    """
    comp_type = comp_data.get('type', '')

    # Skip labels - they don't get assigned to sections
    if comp_type == 'label':
        return None

    # Use explicit section from YAML if present
    explicit_section = comp_data.get('section')
    if explicit_section:
        return explicit_section

    # Components without explicit section go to misc
    return 'misc'


def detect_sections(graph: CircuitGraph) -> Dict[str, Section]:
    """
    Detect sections from circuit graph.

    This is purely YAML-driven:
    1. Sections are created from `metadata.sections` in YAML
    2. Components are assigned based on their `section:` field
    3. Components without `section:` go to 'misc'

    Args:
        graph: CircuitGraph built from YAML

    Returns:
        Dict of section_name -> Section
    """
    sections = {}

    # Create sections from YAML metadata
    yaml_sections = graph.metadata.get('sections', {})
    for section_name, section_title in yaml_sections.items():
        sections[section_name] = Section(
            name=section_name,
            title=section_title
        )

    # Always add misc section for uncategorized components
    sections['misc'] = Section(name='misc', title='Miscellaneous')

    # Classify each component
    for ref in graph.get_all_component_refs():
        comp_data = graph.get_component_data(ref)
        section_name = classify_component(ref, comp_data)

        if section_name:
            # Auto-create section if component references one not in metadata
            if section_name not in sections:
                sections[section_name] = Section(
                    name=section_name,
                    title=section_name.replace('_', ' ').title()
                )
            sections[section_name].add_component(ref)

    # Detect cross-sheet nets for each section
    for section_name, section in sections.items():
        detect_cross_sheet_nets(graph, section, sections)

    # Remove empty sections
    sections = {k: v for k, v in sections.items() if v.refs}

    return sections


def detect_cross_sheet_nets(graph: CircuitGraph, section: Section,
                            all_sections: Dict[str, Section]):
    """
    Detect nets that connect this section to other sections.
    These will use hierarchical labels.
    """
    section_refs = set(section.refs)

    for ref in section.refs:
        for pin, net_name in graph.get_pins_for_component(ref):
            # Check if net connects to components in other sections
            net_components = set(graph.get_components_in_net(net_name))
            external_components = net_components - section_refs

            if external_components:
                # This net crosses section boundaries
                section.add_cross_sheet_net(net_name)

            # Also mark power nets as cross-sheet
            if graph.is_power_net(net_name):
                section.add_cross_sheet_net(net_name)


def print_sections(sections: Dict[str, Section]):
    """Print section summary."""
    print("\nDetected Sections:")
    print("=" * 60)

    for name, section in sections.items():
        print(f"\n{section.title} ({name})")
        print(f"  Components ({len(section.refs)}): {', '.join(sorted(section.refs))}")
        print(f"  Cross-sheet nets: {', '.join(sorted(section.cross_sheet_nets))}")


# =============================================================================
# Test
# =============================================================================

if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage: python section_detector.py <yaml_file>")
        sys.exit(1)

    yaml_path = sys.argv[1]
    print(f"Loading: {yaml_path}")

    graph = CircuitGraph.from_file(yaml_path)
    sections = detect_sections(graph)
    print_sections(sections)
