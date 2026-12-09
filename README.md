# RW-DDT Eureka! Container

This repository provides a containerized **JupyterLab** environment for analyzing JWST data with the **[Eureka!](https://github.com/kevin218/Eureka)** pipeline.

- Works on shared institutional compute and personal/community machines.
- You provide local paths at runtime using the configuration script.
- Generates a `runs/**/docker-compose.yml` file that contains local absolute paths and **must not be committed**.

> **Migration note (breaking change):** If you previously ran `docker compose up` from inside an analyst directory, re-run `./configure_docker_compose.sh` from the repository root. The workflow generates a per-run directory under `runs/` and you manage the container via `./rwddt-run up/logs/exec/down`.

---

## Overview

The container provides:

- A fully configured JupyterLab environment with Eureka! preinstalled.
- Stable in-container paths under `/home/rwddt/*` (see “Notes (inside the container)”).
- Support for both **split-layout** CRDS (common on institutional systems) and **single-layout** CRDS caches (common for community use).
- Automatic seeding of example notebooks if none exist.
- A generated Jupyter access URL (with token) printed at startup.

---

## Prerequisites

- Docker Engine installed and running.
- Docker Compose v2 available via `docker compose` (Compose plugin).
- Permission to run Docker (either in the `docker` group or via `sudo`).

---

## Files you need

You will need several files from this repo, so you are best-off running everything from a local checkout of this repository.

### Option A: Clone with git (recommended)

```bash
git clone https://github.com/taylorbell57/RWDDT_Eureka.git
cd RWDDT_Eureka
```

### Option B: Download a ZIP

Use the GitHub **Code → Download ZIP** button, unzip it, and `cd` into the extracted folder.

---

## Configure a run (from repository root)

### Structured mode (recommended; single visit)

```bash
./configure_docker_compose.sh <rootdir> <planet> <visit_num> <analyst> [<crds_dir>] [split|single]
```

**Visit argument rule (important):**

- `<visit_num>` should be an **integer**, e.g. `12`.
- For backward compatibility, `visit12` and `visit012` are accepted, but are normalized to the directory name `visit12` (no zero padding).

**Example (community single-layout CRDS):**

```bash
./configure_docker_compose.sh $HOME/data TOI-1234b 1 Analyst_A $HOME/crds_cache single
```

This creates:

```text
runs/<planet>_<visit>/
├── docker-compose.yml
├── .rwddt_state
└── rwddt-run
```

> Note: `<visit>` will be the normalized visit directory name, e.g. `visit1`, `visit12`.

---

### Checkpoint mode (joint fit across multiple visits)

Checkpoint mode is intended for combining outputs from multiple prior visits (mounted **read-only**) and writing new joint-fit outputs into a checkpoint workspace (mounted **read-write**).

```bash
./configure_docker_compose.sh --checkpoint <rootdir> <planet> <checkpoint> <analyst> <max_visit_num> \
    [<crds_dir>] [split|single]
```

**Semantics:**

- Visit roots `visit1 ... visit<max_visit_num>` are mounted **read-only** (missing visits are skipped with a warning).
- The checkpoint analyst folder is created/mounted **read-write** at:
  - Host: `<rootdir>/JWST/<planet>/<checkpoint>/<analyst>/`
  - Container: `/mnt/rwddt/JWST/<planet>/<checkpoint>/<analyst>/`

**Example:**

```bash
./configure_docker_compose.sh --checkpoint $HOME/data TOI-1234b checkpoint1 Analyst_A 12 $HOME/crds_cache single
```

This creates:

```text
runs/<planet>_<checkpoint>_maxvisit<max_visit_num>/
├── docker-compose.yml
├── .rwddt_state
└── rwddt-run
```

---

### Simple mode (quick tests)

Simple mode is for quick tests when you **don’t** want to create a host directory tree. By default, work lives inside the container and is **not persisted** if the container is removed.

```bash
./configure_docker_compose.sh --simple [<crds_dir>] [split|single]
```

Examples:

```bash
# Community single-layout CRDS
./configure_docker_compose.sh --simple $HOME/crds_cache single

# Institutional split-layout CRDS
./configure_docker_compose.sh --simple /path/to/crds split
```

This creates:

```text
runs/simple_YYYYmmdd_HHMMSS/
├── docker-compose.yml
├── .rwddt_state
└── rwddt-run
```

---

## Folder structure on host

### Structured Mode (single visit)

Structured mode expects your host filesystem to look like:

```text
<rootdir>/JWST/<planet>/visit<visit_num>/
├── <analyst>/
│   └── notebooks/
├── MAST_Stage1/        (optional)
└── Uncalibrated/       (optional)
```

Notes:

- The script will create `<rootdir>/JWST/<planet>/visit<visit_num>/<analyst>/notebooks/` if needed.
- `MAST_Stage1` and `Uncalibrated` are optional.
- They are mounted automatically **only if those directories exist** on the host at configure time.

---

### Checkpoint Mode

Checkpoint mode assumes you already have visits laid out as:

```text
<rootdir>/JWST/<planet>/
├── visit1/
├── visit2/
├── ...
└── visitN/
```

and creates a new checkpoint workspace:

```text
<rootdir>/JWST/<planet>/<checkpoint>/
└── <analyst>/
    └── notebooks/
```

Notes:

- Visit roots are mounted **read-only**.
- The checkpoint analyst folder is mounted **read-write**.

---

## Mount & isolation model

### Structured Mode

To keep notebooks simple **and** prevent analysts from seeing each other’s work:

- The container bind-mounts **only what is needed**:
  - the analyst folder (read/write)
  - `MAST_Stage1` (read-only, only if it exists on the host)
  - `Uncalibrated` (read-only, only if it exists on the host)
- Inside the container, stable paths are provided via symlinks:
  - `/home/rwddt/analysis` → your analyst folder
  - `/home/rwddt/notebooks` → your notebooks
  - `/home/rwddt/MAST_Stage1` and `/home/rwddt/Uncalibrated` → input folders (or empty dirs if not present)

### Checkpoint Mode

- The container bind-mounts:
  - the checkpoint analyst folder (read/write)
  - visit roots `visit1..visitN` (read-only)
- Inside the container:
  - `/home/rwddt/analysis` → checkpoint analyst folder (RW)
  - `/home/rwddt/notebooks` → checkpoint notebooks (RW)
  - `/home/rwddt/visits` → `/mnt/rwddt/JWST/<planet>` (RO visit roots + checkpoint folder)
- **In checkpoint mode, `/home/rwddt/MAST_Stage1` and `/home/rwddt/Uncalibrated` are not created.**

---

## Start the container

Change into the run directory and start:

```bash
cd runs/<run_name>
./rwddt-run up
```

`up` checks Docker Hub for a newer image each time. If the image changed, Docker Compose recreates the container from the new image; otherwise it leaves the existing container in place. After startup, it prints the RWDDT version, pinned Eureka/notebook refs, image reference, immutable image ID, and repository digest (when available), so you can record exactly what is running.

Examples:

```bash
# structured
cd runs/<planet>_visit12
./rwddt-run up

# checkpoint
cd runs/<planet>_checkpoint1_maxvisit12
./rwddt-run up
```

---

## Access JupyterLab

### View the access URL

```bash
./rwddt-run logs
```

If the URL/token doesn’t appear immediately, wait ~5–15 seconds and run `./rwddt-run logs` again.

Once the container is running, `./rwddt-run url` (and `./rwddt-run status`) also print the full login URL including the token, so you don't have to dig through the logs. A new token is generated every time the container starts.

### Remote host port-forwarding

If Docker is running on a remote host, you’ll need SSH port forwarding. The recommended way of connecting to the server is the
auto-reconnecting helper [`scripts/rwddt-tunnel`](scripts/rwddt-tunnel), which you run **on your laptop**:

```bash
# On the server, in your run directory: prints the exact commands and login URL for your run
./rwddt-run url

# On your laptop (one-time download, then start the tunnel)
scp <user>@<remote-host>:<path-to-RWDDT_Eureka>/scripts/rwddt-tunnel . && chmod +x rwddt-tunnel
./rwddt-tunnel <user>@<remote-host> <hostport>
```

`rwddt-tunnel` keeps the forward alive across Wi-Fi drops and sleep/wake, notices a dead link within ~45 seconds,
and detects a stale tunnel that is still holding the local port (a common reason why a “reconnected” tunnel
silently forwards nothing). Press Ctrl-C to stop it.

If your login needs a password and/or 2FA, `rwddt-tunnel` asks for them when it starts and again each
time it reconnects after a drop. If a login doesn't succeed, it waits longer between attempts (up to a minute) so it
doesn't keep hitting the server or sending 2FA prompts; press Enter to retry immediately. If it never connects,
check that a plain `ssh <user>@<remote-host>` works, then re-run with `-v` after the port number for details.

You can also forward the port manually:

```bash
ssh -L <hostport>:localhost:<hostport> <user>@<remote-host>
```

Keep that terminal open while you use JupyterLab; type `exit` to close the tunnel when finished.

---

## Disconnections, reconnecting, and long runs

Notebooks keep running on the server when your SSH tunnel drops (Wi-Fi blip, closing the laptop, going home).
Whether you can see the output produced while you were away depends on **how** you reconnect.

### Why output can go missing

- While no browser is attached, the Jupyter server buffers the kernel's output and replays it when the
  **same browser tab** reconnects to the kernel.
- JupyterLab only retries that kernel connection for about 1–2 minutes after a drop. After that it shows the
  kernel as disconnected and stops trying on its own.
- **Reloading the page (or reopening the notebook in a new tab) starts a new session, and the buffered output
  is thrown away.** The notebook then shows only what was last saved, and cells that are still running can no
  longer report back to that page.

### What to do after a dropped connection

1. Re-establish the tunnel (`rwddt-tunnel` does this automatically).
2. In the **existing** JupyterLab tab, choose **Kernel → Reconnect to Kernel**. Output produced while you were
   away is replayed into the cells, and running cells continue updating.
3. **Do not reload the page while cells are running.** If you must reload, expect output produced while you were
   disconnected (and until the cell finishes) to be missing from the notebook; results written to disk by
   Eureka! are unaffected.
4. Check what is running without a browser:

   ```bash
   ./rwddt-run status
   ```

   `KERNEL busy` means a cell is still executing; `BROWSERS 0` means no tab is attached and output is being
   buffered.

Also recommended:

- Keep the JupyterLab tab open. Exclude `localhost` from browser tab discarding (Chrome: *Settings → Performance
  → General → Always keep these sites active*), since a discarded tab reloads when you return to it.
- Don't run `./rwddt-run up` or `./rwddt-run update` while a notebook is executing: if the image or configuration
  changed, the container is recreated and running kernels are stopped.

For runs that must survive a page reload, or that you'd rather not babysit, use one of the two options below.

### Option 1: server-side execution (pilot)

Configure the run directory with `--server-exec` (works with structured, checkpoint, and simple modes):

```bash
./configure_docker_compose.sh --server-exec <rootdir> <planet> <visit_num> <analyst> [<crds_dir>] [split|single]
```

This enables [`jupyter-server-nbmodel`](https://github.com/datalayer/jupyter-server-nbmodel) together with
[`jupyter-collaboration`](https://github.com/jupyterlab/jupyter-collaboration). Cells are executed by the server
and outputs are written into a server-side copy of the notebook, so they survive page reloads, closed laptops,
and dropped tunnels — just reopen the notebook.

Things to know:

- It is a **pilot** (upstream is at version 0.2.x). If outputs stop appearing live, recreate the container when no
  notebook is running (`./rwddt-run down && ./rwddt-run up`) to clear the collaborative history.
- ipywidgets and `%matplotlib notebook`/`%matplotlib widget` are **not** supported in this mode; use
  `%matplotlib inline`.
- Progress bars (`tqdm`) are throttled to one refresh per second in this mode (`TQDM_MININTERVAL=1`), because the
  server re-sends every output a running cell has produced each time the page checks on it, and tqdm's default of
  ten refreshes per second makes that list grow quickly in multi-hour loops. Set `TQDM_MININTERVAL` yourself
  (e.g. `import os; os.environ["TQDM_MININTERVAL"] = "5"` in a cell) to change the interval, and avoid very chatty
  `print` loops in long cells.
- The browser-side “Recover the outputs over HTTP” option (`outputRecovery`) is deliberately **off**. Turning it on
  made live output show only part of a cell's output until the page was refreshed.
- The server saves notebooks itself (real-time collaboration), so you will no longer see “file changed on disk”
  prompts. It keeps each opened notebook's server-side copy alive for the life of the container, so output from a
  running cell keeps being saved even if you stay disconnected for hours. This costs a small amount of memory per
  notebook opened.
- To switch an existing run directory's server-side execution setting on or off, re-run the same configure command with or without
  `--server-exec` plus `--force`, then `./rwddt-run up` (this recreates the container, so do it when nothing is
  running). `./rwddt-run info` shows the current setting.

### Option 2: headless execution

Develop and check a notebook interactively, then run the whole thing in the background, with no browser
involved:

```bash
./rwddt-run execute DeepDive_Template.ipynb   # path relative to /home/rwddt/notebooks
./rwddt-run runlog                            # follow the newest run's log (Ctrl-C stops watching only)
./rwddt-run runs                              # list runs and their status
./rwddt-run stoprun                           # interrupt the newest running run
```

Each run executes the **whole notebook** top to bottom with [papermill](https://papermill.readthedocs.io/) in a
detached tmux session, so it is unaffected by disconnects. Results go to the bind-mounted notebooks folder:

```text
/home/rwddt/notebooks/headless_runs/<notebook>_<YYYYmmdd_HHMMSS>/
├── <notebook>_input.ipynb      exact copy of what was executed
├── <notebook>_executed.ipynb   output notebook (saved after every cell and every 30 s inside long cells)
├── <notebook>.log              progress log, including cell output
├── STATUS                      RUNNING | SUCCEEDED | FAILED (exit N) | STOPPED
└── run_info                    when/what/how it was run
```

Open `<notebook>_executed.ipynb` in JupyterLab at any time to view progress and plots; use
**File → Reload Notebook from Disk** to refresh it while the run is in progress. Treat it as read-only until the
run finishes.

Notes:

- Save your notebook before starting a run; the file on disk is what gets executed.
- The run uses the `python3` kernel and `/home/rwddt/notebooks` as its working directory, like interactive work.
- Figures are captured with `%matplotlib inline` (the default). `%matplotlib notebook`/`widget` output and
  ipywidgets are not rendered.
- If a run shows `INTERRUPTED`, the container was restarted while it was running; start it again.
- A headless run competes for CPU with any notebook you are running interactively in the same container.

---

## Useful wrapper commands

```bash
./rwddt-run info     # show what this run directory is configured for
./rwddt-run status   # container status, notebook kernels (busy/idle), and headless runs
./rwddt-run exec bash
./rwddt-run ps
./rwddt-run down
./rwddt-run update   # stop, pull newest image, relaunch, and verify the image ID

# Headless execution (see "Disconnections, reconnecting, and long runs")
./rwddt-run execute <notebook.ipynb>
./rwddt-run runs
./rwddt-run runlog [run]
./rwddt-run stoprun [run]
```

`update` does not pass `--volumes` to Docker Compose, so bind-mounted host data (including files under `/astro/...`) is preserved. For Docker Hub runs, it records the pulled image's immutable ID and confirms that the relaunched container uses that exact image. For `--build-local` runs, it rebuilds, relaunches, and reports the resulting local image ID.

Release images store the Git release number (without a leading `v`) in the standard `org.opencontainers.image.version` label. They also record the exact source pins in `io.github.taylorbell57.rwddt.eureka-ref` and `io.github.taylorbell57.rwddt.notebooks-ref`. The release workflow derives these values automatically from the pushed Git tag and the Dockerfile build arguments; local builds use `RWDDT_VERSION=local` unless overridden.

---

## Persisting work in Simple Mode (recommended add-on)

By default, Simple Mode does **not** mount a host workspace. To persist your notebooks and analysis:

1) Create a host workspace directory (example):

```bash
mkdir -p $HOME/rwddt_simple_work/{notebooks,analysis}
```

2) Edit the generated `runs/simple_YYYYmmdd_HHMMSS/docker-compose.yml` **before** starting (or run `./rwddt-run down` first if already running), and add these mounts under `services -> rwddt_eureka -> volumes`:

```yaml
      - $HOME/rwddt_simple_work/notebooks:/home/rwddt/notebooks:rw
      - $HOME/rwddt_simple_work/analysis:/home/rwddt/analysis:rw
```

3) Start (or restart) the run:

```bash
cd runs/simple_YYYYmmdd_HHMMSS
./rwddt-run up
```

> Tip: Structured Mode is best for collaboration and consistent shared host layout; Simple Mode persistence is intended for quick, self-contained experiments.

---

## Optional environment overrides

Set these in your shell before running `./rwddt-run up`:

- `IMAGE` — override which container image to run (useful for local builds).
- `RWDDT_PULL_POLICY` — control image pulls for `up`: `always` (default), `missing`, or `never`. Use `never` with an image that exists only in the local Docker image store, or when working offline.
- `CRDS_MODE=remote` — run without requiring a local CRDS cache directory on the host (uses the CRDS server).

---

## Troubleshooting

- **No URL printed yet:** wait a few seconds and re-run `./rwddt-run logs`.
- **Reconnected but notebook output stopped updating:** use **Kernel → Reconnect to Kernel** in the existing tab (don't reload); see “Disconnections, reconnecting, and long runs”.
- **New SSH tunnel connects but the browser can't reach JupyterLab:** an old tunnel is probably still holding the local port. `rwddt-tunnel` detects this; manually, find it with `lsof -nP -iTCP:<hostport> -sTCP:LISTEN` on your laptop and `kill` it.
- **Permission denied writing files:** ensure your `<analyst>` directory is writable by your host user (and group, if applicable).
- **Two datasets at once:** each dataset gets its own run directory under `runs/`; start each from its own run directory.
- **An existing run still does not check for updates:** regenerate its wrapper once with the same configuration command plus `--force`. Newly generated wrappers check automatically.

---

## Notes (inside the container)

### Structured mode paths

- `/home/rwddt/notebooks/` — editable notebooks
- `/home/rwddt/analysis/` — analyst writable area
- `/home/rwddt/MAST_Stage1/` — shared Stage 1 inputs (RO if present; else empty)
- `/home/rwddt/Uncalibrated/` — shared Stage 0 inputs (RO if present; else empty)

### Checkpoint mode paths

- `/home/rwddt/notebooks/` — checkpoint notebooks (RW)
- `/home/rwddt/analysis/` — checkpoint workspace (RW)
- `/home/rwddt/visits/` — browse visit roots under this planet (primarily RO)

---

## Support

If you encounter issues, please contact the RW-DDT JWST Data Analysis team lead (Taylor Bell; @taylorbell57).
