"""License and mutation-score gates: each blocks what it should and passes what it should."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / f"infra/ci/{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


licenses = _load("check_licenses")
mutation = _load("mutation_score")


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


def test_reviewed_packages_pass_with_their_reason() -> None:
    state, reason = licenses.verdict("holidayops-core", "UNKNOWN")
    assert state == "ok" and "this project" in reason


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
