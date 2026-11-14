"""The event-set layer of the real-archive analysis (``docs/preregistration_design_notes.md`` 2026-11-14).

Which events the analysis reads, in which §4.3 set, at which T, and (in later pieces) the archive
index and §4.5's matcher. Phases 3, 4 and 5 and the §6.9 battery read their event windows from
here, so the four runs read one definition. The submodules are imported by name: ``sets`` reads
no registry and is safe to import from anywhere, ``plan`` reads the registry.
"""
