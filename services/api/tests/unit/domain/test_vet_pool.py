from collections import Counter
from dataclasses import dataclass, replace

from saveclock.domain.vet_pool import choose


@dataclass(frozen=True)
class Row:
    query: str
    provider_id: str
    status: str = "found"


KEYWORDS = [f"{w} club" for w in ("neon", "dark", "red", "blue", "busy", "late", "loud", "warm")]


def rows_of(keyword: str, count: int) -> list[Row]:
    return [Row(keyword, f"{keyword}-{i:03}") for i in range(count)]


def test_eight_keywords_share_the_limit_evenly() -> None:
    rows = [r for kw in KEYWORDS for r in rows_of(kw, 33)]
    chosen = choose(rows, KEYWORDS, 76)
    assert len(chosen) == 76
    assert set(Counter(r.query for r in chosen).values()) == {9, 10}
    assert [r.query for r in chosen[:8]] == KEYWORDS  # in keyword order, one each


def test_inside_a_keyword_the_given_order_is_kept() -> None:
    rows = list(reversed(rows_of("red", 5)))
    assert choose(rows, ["red"], 3) == rows[:3]


def test_a_short_keyword_passes_its_share_to_the_others() -> None:
    rows = rows_of("red", 3) + rows_of("blue", 33) + rows_of("green", 33)
    counts = Counter(r.query for r in choose(rows, ["red", "blue", "green"], 33))
    assert counts == {"red": 3, "blue": 15, "green": 15}


def test_a_row_of_an_older_keyword_set_is_never_chosen() -> None:
    rows = rows_of("old", 10) + rows_of("red", 2)
    assert choose(rows, ["red"], 50) == rows[10:]


def test_a_broadened_query_belongs_to_the_first_keyword_it_matches() -> None:
    rows = rows_of("club", 4)
    assert choose(rows, KEYWORDS, 4) == rows  # all in the first group, none twice


def test_the_choice_does_not_depend_on_a_status() -> None:
    rows = [r for kw in KEYWORDS for r in rows_of(kw, 33)]
    moved = [replace(r, status=("ranked", "rejected_cut")[i % 2]) for i, r in enumerate(rows)]
    ids = [r.provider_id for r in choose(rows, KEYWORDS, 76)]
    assert [r.provider_id for r in choose(moved, KEYWORDS, 76)] == ids


def test_a_limit_larger_than_the_pool_returns_every_matching_row() -> None:
    rows = rows_of("red", 4) + rows_of("blue", 2) + rows_of("old", 3)
    assert set(choose(rows, ["red", "blue"], 100)) == set(rows[:6])


def test_no_limit_and_no_keywords_choose_nothing() -> None:
    rows = rows_of("red", 4)
    assert choose(rows, ["red"], 0) == []
    assert choose(rows, [], 10) == []
