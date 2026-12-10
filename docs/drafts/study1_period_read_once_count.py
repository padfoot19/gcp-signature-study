"""Count what reading the period rule's shared tiles once does to its blocks (decision 21 (b)).

Draft measurement for `docs/drafts/amendments_2026-12-09_D.md`, [D-7], and its diagnostics entry
(`docs/phase3_diagnostics.md` 2026-12-09 (second entry), drafted there). Registry metadata only:
the pinned snapshot's events, the event plan, the period rule's schedules and shadow weeks as
production builds them (`gcpsig.supervised.period_rule`), every day of each set taken as held. No
trial value and no archive file is read.

Two mechanisms are counted, each on the blocks in registry order and a block's positions in time
order:

- ``drafted``: a position any of whose six tiles is a tile already read (by an earlier block's kept
  position, or an earlier kept position of its own block) leaves its block, as a failing tile's
  position does (§5.3, item 2). Two tiles are one tile when they start at the same second.
- ``substitute``: a shadow week whose moved schedule holds a tile already read is not admissible,
  and the block takes its next admissible week; a block left with fewer than five leaves the rule.
  Then a position whose tiles were already read leaves its block, as in ``drafted``.

Run from the repository root with ``PYTHONPATH=src``::

    python docs/drafts/study1_period_read_once_count.py data/registry/pred_formal_2026-09-26.html
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from gcpsig.acquisition.registry import load_event_registry
from gcpsig.config import MAIN_SET, TUNING_SET
from gcpsig.eventset.matching import registered_occupancy
from gcpsig.eventset.plan import SampleSet, plan_event_windows
from gcpsig.supervised import period_rule as pr


def _in_set(start: datetime, lo: date, hi: date) -> bool:
    return lo <= start.date() and (start + timedelta(seconds=899)).date() <= hi


def _blocks(
    snapshot: Path, which: SampleSet, *, substitute: bool
) -> tuple[dict[str, int], list[int], list[int]]:
    reg = load_event_registry(snapshot)
    plan = plan_event_windows(reg)
    by_id = {e.id: e for e in reg.events}
    occ = registered_occupancy(reg)
    lo, hi = TUNING_SET if which == "tuning" else MAIN_SET
    held = {lo + timedelta(days=k) for k in range((hi - lo).days + 1)}
    events = sorted({w.event_id for w in plan.of(which, 900)})
    read: set[int] = set()
    out = {
        "events": len(events),
        "blocks": 0,
        "positions": 0,
        "removed": 0,
        "removed_event_tile": 0,
        "removed_shadow_only": 0,
    }
    few_weeks: list[int] = []
    emptied: list[int] = []
    rows_after: Counter[int] = Counter()
    for eid in events:
        starts = pr.schedule_tile_starts(by_id[eid].windows)
        weeks = pr.admissible_weeks(starts, occupancy=occ, held_days=held, sample_set=which)
        if len(weeks) < pr.N_SHADOWS:
            continue  # leaves the rule before any read-once (#223 on the main set)
        event_tiles = [int(s.timestamp()) for s in starts]
        if substitute:
            own = set(event_tiles)
            chosen: list[list[int]] = []
            for k in weeks:
                moved = [int(t.timestamp()) for t in pr.moved(starts, k)]
                if any(t in read or t in own for t in moved):
                    continue
                chosen.append(moved)
                own.update(moved)
                if len(chosen) == pr.N_SHADOWS:
                    break
            if len(chosen) < pr.N_SHADOWS:
                out["blocks"] += 1
                few_weeks.append(eid)
                continue
        else:
            chosen = [
                [int(t.timestamp()) for t in pr.moved(starts, k)] for k in weeks[: pr.N_SHADOWS]
            ]
        scheds = [event_tiles, *chosen]
        keep = [
            all(_in_set(datetime.utcfromtimestamp(s[i]), lo, hi) for s in scheds)
            for i in range(len(starts))
        ]
        if not any(keep):
            continue
        out["blocks"] += 1
        kept = 0
        for i, k in enumerate(keep):
            if not k:
                continue
            out["positions"] += 1
            tiles = [s[i] for s in scheds]
            hit = [j for j, t in enumerate(tiles) if t in read]
            if hit:
                out["removed"] += 1
                out["removed_event_tile" if 0 in hit else "removed_shadow_only"] += 1
                continue
            kept += 1
            read.update(tiles)
            rows_after.update(tiles)
        if kept == 0:
            emptied.append(eid)
    out["tiles_read_twice_after"] = sum(1 for n in rows_after.values() if n > 1)
    return out, few_weeks, emptied


def main(snapshot: Path) -> None:
    """Print both mechanisms' counts for the tuning and main sets of the snapshot."""
    for substitute in (False, True):
        name = "substitute" if substitute else "drafted"
        sets: tuple[SampleSet, ...] = ("tuning", "main")
        for which in sets:
            out, few_weeks, emptied = _blocks(snapshot, which, substitute=substitute)
            lost = sorted(few_weeks + emptied)
            print(
                f"{name} {which}: events {out['events']}, blocks {out['blocks']}, "
                f"positions {out['positions']}, removed {out['removed']} "
                f"({out['removed_event_tile']} on a shared event tile, "
                f"{out['removed_shadow_only']} on shared shadow tiles only); "
                f"fewer than five free weeks {len(few_weeks)}; "
                f"emptied {len(emptied)}; blocks lost {len(lost)}: {lost}; "
                f"tiles read twice after the rule {out['tiles_read_twice_after']}"
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
