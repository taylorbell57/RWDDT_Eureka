"""CI check for the server-side execution toggle (run inside the container).

Usage: docker exec -i <container> python - <expect_enabled 0|1> < check_server_exec.py

Verifies that the JupyterLab half (page config disabledExtensions) and the
server half (/api/kernels/<id>/execute from jupyter-server-nbmodel) are either
both enabled or both disabled.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request

from jupyter_server.serverapp import list_running_servers

NBMODEL_LAB = "@datalayer/jupyter-server-nbmodel"
STOCK_EXECUTOR = "@jupyterlab/notebook-extension:cell-executor"

expect_enabled = sys.argv[1] == "1"
server = next(iter(list_running_servers()), None)
assert server is not None, "No running Jupyter server found"
base = f"http://127.0.0.1:{server['port']}"
headers = {"Authorization": f"token {server['token']}", "Content-Type": "application/json"}


def request(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, method=method, headers=headers, data=data)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode(), resp.headers
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode(), err.headers


# Frontend half
status, html, _ = request("GET", "/lab")
assert status == 200, f"/lab returned {status}"
match = re.search(r'id="jupyter-config-data"[^>]*>(.*?)</script>', html, re.DOTALL)
assert match, "jupyter-config-data not found in /lab"
disabled = set(json.loads(match.group(1)).get("disabledExtensions", []))
if expect_enabled:
    assert NBMODEL_LAB not in disabled, f"{NBMODEL_LAB} unexpectedly disabled"
    assert STOCK_EXECUTOR in disabled, "stock cell executor should be replaced by nbmodel"
else:
    assert NBMODEL_LAB in disabled, f"{NBMODEL_LAB} unexpectedly enabled"
    assert STOCK_EXECUTOR not in disabled, "stock cell executor must stay enabled"
print(f"frontend: nbmodel {'enabled' if expect_enabled else 'disabled'} as expected")

# Server half
status, body, _ = request("POST", "/api/kernels", {"name": "python3"})
assert status in (200, 201), f"kernel start returned {status}: {body}"
kernel_id = json.loads(body)["id"]
try:
    status, body, resp_headers = request(
        "POST", f"/api/kernels/{kernel_id}/execute", {"code": "print(6 * 7)"}
    )
    if not expect_enabled:
        assert status == 404, f"execute endpoint should not exist, got {status}"
        print("server: execute endpoint absent as expected")
        sys.exit(0)

    assert status in (200, 202), f"execute returned {status}: {body}"
    location = resp_headers.get("Location")
    assert location, "execute response has no Location header"
    deadline = time.time() + 120
    while True:
        status, body, _ = request("GET", location)
        if status == 200:
            break
        assert status == 202, f"polling returned {status}: {body}"
        assert time.time() < deadline, "execution did not finish in time"
        time.sleep(1)
    result = json.loads(body)
    assert "42" in str(result.get("outputs")), f"unexpected result: {result}"
    print("server: execute endpoint ran code server-side")
finally:
    request("DELETE", f"/api/kernels/{kernel_id}")
