"""
Schemdraw image generation for WireViz-Schematic.

This module generates PNG images of electrical component symbols using Schemdraw,
which are then embedded in WireViz connector boxes.
"""

import os
import tempfile
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

import schemdraw
import schemdraw.elements as elm

from .components import (
    get_component_info,
    get_schemdraw_element,
    get_schemdraw_kwargs,
    is_special_component,
    ComponentDefinition,
)


# Cache directory for generated images
_CACHE_DIR: Optional[Path] = None


def get_cache_dir() -> Path:
    """Get or create the image cache directory."""
    global _CACHE_DIR
    if _CACHE_DIR is None:
        _CACHE_DIR = Path(tempfile.gettempdir()) / "wireviz_schematic_images"
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return _CACHE_DIR


def set_cache_dir(path: str) -> None:
    """Set a custom cache directory for images."""
    global _CACHE_DIR
    _CACHE_DIR = Path(path)
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _get_cache_key(component_type: str, value: Optional[str] = None,
                   extra_kwargs: Optional[Dict] = None) -> str:
    """Generate a cache key for a component image."""
    key_parts = [component_type]
    if value:
        key_parts.append(value)
    if extra_kwargs:
        key_parts.append(str(sorted(extra_kwargs.items())))
    key_str = "_".join(key_parts)
    return hashlib.md5(key_str.encode()).hexdigest()[:12]


def _get_schemdraw_element_class(element_name: str) -> Any:
    """Get the Schemdraw element class by name."""
    element_map = {
        # Two-terminal passive
        "Resistor": elm.Resistor,
        "Capacitor": elm.Capacitor,
        "Inductor": elm.Inductor,
        "Crystal": elm.Crystal,
        "Fuse": elm.Fuse,

        # Two-terminal semiconductor
        "Diode": elm.Diode,
        "LED": elm.LED,
        "Zener": elm.Zener,
        "Schottky": elm.Schottky,

        # Power sources
        "Battery": elm.Battery,
        "SourceV": elm.SourceV,
        "SourceI": elm.SourceI,

        # Switches
        "Switch": elm.Switch,

        # Three-terminal semiconductor
        "BjtNpn": elm.BjtNpn,
        "BjtPnp": elm.BjtPnp,
        "NFet": elm.NFet,
        "PFet": elm.PFet,

        # Op-amps and ICs
        "Opamp": elm.Opamp,
        "Ic": elm.Ic,

        # Special symbols
        "Ground": elm.Ground,
        "Vdd": elm.Vdd,
        "Dot": elm.Dot,
        "Tag": elm.Tag,
    }
    return element_map.get(element_name)


def generate_component_image(
    component_type: str,
    value: Optional[str] = None,
    output_path: Optional[str] = None,
    dpi: int = 72,
    transparent: bool = True,
    show_label: bool = True,
    **kwargs
) -> str:
    """
    Generate a PNG image of a component symbol.

    Args:
        component_type: Component type (e.g., 'resistor', 'led', '555')
        value: Component value to display as label (e.g., '10k', 'Red')
        output_path: Optional output file path. If None, uses cache.
        dpi: Image resolution (default 72 for smaller images)
        transparent: Whether background should be transparent
        show_label: Whether to show value label on component
        **kwargs: Additional kwargs passed to Schemdraw element

    Returns:
        Path to generated PNG file
    """
    comp_def = get_component_info(component_type)
    if comp_def is None:
        raise ValueError(f"Unknown component type: {component_type}")

    element_name = comp_def.schemdraw_element
    if element_name is None:
        # Component doesn't have a schemdraw representation (e.g., connectors)
        return generate_placeholder_image(component_type, value, output_path, dpi)

    # Check cache
    if output_path is None:
        cache_key = _get_cache_key(component_type, value, kwargs)
        cache_dir = get_cache_dir()
        output_path = str(cache_dir / f"{component_type}_{cache_key}.png")

        # Return cached image if exists
        if os.path.exists(output_path):
            return output_path

    # Get element class
    element_class = _get_schemdraw_element_class(element_name)
    if element_class is None:
        return generate_placeholder_image(component_type, value, output_path, dpi)

    # Create drawing
    d = schemdraw.Drawing(show=False, backend='matplotlib')

    # Get default kwargs and merge with provided ones
    default_kwargs = comp_def.schemdraw_kwargs.copy()
    default_kwargs.update(kwargs)

    # Create element
    try:
        element = element_class(**default_kwargs)

        # Add label if value is provided and show_label is True
        if value and show_label:
            element = element.label(str(value))

        d += element

        # Save image
        d.save(output_path, transparent=transparent, dpi=dpi)

    except Exception as e:
        # Fallback to placeholder on error
        return generate_placeholder_image(component_type, value, output_path, dpi, error=str(e))

    return output_path


