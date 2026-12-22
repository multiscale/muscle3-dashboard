# Panel dashboard for MUSCLE3 simulations
muscle_dashboard is a Panel based dashboard for log parsing and debugging of MUSCLE3 simulations.

# Installation

Requires **Python 3.11 or newer**. Check with `python3 --version` before
creating the venv, since the venv uses whichever Python creates it; if your
default `python3` is older, create it with e.g. `python3.11 -m venv ./venv`.

```bash
python3 -m venv ./venv
. venv/bin/activate
pip install git+https://github.com/multiscale/muscle3-dashboard.git
```

This installs the `muscle_dashboard` and `m3dash` commands.

# How to use
```bash
# make sure your virtual environment is activated
muscle_dashboard path/to/my/muscle/simulation/workdir
```

# What the dashboard shows

* **Simulation graph** by [`ymmsl2svg`](https://github.com/multiscale/ymmsl2svg), with:
  * components coloured by status (running, finished or crashed), with a
    colour legend
  * on a crash, the component most likely responsible outlined and its log
    opened automatically
  * click a component to see its ports, program, settings, description and
    logs; referenced text files open in a read-only viewer with copy-path
    and copy-contents buttons
* **Logging**
  * the run's status and when its logs were last updated
  * crash analysis: on failure, the component(s) most likely responsible
    and any collateral crashes
  * the manager log and each component's stdout/stderr, with an instance
    selector for multiplicity (vector-port) components
* **Profiling plots**
  * MUSCLE3's instances, resources and timeline plots, made from the run's
    `performance.sqlite` (see the
    [MUSCLE3 profiling documentation](https://muscle3.readthedocs.io/en/latest/profiling.html))

# m3dash: browse all your runs

`m3dash` finds your MUSCLE3 runs (via SLURM, running `muscle_manager`
processes and a scan of the directories you give it) and serves a page
that lists them, with a dashboard for each run.

## Commands

Each command takes the directories to scan as arguments (default: the
current directory):

* `m3dash open [ROOTS...]`: open the runs page in a browser on this machine.
* `m3dash socket [ROOTS...]`: serve the runs page for access from your own
  machine over SSH.
* `m3dash ls [ROOTS...] [--json]`: list the runs in the terminal.

`open` and `socket` keep running until stopped; restart them to scan other
directories.

## Option 1: on the machine itself

On a desktop session on the machine where the runs are (e.g. NoMachine):

```bash
m3dash open ~/runs
```

## Option 2: from your own machine over SSH

On the remote machine, start the server:

```bash
m3dash socket ~/runs
```

On your own machine, add a forward to `~/.ssh/config` (ITER SDCC example;
`%r` becomes your remote username):

```
Host sdcc1
    HostName sdcc1.iter.org
    LocalForward 127.0.0.1:4333 /home/ITER/%r/.m3dash.sock
    ExitOnForwardFailure no
```

Then connect with `ssh sdcc1` and open http://localhost:4333.

Use one fixed login node: the server and your SSH connection must be on
the same machine.

If SSH reports `administratively prohibited: open failed`, run
`m3dash open --no-open-browser` instead and forward its port with
`LocalForward 127.0.0.1:<port> 127.0.0.1:<port>`. Unlike the socket, this
port can be reached by other users on the same machine.

# Recording your own data

Any MUSCLE3 actor can gain a live/replay Recorder tab in the dashboard by
writing its traffic through `muscle3_dashboard.recorder` -- no dashboard-side
configuration needed, since a recorder is recognised purely by its on-disk
footprint.

Bring two things: a `deserialize(bytes) -> your_message` function per port,
and a `config` file defining `extract(message) -> dict[str, xarray.Dataset]`
(or a `State` class -- see `muscle3_dashboard.visualization.base_state` --
so the same file can double as a `Plotter` for live viewing). Everything
else is generic:

```python
from muscle3_dashboard.recorder.actor import run_recorder_actor


def deserialize(port: str, data: bytes) -> "MyMessage":
    # might have different deserialization behavior for different ports
    ...  # bytes -> your own message type


def main() -> None:
    run_recorder_actor(deserializer_for_port=deserialize)

if __name__ == '__main__':
  main()
```

Wire the recorder's `f_init` ports as extra receivers on the conduits you
want to record:

```yaml
components:
  rec:
    implementation: my_recorder
    ports:
      f_init: state_in
conduits:
  model.state_out: [consumer.state_in, rec.state_in]
settings:
  rec.config: /path/to/config.py
```

Each `reuse_instance()` iteration delivers one message per port, and the
recorder stops by itself once the senders close their ports. All ports of
one recorder advance together, so they must receive the same number of
messages; record senders running at different rates with one recorder each.

`run_recorder_actor` writes one live-tailable Zarr store per port per
outer-loop iteration, snapshots `config` next to the data for provenance,
and supports checkpoint/resume. Its settings are `config`, `store_path`,
`automatic_extract`, `automatic_extract_fields` and `record_interval` (only
record a message once that much simulation time has passed since the last
recorded one; the first and last message of each occurrence are always
kept). See `imas_muscle3.actors.recorder_component` for a complete
reference implementation.

# Legal

Copyright 2026 ITER Organization. The code in this repository is licensed under the
[Apache-2.0 license](LICENSE.txt)
