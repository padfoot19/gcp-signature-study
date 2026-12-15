"""Verdict-file writer for Phase 6 / §9 calibration runners.

A *verdict file* is a JSON document that accompanies ``configs/registered.yaml`` as the evidence
for each gate. **Where it lives** (amendment 2026-11-13, third entry): the files themselves are
deposited on OSF with the calibration commit K's update, and stay out of git, as ``results/``
does. K carries their hashes in the calibration lock record
(:mod:`gcpsig.controls.runners.lock_record`). Until that amendment this was the owner's open
question, and before 2026-09-24 this said the file is "committed to git" (claims lens C3). It
records, for each control / calibration step that gated the lock-in:

* which step the verdict belongs to (``control_id``, matching the
  pre-registration section number, e.g. ``"§9.3"``);
* when the calibration was run (UTC ISO-8601 timestamp);
* the ``HEAD`` commit hash at that moment. **Uncommitted changes are not recorded**: a run
  from a dirty tree records the clean ``HEAD``, so the hash pins the source tree only when the
  tree is clean. This said "so the evidence is pinned to a specific source-tree state", which a
  dirty tree falsifies (claims lens C4, 2026-09-24; measured);
* the runner's structured result (a frozen dataclass instance, expanded
  via :func:`dataclasses.asdict`);
* a free-text ``notes`` field for human-readable context (why this run,
  what was unusual, what the operator was checking).

What guards the audit trail today:

1. The writer refuses to overwrite an existing file unless the caller passes
   ``allow_overwrite=True``. That is a keyword any caller can pass. The two drivers that write
   verdicts (``scripts/study1_event_set_calibration.py``, ``scripts/study1_generator_battery.py``)
   expose no flag for it, and both refuse the ``"unknown"`` commit before running; this said no
   runner CLI existed (review, chunk 4, linear LA6).
2. The lock-in aggregator refuses a verdict whose commit is the ``"unknown"`` sentinel, and
   ties each verdict to the registration commit R through its :func:`import_manifest`. (It
   checked the files' age against ``configs/registered.yaml`` until amendment 2026-11-13,
   third entry.)
3. After K, the calibration lock record names each file's SHA-256 and size, so a re-run that
   overwrites a file no longer matches the record the gate reads.

See ``docs/pre_registration.md`` §10 (contingencies for calibration
failure) and §11 (reproducibility / commit-hash recording).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import resource
import statistics
import subprocess
import sys
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Final

import numpy as np

#: Schema version for the verdict JSON envelope. Bumped on any
#: breaking change to the on-disk format.
VERDICT_SCHEMA_VERSION: Final[str] = "1"

#: Sentinel value written when the git commit hash cannot be resolved
#: (e.g. git unavailable, or the runner was exercised outside a repo
#: in a test fixture). A real OSF lock-in run must never produce this, and the lock-in
#: aggregator refuses a verdict carrying it (``aggregator.py``); both verdict-writing drivers
#: refuse it before running. This said no CLI existed, which was true until they were written
#: (review, chunk 4, linear LA6).
GIT_COMMIT_UNAVAILABLE: Final[str] = "unknown"

#: Set of top-level keys every verdict JSON document must contain. The
#: tests assert this verbatim so the on-disk contract is a single
#: source of truth.
REQUIRED_VERDICT_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "schema_version",
        "control_id",
        "timestamp",
        "git_commit",
        "notes",
        "result",
    }
)


def read_verdict_envelope(path: Path) -> dict[str, Any]:
    """Parse one verdict JSON file and validate its top-level shape.

    Raises
    ------
    ValueError
        If the file is not valid JSON, its top level is not an object, it lacks a field of
        :data:`REQUIRED_VERDICT_FIELDS`, its ``control_id`` is not a string or its ``result`` is
        not an object.
    """
    try:
        payload = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ValueError(f"verdict file is not valid JSON: {path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"verdict file's top level is not an object: {path}")
    missing = REQUIRED_VERDICT_FIELDS - payload.keys()
    if missing:
        raise ValueError(f"verdict file is missing required fields {sorted(missing)}: {path}")
    if not isinstance(payload["control_id"], str):
        # An int or None escaped as ``TypeError`` from sorting, a list or dict as unhashable;
        # every other structural defect is a ``ValueError`` (review, invariants lens, 2026-09-25).
        raise ValueError(f"verdict file's control_id is not a string: {path}")
    if not isinstance(payload.get("result"), dict):
        raise ValueError(f"verdict file's 'result' is not an object: {path}")
    return payload


def read_verdict_directory(verdict_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    """Return every verdict file directly inside ``verdict_dir``, sorted, with its envelope.

    Every ``*.json`` entry is read (not recursively). The lock-in gate and the calibration lock
    record both read a directory through this, so the two cannot disagree on which files are
    verdicts.

    Raises
    ------
    FileNotFoundError
        If ``verdict_dir`` is not a directory.
    ValueError
        If a ``*.json`` entry is not a file, a file is not a verdict
        (:func:`read_verdict_envelope`), or two files declare one ``control_id``: the directory
        is meant to hold at most one verdict per calibration step, and choosing between two is not
        the reader's decision.
    """
    if not verdict_dir.is_dir():
        raise FileNotFoundError(f"verdict directory does not exist: {verdict_dir}")
    files = sorted(verdict_dir.glob("*.json"))
    # The glob matches directories too; one escaped as IsADirectoryError (linear lens, 2026-09-26).
    not_files = [p for p in files if not p.is_file()]
    if not_files:
        raise ValueError(f"verdict entries that are not files: {[str(p) for p in not_files]}")
    read: list[tuple[Path, dict[str, Any]]] = []
    file_by_control: dict[str, Path] = {}
    for file_path in files:
        envelope = read_verdict_envelope(file_path)
        control_id = envelope["control_id"]
        if control_id in file_by_control:
            raise ValueError(
                f"duplicate verdict for control_id {control_id!r}: "
                f"{file_by_control[control_id]} and {file_path}"
            )
        file_by_control[control_id] = file_path
        read.append((file_path, envelope))
    return read


@dataclass(frozen=True)
class VerdictPayload:
    """In-memory representation of one verdict JSON document.

    The on-disk JSON is ``{schema_version, control_id, timestamp,
    git_commit, notes, result, import_manifest}`` where ``result`` is the runner's
    structured result expanded via :func:`dataclasses.asdict`, beside any field of
    :attr:`extra`, written at the top level under its own name. This
    dataclass mirrors that envelope so tests can round-trip without
    re-parsing JSON.
    """

    schema_version: str
    control_id: str
    timestamp: str
    git_commit: str
    notes: str
    result: dict[str, Any]
    #: :func:`import_manifest`: the git blob of every ``gcpsig`` module the writing process imported
    #: and of its driver, and whether the tree was clean. The lock-in gate ties each verdict to the
    #: registration commit R through it (amendment 2026-11-13, third entry). Not a required field: a
    #: verdict without one is refused by that tie, not by the reader.
    import_manifest: dict[str, Any] = field(default_factory=dict)
    #: Fields a writer records beside the envelope's, each written at the top level under its own
    #: name (not under ``extra``), and none of them an envelope field. Empty for every verdict but
    #: the real Phase-4 run's, which names the Phase-1 verdict it was released on
    #: (``phase1_verdict``, :func:`gcpsig.controls.phase4_run.write_run_verdict`, 2026-12-06), as
    #: Phases 3 and 5 name theirs: a verdict with none is written byte for byte as before.
    extra: dict[str, Any] = field(default_factory=dict)


#: The envelope's own top-level names, which :attr:`VerdictPayload.extra` may not reuse.
ENVELOPE_FIELDS: Final[frozenset[str]] = frozenset(
    {*REQUIRED_VERDICT_FIELDS, "import_manifest", "extra"}
)


def write_verdict(
    result: Any,
    path: Path,
    *,
    control_id: str,
    notes: str = "",
    allow_overwrite: bool = False,
    git_commit: str | None = None,
    timestamp: datetime | None = None,
    repo_root: Path | None = None,
    manifest: dict[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> VerdictPayload:
    """Write ``result`` as a verdict JSON file at ``path``.

    Parameters
    ----------
    result
        A dataclass instance (typically the runner's ``*Result``
        bundle). Serialised via :func:`dataclasses.asdict`. Must be a
        dataclass — non-dataclass inputs are rejected so future
        readers can rely on the on-disk shape.
    path
        Destination file path. Parent directory must exist.
    control_id
        Pre-registration section identifier the verdict belongs to
        (e.g. ``"§9.3"``). Free-form string; recorded verbatim.
    notes
        Free-text human-readable context. Optional.
    allow_overwrite
        If ``False`` (default) and ``path`` already exists, raises
        :class:`FileExistsError`. The caller opts in explicitly; neither verdict-writing driver
        exposes it.
    git_commit
        Optional override for the project's git commit hash. If
        ``None``, the function runs ``git rev-parse HEAD`` at
        ``repo_root`` (or, without one, this module's own directory) and
        records the output; without a ``repo_root``, a built copy of this module outside the
        repository's ``src/`` records :data:`GIT_COMMIT_UNAVAILABLE` (review, chunk 4, linear LA2).
        Tests inject a deterministic value through this parameter.
    timestamp
        Optional override for the recorded timestamp. If ``None``,
        the current UTC time is recorded. Tests inject a fixed value
        through this parameter.
    repo_root
        Optional directory in which to run ``git rev-parse HEAD``. Defaults to this module's own
        directory, so the hash names the code that ran. It defaulted to the verdict file's parent
        directory, which recorded another repository's HEAD for a verdict written into it
        (invariants lens I7, 2026-09-24).
    manifest
        Optional override for the import manifest. If ``None``, :func:`import_manifest` is read
        in this process, at the moment of writing. Tests inject a fixed value through this
        parameter.
    extra
        Optional fields recorded beside the envelope's, each at the top level under its own name
        (:attr:`VerdictPayload.extra`). The real Phase-4 run's writers pass one, and so does Phase
        1's day-of-year step (:func:`gcpsig.acquisition.phase1_run.day_of_year_diagnostic`).

    Returns
    -------
    VerdictPayload
        The on-disk payload, also returned so the caller can log or
        re-check it without re-reading the file.

    Raises
    ------
    TypeError
        If ``result`` is not a dataclass instance.
    ValueError
        If a name of ``extra`` is not a string or is one of the envelope's own
        (:data:`ENVELOPE_FIELDS`), which it would overwrite.
    FileExistsError
        If ``path`` exists and ``allow_overwrite`` is ``False``: before anything is serialised, or
        at the instant the verdict is linked into place, so of two writers racing one path exactly
        one lands (:func:`_publish`).
    FileNotFoundError
        If ``path``'s parent directory does not exist.
    """
    if not is_dataclass(result) or isinstance(result, type):
        raise TypeError(f"result must be a dataclass instance; got {type(result).__name__}")
    beside = dict(extra or {})
    clashing = sorted(repr(k) for k in beside if not isinstance(k, str) or k in ENVELOPE_FIELDS)
    if clashing:
        raise ValueError(f"extra fields {', '.join(clashing)} would replace the envelope's own")
    path = Path(path)
    if not path.parent.exists():
        raise FileNotFoundError(f"verdict file's parent directory does not exist: {path.parent}")
    # An early refusal only, so a verdict already there costs no serialisation: the refusal that
    # holds between two writers is the link in _publish, which this check cannot be.
    if path.exists() and not allow_overwrite:
        raise FileExistsError(
            f"verdict file already exists at {path}; pass allow_overwrite=True "
            "to replace it deliberately."
        )

    ts = timestamp if timestamp is not None else datetime.now(tz=timezone.utc)
    if ts.tzinfo is None:
        raise ValueError("timestamp must be timezone-aware")
    timestamp_str = ts.astimezone(timezone.utc).isoformat()

    if git_commit is None:
        # I7, 2026-09-24: default to the code's own location, not the output directory's. Written
        # into another repository, a verdict recorded THAT repository's HEAD; the provenance field
        # must name the code that ran, or "unknown" so the aggregator refuses it.
        git_commit = _resolve_git_commit(repo_root) if repo_root is not None else code_commit()

    payload = VerdictPayload(
        schema_version=VERDICT_SCHEMA_VERSION,
        control_id=str(control_id),
        timestamp=timestamp_str,
        git_commit=str(git_commit),
        notes=str(notes),
        result=asdict(result),
        import_manifest=import_manifest() if manifest is None else manifest,
        extra=beside,
    )
    document = asdict(payload)
    document.update(document.pop("extra"))
    sanitised = _json_sanitise(document)
    _publish(
        (json.dumps(sanitised, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        path,
        replace=allow_overwrite,
    )
    return payload


def _publish(data: bytes, path: Path, *, replace: bool) -> None:
    """Put ``data`` at ``path`` whole or not at all; unless ``replace``, never over a file there.

    Atomic: a writer killed mid-write left a truncated file, which the lock-in gate refuses as
    unreadable and ``allow_overwrite=False`` then kept the re-run from replacing (review, chunk 4,
    S7). So the bytes go to a temporary sibling, written and synced, which is then linked into place
    or, for ``replace``, renamed over it: a reader sees no file or the whole one.

    Exclusive (2026-12-06): until then the writer checked that ``path`` did not exist and then
    renamed into it, which replaces whatever is there, so two writers past the check both succeeded,
    the second silently replacing the first's verdict, and both wrote one shared temporary,
    ``.<name>.tmp``. The link is now the refusal: it fails if ``path`` exists at the instant it
    would be made. The temporary's name is unique, not the process id, which two nodes' jobs can
    share, and it is created exclusively, with the mode ``write_text`` gave the verdict (0o666 under
    the umask). It is synced before it is published, so a host that fails after the link leaves the
    whole verdict, not an empty one the re-run may not replace. It matches no ``*.json`` glob, so
    one left by a killed writer is never read as a verdict.
    :func:`gcpsig.controls.phase4_scan_run.write_exclusive` is the same construction for the
    Phase-4 run's records. A filesystem without hard links raises ``OSError``.

    Raises
    ------
    FileExistsError
        If ``path`` exists and ``replace`` is ``False``.
    """
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _json_sanitise(obj: Any) -> Any:
    """Make ``obj`` JSON-serialisable in a structural-only way.

    Three rewrites happen recursively, in priority order:

    1. ``np.ndarray`` is replaced by ``arr.tolist()`` (each element
       becomes a native Python scalar).
    2. ``np.generic`` scalars (``np.float64``, ``np.int64``, …) are
       unwrapped via ``.item()`` to their native Python type.
    3. Non-string dict keys are stringified (tuples become
       ``"(a, b)"``-style strings; other types fall back to ``repr``).

    ``json.dumps(..., sort_keys=True)`` rejects non-string keys and
    cannot serialise numpy types directly; runners are free to use
    natural Python / numpy types in their result dataclasses and let
    this sanitiser produce a valid JSON projection.

    The transformation is structural only — numeric values are
    preserved bit-for-bit (within JSON's float precision). The
    stringified key form is intended for human audit, not for
    programmatic re-parsing; downstream consumers that need the
    original Python structure should re-read the runner's typed
    result rather than parse the JSON.
    """
    if isinstance(obj, np.ndarray):
        return _json_sanitise(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, dict):
        return {_key_to_str(k): _json_sanitise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_sanitise(v) for v in obj]
    return obj


def _key_to_str(k: Any) -> str:
    """Convert a dict key to a stable string form for JSON output."""
    if isinstance(k, str):
        return k
    if isinstance(k, tuple):
        return "(" + ", ".join(repr(x) for x in k) + ")"
    return repr(k)


#: Where the code that writes a verdict lives; ``git rev-parse HEAD`` here names the code that ran.
_CODE_ROOT: Final[Path] = Path(__file__).resolve().parent


#: How long one git call may take. The commit read had 5 s, and on Atlas, with 24 tasks of a pack
#: ending together on one shared clone, it did not always answer in time: eight tasks of about
#: 2,400 computed their replicates and were then refused for a commit read as unknown. The two
#: whose records show it had their tree read clean by the status call, which had 30 s
#: (``docs/phase6_diagnostics.md`` 2026-11-10 and 2026-11-12).
_GIT_TIMEOUT_SECONDS: Final[float] = 30.0

#: How long :func:`unmoved` waits, in seconds, before each further try when git gave no answer.
_GIT_RETRY_WAITS: Final[tuple[float, ...]] = (15.0, 60.0, 180.0)


def _resolve_git_commit(repo_root: Path) -> str:
    """Return the HEAD commit hash of the repo containing ``repo_root``.

    Returns :data:`GIT_COMMIT_UNAVAILABLE` if git is not installed, the
    directory is not inside a repo (or is not a directory), or the call times out. The runner's
    public API never raises on a git failure — the verdict file is the
    audit artefact and must always be writable; the lock-in aggregator
    refuses a verdict carrying the sentinel (linear lens L8), as both verdict-writing drivers do.

    Git runs *in* ``repo_root`` (``cwd``), not with ``git -C``: Atlas's compute and login nodes
    run git 1.8.3, which predates ``-C``, so every record written there carried no commit
    (the §6.8.5 stage-1 records, 2026-09-26; ``docs/phase4_diagnostics.md`` fifth entry).
    """
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (
        subprocess.CalledProcessError,
        OSError,  # git not installed, or repo_root missing or not a directory
        subprocess.TimeoutExpired,
    ):
        return GIT_COMMIT_UNAVAILABLE
    return completed.stdout.strip() or GIT_COMMIT_UNAVAILABLE


def _outside_tracked_src(code_root: Path, top: Path) -> bool:
    """Whether ``code_root`` lies in repository ``top`` but outside its tracked ``src/``.

    A non-editable install (``pip install .``, ``uv sync --no-editable``) puts a built copy of the
    package under the repository's own gitignored ``.venv/``. Git still resolves the enclosing
    repository from there, so the record named its HEAD and a clean ``src/`` for a copy that could
    be from any commit (review, chunk 4, linear LA2).
    """
    try:
        Path(code_root).resolve().relative_to(top / "src")
    except ValueError:
        return True
    return False


def _code_commit(code_root: Path) -> str:
    """HEAD of the repository whose ``src/`` holds ``code_root``; the sentinel for a built copy."""
    top = code_repository(code_root)
    if top is not None and _outside_tracked_src(code_root, top):
        return GIT_COMMIT_UNAVAILABLE
    return _resolve_git_commit(code_root)


def code_commit(code_root: Path | None = None) -> str:
    """Return the commit of the imported code: its repository's HEAD, or the sentinel for a built copy.

    The one resolver for every record of the code that runs: :func:`write_verdict`'s default, the
    §6.8.5 task records (``phase4_control_run.run_provenance``) and the scan's chunk records. Those
    two had their own copy of the bare resolver, which LA2's built-copy rule never reached (the
    ``scripts/`` round, lens 5, R1). ``code_root`` defaults to :data:`_CODE_ROOT`, read at call time.
    """
    return _code_commit(_CODE_ROOT if code_root is None else code_root)


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str] | None:
    """Run git in ``cwd`` (no ``-C``: Atlas has git 1.8.3); ``None`` if it cannot run or fails."""
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed if completed.returncode == 0 else None


def code_repository(code_root: Path = _CODE_ROOT) -> Path | None:
    """Return the top level of the repository holding the imported code, or ``None``."""
    completed = _git(["rev-parse", "--show-toplevel"], code_root)
    if completed is None or not completed.stdout.strip():
        return None
    return Path(completed.stdout.strip()).resolve()


def driver_repository_mismatch(driver_repo: Path, code_root: Path = _CODE_ROOT) -> str | None:
    """Return why a driver in ``driver_repo`` must not record the imported code, or ``None``.

    A driver records :func:`source_state`, the imported code's commit. Run from one checkout with
    ``gcpsig`` imported from another (an editable install naming its own checkout), the two differ,
    and which one ran is exactly what the record is for (review, chunk 4, I6). ``None`` also when
    the imported code is in no repository: :func:`source_state` then reads unknown, which every
    consumer refuses.
    """
    code_repo = code_repository(code_root)
    if code_repo is None or code_repo == driver_repo.resolve():
        return None
    return (
        f"this driver is in {driver_repo}, but the gcpsig it imported is in {code_repo}; its "
        "records would name code that did not run"
    )


def source_state(
    code_root: Path = _CODE_ROOT, *, also: Sequence[Path] = ()
) -> tuple[str, bool | None]:
    """Return the commit of the code that runs, and whether it differs from that commit.

    Resolved where the imported code lives, as :func:`write_verdict` resolves its default commit
    (I7, 2026-09-24): a driver that asked the repository it sat in named that checkout even when
    ``gcpsig`` was imported from another. Dirtiness is read over ``src/`` and each path in
    ``also`` — a driver passes itself, since it assembles and stamps what it records and an edit
    to it read clean (review, chunk 4, S6) — and counts untracked files, which ``git diff`` does
    not see and which can shadow a tracked module (I6). The flag is ``None`` when git cannot say,
    when the imported code is not the repository's tracked ``src/`` (a built copy in its ignored
    ``.venv/``; review, chunk 4, linear LA2), or when a path in ``also`` lies outside the
    repository; the commit is then :data:`GIT_COMMIT_UNAVAILABLE` or the repository's.

    Ignored files are not read, and two can be imported: a sourceless ``.pyc`` package beside a
    module (``compileall -b``) and an unchecked-hash ``.pyc`` in ``__pycache__``. Each takes a
    deliberate build, so this check is for an ordinary dirty tree, not for a bypass (the
    ``scripts/`` round, chunk 3, lens 3, I6, declined: refusing every ignored file would refuse
    every run, since importing writes ``__pycache__``).
    """
    commit = _resolve_git_commit(code_root)
    top = code_repository(code_root)
    if top is None or _outside_tracked_src(code_root, top):
        return commit, None
    paths = ["src"]
    for path in also:
        try:
            paths.append(str(Path(path).resolve().relative_to(top)))
        except ValueError:
            return commit, None
    status = _git(["status", "--porcelain", "--untracked-files=all", "--", *paths], top)
    if status is None:
        return commit, None
    return commit, bool(status.stdout.strip())


def git_blob_sha(data: bytes) -> str:
    """Return the git blob hash of ``data``: what ``git hash-object`` prints for a file holding it."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def import_manifest(
    code_root: Path = _CODE_ROOT, *, scripts: Sequence[Path] = ()
) -> dict[str, Any]:
    """Return this process's import manifest: what the lock-in gate ties a verdict to R by.

    ``files`` maps the repository path of every imported ``gcpsig`` module, and of the driver
    (``__main__``) where it lies in the repository, to the git blob hash of its bytes on disk;
    ``driver`` names that path, ``None`` for a driver outside the repository or untracked in it,
    which the tie refuses (:func:`import_tie_failures`).
    ``clean`` is whether ``src/`` and the driver match their commit, untracked files included
    (:func:`source_state`), so the bytes hashed are a commit's. A Study 2 or documentation commit
    leaves every Study 1 verdict's blobs as they were; a change to code a verdict imported does
    not (amendment 2026-11-13, third entry, decision 3).

    ``scripts`` names other scripts of the repository the verdict's numbers were drawn by, in
    processes of their own: §9.4's battery's harnesses (review round 10, I2). Each is listed in
    ``files`` by its blob and read for cleanliness with the driver, so the tie holds it to R as it
    holds an imported module; one outside the repository or untracked in it leaves the manifest
    not clean, since nothing could tie it.

    A module outside the repository (a built copy) is not listed, and with no repository the
    manifest is empty and not clean: the gate refuses both.
    """
    top = code_repository(code_root)
    files: dict[str, str] = {}
    driver: str | None = None
    also: list[Path] = []
    if top is not None:
        for name, module in list(sys.modules.items()):
            if name != "gcpsig" and not name.startswith("gcpsig."):
                continue
            location = getattr(module, "__file__", None)
            if not location:
                continue
            path = Path(location).resolve()
            if path.is_relative_to(top) and path.is_file():
                files[path.relative_to(top).as_posix()] = git_blob_sha(path.read_bytes())
        main_file = getattr(sys.modules.get("__main__"), "__file__", None)
        if main_file:
            main_path = Path(main_file).resolve()
            rel = main_path.relative_to(top).as_posix() if main_path.is_relative_to(top) else None
            # A driver is the repository's own tracked script; a test runner's or an installed
            # tool's ``__main__`` in the repository's ``.venv/`` is not one.
            if rel is not None and _git(["ls-files", "--error-unmatch", rel], top) is not None:
                driver = rel
                files[driver] = git_blob_sha(main_path.read_bytes())
                also.append(main_path)
    untied = False
    for script in scripts:
        path = Path(script).resolve()
        rel = (
            path.relative_to(top).as_posix()
            if top is not None and path.is_relative_to(top)
            else None
        )
        if top is None or rel is None or _git(["ls-files", "--error-unmatch", rel], top) is None:
            untied = True
            continue
        files[rel] = git_blob_sha(path.read_bytes())
        also.append(path)
    _, dirty = source_state(code_root, also=also)
    return {
        "files": dict(sorted(files.items())),
        "driver": driver,
        "clean": dirty is False and not untied,
    }


