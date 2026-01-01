"""
Command-line interface for WireViz-Schematic.

Usage:
    wireviz-schematic input.yml [-o output] [-f svg,png] [--no-images]
"""

import argparse
import sys
from pathlib import Path

from .converter import generate_diagram, validate_yaml, generate_bom


def main():
    parser = argparse.ArgumentParser(
        prog='wireviz-schematic',
        description='Generate wiring diagrams from extended schematic YAML',
    )
    parser.add_argument(
        'input',
        help='Input YAML file path',
    )
    parser.add_argument(
        '-o', '--output',
        help='Output file base path (without extension)',
    )
    parser.add_argument(
        '-f', '--formats',
        default='svg',
        help='Output formats (comma-separated: svg,png)',
    )
    parser.add_argument(
        '--validate',
        action='store_true',
        help='Only validate YAML, do not generate diagram',
    )
    parser.add_argument(
        '--bom',
        action='store_true',
        help='Generate only Bill of Materials',
    )
    parser.add_argument(
        '--show-wireviz-yaml',
        action='store_true',
        help='Print converted WireViz YAML to stdout',
    )
    parser.add_argument(
        '--no-images',
        action='store_true',
        help='Skip generating Schemdraw component images',
    )

    args = parser.parse_args()

    # Read input file
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        sys.exit(1)

    with open(input_path, 'r', encoding='utf-8') as f:
        yaml_content = f.read()

    # Validation mode
    if args.validate:
        result = validate_yaml(yaml_content)
        if result['valid']:
            print("YAML is valid")
            print(f"  Components: {result['component_count']}")
            print(f"  Nets: {result['net_count']}")
            print(f"  Labels: {result['label_count']}")
            if result['warnings']:
                print("\nWarnings:")
                for w in result['warnings']:
                    print(f"  - {w}")
            sys.exit(0)
        else:
            print("YAML validation failed:", file=sys.stderr)
            for e in result['errors']:
                print(f"  - {e}", file=sys.stderr)
            sys.exit(1)

    # BOM mode
    if args.bom:
        bom = generate_bom(yaml_content)
        if args.output:
            output_path = Path(args.output)
            if not output_path.suffix:
                output_path = output_path.with_suffix('.tsv')
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(bom)
            print(f"BOM written to: {output_path}")
        else:
            print(bom)
        sys.exit(0)

    # Determine output path
    if args.output:
        output_path = args.output
    else:
        output_path = str(input_path.with_suffix(''))

    # Parse formats
    formats = [f.strip().lower() for f in args.formats.split(',')]

    # Generate diagram
    result = generate_diagram(
        yaml_content,
        output_path=output_path,
        output_formats=formats,
    )

    if 'error' in result:
        print(f"Error generating diagram: {result['error']}", file=sys.stderr)
        sys.exit(1)

    # Print WireViz YAML if requested
    if args.show_wireviz_yaml:
        print("=== Generated WireViz YAML ===")
        print(result['wireviz_yaml'])
        print("=== End WireViz YAML ===\n")

    # Report results
    if result['output_files']:
        print("Generated files:")
        for f in result['output_files']:
            print(f"  - {f}")
    else:
        print("No output files generated")

    sys.exit(0)


if __name__ == '__main__':
    main()
