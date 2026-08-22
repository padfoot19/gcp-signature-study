# LaTeX Toolchain Diagnostics

Decision log for the local LaTeX toolchain used to build the tracked `.tex` documents
(`docs/proposal_v2.tex`, `docs/proposal_study2.tex`, `docs/route_c_report.tex`) and the
`.pdf` artifacts committed alongside them. Mirrors the phase / study diagnostics: dated
entries for every decision made under uncertainty, with the measurement that steered it
and the honest limits of that measurement.

Until 2026-08-15 the documents were compiled by copying the source into Overleaf by hand.
The committed PDFs were therefore artifacts of an external, drifting toolchain, and
nothing in the repository could rebuild them.

---

## 2026-08-15 — Local toolchain adopted; Overleaf equivalence measured

### What was installed

Ubuntu 22.04 / WSL2. Installed from the distribution archive:

```
texlive-latex-recommended texlive-latex-extra
texlive-fonts-recommended texlive-pictures latexmk    (--no-install-recommends)
lmodern                                               (second pass, see below)
```

Resulting binaries: **pdfTeX 3.141592653-2.6-1.40.22 (TeX Live 2022/dev/Debian)**,
latexmk 4.76. On-disk cost 275 MB (`/usr/share/texlive` 230 MB + `/usr/share/texmf`
45 MB); 32 packages.

`--no-install-recommends` was chosen deliberately — the recommends closure is 145
packages / 0.77 GB and pulls X11 and printing components (`xpdf`, `x11-xserver-utils`,
`cups-bsd`) that a headless WSL build never uses. The flag has exactly one cost, found
by compiling rather than by reading: it omits **`lmodern`**, which all three preambles
load. Without it METAFONT silently generates bitmap fonts (`ecrm1000.600gf` and
friends) and `microtype`'s font expansion then fails hard with *"auto expansion is only
possible with scalable fonts"*. `lmodern` is a separate 9 MB package and is required.

`texlive-full` was rejected: 498 packages, 6.48 GB on disk, to supply ~490 packages
these preambles never load.

### Package coverage is exact, not approximate

Every package the three preambles load resolves. The two non-obvious ones — `forest`
(proposal trees) and `pgfplots` (`route_c_report`) — are both in `texlive-pictures`.
`comment`, `enumitem`, `titlesec` are in `texlive-latex-extra`; `microtype`, `booktabs`,
`tabularx` in `texlive-latex-recommended`. No document references an external figure
(`\includegraphics` count: 0) and no document needs an external `.bib` —
`proposal_study2.tex` carries an inline `thebibliography` at line 563, so citations
resolve on latexmk's rerun and the finished PDFs contain zero `[?]` markers.

### The measurement: local TeX Live 2022/dev vs Overleaf TeX Live 2025

The concern that motivated this measurement: the committed PDFs were built on Overleaf
(`/Producer: pdfTeX-1.40.27`, i.e. TeX Live 2025) and the local toolchain is pdfTeX
1.40.22. Compiling locally could silently reflow a binding document.

Measured on `docs/proposal_v2.tex`, comparing the local build against the committed
Overleaf PDF after normalising away all whitespace:

| | pages | chars (ws-stripped) |
|---|---|---|
| local rebuild | 22 | 66,309 |
| committed (Overleaf) | 22 | 65,359 |

**Similarity 99.2648%**, and every differing hunk is accounted for without residue:

1. the **Erratum (2026-07-14)** block (`proposal_v2.tex:234`), present locally, absent from the committed PDF;
2. the **Governance note (2026-07-08)** block (`proposal_v2.tex:469`), likewise;
3. the running page-number tokens `9`, `18`, `19`, `20`, `21` landing at different
   offsets in the extracted stream — a mechanical consequence of (1) and (2) pushing
   content forward.

**No difference attributable to the toolchain version gap.** The pdfTeX 1.40.22 /
1.40.27 skew is not observable in these documents.

### What this measurement does *not* establish

- **It is a text-layer comparison, not a visual one.** The comparison strips all
  whitespace before diffing, so it establishes *the same characters in the same order*.
  It is deliberately blind to line breaking, hyphenation, inter-word spacing and float
  placement — which is precisely what `microtype` manipulates. Equal page counts (22 vs
  22) are the only layout evidence collected, and that is a coarse check. A glyph- or
  raster-level comparison was not performed.
- **It covers one document and one preamble.** The three tracked documents share a
  preamble, so the result plausibly extends to them, but only `proposal_v2` was compared
  against an Overleaf reference. `proposal_study2` could not be compared this way (its
  committed PDF is 9 pages stale — see below), and no Overleaf PDF exists for
  `route_c_report`.
- **It is not a forward guarantee.** It says nothing about a package added later, and
  nothing about what Overleaf will do after its next TeX Live upgrade.

### Finding: both committed PDFs were stale relative to their sources

The local build surfaced this immediately, and it is the substantive result of the day's
work rather than a side effect:

- **`proposal_v2.pdf`** was missing the Erratum (2026-07-14) and the Governance note
  (2026-07-08) — both recorded amendments, both present in the tracked `.tex`, neither in
  the published artifact.
- **`proposal_study2.pdf`** was **30 pages against the source's 39**, 34,215 characters
  behind: the Translations A & B propagation, the Appendix-B read-out addendum and the
  coupling follow-up had all been transcribed into the source and never compiled.

A binding document whose published PDF omits its own recorded amendments is the same
defect class as the stale φ-scaling grid line documented in `CLAUDE.md`: a binding
artifact disagreeing with its own amendment. The manual Overleaf round-trip is what let
it persist — there was no step that could fail when the PDF fell behind. Both PDFs were
rebuilt from source in this commit.

### Author line

`docs/proposal_v2.tex:39` carried a placeholder `\author{[\,Author Name\,]...}` while the
committed PDF read "Prayas Rautray" — so the source could not reproduce its own artifact.
Resolved on instruction by putting the real name in the source, matching
`proposal_study2.tex:43` and `route_c_report.tex:44`, which already did.

### Operational note: the WSL disk image does not shrink

Installing TeX Live cost 275 MB inside the filesystem but grew
`D:\WSL\Ubuntu-22.04\ext4.vhdx` by **9.7 GiB** (23.1 → 32.8 GiB), taking D: from 30 GB
free to 21 GB (96% full). VHDX files grow on write and never shrink on their own; only
21 GB of the 32.8 GB is in use, so roughly 10 GB is reclaimable. This is a property of
the disk image, not of TeX Live, but it is the number that actually binds on this
machine — `df` inside WSL reports 935 GB available and that figure is virtual.

Reclaim from Windows (requires `wsl --shutdown`, so not from inside a session):

```
wsl --shutdown
wsl --manage Ubuntu-22.04 --set-sparse true
```

### Known limitation of the apt route

Debian/Ubuntu ship TeX Live with `tlmgr` deliberately crippled — `tlmgr install` does not
work. If a future document needs a package outside the 2022/dev snapshot (a journal
`.cls`, a newer `siunitx`, a `biblatex` style), apt cannot supply it and the options are
a manual `.sty` drop or migrating to an upstream `install-tl` distribution. Nothing in the
three current documents is affected. Migrating later is not made harder by having started
with apt.
