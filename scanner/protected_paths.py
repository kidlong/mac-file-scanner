"""System path blacklist to prevent scanning critical directories."""

from enum import Enum
from pathlib import Path
import os


class ProtectedPath(Enum):
    """Enumerates protected system and user directories that must not be scanned."""

    # System protected paths (always protected)
    SYSTEM = "/System"
    BIN = "/bin"
    SBIN = "/sbin"
    USR = "/usr"
    VAR = "/var"
    TMP = "/tmp"

    # User home protected paths
    LIBRARY_HOME = "~/Library"
    SYSTEM_HOME = "~/System"

    def resolve(self) -> Path:
        """Resolve the protected path to an absolute Path."""
        return Path(os.path.expanduser(self.value)) if self.value.startswith("~") else Path(self.value)

    def contains(self, path: Path) -> bool:
        """Check if the given path is inside this protected directory."""
        try:
            resolved = path.resolve()
            protected = self.resolve()
            # Use `in` with strict prefix check — must be actual subdirectory
            return resolved == protected or str(resolved).startswith(str(protected) + "/")
        except OSError:
            return False


# All protected paths as a tuple for iteration
ALL_PROTECTED = tuple(ProtectedPath)


def is_protected(path: Path) -> bool:
    """Return True if the given path matches any protected path.

    Protected paths cannot be scanned unless --force is used.
    """
    for protected in ALL_PROTECTED:
        if protected.contains(path):
            return True
    return False
