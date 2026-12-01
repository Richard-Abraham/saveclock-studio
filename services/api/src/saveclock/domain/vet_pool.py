"""Which found clips a draft vets: a bounded number, shared evenly between the keywords.

The bound is a COUNT, never a clock, so the same pool gives the same choice on every run."""

from collections.abc import Sequence
from typing import Protocol

from saveclock.domain.clip_assign import matches

VET_FACTOR = 2  # hypothesis: vet about twice the clips the plan needs (revisit with eval-soak)


class Found(Protocol):
    @property
    def query(self) -> str: ...


def choose[T: Found](rows: Sequence[T], keywords: Sequence[str], limit: int) -> list[T]:
    """Up to `limit` rows, one per keyword in turn. A row belongs to the first keyword it matches;
    a row of an older keyword set is never chosen. The row's status plays no part, so a retried
    job chooses the same rows again."""
    groups: dict[str, list[T]] = {kw: [] for kw in keywords}
    for row in rows:
        owner = next((kw for kw in keywords if matches(row.query, kw)), None)
        if owner is not None:
            groups[owner].append(row)
    in_turn = sorted(
        (
            (turn, order, row)
            for order, g in enumerate(groups.values())
            for turn, row in enumerate(g)
        ),
        key=lambda item: item[:2],
    )
    return [row for _, _, row in in_turn[: max(0, limit)]]
