"""Typer CLI entry point for mac-file-scanner."""

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from scanner import FileInfo, is_protected, scan_path
from scanner.scanner import ScanError

app = typer.Typer(
    name="mac-file-scanner",
    help="Scan directories and identify deletable files using LM Studio.",
    add_completion=False,
)

console = Console()


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="Directory to scan.")],
    batch_size: Annotated[int, typer.Option("--batch-size", "-b", help="Number of files per batch for LLM analysis. Default: 50.")] = 50,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Print verbose progress output.")] = False,
    force: Annotated[bool, typer.Option("--force", "-f", help="Override blacklist protection and scan system directories. DANGEROUS!")] = False,
) -> None:
    """Scan a directory and classify files using LM Studio.

    This command scans the specified directory recursively, collecting file metadata.
    File classification against LM Studio happens in Phase 2.
    Currently runs in DRY-RUN mode (no LLM calls are made).
    """
    dry_run_mode = True  # Phase 1: dry-run by default

    if verbose:
        console.print(f"[bold]mac-file-scanner[/bold] (dry-run mode: {dry_run_mode})")
        console.print(f"Scanning: {path}")

    # Validate path exists
    if not path.exists():
        console.print(f"[red]Error:[/red] Path does not exist: {path}", err=True)
        raise typer.Exit(code=1)

    if not path.is_dir():
        console.print(f"[red]Error:[/red] Not a directory: {path}", err=True)
        raise typer.Exit(code=1)

    # CLI-04: Graceful check for LM Studio availability
    # This check is informational in Phase 1 — the actual LM Studio connection
    # happens in Phase 2. We print the expected behavior.
    lm_host = "localhost:1234"
    if verbose:
        console.print(f"[dim]LM Studio endpoint: {lm_host} (checked in Phase 2)[/dim]")

    # DRY-RUN banner
    if dry_run_mode:
        console.print("[yellow]DRY-RUN MODE:[/yellow] No files will be analyzed or deleted.")

    # Print force warning
    if force:
        if _is_protected_path(path):
            console.print(
                "[bold yellow]WARNING:[/bold yellow] --force is active. "
                "You are scanning protected system directories. This is dangerous!"
            )

    try:
        file_infos, warnings = scan_path(
            path,
            force=force,
            verbose=verbose,
        )
    except ScanError as e:
        console.print(f"[red]Scan error:[/red] {e}", err=True)
        raise typer.Exit(code=1)

    # Print any warnings (amber/yellow)
    for warning in warnings:
        console.print(f"[yellow]Warning:[/yellow] {warning}")

    # Summary output
    _print_scan_summary(file_infos, batch_size, verbose)

    if dry_run_mode:
        console.print("\n[dim]Phase 1 complete. Run with LM Studio (Phase 2) for actual file classification.[/dim]")


def _is_protected_path(path: Path) -> bool:
    """Check if path is protected (helper for CLI warning)."""
    return is_protected(path.resolve())


def _print_scan_summary(file_infos: list[FileInfo], batch_size: int, verbose: bool) -> None:
    """Print scan summary."""
    total_files = len(file_infos)
    total_size = sum(f.size for f in file_infos)
    batch_count = (total_files + batch_size - 1) // batch_size if total_files > 0 else 0

    console.print(f"\n[bold]Scan Summary[/bold]")
    console.print(f"  Files found:   {total_files:,}")
    console.print(f"  Total size:    {_format_size(total_size)}")
    console.print(f"  Batch size:    {batch_size}")
    console.print(f"  Batches:       {batch_count}")

    if verbose and total_files > 0:
        # Extension breakdown
        ext_counts: dict[str, int] = {}
        for fi in file_infos:
            ext = fi.extension or "(no ext)"
            ext_counts[ext] = ext_counts.get(ext, 0) + 1

        console.print("\n[bold]Top Extensions[/bold]")
        for ext, count in sorted(ext_counts.items(), key=lambda x: -x[1])[:10]:
            console.print(f"  {ext}: {count}")


def _format_size(size_bytes: int) -> str:
    """Format bytes as human-readable string."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


if __name__ == "__main__":
    app()
