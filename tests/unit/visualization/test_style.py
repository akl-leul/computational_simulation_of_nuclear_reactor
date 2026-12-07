"""Shared style: palette, roles, units, figure helpers."""

from pathlib import Path

import numpy as np
import pytest
from matplotlib.figure import Figure

from radtherm.visualization.style import (
    COLORMAP,
    FIGURE_SIZES_IN,
    OKABE_ITO,
    ROLES,
    TemperatureUnit,
    line_style,
    new_figure,
    save_png,
    style_axes,
)

OKABE_ITO_HEX = {
    "#000000",
    "#E69F00",
    "#56B4E9",
    "#009E73",
    "#F0E442",
    "#0072B2",
    "#D55E00",
    "#CC79A7",
}


def test_palette_is_okabe_ito() -> None:
    assert set(OKABE_ITO.values()) == OKABE_ITO_HEX
    data_roles = ("fuel", "clad", "wall", "coolant", "power", "flow")
    colours = [ROLES[r]["color"] for r in data_roles]
    assert set(colours) <= OKABE_ITO_HEX
    assert len(set(colours)) == len(colours)  # every quantity has its own colour
    styles = {(ROLES[r]["linestyle"], ROLES[r]["marker"]) for r in data_roles}
    assert len(styles) == len(data_roles)  # also distinguishable in greyscale
    assert COLORMAP == "inferno"


def test_temperature_unit_conversion() -> None:
    t = np.array([273.15, 600.0])
    assert TemperatureUnit.CELSIUS.convert(t) == pytest.approx([0.0, 326.85], abs=1e-12)
    assert TemperatureUnit.KELVIN.convert(t) == pytest.approx(t)
    assert TemperatureUnit.CELSIUS.label() == "T (°C)"
    assert TemperatureUnit.KELVIN.label("T_in") == "T_in (K)"
    assert float(TemperatureUnit.CELSIUS.convert(300.0)) == pytest.approx(26.85)


def test_line_style() -> None:
    s = line_style("fuel")
    assert s["color"] == OKABE_ITO["vermillion"] and s["markevery"] == 5
    assert "markevery" not in line_style("saturation")  # no marker, no markevery
    assert "markevery" not in line_style("fuel", markevery=None)
    assert line_style("clad", linestyle=":")["linestyle"] == ":"
    assert ROLES["fuel"]["linestyle"] == "-"  # overrides do not leak into the shared table


def test_new_figure_and_axes(tmp_path: Path) -> None:
    fig = new_figure("wide")
    assert isinstance(fig, Figure)
    assert tuple(fig.get_size_inches()) == pytest.approx(FIGURE_SIZES_IN["wide"])
    assert tuple(new_figure(size_in=(3.0, 2.0)).get_size_inches()) == pytest.approx((3.0, 2.0))
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1], label="a")
    style_axes(ax, xlabel="z (m)", ylabel="T (K)", title="t", legend=True)
    assert (ax.get_xlabel(), ax.get_ylabel(), ax.get_title()) == ("z (m)", "T (K)", "t")
    assert ax.get_legend() is not None
    data = save_png(fig, tmp_path / "a" / "f.png").read_bytes()
    assert data.startswith(b"\x89PNG") and b"Software" not in data
