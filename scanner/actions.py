"""Delete actions and export utilities."""

import subprocess
from datetime import datetime
from pathlib import Path

from rich.console import Console

from scanner.classification import FileClassification
from scanner.file_info import FileInfo

console = Console()


def _format_size(size_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def move_to_trash(paths: list[Path]) -> tuple[list[Path], list[tuple[Path, str]]]:
    """Move files to Trash using AppleScript (macOS Finder).

    Returns (succeeded, failed) where failed is a list of (path, error_message).
    """
    succeeded: list[Path] = []
    failed: list[tuple[Path, str]] = []

    for path in paths:
        if not path.exists():
            failed.append((path, "File does not exist"))
            continue

        script = f'tell application "Finder" to delete POSIX file "{path}"'
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0:
                succeeded.append(path)
            else:
                err = result.stderr.strip() or "Unknown Finder error"
                failed.append((path, err))
        except subprocess.TimeoutExpired:
            failed.append((path, "AppleScript timed out"))
        except FileNotFoundError:
            failed.append((path, "osascript not found (macOS only)"))
        except Exception as e:
            failed.append((path, str(e)))

    return succeeded, failed


def export_shell_script(
    classifications: list[FileClassification],
    path_to_info: dict[Path, FileInfo],
    output_path: Path | None = None,
) -> Path:
    """Export a shell script with commented rm commands for manual review.

    If output_path is None, writes to mac-file-scanner-deletions-YYYY-MM-DD.sh
    in the current working directory.
    """
    if output_path is None:
        today = datetime.now().strftime("%Y-%m-%d")
        output_path = Path.cwd() / f"mac-file-scanner-deletions-{today}.sh"

    delete_items = [c for c in classifications if c.decision == "delete"]
    total_size = sum(path_to_info.get(c.path, FileInfo(c.path, 0, "", datetime.now(), datetime.now())).size for c in delete_items)

    lines: list[str] = [
        "#!/bin/bash",
        "# mac-file-scanner deletion script",
        f"# Generated: {datetime.now().isoformat()}",
        f"# Total files: {len(delete_items)}",
        f"# Total size: {_format_size(total_size)}",
        "",
        "# WARNING: Review carefully before uncommenting any rm command.",
        "# Files are commented out for safety.",
        "",
    ]

    for c in delete_items:
        size_info = ""
        info = path_to_info.get(c.path)
        if info:
            size_info = f" | Size: {_format_size(info.size)}"
        lines.append(f"# {c.path}")
        lines.append(f"# Reason: {c.reason}{size_info}")
        lines.append(f"# rm '{c.path}'")
        lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    output_path.chmod(0o755)
    return output_path
