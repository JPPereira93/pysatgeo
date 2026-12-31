"""Tests for styles."""

import pysatgeo


def test_parse_qml_colors_extracts_rgba_values(tmp_path):
    qml_path = tmp_path / "style.qml"
    qml_path.write_text(
        """
<qgis>
  <pipe>
    <rasterrenderer>
      <rastershader>
        <colorrampshader>
          <item color="#ff0000" />
          <item color="#00ff00" />
        </colorrampshader>
      </rastershader>
    </rasterrenderer>
  </pipe>
</qgis>
""".strip(),
        encoding="utf-8",
    )

    colors = pysatgeo.parse_qml_colors(str(qml_path))

    assert colors == [(1.0, 0.0, 0.0, 1), (0.0, 1.0, 0.0, 1)]


def test_qml_preserves_alpha(tmp_path):
    import pytest

    qml = tmp_path / "style.qml"
    qml.write_text(
        '<qgis><rastershader><colorrampshader><item color="#0000ff" alpha="128"/></colorrampshader></rastershader></qgis>'
    )
    assert pysatgeo.parse_qml_colors(qml)[0] == pytest.approx((0, 0, 1, 128 / 255))
