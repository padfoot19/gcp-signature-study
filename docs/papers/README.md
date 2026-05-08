# Reference papers

These four papers are referenced equation-by-equation in the implementation
of Phases 2–4. They are committed to the repository as documentation, not
as code dependencies.

- `morrill_2021_generalised_signature_method.pdf` — lead-lag transform
  variant used in `src/gcpsig/paths/transforms.py`. See §3.2 for the
  parameterisation we follow.
- `chevyrev_oberhauser_2022_signature_moments.pdf` — truncated-MMD theory
  underlying Test A. Cited in `src/gcpsig/supervised/test_a.py` docstring.
- `alden_2025_phi_signature_mmd.pdf` — φ-scaling parameter selection
  procedure for §9.1 calibration.
- `shao_2023_sigmahaknn.pdf` — SigMahaKNN anomaly detection algorithm
  used in Phase 4.
- `signature_methods_in_finance.pdf` — Christian Bayer • Gonçalo dos Reis •
  Blanka Horvath • Harald Oberhauser Editors  *Signature Methods
  in Finance: An Introduction with Computational Applications*, Springer (year).
  Licensed under CC BY 4.0, retrieved from
  [https://link.springer.com/book/10.1007/978-3-031-97239-3].
  Pedagogical reference covering signatures, MMD, and applications. Chapters
  cited in code docstrings as needed.
- `may_spottiswoode_2011_identifying_source_of_psi.pdf` — May, E. C., &
  Spottiswoode, S. J. P. (2011), "The Global Consciousness Project:
  Identifying the Source of Psi", *Journal of Scientific Exploration*,
  25(4). Retrieved from [https://journalofscientificexploration.org/index.php/jse/article/view/14/246]. Primary methodological reference
  for Test E (experimenter-selection replication, pre-reg §6.5).
