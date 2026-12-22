from pathlib import Path
from unittest.mock import Mock

import pytest

from muscle3_dashboard.components.profiling_information import (
    ProfilingInformationViewer,
)

ASSETS = Path(__file__).parent / "assets"
INSTANCES, RESOURCES, TIMELINE = 0, 1, 2


def _open(run_folder: Path) -> ProfilingInformationViewer:
    viewer = ProfilingInformationViewer(Mock(run_folder=run_folder))
    viewer.card.collapsed = False
    return viewer


def test_refresh(tmp_path, monkeypatch):
    viewer = _open(ASSETS / "run-accumulator")
    plotpane = viewer.plots[TIMELINE][1]
    assert plotpane.mpl_pane.object is None  # Not drawn yet

    viewer.tabs.active = TIMELINE
    fig1 = plotpane.mpl_pane.object
    assert fig1 is not None

    viewer.refresh()
    # New figure should be created
    fig2 = plotpane.mpl_pane.object
    assert fig2 is not None
    assert fig2 is not fig1


@pytest.mark.filterwarnings(
    "ignore::UserWarning:muscle3.*",
    "ignore::UserWarning:libmuscle.*",
)
def test_crashed_run_shows_message_instead_of_raising():
    # No instance registered: resource_stats() raises KeyError and the
    # timeline refuses the empty database.
    viewer = _open(ASSETS / "run-chease")

    viewer.tabs.active = RESOURCES
    pane = viewer.plots[RESOURCES][1]
    assert pane.figure is None
    assert pane.error.visible
    assert "Got an error during plotting" in pane.error.object


def test_missing_database(tmp_path):
    viewer = _open(tmp_path)
    assert not (tmp_path / "performance.sqlite").exists()

    pane = viewer.plots[INSTANCES][1]
    assert pane.error.visible
    assert "Could not find profiling information" in pane.error.object
