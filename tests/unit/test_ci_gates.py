"""License, mutation-score and maintainability-index gates: each blocks what it should."""

import importlib.util
import json
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / f"infra/ci/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


licenses = _load("check_licenses")
mutation = _load("mutation_score")
mi = _load("maintainability_index")


def test_permissive_and_weak_copyleft_libraries_pass() -> None:
    for lic in (
        "MIT",
        "MIT; MIT License",
        "BSD-3-Clause",
        "Apache-2.0 OR BSD-3-Clause",
        "LGPL-3.0-only",
        "MPL-2.0; Mozilla Public License 2.0 (MPL 2.0)",
        "(MIT)",
    ):
        assert licenses.verdict("pkg", lic)[0] == "ok", lic


def test_copyleft_noncommercial_and_unknown_fail() -> None:
    for lic in (
        "GPL-3.0-only",
        "AGPL-3.0-or-later",
        "GNU General Public License v3 (GPLv3)",
        "SSPL-1.0",
        "CC-BY-NC-4.0",
        "MIT AND GPL-3.0",
        "UNKNOWN",
        "Some Custom",
    ):
        assert licenses.verdict("pkg", lic)[0] == "fail", lic


def test_dual_license_with_an_allowed_option_passes() -> None:
    assert licenses.verdict("pkg", "MIT OR GPL-3.0")[0] == "ok"


def test_reviewed_packages_pass_with_their_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(licenses.REVIEWED, "some-lib", "checked by hand: MIT text in the sdist")
    state, reason = licenses.verdict("some-lib", "UNKNOWN")
    assert state == "ok" and "checked by hand" in reason


def test_workspace_packages_are_mit_and_need_no_exception() -> None:
    """Dependency review and pip-licenses read MIT from the metadata, not a hand review."""
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    for folder in ("packages/holidayops_core", "services/api", "services/backoffice"):
        project = tomllib.loads((ROOT / folder / "pyproject.toml").read_text(encoding="utf-8"))
        assert project["project"]["license"] == "MIT", folder
        assert (ROOT / folder / "LICENSE").read_text(encoding="utf-8") == text, folder
        name = project["project"]["name"]
        assert licenses.verdict(name, "MIT") == ("ok", "MIT")
        assert licenses.verdict(name, "UNKNOWN")[0] == "fail"


def test_license_gate_exit_code_and_report(tmp_path: Path) -> None:
    data = tmp_path / "l.json"
    data.write_text(json.dumps([{"Name": "a", "Version": "1", "License": "MIT"}]), "utf-8")
    report = tmp_path / "r.md"
    assert licenses.main([str(data), "--report", str(report)]) == 0
    assert "| a | 1 | MIT | ok |" in report.read_text(encoding="utf-8")
    data.write_text(json.dumps([{"Name": "b", "Version": "2", "License": "AGPL-3.0"}]), "utf-8")
    assert licenses.main([str(data)]) == 1


def test_mutation_score_counts_untested_mutants_against_the_score() -> None:
    value, total = mutation.score({"killed": 6, "timeout": 1, "survived": 2, "no_tests": 1})
    assert total == 10 and value == 70.0


