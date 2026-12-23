"""Demo requests: built from recorded answers only, the committed file matches the cassettes."""

import json

from holidayops_core.evaluation.demo import DEMO_EMAILS, DEMO_PATH, demo_request_bodies


def test_committed_demo_file_matches_the_cassettes() -> None:
    committed = json.loads(DEMO_PATH.read_text(encoding="utf-8"))["requests"]
    assert committed == json.loads(json.dumps(demo_request_bodies(), ensure_ascii=False))


def test_demo_emails_come_from_dev_and_adversarial_only() -> None:
    assert {d.split for d in DEMO_EMAILS} <= {"dev", "adversarial"}
    assert len({d.email_id for d in DEMO_EMAILS}) == len(DEMO_EMAILS)


def test_demo_covers_the_e2e_scenarios() -> None:
    bodies = demo_request_bodies()
    codes = [{f["code"] for f in b["extraction"]["findings"]} for b in bodies]
    tasks = [t for b in bodies for t in b["extraction"]["tasks"]]
    assert any("R015" in c for c in codes)
    assert any("R016" in c for c in codes)  # cancellation without reference
    assert any("R009" in c for c in codes)
    assert any(t["status"] == "pending_guest_confirmation" for t in tasks)
    assert any("category" not in b for b in bodies)  # the model gave none
    assert {b["camp_code"] for b in bodies} >= {"KOP", "SWP"}
    # Offsets refer to body_text: every exactly matched quote sits at its offsets.
    exact = 0
    for b in bodies:
        text = b["email"]["body_text"]
        for f in b["extraction"]["fields"].values():
            if f.get("match") == "exact":
                assert text[f["start"] : f["end"]] == f["quote"]
                exact += 1
    assert exact > 20
