"""Phase 1 acquisition module — raw GCP archive parsing, cleaning, and validation.

Only the format-level parser is implemented at this stage; ``clean``,
``registry``, ``download``, and ``validate`` will follow in later commits per
``docs/phase1_acquisition_spec.md`` §3.
"""

from gcpsig.acquisition.parse import RawDayData, load_raw_day

__all__ = ["RawDayData", "load_raw_day"]
