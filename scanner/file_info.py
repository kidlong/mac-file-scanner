"""FileInfo dataclass for storing file metadata."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import os


@dataclass(frozen=True)
class FileInfo:
    """Immutable file metadata record."""

    path: Path
    """Absolute path to the file."""

    size: int
    """File size in bytes."""

    extension: str
    """File extension (e.g., '.txt', '.pdf'). Empty string if no extension."""

    mtime: datetime
    """Last modified time."""

    ctime: datetime
    """Creation time (macOS st_birthtime or st_ctime)."""

    @classmethod
    def from_path(cls, path: Path) -> "FileInfo":
        """Create FileInfo from a Path object, handling errors gracefully."""
        stat = path.stat()
        return cls(
            path=path.resolve(),
            size=stat.st_size,
            extension=path.suffix.lower(),
            mtime=datetime.fromtimestamp(stat.st_mtime),
            ctime=datetime.fromtimestamp(get_ctime(stat)),
        )


def get_ctime(stat_result: "os.stat_result") -> float:
    """Get creation time from stat result.

    On macOS, st_birthtime is available. On other platforms, fall back to st_ctime.
    """
    return getattr(stat_result, "st_birthtime", stat_result.st_ctime)
