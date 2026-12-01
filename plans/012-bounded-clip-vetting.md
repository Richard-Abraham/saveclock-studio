# Plan 012: A draft vets a bounded, fair set of clips, so 8 keywords finish on a slow connection

> **Executor instructions**: Follow this plan step by step and run every verification command before
> moving on. On any STOP condition, stop and report. Run `make guard` before any make/pnpm/uv command.
> Do not commit or push. When done, update the 012 row in `plans/README.md` (unless a reviewer keeps it).
>
> **Drift check (run first)**:
> `git diff --stat 6ac7bd9..HEAD -- services/api/src/saveclock/services/footage.py services/api/src/saveclock/services/draft.py services/api/src/saveclock/domain/ranking.py`
> On any change, compare the excerpts below with the live code; a mismatch is a STOP condition.

## Status

- **Priority**: P1 · **Effort**: M · **Risk**: MED (changes which clips a draft can choose from)
- **Depends on**: none · **Category**: bug / perf · **Planned at**: commit `6ac7bd9`, 2026-11-30
- **DB change**: none

## Why this matters

The skill tells Claude Code to send 5 to 8 keywords. Each keyword keeps up to 40 search results, and the
draft downloads and analyses ALL of them before it ranks any. Measured on 2026-11-30 (WSL Fedora 44,
8 threads, Pexels, 2 to 8 MB/s): 8 keywords found 260 candidates; the 180 s job limit allowed about
42 per attempt, so 4 attempts (about 756 s, 2.3 GB on disk) reached 171 and the project ended `failed`,
`retries_exhausted`. The plan used 28 clips and 38 were normalized. After this plan a draft vets about
twice what it needs, taken evenly from every keyword.

## Current state

- `services/footage.py`: `PER_KEYWORD = 40`; `search(...)` stores every usable result as `found`.
- `services/footage.py`, `vet_and_rank(deps, *, user_id, project_id, candidates)`: `todo` is every
  candidate not in `DONE_STATUSES | REJECTED_STATUSES`; `asyncio.gather(*(guarded(r) for r in todo))`
  downloads, cut-checks and embeds all of them.
- `services/draft.py`, `_run`: stage `estimate` computes `cuts`; stage `vet` lists all the project's rows
  and calls `vet_and_rank`; `_normalize` keeps the ranked clips whose query matches a keyword
  (`wanted`) and needs `top_k_count(cuts, topk_factor)` of them.
- `domain/ranking.py:41` `top_k_count(cuts, factor) -> int` (K). `domain/clip_assign.matches(query, kw)`
  says whether a row's query belongs to a keyword.
- Every stage is idempotent: a retried job reads finished rows back, so a cap never loses work.
- Rows of earlier keyword sets stay in the project, and `list_for_project` returns them too.
- Rules: the domain layer is pure (`make arch`); the ranking must stay reproducible for a given pool and
  seed. So the cap is a COUNT, never a clock.

## Commands

| Purpose | Command (repo root) | Expected |
|---|---|---|
| Guard | `make guard` | exit 0 |
| Static | `make fmt-check lint types arch` | exit 0 |
| Unit | `uv --directory services/api run pytest tests/unit/domain/test_vet_pool.py -q` | all pass |
| Integration | `make test-deps-up`, then `uv --directory services/api run pytest tests/integration/test_vet_and_rank.py tests/integration/test_draft_worker.py -q` | all pass |

Report each command's own last line verbatim.

## Scope

**In**: `domain/vet_pool.py` (create), `services/draft.py` (`_run`, stage `vet`),
`tests/unit/domain/test_vet_pool.py` (create), `tests/integration/test_draft_worker.py` (add),
`docs/ARCHITECTURE.md` and `docs/DECISIONS.md` (one dated line each), `plans/README.md`.
**Out**: `vet_and_rank` itself, `DRAFT_LIMIT_S`, retry counts, `PER_KEYWORD`, the search, the database, the UI.

## Steps

### Step 1: the pure chooser

`domain/vet_pool.py`: `VET_FACTOR = 2` (hypothesis) and `choose(rows, keywords, limit) -> list`. Keep only
rows that match a keyword; group them by the FIRST keyword they match, in keyword order; inside a group
keep the given order; take one per group in turn until `limit` rows are taken. The choice must not depend
on a row's status, so a retry chooses the same set.

**Verify**: the unit command passes (tests in Step 3).

### Step 2: use it

In `_run`, stage `vet`: `limit = VET_FACTOR * top_k_count(cuts, settings.topk_factor)`; pass
`choose(rows, keywords.keywords, limit)` to `vet_and_rank`. While fewer than K clips come back ranked and
rows are left, double `limit` and call it again with freshly read rows (finished rows are read back, so
only new ones cost time). Check that the row order from `list_for_project` is deterministic; if it has no
`ORDER BY`, sort by `(provider, provider_id)` before choosing. Log `footage.vet_pool` with counts only
(`candidates`, `chosen`, `needed`), never keywords.

**Verify**: the integration command passes.

### Step 3: tests

- Unit: 8 keywords x 33 rows with limit 76 gives 76 rows, 9 or 10 per keyword; one keyword with 3 rows
  passes its share to the others; a row of an older keyword set is never chosen; the same rows with
  different statuses give the same set; a limit larger than the pool returns the matching pool.
- Integration (fake stock harness): a project with many fake candidates ends `draft_ready` and the number
  of rows that left `found` is at most `VET_FACTOR * K`; a pool where most chosen clips are rejected uses
  the wider pass and still drafts.

### Step 4: docs

Record the measurement, the factor and the reason (a count keeps the ranking reproducible; a clock would not).

## Prove the gate can fail (report exit codes; revert each; `git diff` clean after)

1. **Bound**: return every row from `choose` -> unit and integration red.
2. **Fairness**: take rows keyword by keyword instead of in turn -> unit red.
3. **Wider pass**: never widen -> the mostly-rejected integration case red.

## Done criteria

- [ ] All commands above pass; three injections red then green, with exit codes
- [ ] `git diff --stat` shows only in-scope files; no `models/` or `migrations/` file
- [ ] `plans/README.md` row updated; DB change: none

## STOP conditions

- A golden file changes, or `make arch` refuses the new module.
- The fake-stock harness cannot produce a large pool without changing production code.

## Maintenance

Revisit `VET_FACTOR` with the numbers of `make eval-soak`. At the measured 42 clips per attempt, 76 clips
still need about two attempts on that machine; that is inside the retry budget but above the 180 s hard
limit of QM-085, so the speed target stays open. Plan 013 raises the rejection rate slightly.
