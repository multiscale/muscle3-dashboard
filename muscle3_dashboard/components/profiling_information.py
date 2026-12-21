"""The run page's "Profiling" card.

Shows the three plots from the MUSCLE3 profiling documentation
(https://muscle3.readthedocs.io/en/latest/profiling.html), made by the same
functions as ``muscle3 profile --instances / --resources / --timeline``, as
static images of the run's ``performance.sqlite``.
"""

import threading
from collections.abc import Callable
from pathlib import Path

import matplotlib
import panel as pn
from matplotlib import pyplot as plt
from muscle3 import profiling

from muscle3_dashboard.constants import CARD_MARGIN
from muscle3_dashboard.data_manager import DataManager

# Render off-screen:
matplotlib.use("Agg")

PROFILE_FILE = "performance.sqlite"

_pyplot_lock = threading.Lock()


class PlotPane(pn.viewable.Viewer):
    """Plot pane for a single profiling plot."""

    def __init__(self, db_path: Path, plot_method: Callable[[Path], None]) -> None:
        super().__init__()
        self.db_path = db_path
        self.plot_method = plot_method
        self.figure: plt.Figure | None = None
        self.mpl_pane = pn.pane.Matplotlib(
            tight=True, height=500, sizing_mode="stretch_width"
        )
        self.error = pn.pane.Alert(
            "Click refresh to load plot",
            # Alert is visible when no figure is displayed:
            visible=self.mpl_pane.param.object.rx.is_(None),
        )
        self.view = pn.Column(
            pn.widgets.Button(label="🔄️ Refresh plot", on_click=self.refresh),
            self.error,
            self.mpl_pane,
        )

    def refresh(self, _event=None) -> None:
        """Refresh the profiling plot."""
        if self.figure is not None:
            plt.close(self.figure)
        if not self.db_path.exists():
            self.error.object = "Could not find profiling information in the run folder"
            return
        # The muscle3 plot functions draw on pyplot's global "current figure", so
        # ensure there's only one plot method called at any time:
        with _pyplot_lock:
            try:
                self.plot_method(self.db_path)
                self.figure = plt.gcf()
            except Exception as exc:
                import traceback

                exc_txt = "".join(traceback.format_exception(exc))
                self.error.object = f"Got an error during plotting:\n\n```{exc_txt}```"
                self.figure = None
        self.mpl_pane.object = self.figure

    def __panel__(self):
        return self.view


class ProfilingInformationViewer(pn.viewable.Viewer):
    """Viewer of profiling plots."""

    def __init__(self, data_manager: DataManager) -> None:
        super().__init__()
        self.data_manager = data_manager
        self.db = data_manager.run_folder / PROFILE_FILE
        self.plots = [
            ("Instances", PlotPane(self.db, profiling.plot_instances)),
            ("Resources", PlotPane(self.db, profiling.plot_resources)),
            ("Timeline", PlotPane(self.db, profiling.plot_timeline)),
        ]
        self.tabs = pn.Tabs(
            *self.plots,
            sizing_mode="stretch_width",
        )
        self.card = pn.Card(
            self.tabs,
            title="Profiling",
            collapsed=True,
            margin=CARD_MARGIN,
            sizing_mode="stretch_width",
        )
        self.card.param.watch(self.refresh, "collapsed")
        self.tabs.param.watch(self.refresh, "active")

    def refresh(self, _event=None) -> None:
        """Refresh plot of the active tab."""
        if self.card.collapsed:
            return
        # Refresh plot of the active tab:
        self.plots[self.tabs.active][1].refresh()

    def __panel__(self):
        return self.card
