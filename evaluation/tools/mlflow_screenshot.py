"""Screenshot of the MLflow comparison view for the README (local store, synthetic data only).

Starts the MLflow UI on 127.0.0.1 against the local store (``tracking-sync`` first), opens
the comparison of the runs under one report folder, saves a PNG and always stops the server.
The server is the full mlflow, run isolated and pinned with ``uvx`` (``tracking.MLFLOW_UI_TOOL``,
outside uv.lock, ADR 027); the ``tracking`` group only holds the mlflow-skinny client. Needs the
``tracking`` and ``e2e`` groups, ``uvx`` on PATH and a local Google Chrome:

    uv run --frozen --group tracking --group e2e python evaluation/tools/mlflow_screenshot.py
"""

import argparse
import json
import shutil
import subprocess  # nosec B404 -- one fixed local command, see _server
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from holidayops_core.evaluation import tracking

PORT = 5000
BASE = f"http://127.0.0.1:{PORT}"
OUT = Path("docs/screenshots/mlflow-model-comparison.png")
PREFIX = "evaluation/reports/model-comparison/"


def _server() -> subprocess.Popen[bytes]:
    uvx = shutil.which("uvx")
    if uvx is None:
        raise SystemExit("uvx not found on PATH (it ships with uv)")
    # Fixed argument list, no shell, no user input (ruff S603 / bandit B603 do not apply).
    return subprocess.Popen(  # noqa: S603  # nosec B603
        [
            uvx,
            *("--from", tracking.MLFLOW_UI_TOOL, "mlflow", "server"),
            *("--host", "127.0.0.1", "--port", str(PORT)),
            *("--workers", "1", "--backend-store-uri", tracking.tracking_uri()),
            *("--default-artifact-root", tracking.artifact_root()),
        ]
    )


def _stop(server: subprocess.Popen[bytes]) -> None:
    """Stop the server and its uvicorn children (on Windows terminate() leaves them running)."""
    if sys.platform == "win32":
        # Fixed argument list on our own child's pid (ruff S603/S607, bandit B603/B607).
        subprocess.run(  # noqa: S603  # nosec B603 B607
            ["taskkill", "/T", "/F", "/PID", str(server.pid)],  # noqa: S607
            capture_output=True,
            check=False,
        )
    else:
        server.terminate()
    try:
        server.wait(timeout=20)
    except subprocess.TimeoutExpired:
        server.kill()


def _wait(timeout_s: float = 300) -> None:  # first uvx run installs mlflow
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/health", timeout=3):  # noqa: S310  # nosec B310 -- fixed local URL
                return
        except (urllib.error.URLError, OSError):
            time.sleep(1)
    raise RuntimeError(f"MLflow did not answer on {BASE}")


def _compare_url(prefix: str, split: str) -> str:
    import mlflow  # noqa: PLC0415 -- optional group, imported after quiet_environment()

    mlflow.set_tracking_uri(tracking.tracking_uri())
    client = mlflow.MlflowClient()
    experiment = client.get_experiment_by_name(tracking.EXPERIMENT)
    if experiment is None:
        raise RuntimeError("no local experiment: run tracking-sync first")
    query = f"tags.report LIKE '{prefix}%' and tags.split = '{split}'"
    runs = client.search_runs([experiment.experiment_id], filter_string=query)
    if not runs:
        raise RuntimeError(f"no {split} run under {prefix}")
    ids = json.dumps([r.info.run_id for r in runs])
    experiments = json.dumps([experiment.experiment_id])
    params = urllib.parse.urlencode({"runs": ids, "experiments": experiments})
    return f"{BASE}/#/compare-runs?{params}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prefix", default=PREFIX)
    parser.add_argument("--split", default="dev")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    tracking.quiet_environment()
    from playwright.sync_api import sync_playwright  # noqa: PLC0415 -- optional e2e group

    url = _compare_url(args.prefix, args.split)
    server = _server()
    try:
        _wait()
        print("mlflow up", flush=True)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.goto(url, timeout=60_000)
            print("page loaded", flush=True)
            page.get_by_text("nuextract", exact=False).first.wait_for(timeout=30_000)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(args.out), full_page=False)
            browser.close()
    finally:
        _stop(server)
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
