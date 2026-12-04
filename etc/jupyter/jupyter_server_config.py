import json
import os

c = get_config()  # noqa: F821

# Keep server and kernels alive indefinitely
c.ServerApp.shutdown_no_activity_timeout = 0
c.MappingKernelManager.cull_idle_timeout = 0
c.MappingKernelManager.cull_interval = 0
c.MappingKernelManager.cull_connected = False
c.MappingKernelManager.cull_busy = False

# Buffer kernel output while no browser is attached and replay it on reconnect.
# Replay only happens for the SAME client session id, i.e. when JupyterLab
# reconnects its existing kernel connection (automatic retries, or
# "Kernel > Reconnect to Kernel"). Reloading the page creates a new session id
# and the buffered output is discarded. This is the upstream default; it is set
# explicitly because the disconnect/reconnect workflow depends on it.
c.MappingKernelManager.buffer_offline_messages = True

# High IOPub limits (Jupyter Server 2.x)
c.ZMQChannelsWebsocketConnection.iopub_msg_rate_limit = 1.0e12
c.ZMQChannelsWebsocketConnection.rate_limit_window = 1.0

# WebSocket keepalives
c.ServerApp.websocket_ping_interval = 30000   # ms
c.ServerApp.websocket_ping_timeout = 30000   # ms
c.ZMQChannelsWebsocketConnection.websocket_ping_interval = 30000
c.ZMQChannelsWebsocketConnection.websocket_ping_timeout = 30000
c.TerminalsWebsocketConnection.websocket_ping_interval = 30000
c.TerminalsWebsocketConnection.websocket_ping_timeout = 30000

# Token provided via env; entrypoint exports JUPYTER_TOKEN
c.IdentityProvider.token = os.environ.get("JUPYTER_TOKEN", "")

# Opt-in server-side execution pilot (RWDDT_SERVER_EXEC=1, written into the
# compose file by `configure_docker_compose.sh --server-exec`). With it, cells
# execute server-side and outputs land in a server-held document, so they
# survive page reloads and dropped SSH tunnels. The image disables these
# extensions at the sys-prefix level; the server half and the JupyterLab half
# are always toggled together here because the nbmodel frontend replaces the
# notebook cell executor and every cell run would fail without its server
# extension.
_SERVER_EXEC = os.environ.get("RWDDT_SERVER_EXEC", "0") == "1"
_SERVER_EXEC_SERVER_EXTS = (
    "jupyter_server_fileid",
    "jupyter_server_ydoc",
    "jupyter_server_nbmodel",
)
_SERVER_EXEC_LAB_EXTS = (
    "@jupyter/collaboration-extension",
    "@jupyter/docprovider-extension",
    "@datalayer/jupyter-server-nbmodel",
)


def _sync_user_labconfig(enable):
    """Set (or clear) only our keys in the user-level labconfig.

    This is the same file `jupyter labextension enable --level user` writes;
    JupyterLab reads it on every page load, and the user level overrides the
    sys-prefix level.
    """
    from jupyter_core.paths import jupyter_config_dir

    path = os.path.join(jupyter_config_dir(), "labconfig", "page_config.json")
    try:
        with open(path) as fh:
            data = json.load(fh)
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError):
        return
    disabled = data.get("disabledExtensions", {})
    if isinstance(disabled, list):
        disabled = {name: True for name in disabled}
    changed = False
    for name in _SERVER_EXEC_LAB_EXTS:
        if enable and disabled.get(name) is not False:
            disabled[name] = False
            changed = True
        elif not enable and name in disabled:
            del disabled[name]
            changed = True
    if not changed:
        return
    data["disabledExtensions"] = disabled
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            json.dump(data, fh, indent=2)
    except OSError:
        pass


# Python-config values take precedence over jupyter_server_config.d JSON files.
c.ServerApp.jpserver_extensions.update(
    {name: _SERVER_EXEC for name in _SERVER_EXEC_SERVER_EXTS}
)
_sync_user_labconfig(_SERVER_EXEC)
if _SERVER_EXEC:
    # Keep collaborative history in the container, never on the bind-mounted
    # analyst folder, so recreating the container starts it fresh.
    c.SQLiteYStore.db_path = "/home/rwddt/.jupyter_ystore.db"

    # By default the server deletes a document's room (and stops autosaving it)
    # 60 s after the last browser disconnects, while nbmodel keeps writing a
    # running cell's output into the now-orphaned object. Output produced after
    # that point would never reach the saved notebook, which defeats surviving a
    # dropped connection. None keeps rooms alive; the memory cost is one small
    # in-memory copy per notebook opened since the container started.
    c.YDocExtension.document_cleanup_delay = None

    # nbmodel keeps every stream message of a running cell and re-serialises
    # the whole list each time the browser polls the request, on the server's
    # event loop. tqdm's default of 10 updates/s makes that list grow by
    # ~36,000 entries/hour. Kernels inherit this environment, so throttle
    # progress bars to keep it small in very long cells. This is precautionary;
    # the partial-output problem seen in testing was caused by outputRecovery
    # (see etc/jupyter/lab/overrides.json), not by output volume.
    # Override with TQDM_MININTERVAL.
    os.environ.setdefault("TQDM_MININTERVAL", "1")
