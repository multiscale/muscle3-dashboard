import os
import shutil
from pathlib import Path

import panel as pn
import param

from muscle3_dashboard.components import profiling_information
from muscle3_dashboard.components.profiling_information import (
    ProfilingInformationViewer,
)

ASSETS = Path(__file__).parent / "assets"
INSTANCES, RESOURCES, TIMELINE = 0, 1, 2


class _DataManager(param.Parameterized):
    """The card only needs the run folder and the log-poll event."""

    data_updated = param.Event()

    def __init__(self, run_folder: Path) -> None:
        super().__init__()
        self.run_folder = run_folder


def _viewer(run_folder: Path) -> ProfilingInformationViewer:
    return ProfilingInformationViewer(_DataManager(run_folder))


def _open(run_folder: Path) -> ProfilingInformationViewer:
    viewer = _viewer(run_folder)
    viewer.card.collapsed = False
    return viewer


def _plot(viewer: ProfilingInformationViewer, name: str):
    objects = viewer._plots[name].objects
    return objects[0] if objects else None


def _live_copy(tmp_path: Path, monkeypatch) -> Path:
    """A copy of a run's database we can 'change', with no redraw spacing."""
    shutil.copy(ASSETS / "run-accumulator" / "performance.sqlite", tmp_path)
    monkeypatch.setattr(profiling_information, "_MIN_REFRESH_SECONDS", 0)
    return tmp_path / "performance.sqlite"


def _touch(db: Path) -> None:
    st = db.stat()
    os.utime(db, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))


def test_nothing_is_drawn_while_collapsed():
    viewer = _viewer(ASSETS / "run-accumulator")
    viewer.data_manager.data_updated = True

    assert viewer.card.collapsed
    assert all(_plot(viewer, name) is None for name in viewer._plots)


def test_only_the_visible_tab_is_drawn():
    viewer = _open(ASSETS / "run-accumulator")

    assert viewer.tabs._names == ["Instances", "Resources", "Timeline"]
    assert isinstance(_plot(viewer, "Instances"), pn.pane.PNG)
    assert _plot(viewer, "Timeline") is None

    viewer.tabs.active = TIMELINE
    assert isinstance(_plot(viewer, "Timeline"), pn.pane.PNG)


def test_instances_redraw_live_when_database_changes(tmp_path, monkeypatch):
    db = _live_copy(tmp_path, monkeypatch)
    viewer = _open(tmp_path)
    first = _plot(viewer, "Instances")

    viewer.data_manager.data_updated = True  # unchanged database
    assert _plot(viewer, "Instances") is first

    _touch(db)
    viewer.data_manager.data_updated = True
    assert _plot(viewer, "Instances") is not first


def test_live_redraws_are_spaced(tmp_path):
    shutil.copy(ASSETS / "run-accumulator" / "performance.sqlite", tmp_path)
    viewer = _open(tmp_path)
    first = _plot(viewer, "Instances")

    _touch(tmp_path / "performance.sqlite")
    viewer.data_manager.data_updated = True  # within _MIN_REFRESH_SECONDS

    assert _plot(viewer, "Instances") is first


def test_timeline_redraws_only_on_refresh_button(tmp_path, monkeypatch):
    db = _live_copy(tmp_path, monkeypatch)
    viewer = _open(tmp_path)
    viewer.tabs.active = TIMELINE
    first = _plot(viewer, "Timeline")
    assert "Drawn at" in viewer.timeline_status.object

    _touch(db)
    viewer.data_manager.data_updated = True
    viewer.tabs.active = INSTANCES
    viewer.tabs.active = TIMELINE
    assert _plot(viewer, "Timeline") is first

    viewer.timeline_button.clicks += 1
    assert _plot(viewer, "Timeline") is not first


def test_crashed_run_shows_message_instead_of_raising():
    # No instance registered: resource_stats() raises KeyError and the
    # timeline refuses the empty database.
    viewer = _open(ASSETS / "run-chease")
    viewer.tabs.active = RESOURCES
    viewer.tabs.active = TIMELINE

    assert isinstance(_plot(viewer, "Resources"), pn.pane.Markdown)
    assert "Not available" in _plot(viewer, "Timeline").object


def test_missing_database(tmp_path):
    viewer = _open(tmp_path)

    assert "No `performance.sqlite`" in _plot(viewer, "Instances").object
    assert not (tmp_path / "performance.sqlite").exists()
