# Fact sheet: the references, and the sources of Chapter 2's statements

Checked on 28 December 2026. Every entry of the bibliography was compared with the publisher's record, with a registry (Crossref, DataCite, PubMed, arXiv) or with the work itself. The names in the first column are the keys of the bibliography file.

## References that this repository's documents gave wrongly

`docs/proposal_v2.tex` had three wrong references, as registered. They were corrected on 29 December 2026 (AM 2026-12-29). `docs/pre_registration.md` §1.1 still gives 2002 for the third, as registered.

| Entry | The proposal had | It is | Source |
|---|---|---|---|
| alden2025 | Alden, Z. | Alden, A. (Andrew) | arXiv 2506.01718 |
| bancel2017 | pages 94-104 | pages 94-101 | PubMed 28279629, Crossref |
| mayspottiswoode2002 | Journal of Scientific Exploration, 2002 | technical report, Laboratories for Fundamental Research, 2001 | the PDF that GCP serves. It prints no date, and the file was created on 29 October 2001 |

`src/gcpsig/paths/transforms.py` cites the lead-lag paper as "Morrill, Salvi, Kidger, Foster, Lyons", Section 3.2. The authors are Morrill, Fermanian, Kidger and Lyons, and the section is 3.1. The file is frozen by the registration, so the comment stays as it is.

## How each entry was confirmed

- **From Crossref or DataCite:** chen1954, ree1958 (first page; the last page from a paper that cites it), lyons1998, lyonscaruanalevy2007, hamblylyons2010, chevyrevlyons2016, lyonsvictoir2004, flinthamblylyons2016, reizensteingraham2020, salvi2021, phipsonsmyth2010, hemerikgoeman2018, nelson2002, gpw4, simmons2011, greenland2016, meng2018, nosek2018, kekecs2023, bancel2017, prereg.
- **From arXiv:** lyons2014, levinlyonsni2013, chevyrevkormilitzin2016, gyurko2013, morrill2021, shao2023, alden2025, chevyrevoberhauser2022 (with its journal reference).
- **From the journal or the work itself:** gretton2012, sriperumbudur2010 and kiralyoberhauser2019 (jmlr.org), levy1951, mayspottiswoode2002, mayspottiswoode2011 (its first page).
- **At second hand:** bancelnelson2008 and nelson2002sept (the header of the published PDF, through a search engine's extract), fawcett2003 (Oxford's archive, through a search engine; some papers cite it as 2002), lehmannromano2005 (as cited by Hemerik and Goeman), westfallyoung1993 (reviews of the book, and papers that cite it), bancel2015 (contents lists of the book: the chapter starts at page 255; its last page was not found, so the thesis gives none).
- **Web pages, read on the dates given:** gcpmethodology, gcp2.

## Chapter 2's statements against their sources

| Statement | Source read | Result |
|---|---|---|
| Theorem 2.4, Chen's identity | Levin, Lyons and Ni, Theorem 2.10 | agrees; proved in the chapter |
| Theorem 2.8, the shuffle identity | Levin, Lyons and Ni, Theorem 2.18. Ree's paper itself was not opened; later papers credit it with the proof | agrees |
| Tree-like paths; Theorem 2.10, uniqueness | Hambly and Lyons, Definition 1.3, Theorem 1, Corollary 1.5 (arXiv numbering) | agrees |
| Corollary 2.11, time augmentation | Levin, Lyons and Ni, Lemma 2.14 | agrees; the source asks only for a monotone coordinate |
| Theorem 2.12, universality | Levin, Lyons and Ni, Theorem 3.1 | agrees. The source states it for compact sets of signatures; the chapter states it for paths and sketches the step |
| Theorem 2.16, the expected signature determines the law | Chevyrev and Lyons, Proposition 6.1 | agrees |
| The normalised signature is characteristic | Chevyrev and Oberhauser, Theorem 21, Corollary 23 | agrees, up to tree-like equivalence |
| Example 2.17, the expected signature of Brownian motion | Lyons and Ni (arXiv 1101.5902), equation (1); Cass and Salvi (arXiv 2404.06583). Fawcett's thesis and Lyons and Victoir were not opened | agrees |
| Lévy's area, 1/cosh(λT/2) | Lévy (1951), equation (1.3.5) | agrees |
| The lead-lag path | Morrill and others, Section 3.1 and appendix | agrees |
| Mean embedding, estimator, Lemma 6 | Gretton and others, Lemmas 3, 4 and 6 | agrees |
| The Gaussian kernel is characteristic | Sriperumbudur and others, Theorem 9 and Table 2 | agrees |
| The signature kernel's equation | Salvi and others, Theorem 2.5 | agrees, for continuously differentiable paths |
| The weight function φ | Alden and others, the φ-signature kernel | agrees |
| Theorem 2.23, random permutations | Hemerik and Goeman, Theorem 2 | agrees; proved in the chapter |
| "Chapter 15" of Lehmann and Romano | Hemerik and Goeman cite its Theorem 15.2.2 for this | agrees |
| Subset pivotality | papers that cite Westfall and Young | agrees: it is sufficient for control, not required |
| A signature determines the series | Proposition 2.6(i) of the chapter | agrees, up to the starting value |
