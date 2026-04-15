"""Core file system scanner using os.scandir recursively."""

from pathlib import Path
import os
import stat as stat_module
import structlog

from scanner.file_info import FileInfo
from scanner.protected_paths import is_protected, ProtectedPath

log = structlog.get_logger()


class ScanError(Exception):
    """Raised when a scan operation fails."""

    pass


def scan_path(
    root: Path,
    *,
    force: bool = False,
    verbose: bool = False,
) -> tuple[list[FileInfo], list[str]]:
    """Recursively scan a directory and return (file_infos, warnings).

    Args:
        root: Root directory to scan.
        force: If True, override blacklist and scan protected paths.
        verbose: If True, print per-directory progress.

    Returns:
        A tuple of (list of FileInfo, list of warning messages).

    Raises:
        ScanError: If root is not a valid directory.

    This generator:
    - Skips symlinks to prevent loops
    - Logs permission errors at debug level, continues scanning
    - Skips protected paths unless force=True
    - Tracks visited directories by inode to prevent cycles
    """
    if not root.is_dir():
        raise ScanError(f"Not a directory: {root}")

    root_resolved = root.resolve()

    # Check blacklist unless forced
    warnings: list[str] = []
    if is_protected(root_resolved) and not force:
        warnings.append(f"Protected path {root_resolved} skipped. Use --force to override.")
        log.debug("protected_path_skipped", path=str(root_resolved))
        return [], warnings

    if force and is_protected(root_resolved):
        warnings.append(
            f"WARNING: Scanning protected path {root_resolved} with --force. This is dangerous!"
        )
        log.warning("forced_scan_of_protected_path", path=str(root_resolved))

    file_infos: list[FileInfo] = []
    visited_inodes: set[tuple[int, int]] = set()  # (device, inode) pairs

    def _scan_dir(dir_path: Path, depth: int = 0) -> None:
        """Recursively scan a directory using os.scandir."""
        try:
            entries = list(os.scandir(dir_path))
        except PermissionError as e:
            log.debug("permission_denied", path=str(dir_path), error=str(e))
            return
        except OSError as e:
            log.debug("os_error_scandir", path=str(dir_path), error=str(e))
            return

        for entry in entries:
            try:
                # Skip symlinks to prevent loops (Pitfall 1)
                if entry.is_symlink():
                    log.debug("symlink_skipped", path=entry.path)
                    continue

                # Track visited directories by inode to prevent cycles
                entry_stat = entry.stat(follow_symlinks=False)
                inode_key = (entry_stat.st_dev, entry_stat.st_ino)
                if inode_key in visited_inodes:
                    log.debug("cycle_detected", path=entry.path)
                    continue
                visited_inodes.add(inode_key)

                if entry.is_dir(follow_symlinks=False):
                    # Check if this subdirectory is protected
                    subdir_path = Path(entry.path)
                    if is_protected(subdir_path):
                        if force:
                            warnings.append(f"WARNING: Scanning protected subdirectory: {subdir_path}")
                            log.warning("forced_scan_of_protected_subdir", path=str(subdir_path))
                        else:
                            warnings.append(f"Protected subdirectory skipped: {subdir_path}")
                            log.debug("protected_subdir_skipped", path=str(subdir_path))
                            continue  # Skip this subdirectory without recursing

                    if verbose and depth == 0:
                        print(f"Scanning: {entry.name}/")

                    _scan_dir(subdir_path, depth + 1)
                elif entry.is_file(follow_symlinks=False):
                    # Skip symlinks (already handled above)
                    file_path = Path(entry.path)
                    try:
                        file_info = FileInfo.from_path(file_path)
                        file_infos.append(file_info)
                    except PermissionError:
                        # SCAN-04: Permission errors logged at debug, not fatal
                        log.debug("file_permission_denied", path=str(file_path))
                    except OSError as e:
                        log.debug("file_os_error", path=str(file_path), error=str(e))

            except PermissionError as e:
                log.debug("entry_permission_error", path=entry.path, error=str(e))
            except OSError as e:
                log.debug("entry_os_error", path=entry.path, error=str(e))

    _scan_dir(root_resolved)
    return file_infos, warnings