def test_survivors_are_listed_with_decisions(tmp_path: Path) -> None:
    results = tmp_path / "results.txt"
    results.write_text(
        "    a.b.x_f__mutmut_1: survived\n    a.b.x_f__mutmut_2: killed\n"
        "    a.b.x_g__mutmut_3: no tests\n",
        encoding="utf-8",
    )
    assert mutation.survivors(results.read_text(encoding="utf-8")) == [
        "a.b.x_f__mutmut_1",
        "a.b.x_g__mutmut_3",
    ]
    stats = tmp_path / "stats.json"
    stats.write_text(json.dumps({"killed": 8, "survived": 1, "no_tests": 1}), encoding="utf-8")
    decisions = tmp_path / "d.toml"
    decisions.write_text('[mutants]\n"a.b.x_f__mutmut_1" = "accepted: log text only"\n', "utf-8")
    out = tmp_path / "s.md"
    args = ["--results", str(results), "--stats", str(stats), "--decisions", str(decisions)]
    assert mutation.main([*args, "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "accepted: log text only" in text and "**undecided**" in text and "PASS" in text
    assert mutation.main([*args, "--min-score", "90"]) == 1


def test_missing_stats_fail_the_gate(tmp_path: Path) -> None:
    missing = ["--results", str(tmp_path / "r"), "--stats", str(tmp_path / "none.json")]
    assert mutation.main(missing) == 1


def _radon(tmp_path: Path, data: dict[str, object]) -> Path:
    path = tmp_path / "mi.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_maintainability_index_blocks_rank_c(tmp_path: Path) -> None:
    data = {
        "a\\good.py": {"mi": 64.2, "rank": "A"},
        "b/fair.py": {"mi": 12.0, "rank": "B"},
        "c/poor.py": {"mi": 9.9, "rank": "C"},
    }
    report = tmp_path / "mi.md"
    assert mi.main([str(_radon(tmp_path, data)), "--report", str(report)]) == 1
    text = report.read_text(encoding="utf-8")
    assert text.index("c/poor.py") < text.index("b/fair.py") < text.index("a/good.py")
    assert "3 modules: 1 A, 1 B, 1 C" in text


def test_maintainability_index_passes_from_ten_and_fails_on_errors(tmp_path: Path) -> None:
    assert mi.main([str(_radon(tmp_path, {"x.py": {"mi": 10.0, "rank": "B"}}))]) == 0
    assert mi.main([str(_radon(tmp_path, {}))]) == 1  # nothing analysed is not a pass
    broken = _radon(tmp_path, {"y.py": {"error": "invalid syntax"}})
    # A module radon could not analyse must not pass silently.
    with pytest.raises(ValueError, match=r"y\.py"):
        mi.main([str(broken)])


def _load_web(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / f"infra/web/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


zap = _load_web("zap_gate")


def _zap_report(tmp_path: Path, risks: dict[str, int]) -> Path:
    report = {
        "site": [
            {
                "@name": "http://127.0.0.1:8767",
                "alerts": [
                    {"pluginid": p, "alert": f"alert {p}", "riskcode": str(r), "instances": [{}]}
                    for p, r in risks.items()
                ],
            }
        ]
    }
    path = tmp_path / "zap.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


def test_zap_blocks_medium_and_high_but_not_low(tmp_path: Path) -> None:
    accepted = tmp_path / "accepted.toml"
    accepted.write_text("[accepted]\n", encoding="utf-8")
    low = _zap_report(tmp_path, {"10021": 1, "10096": 0})
    assert zap.main([str(low), "--accepted", str(accepted)]) == 0
    medium = _zap_report(tmp_path, {"10038": 2})
    assert zap.main([str(medium), "--accepted", str(accepted)]) == 1
    high = _zap_report(tmp_path, {"40012": 3})
    assert zap.main([str(high), "--accepted", str(accepted)]) == 1


def test_zap_acceptance_needs_a_reason_and_expires(tmp_path: Path) -> None:
    medium = _zap_report(tmp_path, {"10038": 2})
    current = tmp_path / "current.toml"
    current.write_text(
        '[accepted."10038"]\nreason = "reviewed"\nuntil = 2999-01-01\n', encoding="utf-8"
    )
    assert zap.main([str(medium), "--accepted", str(current)]) == 0
    expired = tmp_path / "expired.toml"
    expired.write_text(
        '[accepted."10038"]\nreason = "reviewed"\nuntil = 2020-01-01\n', encoding="utf-8"
    )
    assert zap.main([str(medium), "--accepted", str(expired)]) == 1
    assert zap.main([str(tmp_path / "missing.json")]) == 1  # no scan is not a pass


def test_gitignore_never_hides_a_package_source_folder() -> None:
    # Hatchling applies the root .gitignore inside each workspace package: a "/src/" line
    # (meant for mutmut's CI staging copy) built empty wheels and broke every CI import.
    root = Path(__file__).resolve().parents[2]
    patterns = {
        line.strip().strip("/")
        for line in (root / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    assert not patterns & {"src", "src/*", "src/**", "*/src", "**/src"}


def test_serve_stack_fills_known_placeholders_and_leaves_shell_braces() -> None:
    # The ZAP step passes shell code with a function body; str.format raised KeyError on it.
    fill = _load_web("serve_stack").fill
    values = {"WEB_BASE": "http://w", "API_BASE": "http://a", "WEB_REQUEST_ID": "42"}
    script = 'zap() { docker run "$@"; }; zap -t "$WEB_BASE/login/" {API_BASE}/openapi.json'
    assert fill(script, values) == (
        'zap() { docker run "$@"; }; zap -t "$WEB_BASE/login/" http://a/openapi.json'
    )
    assert fill("--collect.url={WEB_BASE}/requests/{WEB_REQUEST_ID}/", values) == (
        "--collect.url=http://w/requests/42/"
    )