def generate_label_image(
    label_name: str,
    label_value: Optional[str] = None,
    style: str = "signal",
    output_path: Optional[str] = None,
    dpi: int = 72,
) -> str:
    """
    Generate a label symbol image.

    Args:
        label_name: Label reference name (e.g., 'VCC', 'GND', 'CLK')
        label_value: Display value (defaults to label_name)
        style: Label style - 'power', 'ground', or 'signal'
        output_path: Optional output file path. If None, uses cache.
        dpi: Image resolution

    Returns:
        Path to generated PNG file
    """
    display_text = label_value or label_name

    # Check cache
    if output_path is None:
        cache_key = _get_cache_key(f"label_{style}", display_text)
        cache_dir = get_cache_dir()
        output_path = str(cache_dir / f"label_{style}_{cache_key}.png")

        if os.path.exists(output_path):
            return output_path

    d = schemdraw.Drawing(show=False, backend='matplotlib')

    try:
        if style == "power" or label_name.upper() in ("VCC", "VDD", "3V3", "5V", "12V"):
            # Arrow pointing up with text
            d += elm.Vdd().label(display_text)
        elif style == "ground" or label_name.upper() in ("GND", "VSS", "DGND", "AGND"):
            # Ground symbol
            d += elm.Ground().label(display_text)
        else:
            # Signal label - simple tag
            d += elm.Tag().label(display_text)

        d.save(output_path, transparent=True, dpi=dpi)

    except Exception:
        return generate_placeholder_image("label", display_text, output_path, dpi)

    return output_path


def generate_placeholder_image(
    component_type: str,
    value: Optional[str] = None,
    output_path: Optional[str] = None,
    dpi: int = 150,
    error: Optional[str] = None,
) -> str:
    """
    Generate a placeholder image when Schemdraw element is not available.

    Args:
        component_type: Component type
        value: Component value
        output_path: Output file path
        dpi: Image resolution
        error: Optional error message for logging

    Returns:
        Path to generated placeholder PNG file
    """
    from PIL import Image, ImageDraw, ImageFont

    # Calculate image size
    width, height = 80, 40

    # Create image
    img = Image.new('RGBA', (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)

    # Draw box
    draw.rectangle([2, 2, width - 3, height - 3], outline=(100, 100, 100), width=2)

    # Draw text
    text = value if value else component_type[:6]
    try:
        font = ImageFont.truetype("arial.ttf", 12)
    except OSError:
        font = ImageFont.load_default()

    # Center text
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (width - text_width) // 2
    y = (height - text_height) // 2
    draw.text((x, y), text, fill=(50, 50, 50), font=font)

    # Ensure output path
    if output_path is None:
        cache_key = _get_cache_key(f"placeholder_{component_type}", value)
        cache_dir = get_cache_dir()
        output_path = str(cache_dir / f"placeholder_{cache_key}.png")

    img.save(output_path)
    return output_path


def generate_all_component_images(
    output_dir: Optional[str] = None,
    dpi: int = 150,
) -> Dict[str, str]:
    """
    Pre-generate images for all standard component types.

    Args:
        output_dir: Directory to save images. If None, uses cache.
        dpi: Image resolution

    Returns:
        Dictionary mapping component types to image paths
    """
    from .components import COMPONENT_TYPES

    if output_dir:
        set_cache_dir(output_dir)

    generated = {}

    for comp_type, comp_def in COMPONENT_TYPES.items():
        if comp_def.schemdraw_element is None:
            continue
        if comp_def.is_special:
            continue  # Labels are generated on-demand with specific values

        try:
            path = generate_component_image(comp_type, show_label=False)
            generated[comp_type] = path
        except Exception as e:
            print(f"Warning: Failed to generate image for {comp_type}: {e}")
            generated[comp_type] = generate_placeholder_image(comp_type)

    return generated


def get_image_dimensions(image_path: str) -> Tuple[int, int]:
    """
    Get the dimensions of an image.

    Args:
        image_path: Path to image file

    Returns:
        Tuple of (width, height) in pixels
    """
    from PIL import Image
    with Image.open(image_path) as img:
        return img.size


def cleanup_cache() -> None:
    """Remove all cached images."""
    cache_dir = get_cache_dir()
    for f in cache_dir.glob("*.png"):
        try:
            f.unlink()
        except OSError:
            pass
