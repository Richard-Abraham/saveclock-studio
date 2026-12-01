# Plan 013: Dark clips never reach a plan, and a rejected render can be fixed instead of started over

> **Executor instructions**: Follow this plan step by step and run every verification command before
> moving on. On any STOP condition, stop and report. Run `make guard` before any make/pnpm/uv command.
> Do not commit or push. When done, update the 013 row in `plans/README.md` (unless a reviewer keeps it).
>
> **Drift check (run first)**:
> `git diff --stat 6ac7bd9..HEAD -- services/api/src/saveclock/services services/api/src/saveclock/domain/states.py services/api/src/saveclock/domain/stock_rules.py services/api/src/saveclock/adapters/verify_media.py services/api/src/saveclock/config.py`
> On any change, compare the excerpts below with the live code; a mismatch is a STOP condition (except
> plan 012's change to `services/draft.py`).

## Status

- **Priority**: P1 · **Effort**: M · **Risk**: MED (adds two edges to the project state machine)
- **Depends on**: none (easier to review after 012) · **Category**: bug
- **Planned at**: commit `6ac7bd9`, 2026-11-30
- **DB change**: none (`reject_reason` is a plain text column; no status is added)

## Why this matters

On 2026-11-30 a render failed `verification_failed`: QM-070, "38 black frames in a row". One stock clip
from a "night drive" search was so dark that its whole cut counted as black. Two gaps met: nothing checks
brightness before a clip is planned, and from `failed_render` the owner can only render the same plan
again. `keywords set` answered `conflict (reason=wrong_state)`, so the owner had to make a new project and
download the footage again. QUALITY section 7, row 8 already names the remedy: "Replace offending clip
and re-render the affected span".

## Current state

- `domain/verify.py`: `BLACK_WARN_FRAMES, BLACK_BLOCK_FRAMES = 3, 6`. `adapters/verify_media.py:33`:
  `BLACK_VF = "blackdetect=d=0.066:pic_th=0.98:pix_th=0.10"`; `parse_black(stderr)` returns the black
  runs in frames; `_filter_stderr(tools, path, vf)` runs the filter.
- `services/normalize.py` `_encode_and_check(...) -> int | RejectReason`: encodes the mezzanine, probes it,
  runs `video_checks`, stores it. A returned `RejectReason` marks the candidate `rejected_quality` and
  `normalize_topk` takes the next ranked clip. That is the hook to use.
- `domain/stock_rules.py:19` `class RejectReason(StrEnum)` ends with `BLURRY = "blurry"`.
- `config.py`: `NORMALIZE_HOLD_S = 300  # one encode (120 s) + the checks that follow (3 x 60 s probes)`.
  `tests/unit/test_time_budgets.py` guards the budgets (`HEAVY_TTL_S > *_HOLD_S`).
- `domain/states.py`: `_DRAWN` has `("failed_render", "rendering")` as the only way out besides delete;
  `_ADDED` holds documented additions (P4-7, P4-13). `tests/unit/domain/test_states.py` copies both lists
  by hand (`DIAGRAM`, `ADDITIONS`).
- `services/plans.py`: `PATCHABLE = (DRAFT_READY, READY, RENDERING)`. After a synchronous edit a project
  in `ready` moves to `draft_ready`. `_fetch_edit` refuses `set_keywords` unless the status is
  `draft_ready`, then transitions `draft_ready -> planning`.
- A replan that fails or is cancelled returns to `draft_ready` when a plan exists (`draft._back_to_draft`,
  `pipeline_failure.job_died`, `projects.cancel`). No change needed there.
- `draft.py` `_plan` writes a new plan version when the latest one is frozen.

## Commands

| Purpose | Command (repo root) | Expected |
|---|---|---|
| Guard | `make guard` | exit 0 |
| Static | `make fmt-check lint types arch contracts-check skill-check` | exit 0 |
| Unit | `uv --directory services/api run pytest tests/unit/domain/test_states.py tests/unit/test_time_budgets.py tests/unit/test_filter_parsers.py -q` | all pass |
| Integration | `make test-deps-up`, then `uv --directory services/api run pytest tests/integration/test_normalize.py tests/integration/test_plan_api.py tests/integration/test_render_worker.py -q` | all pass |

Report each command's own last line verbatim.

## Scope

**In**: `adapters/verify_media.py` (a public `black_runs(tools, path, timeout_s)` over the existing filter
and parser), `domain/stock_rules.py` (`TOO_DARK = "too_dark"`), `services/normalize.py`, `config.py`
(the normalize hold budget), `domain/states.py`, `services/plans.py`, the docstring of `patch_plan` in
`api/v1/plan.py` plus the regenerated contract if that text is part of it, the tests named here,
`docs/ARCHITECTURE.md` section 4 diagram, `docs/QUALITY.md` (one line),
`.claude/skills/saveclock/SKILL.md` (recovery text), `plans/README.md`.
**Out**: the QM-070 thresholds and every other render check (never loosen one), the UI, migrations.

## Steps

### Step 1: reject dark mezzanines

In `_encode_and_check`, after `video_checks` pass and before the blob is stored: if any black run is
`>= BLACK_BLOCK_FRAMES` (import it from `domain.verify`; do not write the number again) return
`RejectReason.TOO_DARK`. Give the filter a 60 s timeout and raise `NORMALIZE_HOLD_S` by that 60 s. Keep
the existing `FfTimeout` handling (transient).

**Verify**: `test_time_budgets.py` and `test_normalize.py` pass.

### Step 2: two state edges

Add to `_ADDED` (and to `ADDITIONS` in the test and to the ARCHITECTURE diagram), each with a comment
naming this plan: `("failed_render", "draft_ready")` and `("failed_render", "planning")`.

**Verify**: `test_states.py` passes.

### Step 3: allow the edits

`PATCHABLE` gains `FAILED_RENDER`. A synchronous edit moves `failed_render -> draft_ready` the same way
`ready -> draft_ready` moves now. `_fetch_edit` accepts `draft_ready` or `failed_render` and transitions
from the status it read. The failed render row and its `verify` report stay.

**Verify**: `test_plan_api.py` passes.

### Step 4: tests

- Normalize: a generated black clip is `rejected_quality` / `too_dark` and the next ranked clip takes its
  place; a normal clip and a clip with a 3-frame black run are kept.
- Plan API: from `failed_render`, `set_keywords` answers 202 and the project is `planning`; a synchronous
  clip edit answers 200 and the project is `draft_ready`; from `failed_analysis` both still answer 409; a
  failed replan that started from `failed_render` ends `draft_ready` with the old plan and old keywords.
- Render: after the edit a new render starts and uses the new plan version.

### Step 5: the skill text

State the recovery after `verification_failed`: set other keywords (or edit the clip), then render again.
`make skill-check` must stay green.

## Prove the gate can fail (report exit codes; revert each; `git diff` clean after)

1. **Content**: make the dark check always pass -> the normalize test red.
2. **State**: remove `("failed_render", "planning")` -> states and plan API tests red.
3. **Threshold**: compare with `BLACK_WARN_FRAMES` -> the 3-frame test red.

## Done criteria

- [ ] All commands pass; three injections red then green, with exit codes
- [ ] `grep -n "BLACK_BLOCK_FRAMES = " services/api/src/saveclock/domain/verify.py` still shows `3, 6`
- [ ] No `models/` or `migrations/` file changed; DB change: none; `plans/README.md` row updated

## STOP conditions

- The raised `NORMALIZE_HOLD_S` no longer fits under `HEAVY_TTL_S`, or another time-budget test fails.
- The database rejects a status or transition (a CHECK or trigger not visible in `states.py`).
- The contract changes by more than description text.

## Maintenance

Old projects: a selected dark clip that is re-encoded later (rehydration) is now refused as
`clip_unavailable`; confirm in review that this leaves the project editable. Preferring brighter clips in
the ranking is left out on purpose; this plan only removes clips the render check would refuse.
