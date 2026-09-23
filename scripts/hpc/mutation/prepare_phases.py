"""Build the three cluster phases from the completed laptop campaign.

The laptop settled 6,643 of 8,570 mutants. The rest were bounded by wall clock,
not by anything the cluster cannot fix, and each bound is a stated caveat in
``docs/test_provenance_audit.md`` §9:

``timeouts``   576 mutants whose covering tests exceeded the 180 s cap. Currently
               excluded from the kill rate — the single largest open caveat.
``uncapped``   mutants that SURVIVED while their covering set exceeded
               ``MAX_COVERING_TESTS``. Their verdict is weakened by the cap and
               only re-running the full covering set can firm it up. Killed
               mutants need no re-run: ``-x`` stops at the first failure, so a
               kill under the cap is exactly as sound as an uncapped one.
``fullsuite``  every survivor against the ENTIRE suite. Upgrades "survived its
               covering tests" to "survived every test in the project", and is
               what allows a survivor to be called an equivalent mutant on
               evidence rather than on judgement.

Phases are emitted largest-consequence-first. ``mutation_slice.pbs`` deals the
file round-robin into shards (``i % NSHARDS``), so the order survives within each
shard — a shard cut short has run its highest-consequence mutants — but a
truncated *array* drops an interleaved cross-section of every tier.

Usage
-----
    python scripts/hpc/mutation/prepare_phases.py ~/gcpsig-review out/hpc
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mutation"))

from final_report import merge

#: Modules whose defects change a reported number, ordered first within a phase.
PRIORITY = (
    "/paths/",
    "/mmd/",
    "/supervised/",
    "/network/",
    "/controls/",
    "/anomaly/",
    "/study2/gdelt/families/",
    "/study2/gdelt/sweep/",
    "/study2/gdelt/binning/",
    "/study2/gdelt/l2/",
    "/study2/gdelt/projection/",
    "/study2/gdelt/clustering/",
)


def _priority(mutant: dict) -> int:
    for i, pat in enumerate(PRIORITY):
        if pat in mutant["file"]:
            return i
    return len(PRIORITY)


def main(review_root: str, out_root: str) -> None:
    """Emit phase_{timeouts,uncapped,fullsuite}.jsonl for the PBS array."""
    review = Path(review_root).expanduser()
    out = Path(out_root).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    final, _ = merge(review)
    with open(review / "mutants.jsonl", encoding="utf-8") as fh:
        by_mid = {json.loads(line)["mid"]: json.loads(line) for line in fh if line.strip()}

    covmap: dict[str, list[str]] = {}
    cov_path = review / "cov" / "covmap.json"
    if cov_path.exists():
        with open(cov_path, encoding="utf-8") as fh:
            covmap = json.load(fh)

    cap = 8  # the cap the laptop campaign ran under
    phases: dict[str, list[dict]] = {"timeouts": [], "uncapped": [], "fullsuite": []}

    for mid, rec in final.items():
        mutant = by_mid.get(mid)
        if mutant is None:
            continue
        status = rec["status"]
        if status == "timeout":
            phases["timeouts"].append(mutant)
        elif status == "survived":
            phases["fullsuite"].append(mutant)
            n_cov = len(covmap.get(f"{rec['file']}:{rec['line']}", []))
            if n_cov > cap:
                phases["uncapped"].append(mutant)

    for name, mutants in phases.items():
        mutants.sort(key=lambda m: (_priority(m), m["file"], m["line"]))
        dest = out / f"phase_{name}.jsonl"
        with open(dest, "w", encoding="utf-8") as fh:
            for mutant in mutants:
                fh.write(json.dumps(mutant) + "\n")
        top = Counter(m["file"].split("/")[-1] for m in mutants).most_common(3)
        print(f"{name:10s} {len(mutants):5d} mutants -> {dest}")
        print(f"           top: {', '.join(f'{f} ({n})' for f, n in top)}")

    print()
    print("Each phase is independent; run them in any order. `fullsuite` is the")
    print("expensive one — budget roughly one suite run per mutant in the worst case.")


if __name__ == "__main__":
    main(
        sys.argv[1] if len(sys.argv) > 1 else "~/gcpsig-review",
        sys.argv[2] if len(sys.argv) > 2 else "out/hpc",
    )
