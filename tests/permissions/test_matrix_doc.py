"""docs/permissions.md and holidayops_core.permissions.matrix must say the same thing."""

import re
from pathlib import Path

import pytest

from holidayops_core.domain.enums import Department, Role
from holidayops_core.permissions.actions import Action, HealthAccess, Scope
from holidayops_core.permissions.matrix import HEALTH_MATRIX, MATRIX, Grant, HealthGrant

DOC = Path(__file__).resolve().parents[2] / "docs" / "permissions.md"
CELL = re.compile(r"^(?P<scope>[AC])(?:\[(?P<departments>[a-z_,]+)\])?$")


def _table(name: str) -> list[list[str]]:
    text = DOC.read_text(encoding="utf-8")
    block = text.split(f"<!-- matrix:{name}:start -->")[1].split(f"<!-- matrix:{name}:end -->")[0]
    rows = [line.strip() for line in block.strip().splitlines() if line.strip().startswith("|")]
    return [[c.strip() for c in row.strip("|").split("|")] for row in rows]


def _parse_cell(cell: str) -> Grant | None:
    if cell == "-":
        return None
    match = CELL.match(cell)
    assert match, f"unparseable cell {cell!r}"
    scope = Scope.ALL if match["scope"] == "A" else Scope.OWN_CAMPS
    deps = match["departments"]
    return Grant(scope, frozenset(Department(d) for d in deps.split(",")) if deps else None)


def doc_action_matrix() -> dict[Role, dict[Action, Grant]]:
    header, _separator, *rows = _table("actions")
    roles = [Role(r) for r in header[1:]]
    result: dict[Role, dict[Action, Grant]] = {r: {} for r in roles}
    for row in rows:
        action = Action(row[0])
        for role, cell in zip(roles, row[1:], strict=True):
            grant = _parse_cell(cell)
            if grant is not None:
                result[role][action] = grant
    return result


def doc_health_matrix() -> dict[Role, HealthGrant]:
    _header, _separator, *rows = _table("health")
    result = {}
    for role, access, scope in rows:
        result[Role(role)] = HealthGrant(
            HealthAccess(access),
            None if scope == "-" else (Scope.ALL if scope == "A" else Scope.OWN_CAMPS),
        )
    return result


def test_doc_lists_every_role_and_action() -> None:
    header, _sep, *rows = _table("actions")
    assert [Role(r) for r in header[1:]] == list(Role)
    assert sorted(Action(r[0]) for r in rows) == sorted(Action)


@pytest.mark.parametrize("role", list(Role))
def test_action_grants_match_doc(role: Role) -> None:
    assert dict(MATRIX[role]) == doc_action_matrix()[role]


@pytest.mark.parametrize("role", list(Role))
def test_health_grants_match_doc(role: Role) -> None:
    assert HEALTH_MATRIX[role] == doc_health_matrix()[role]
