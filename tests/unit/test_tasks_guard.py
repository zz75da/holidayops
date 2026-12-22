"""tasks.ps1: every heavy step checks memory itself and aborts on a STOP reading (log #42).

The real script runs with the free-RAM limit forced above any machine's RAM (the override can
only make the limit stricter) and a PATH without docker or uv: if a task got past the guard it
would fail with another error and exit code, so exit code 2 plus the message proves it
stopped before starting anything.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PWSH = shutil.which("pwsh")
HEAVY = ["up", "test-db", "test", "check", "bench-llm"]

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or PWSH is None, reason="tasks.ps1 memory guard is Windows-only"
)


def _run(task: str, min_free_gb: str) -> subprocess.CompletedProcess[str]:
    assert PWSH is not None
    system32 = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
    env = {
        **os.environ,
        "PATH": os.pathsep.join([str(Path(PWSH).parent), str(system32)]),
        "HOLIDAYOPS_MEM_MIN_FREE_GB": min_free_gb,
    }
    return subprocess.run(  # noqa: S603 - fixed command, test only
        [PWSH, "-NoProfile", "-NonInteractive", "-File", str(ROOT / "tasks.ps1"), task],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
        timeout=120,
        check=False,
    )


@pytest.mark.parametrize("task", HEAVY)
def test_heavy_step_aborts_on_a_stop_reading(task: str) -> None:
    proc = _run(task, "9999")
    output = proc.stdout + proc.stderr
    assert proc.returncode == 2, output
    assert f"'{task}' was not started" in output
    assert "Container" not in output  # docker compose never ran


def test_the_override_cannot_loosen_the_limit() -> None:
    # 0 GB would disable the guard; the script keeps its 2 GB floor.
    script = (
        f"$env:HOLIDAYOPS_MEM_MIN_FREE_GB = '0'; . '{ROOT / 'tasks.ps1'}'; "
        "Write-Output $MemMinFreeGb"
    )
    assert PWSH is not None
    proc = subprocess.run(  # noqa: S603 - fixed command, test only
        [PWSH, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.stdout.strip().splitlines()[-1] == "2", proc.stdout + proc.stderr


def test_light_tasks_are_not_guarded() -> None:
    proc = _run("help", "9999")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "was not started" not in proc.stdout + proc.stderr
