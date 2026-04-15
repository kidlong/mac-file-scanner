"""mac-file-scanner: Scan directories and identify deletable files via LM Studio."""

from scanner.file_info import FileInfo
from scanner.protected_paths import is_protected, ProtectedPath
from scanner.scanner import ScanError, scan_path

__all__ = ["app", "FileInfo", "is_protected", "ProtectedPath", "scan_path", "ScanError"]


def __getattr__(name: str):
    """Lazy-load 'app' to avoid circular import."""
    if name == "app":
        from scanner.cli import app

        return app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
