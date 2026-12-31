"""Helpers for parsing GIS style files."""

import xml.etree.ElementTree as ET


def parse_qml_colors(qml_file_path):
    """Parse QGIS QML raster colors into RGBA tuples."""
    tree = ET.parse(qml_file_path)
    root = tree.getroot()

    colors = []
    for item in root.findall(".//rastershader/colorrampshader/item"):
        color_hex = item.get("color")
        if color_hex:
            if len(color_hex) != 7 or not color_hex.startswith("#"):
                raise ValueError(f"Invalid QML RGB color: {color_hex}")
            alpha = int(item.get("alpha", "255"))
            if not 0 <= alpha <= 255:
                raise ValueError("QML color alpha must be between 0 and 255")
            rgb = tuple(int(color_hex[i : i + 2], 16) / 255.0 for i in (1, 3, 5)) + (
                alpha / 255.0,
            )
            colors.append(rgb)

    return colors
