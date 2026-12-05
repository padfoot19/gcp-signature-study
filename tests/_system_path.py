"""The PATH a test gives a subprocess that should see only the system's tools.

Job-script and driver tests run their subject with ``PATH`` cut down to the system directories,
so a stub or a tool on the developer's own PATH cannot stand in for what the job will meet. They
all need ``git``, which is in ``/usr/bin`` on the workstation and on CI, but which Vanda's
free-queue nodes provide only through ``module load git`` (2026-12-06: 149 of these tests failed
there with ``FileNotFoundError: 'git'``, and passed on the workstation). :data:`SYSTEM_PATH` is
``/usr/bin:/bin`` plus the directory of the ``git`` this process would run, when that directory
is not already one of the two, so the string is unchanged wherever git is a system tool.
"""

from __future__ import annotations

import os
import shutil
from typing import Final

_SYSTEM_DIRS: Final[tuple[str, ...]] = ("/usr/bin", "/bin")


def _system_path() -> str:
    dirs = list(_SYSTEM_DIRS)
    git = shutil.which("git")
    if git is not None and os.path.dirname(git) not in dirs:
        dirs.append(os.path.dirname(git))
    return os.pathsep.join(dirs)


SYSTEM_PATH: Final[str] = _system_path()