def blobs_at(commit: str, code_root: Path = _CODE_ROOT) -> dict[str, str] | None:
    """Return ``{path: blob}`` for every file at ``commit`` in the code's repository, or ``None``.

    ``None`` when there is no repository, git cannot run, or ``commit`` is not one of its commits.
    The lock-in gate's half of the import tie (:func:`import_tie_failures`); moved here from
    :mod:`gcpsig.controls.runners.aggregator` on 2026-12-07 so that K's writer could tie §9.5's
    verdict to R by the gate's own rule. §9.5 is retired and K's writer reads no verdict for E
    (amendment 2026-12-08, seventh entry); the gate is its one reader.
    """
    top = code_repository(code_root)
    if top is None:
        return None
    try:
        completed = subprocess.run(
            ["git", "ls-tree", "-r", commit],
            cwd=top,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    blobs: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        meta, _, path = line.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and parts[1] == "blob":
            blobs[path] = parts[2]
    return blobs


def import_tie_failures(
    control_id: str, envelope: Mapping[str, Any], blobs: Mapping[str, str]
) -> list[str]:
    """Return why ``envelope`` is not tied to the registration commit R; empty when it is.

    The Lock-in clause (amendment 2026-11-13, third entry): every ``gcpsig`` module the verdict's
    writing process imported, and its driver, at R's blob (``blobs``, :func:`blobs_at` at R), from
    a clean tree (:func:`import_manifest`). At most one failure, the first that applies. The lock-in
    gate reads every verdict by it (``aggregator._audit_import_tie``); K's writer read §9.5's by it
    from 2026-12-07 until §9.5's retirement (amendment 2026-12-08, seventh entry).

    The driver is required, and its blob is read at R as each module's is: a manifest whose
    ``driver`` is ``None`` (a script outside the repository, or untracked in it), or whose
    ``files`` do not hold the driver it names, is refused. Until 2026-12-08 such a verdict was tied
    to R on its library imports alone, while the drivers carry verdict logic of their own (review
    round 4, K3).
    """
    manifest = envelope.get("import_manifest")
    if not isinstance(manifest, Mapping):
        manifest = {}
    files = manifest.get("files")
    if not isinstance(files, Mapping) or not files:
        return [f"import tie: verdict {control_id!r} records no import manifest"]
    if manifest.get("clean") is not True:
        return [f"import tie: verdict {control_id!r} was written from a tree that was not clean"]
    driver = manifest.get("driver")
    if not isinstance(driver, str) or driver not in files:
        return [
            f"import tie: verdict {control_id!r} names no driver of the repository's whose blob "
            f"it records (driver {driver!r}), so its driver cannot be tied to R"
        ]
    moved = sorted(path for path, blob in files.items() if blobs.get(path) != blob)
    if moved:
        return [
            f"import tie: verdict {control_id!r} ran code other than R's: {moved[:5]}"
            + (f" and {len(moved) - 5} more" if len(moved) > 5 else "")
        ]
    return []


# --------------------------------------------------------------------- driver provenance
# The drivers' start and end checks and the provenance a cluster record carries, built on the
# resolvers above. Moved from gcpsig.controls.phase4_control_run on 2026-11-28 (which re-exports
# them) so that a main-set driver can use them without reaching the calibration anchor.


#: The configuration a driver reads beside its code, read clean with it: K's registered values, the
#: event-window override table, the error list and its prose arm, the device and category tables.
#: A file ignored there by design (``configs/exploratory.yaml``) is not read as dirty.
RUN_CONFIG_DIR: Final[str] = "configs"


def _run_paths(driver: Path) -> tuple[Path, Path]:
    """Return the paths a run's cleanliness is read over beside ``src/``: driver, ``configs/``.

    ``configs/`` is the driver's repository's, ``scripts/``'s parent, the repository
    :func:`driver_repository_mismatch` reads the driver as sitting in.
    """
    return driver, driver.resolve().parents[1] / RUN_CONFIG_DIR


def start_state(driver: Path, *, code_root: Path | None = None) -> str:
    """Return the commit a §6.8.5 driver's records will name, refusing one that cannot vouch for a run.

    The verdict drivers' start check (``scripts/study1_generator_battery.py``): the driver and the
    ``gcpsig`` it imported must be one checkout, and ``src/``, the driver and ``configs/`` clean,
    untracked files included, which ``git diff`` (the PBS guard) does not see and which can shadow a
    tracked module. The §6.8.5 drivers had only the PBS guard (the ``scripts/`` round, lens 5, R1). A
    record names this commit, after :func:`unmoved` confirms nothing moved while it was computed.

    ``configs/`` is read since 2026-12-04: a run reads the event-window override table and GCP's
    error list from it, so an uncommitted edit to either was read by a run whose record named a
    clean commit. Files ignored there by design are not read (:func:`source_state`).

    ``code_root`` is the imported code's location, by default this package's.

    Defined in :mod:`gcpsig.controls.phase4_control_run` until 2026-11-28, which still exports it.
    It moved here, beside the resolvers it wraps, so that a main-set driver can name its commit
    without importing a module that reaches the calibration anchor (§7.8-D3,
    ``tests/controls/test_anchor_quarantine.py``); the §6.6 run is the first such driver.

    Raises
    ------
    RuntimeError
        If the driver's repository is not the imported code's, the commit is unknown, or
        ``src/``, the driver or ``configs/`` is dirty or cannot be read.
    """
    root: dict[str, Path] = {} if code_root is None else {"code_root": code_root}
    mismatch = driver_repository_mismatch(driver.resolve().parents[1], **root)
    if mismatch is not None:
        raise RuntimeError(mismatch)
    commit, dirty = source_state(also=_run_paths(driver), **root)
    if commit == GIT_COMMIT_UNAVAILABLE or dirty is not False:
        raise RuntimeError(
            f"the code to run is at {commit} with src/, {driver.name} or {RUN_CONFIG_DIR}/ "
            f"dirty={dirty}; a record must name a clean commit"
        )
    return commit


def unmoved(commit: str, driver: Path, *, code_root: Path | None = None) -> None:
    """Refuse a record whose code moved since :func:`start_state` named ``commit``.

    The verdict drivers' end check (the ``controls/runners/`` chunk-4 I7 rule): a commit landing
    while a task ran was stamped on records the old code computed, since the record took its commit
    when it was written. The §6.8.5 drivers checked at start only and stamped the write-time commit
    (the ``scripts/`` round, chunk 3, lens 5, R1).

    Git answered at the start, so no answer now is a slow disk rather than moved code, and it is
    asked again after each of :data:`_GIT_RETRY_WAITS`. Until 2026-12-15 one late answer discarded
    the whole task: six on one Atlas node on 2026-12-07, at about 50 minutes each, where a kNN task
    of the §6.8.5 control is about 170 core-hours. Git that answers is believed the first time, and
    git that never does is still refused.

    Raises
    ------
    RuntimeError
        If the commit, or the cleanliness of ``src/``, the driver and ``configs/``, is not what it
        was at start, or git cannot say after the last try.
    """
    root: dict[str, Path] = {} if code_root is None else {"code_root": code_root}
    now = source_state(also=_run_paths(driver), **root)
    for wait in _GIT_RETRY_WAITS:
        if now[0] != GIT_COMMIT_UNAVAILABLE and now[1] is not None:
            break
        time.sleep(wait)
        now = source_state(also=_run_paths(driver), **root)
    if now != (commit, False):
        raise RuntimeError(
            f"HEAD or src/ moved while the task ran ({commit} -> {now}); the record would not name "
            "the code that ran"
        )


def run_provenance(
    *, started: datetime, wall_s: float, workers: int, git_head: str | None = None
) -> dict[str, Any]:
    """Return the provenance a cluster record carries: code, host, timing, and peak memory.

    ``git_head`` is the commit :func:`start_state` named, which the §6.8.5 drivers pass after
    :func:`unmoved`. Left out, the commit is resolved now, where the verdict writer resolves it
    (:func:`code_commit`), and a built copy reads unknown; that names the code that ran only if
    nothing moved while it ran (the ``scripts/`` round, chunk 3, lens 5, R1). It had a copy of the
    bare resolver, which named the repository's HEAD for a built copy (the ``scripts/`` round, lens
    5, R1). Peak memory is the process's own and its largest finished child's (the fork pool's
    workers).
    """
    gib = 1024**2  # ru_maxrss is in KiB on Linux
    return {
        "git_head": code_commit() if git_head is None else git_head,
        "host": os.uname().nodename,
        "started": started.isoformat(),
        "wall_s": wall_s,
        "workers": workers,
        "peak_rss_self_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / gib,
        "peak_rss_worker_gb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / gib,
    }


#: The numbers :func:`cost_of` reads from each :func:`run_provenance` record.
COST_FIELDS: Final[tuple[str, ...]] = ("wall_s", "peak_rss_self_gb")


def cost_of(provenances: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return what a set of tasks cost, from their :func:`run_provenance` records.

    Each of :data:`COST_FIELDS` as its least, median and most over the tasks, the task count, and
    the hosts they ran on. A dated pilot reports these to size the run it precedes (the owner's
    decision of 2026-12-03: the pre-R pilots of §6.8.6's period arm and §6.8.7's period reading).

    Raises
    ------
    ValueError
        If there is no record, or a record's field is not a finite non-negative number.
    """
    if not provenances:
        raise ValueError("no task's provenance to read")
    out: dict[str, Any] = {"tasks": len(provenances)}
    for key in COST_FIELDS:
        values = [p.get(key) for p in provenances]
        numbers = [
            float(v)
            for v in values
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            if v >= 0
        ]
        if len(numbers) != len(values):
            raise ValueError(f"a task's {key} is not a finite non-negative number: {values}")
        out[key] = {
            "min": min(numbers),
            "median": statistics.median(numbers),
            "max": max(numbers),
        }
    out["hosts"] = sorted({str(p.get("host")) for p in provenances})
    return out
