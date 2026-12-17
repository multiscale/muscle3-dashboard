"""The run page's "Profiling" card.

Shows the three plots from the MUSCLE3 profiling documentation
(https://muscle3.readthedocs.io/en/latest/profiling.html), made by the same
functions as ``muscle3 profile --instances / --resources / --timeline``, as
static images of the run's ``performance.sqlite``. The card starts collapsed.
Once open, the Instances and Resources plots follow a live run; the Timeline,
which can take seconds to draw, is redrawn with its Refresh button.
"""

import io
import threading
import time

import matplotlib
import panel as pn
from matplotlib import pyplot as plt
from muscle3 import profiling

from muscle3_dashboard.constants import CARD_MARGIN
from muscle3_dashboard.data_manager import DataManager

# Render off-screen: the dashboard is a web server, not a desktop session.
# (Allowed after importing pyplot, as long as no figure exists yet.)
matplotlib.use("Agg")

PROFILE_FILE = "performance.sqlite"

_PLOTS = {
    "Instances": profiling.plot_instances,
    "Resources": profiling.plot_resources,
    "Timeline": profiling.plot_timeline,
}

#: Plots cheap enough (~0.05 s) to redraw live. The timeline takes ~2 s on a
#: 5k-event run and more on bigger ones, and drawing blocks the server for
#: every session, so it only redraws when asked to.
_LIVE = {"Instances", "Resources"}

#: Least time between two live redraws.
_MIN_REFRESH_SECONDS = 5.0

_pyplot_lock = threading.Lock()


def _plot_png(plot, db) -> pn.viewable.Viewable:
    """Run one muscle3 plot function and return its figure as an image.

    The muscle3 plot functions draw on pyplot's global "current figure", so
    sessions must not draw at the same time: all share ``_pyplot_lock``.
    """
    with _pyplot_lock:
        try:
            plot(db)
            fig = plt.gcf()
            fig.set_size_inches(11, 4.5)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=100)
            if plot is profiling.plot_timeline:
                # Release its database cursor, as muscle3's show_plots() does.
                profiling.tplot.close()
        except Exception as e:
            return pn.pane.Markdown(f"*Not available: {e}*")
        finally:
            plt.close("all")
    return pn.pane.PNG(buf.getvalue(), sizing_mode="scale_width", max_width=1100)


class ProfilingInformationViewer(pn.viewable.Viewer):
    """Only the visible tab is drawn. Instances and Resources redraw on the
    log poll when the database changed (at most every
    ``_MIN_REFRESH_SECONDS``), like the rest of the run page. The Timeline is
    drawn when its tab is opened and redrawn with its Refresh button.
    """

    def __init__(self, data_manager: DataManager) -> None:
        super().__init__()
        self.data_manager = data_manager
        self.db = data_manager.run_folder / PROFILE_FILE
        #: Tab name -> the area its plot goes in, and the database version
        #: that plot shows.
        self._plots = {name: pn.Column(sizing_mode="stretch_width") for name in _PLOTS}
        self._drawn: dict[str, tuple | None] = {}
        self._next_live_draw = 0.0

        self.timeline_button = pn.widgets.Button(
            name="↻ Refresh", button_type="light", width=110, margin=(5, 10)
        )
        self.timeline_button.on_click(lambda e: self._draw("Timeline"))
        self.timeline_status = pn.pane.Markdown("", margin=(5, 10), align="center")
        self.tabs = pn.Tabs(
            ("Instances", self._plots["Instances"]),
            ("Resources", self._plots["Resources"]),
            (
                "Timeline",
                pn.Column(
                    pn.Row(self.timeline_button, self.timeline_status),
                    self._plots["Timeline"],
                    sizing_mode="stretch_width",
                ),
            ),
            sizing_mode="stretch_width",
        )
        self.card = pn.Card(
            self.tabs,
            title="Profiling",
            collapsed=True,
            margin=CARD_MARGIN,
            sizing_mode="stretch_width",
        )
        self.card.param.watch(lambda e: self.refresh(opened=True), "collapsed")
        self.tabs.param.watch(lambda e: self.refresh(opened=True), "active")
        data_manager.param.watch(lambda e: self.refresh(), "data_updated")

    def _db_version(self) -> tuple | None:
        try:
            st = self.db.stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def refresh(self, opened: bool = False) -> None:
        """Draw the visible tab if it needs it.

        ``opened``: the card or a tab was just opened, so a live plot that is
        out of date is drawn now rather than after the live-redraw spacing.
        """
        if self.card.collapsed:
            return
        name = list(_PLOTS)[self.tabs.active]
        first_time = name not in self._drawn
        live_and_stale = name in _LIVE and self._drawn.get(name) != self._db_version()
        due = opened or time.monotonic() >= self._next_live_draw
        # The Timeline is never live: after its first draw only its Refresh
        # button redraws it.
        if first_time or (live_and_stale and due):
            self._draw(name)

    def _draw(self, name: str) -> None:
        version = self._db_version()
        if version is None:
            content = pn.pane.Markdown(f"*No `{PROFILE_FILE}` in this run directory.*")
        else:
            content = _plot_png(_PLOTS[name], self.db)
        self._plots[name].objects = [content]
        self._drawn[name] = version
        if name in _LIVE:
            self._next_live_draw = time.monotonic() + _MIN_REFRESH_SECONDS
        else:
            self.timeline_status.object = f"*Drawn at {time.strftime('%H:%M:%S')}*"

    def __panel__(self):
        return self.card
