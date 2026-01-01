"""
DOT file post-processing for WireViz-Schematic.

This module fixes wire alignment issues by modifying GraphViz DOT code
to use centered compass points for edge connections.

The Problem:
WireViz creates edges with compass points like :e (east) and :w (west),
which attach wires to the edge of port cells instead of their centers.
This causes visual misalignment between wires and pin rows.

The Solution:
Replace :e and :w compass points with :c (center) in edge definitions,
so GraphViz connects wires to the center of each port cell.
"""

import re
from typing import Optional


def fix_edge_compass_points(dot_content: str) -> str:
    """
    Replace compass points in edge definitions for better wire-to-pin alignment.

    Transforms edge definitions from:
        "R1:p1r:e" -> "Cable:w1:w"
    To:
        "R1:p1r:c" -> "Cable:w1:c"

    Args:
        dot_content: The DOT graph source code

    Returns:
        Modified DOT source with centered compass points
    """
    # Pattern matches port identifiers followed by :e or :w compass points
    # Port patterns in WireViz:
    #   - Connector pins: p1l, p1r, p2l, p2r, etc. (l=left, r=right)
    #   - Cable wires: w1, w2, w3, etc.
    #   - Shield: ws
    #
    # We want to match patterns like:
    #   :p1r:e  -> :p1r:c
    #   :p2l:w  -> :p2l:c
    #   :w1:e   -> :w1:c
    #   :ws:w   -> :ws:c

    # Replace east (:e) and west (:w) compass points with center (:c)
    # Pattern: :portname:compass where compass is e or w
    pattern = r':(p\d+[lr]?|w\d+|ws):([ew])'

    def replace_with_center(match):
        port = match.group(1)
        return f':{port}:c'

    modified = re.sub(pattern, replace_with_center, dot_content)

    return modified


def remove_compass_points(dot_content: str) -> str:
    """
    Remove compass points from edge definitions entirely.

    This lets GraphViz pick the best attachment point automatically.
    May work better in some cases than forcing center (:c).

    Args:
        dot_content: The DOT graph source code

    Returns:
        Modified DOT source without compass points on ports
    """
    # Remove compass points after port identifiers
    pattern = r':(p\d+[lr]?|w\d+|ws):([ensw]|ne|nw|se|sw|c|_)'

    def remove_compass(match):
        port = match.group(1)
        return f':{port}'

    modified = re.sub(pattern, remove_compass, dot_content)

    return modified


def set_ortho_splines(dot_content: str) -> str:
    """
    Ensure the graph uses orthogonal splines for schematic-style routing.

    Args:
        dot_content: The DOT graph source code

    Returns:
        Modified DOT source with splines=ortho
    """
    # Check if splines is already set
    if 'splines=' in dot_content or 'splines =' in dot_content:
        # Replace existing splines setting
        dot_content = re.sub(
            r'splines\s*=\s*["\']?\w+["\']?',
            'splines=ortho',
            dot_content
        )
    else:
        # Add splines=ortho to graph attributes
        # Look for graph [ or digraph {
        dot_content = re.sub(
            r'(digraph\s+\w*\s*\{)',
            r'\1\n  splines=ortho;',
            dot_content
        )

    return dot_content


def postprocess_dot(
    dot_content: str,
    fix_compass: bool = True,
    use_ortho: bool = True
) -> str:
    """
    Apply all DOT post-processing fixes.

    Args:
        dot_content: The DOT graph source code
        fix_compass: Whether to fix compass points for alignment
        use_ortho: Whether to force orthogonal splines

    Returns:
        Fully processed DOT source
    """
    result = dot_content

    if fix_compass:
        result = fix_edge_compass_points(result)

    if use_ortho:
        result = set_ortho_splines(result)

    return result


def get_graph_source_from_harness(harness) -> Optional[str]:
    """
    Extract the DOT source from a WireViz Harness object.

    Args:
        harness: A WireViz Harness instance after create_graph() was called

    Returns:
        DOT source string, or None if not available
    """
    if hasattr(harness, 'graph') and hasattr(harness.graph, 'source'):
        return harness.graph.source
    return None


def set_graph_source_on_harness(harness, source: str) -> bool:
    """
    Set the DOT source on a WireViz Harness object.

    Args:
        harness: A WireViz Harness instance
        source: New DOT source string

    Returns:
        True if successful, False otherwise
    """
    if hasattr(harness, 'graph') and hasattr(harness.graph, 'source'):
        harness.graph.source = source
        return True
    return False
