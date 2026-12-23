"""Serve the real web stack on loopback, run one command against it, then stop everything.

``python -m infra.web.serve_stack -- <command ...>`` (test PostgreSQL up). Used by the nightly
Lighthouse CI and ZAP baseline jobs (and locally the same way). Steps: fresh test database
(Alembic migrations, reference + demo data, demo requests), a throwaway RSA key pair, the API
by uvicorn, Django's own migrations and static files, one synthetic Reservations user with a
password generated for this run, the back office (gunicorn as in the container; Django's
server where gunicorn cannot run, i.e. Windows). The command then runs with:

- ``WEB_BASE`` back-office URL, ``API_BASE`` API URL,
- ``WEB_USER`` / ``WEB_PASSWORD`` the run's user (env only, never on a command line),
- ``WEB_REQUEST_ID`` one demo request, for the detail page;

``{WEB_BASE}``, ``{API_BASE}`` and ``{WEB_REQUEST_ID}`` in its arguments are replaced too.
Both servers are stopped and the key pair deleted whatever the command's result, which is
this script's exit code.
"""

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from holidayops_api.demo import load_demo_requests
from holidayops_api.models import Request
from holidayops_api.seed import seed_demo, seed_reference
from holidayops_core.auth.tokens import generate_rsa_keypair
from tests.support import testdb

ROOT = Path(__file__).resolve().parents[2]
API_PORT = 8766
WEB_PORT = 8767
CREATE_USER = (
    "import os; from holidayops_bo.accounts.models import User; "
    "u = User(username=os.environ['WEB_USER'], role='reservations', camps=[]); "
    "u.set_password(os.environ['WEB_PASSWORD']); u.save()"
)


def fill(argument: str, values: dict[str, str]) -> str:
    """Replace the known ``{NAME}`` placeholders only.

    ``str.format`` choked on shell code passed as one argument (``zap() { ...; }`` in the ZAP
    step: KeyError, the scan never ran); every other brace is left as it is.
    """
    for name, value in values.items():
        argument = argument.replace("{" + name + "}", value)
    return argument


def _wait(url: str, timeout_s: float = 90) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:  # noqa: S310 -- local http URL
                if r.status < 500:
                    return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"not ready after {timeout_s:.0f} s: {url}")


@contextmanager
def _process(cmd: list[str], env: dict[str, str]) -> Iterator[None]:
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env)  # noqa: S603 -- fixed list, no shell
    try:
        yield
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


def _django(args: list[str], env: dict[str, str]) -> None:
    django_admin = [sys.executable, "-m", "django"]
    subprocess.run([*django_admin, *args], cwd=ROOT, env=env, check=True)  # noqa: S603 -- fixed


def _backoffice_cmd() -> list[str]:
    if sys.platform != "win32" and shutil.which("gunicorn", path=str(Path(sys.executable).parent)):
        return [
            str(Path(sys.executable).parent / "gunicorn"),
            *("holidayops_bo.wsgi:application", "--bind", f"127.0.0.1:{WEB_PORT}"),
            *("--workers", "2", "--threads", "2"),
        ]
    return [sys.executable, "-m", "django", "runserver", f"127.0.0.1:{WEB_PORT}", "--noreload"]


def prepare() -> tuple[testdb.TestDatabase, str]:
    """Fresh database with the demo data; returns it and one demo request id."""
    db = testdb.create()
    engine = create_engine(db.api_url)
    with Session(engine) as s:
        seed_reference(s)
        seed_demo(s, date.today())
        load_demo_requests(s)
        s.commit()
        request_id = str(s.scalars(select(Request.id).order_by(Request.created_at)).first())
    engine.dispose()
    return db, request_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = [a for a in args.command if a != "--"]
    if not command:
        parser.error("give the command to run against the stack after --")
    db, request_id = prepare()
    work = Path(tempfile.mkdtemp(prefix="holidayops-web-"))
    try:
        private, public = generate_rsa_keypair(key_size=2048)
        (work / "jwt_private.pem").write_bytes(private)
        (work / "jwt_public.pem").write_bytes(public)
        api_base = f"http://127.0.0.1:{API_PORT}"
        web_base = f"http://127.0.0.1:{WEB_PORT}"
        api_env = {
            **os.environ,
            "DATABASE_URL": db.api_url,
            "JWT_PUBLIC_KEY_PATH": str(work / "jwt_public.pem"),
        }
        web_env = {
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "holidayops_bo.settings",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
            "DATABASE_URL": (
                f"postgresql://backoffice_app:{testdb.ROLE_PASSWORD}@{db.host}:{db.port}/"
                f"{testdb.TEST_DB}"
            ),
            "API_BASE_URL": api_base,
            "JWT_PRIVATE_KEY_PATH": str(work / "jwt_private.pem"),
            "STATIC_ROOT_OVERRIDE": str(work / "static"),
            "WEB_USER": "web-check.reservations",
            "WEB_PASSWORD": secrets.token_urlsafe(18),
        }
        _django(["migrate", "--noinput", "-v", "0"], web_env)
        _django(["collectstatic", "--noinput", "-v", "0"], web_env)
        _django(["shell", "-c", CREATE_USER], web_env)
        api_cmd = [sys.executable, "-m", "uvicorn", "--factory", "holidayops_api.main:app_factory"]
        api_cmd += ["--host", "127.0.0.1", "--port", str(API_PORT), "--log-level", "warning"]
        with _process(api_cmd, api_env), _process(_backoffice_cmd(), web_env):
            _wait(f"{api_base}/health")
            _wait(f"{web_base}/login/")
            values = {"WEB_BASE": web_base, "API_BASE": api_base, "WEB_REQUEST_ID": request_id}
            run_env = {
                **os.environ,
                **values,
                "WEB_USER": web_env["WEB_USER"],
                "WEB_PASSWORD": web_env["WEB_PASSWORD"],
            }
            final = [fill(a, values) for a in command]
            print(f"stack up: {web_base} (API {api_base}); running {final[0]}", flush=True)
            # The command is the caller's (CI step or tasks.ps1), like any make target.
            result = subprocess.run(final, cwd=ROOT, env=run_env, check=False)  # noqa: S603
            return result.returncode
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
