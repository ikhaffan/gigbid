"""Start everything without Docker: python -m scripts.dev [--fresh]   then open http://127.0.0.1:8000

GigSim, three MCP servers over HTTP, the worker and the API (which serves the built web app). Ctrl+C stops all.
--fresh uses a new empty data folder instead of ./var.
"""
import os
import subprocess
import sys
import tempfile
import time

PY = sys.executable
PORT = os.environ.get("PORT", "8000")


def main() -> None:
    env = {**os.environ, "MCP_TRANSPORT": "http", "PYTHONUNBUFFERED": "1"}
    if "--fresh" in sys.argv:
        d = tempfile.mkdtemp(prefix="gigbid-")
        env |= {"GIGBID_VAR": d, "GIGSIM_DB": f"{d}/gigsim.db", "AUDIT_LOG": f"{d}/audit.jsonl", "WORKSPACE_DB": f"{d}/workspace.db"}
    cmds = [[PY, "-m", "uvicorn", "gigsim.app:make", "--factory", "--port", "8081", "--log-level", "warning"],
            *[[PY, "-m", f"mcp_servers.{s}.server", "--http"] for s in ("marketplace", "portfolio", "workspace")],
            [PY, "-m", "uvicorn", "apps.api.main:app", "--port", PORT, "--log-level", "warning"],
            [PY, "-m", "worker.main"]]
    procs = []
    try:
        for c in cmds:
            procs.append(subprocess.Popen(c, env=env))
            print("started", " ".join(c[2:5]), "pid", procs[-1].pid, flush=True)
        while all(p.poll() is None for p in procs[-2:]):  # an MCP server may die (degraded-mode demo); API or worker may not
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
