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
    batch_size: Annotated[
        int,
        typer.Option("--batch-size", "-b", help="Number of files per batch for LLM analysis. Default: 50."),
    ] = 50,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Print verbose progress output.")] = False,
    force: Annotated[
        bool,
        typer.Option("--force", "-f", help="Override blacklist protection and scan system directories. DANGEROUS!"),
    ] = False,
) -> None:
    """Scan a directory and classify files using LM Studio."""
    if verbose:
        console.print("[bold]mac-file-scanner[/bold]")
        console.print(f"Scanning: {path}")

    # Validate path exists
    if not path.exists():
        console.print(f"[red]Error:[/red] Path does not exist: {path}", err=True)
        raise typer.Exit(code=1)

    if not path.is_dir():
        console.print(f"[red]Error:[/red] Not a directory: {path}", err=True)
        raise typer.Exit(code=1)

    if verbose:
        console.print("[dim]9Router endpoint: localhost:20128[/dim]")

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

    if not file_infos:
        console.print("[yellow]No files found to classify.[/yellow]")
        raise typer.Exit(code=0)

    # Summary output
    _print_scan_summary(file_infos, batch_size, verbose)

    # Phase 2: LLM Classification
    from scanner.llm_client import LLMError, classify_files

    try:
        classifications = classify_files(
            file_infos,
            batch_size=batch_size,
            verbose=verbose,
        )
    except LLMError as e:
        console.print(f"[red]LLM Error:[/red] {e}", err=True)
        raise typer.Exit(code=1)

    # Phase 3 + 4: TUI + Actions
    from scanner.actions import export_shell_script, move_to_trash
    from scanner.tui import ResultTUI

    tui = ResultTUI(file_infos, classifications)
    to_trash, to_export = tui.run()

    # Execute trash actions
    if to_trash:
        trash_paths = [c.path for c in to_trash]
        succeeded, failed = move_to_trash(trash_paths)
        if succeeded:
            console.print(f"[green]Moved {len(succeeded)} file(s) to Trash.[/green]")
        if failed:
            console.print(f"[red]Failed to move {len(failed)} file(s):[/red]")
            for p, err in failed:
                console.print(f"  [red]- {p}: {err}[/red]")

    # Execute export actions
    if to_export:
        path_to_info = {fi.path: fi for fi in file_infos}
        script_path = export_shell_script(to_export, path_to_info)
        console.print(f"[green]Exported deletion script to:[/green] {script_path}")

    console.print("\n[dim]Done.[/dim]")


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
