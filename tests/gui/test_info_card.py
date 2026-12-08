"""The plant info card widget: values shown in display units, badge, actions."""

from __future__ import annotations

from pytestqt.qtbot import QtBot

from radtherm.interface.plant.info_card import InfoCardPanel, Sparkline, display_value
from radtherm.services.plant_service import CardValue, InfoCard


def _card(illustrative: bool = False) -> InfoCard:
    return InfoCard(
        "sg1",
        "Steam generator 1",
        "One. Two.",
        (
            CardValue("sg1.pressure", "Steam pressure", 6.9e6, "Pa"),
            CardValue("sg1.t_in", "Inlet", 600.15, "K"),
            CardValue("sg1.level", "Level", 0.5, illustrative=illustrative),
            CardValue("sg1.heat", "Heat", 765e6, "W"),
            CardValue("rcp1.running", "Running", True),
        ),
        "secondary",
    )


def test_display_units() -> None:
    v = _card().values
    assert display_value(v[0]) == "6.9 MPa"
    assert display_value(v[1]) == "327.0 °C"
    assert display_value(v[2]) == "50.0 %"
    assert display_value(v[3]) == "765.0 MW"
    assert display_value(v[4]) == "yes"


def test_card_shows_values_badge_and_actions(qtbot: QtBot) -> None:
    panel = InfoCardPanel()
    qtbot.addWidget(panel)
    panel.show_card(_card(), can_cut=True)
    assert panel.isVisibleTo(panel.parentWidget() or panel) and panel.key == "sg1"
    assert panel.title.text() == "Steam generator 1"
    assert panel.value_text("sg1.t_in") == "327.0 °C"
    assert panel.badge.isHidden()
    panel.show_card(_card(illustrative=True), can_cut=False)
    assert not panel.badge.isHidden()
    assert panel.rows["sg1.level"][0].text().endswith("*")
    assert not panel.cutaway_button.isEnabled() and not panel.mimic_button.isEnabled()
    with qtbot.waitSignal(panel.focusRequested) as sig:
        panel.focus_button.click()
    assert sig.args == ["sg1"]
    panel.cutaway_button.setEnabled(True)
    with qtbot.waitSignal(panel.cutawayToggled) as sig:
        panel.cutaway_button.click()
    assert sig.args == ["sg1", True]
    panel.refresh(_card(), {"sg1.heat": (1.0, 2.0, 3.0)})
    assert panel.rows["sg1.heat"][2].values == (1.0, 2.0, 3.0)
    panel.rows["sg1.heat"][2].grab()  # paints the sparkline
    other = InfoCard("rcp1", "x", "y", (), "primary")
    panel.refresh(other)  # another card: ignored
    with qtbot.waitSignal(panel.closed):
        panel.close_card()
    assert panel.key is None and panel.isHidden()


def test_sparkline_needs_two_points(qtbot: QtBot) -> None:
    s = Sparkline()
    qtbot.addWidget(s)
    s.set_values((1.0,))
    s.grab()
    s.set_values((1.0, 1.0))  # flat line: no division by zero
    s.grab()
