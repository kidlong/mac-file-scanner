"""Rich TUI for viewing and interacting with classification results."""

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from scanner.classification import FileClassification
from scanner.file_info import FileInfo

console = Console()


@dataclass
class DisplayRow:
    """Combined row for display, binding FileInfo + FileClassification."""

    idx: int
    """1-based visible index."""

    file_info: FileInfo
    classification: FileClassification


def _decision_color(decision: str) -> str:
    if decision == "keep":
        return "green"
    if decision == "delete":
        return "red"
    return "yellow"


def _format_size(size_bytes: int) -> str:
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def _build_table(rows: list[DisplayRow], title: str = "Scan Results") -> Table:
    table = Table(
        title=title,
        show_header=True,
        header_style="bold magenta",
        row_styles=["", "dim"],
    )
    table.add_column("#", style="dim", width=4, justify="right")
    table.add_column("Path", min_width=30, no_wrap=True)
    table.add_column("Size", justify="right", width=10)
    table.add_column("Decision", justify="center", width=10)
    table.add_column("Conf", justify="right", width=6)
    table.add_column("Reason", min_width=20)

    for row in rows:
        color = _decision_color(row.classification.decision)
        decision_text = Text(row.classification.decision.upper(), style=f"bold {color}")
        table.add_row(
            str(row.idx),
            str(row.file_info.path),
            _format_size(row.file_info.size),
            decision_text,
            f"{row.classification.confidence:.2f}",
            row.classification.reason,
        )
    return table


def _parse_indices(text: str, max_idx: int) -> list[int]:
    """Parse user index input like '1 3 5' or '10-20' into 0-based indices."""
    selected: set[int] = set()
    parts = text.strip().split()
    for part in parts:
        if "-" in part:
            try:
                start, end = part.split("-", 1)
                s = int(start.strip())
                e = int(end.strip())
                for i in range(s, e + 1):
                    if 1 <= i <= max_idx:
                        selected.add(i - 1)
            except ValueError:
                continue
        else:
            try:
                i = int(part.strip())
                if 1 <= i <= max_idx:
                    selected.add(i - 1)
            except ValueError:
                continue
    return sorted(selected)


def _match_pattern(path: str, pattern: str) -> bool:
    """Case-insensitive glob or substring match."""
    pattern = pattern.lower()
    path_lower = path.lower()
    if fnmatch.fnmatch(path_lower, pattern) or fnmatch.fnmatch(path_lower, f"*{pattern}*"):
        return True
    try:
        if re.search(pattern, path_lower):
            return True
    except re.error:
        pass
    return pattern in path_lower


class ResultTUI:
    """Interactive terminal UI for classification results."""

    def __init__(
        self,
        file_infos: list[FileInfo],
        classifications: list[FileClassification],
    ) -> None:
        if len(file_infos) != len(classifications):
            raise ValueError("file_infos and classifications must have same length")
        self._all_rows = [
            DisplayRow(idx=0, file_info=fi, classification=cl)
            for fi, cl in zip(file_infos, classifications)
        ]
        self._filter_decision: str | None = None
        self._sort_key: str | None = None
        self._search_pattern: str | None = None

    def _visible_rows(self) -> list[DisplayRow]:
        rows = list(self._all_rows)

        if self._filter_decision:
            rows = [r for r in rows if r.classification.decision == self._filter_decision]

        if self._search_pattern:
            rows = [
                r for r in rows if _match_pattern(str(r.file_info.path), self._search_pattern)
            ]

        if self._sort_key == "size":
            rows.sort(key=lambda r: r.file_info.size, reverse=True)
        elif self._sort_key == "confidence":
            rows.sort(key=lambda r: r.classification.confidence, reverse=True)
        elif self._sort_key == "decision":
            order = {"delete": 0, "uncertain": 1, "keep": 2}
            rows.sort(key=lambda r: order.get(r.classification.decision, 3))

        # Re-assign visible indices
        for i, row in enumerate(rows, start=1):
            row.idx = i
        return rows

    def _status_text(self) -> str:
        parts = []
        if self._filter_decision:
            parts.append(f"filter={self._filter_decision}")
        if self._sort_key:
            parts.append(f"sort={self._sort_key}")
        if self._search_pattern:
            parts.append(f"search='{self._search_pattern}'")
        if parts:
            return " | ".join(parts)
        return "showing all"

    def run(self) -> tuple[list[FileClassification], list[FileClassification]]:
        """Run the interactive TUI loop.

        Returns (to_trash, to_export) where each is a list of classifications
        the user has selected for deletion or export.
        """
        to_trash: list[FileClassification] = []
        to_export: list[FileClassification] = []

        while True:
            visible = self._visible_rows()
            console.clear()

            console.print(
                Panel(
                    "[bold]mac-file-scanner[/bold] — Review LLM classifications\n"
                    "[dim]Commands: a=all k=keep d=delete u=uncertain | s size/confidence/decision | /pattern | "
                    "x indices=select delete | e=export | t=trash | q=quit[/dim]"
                )
            )
            console.print(f"[dim]{self._status_text()} — {len(visible)} rows[/dim]\n")

            if visible:
                console.print(_build_table(visible))
            else:
                console.print("[italic yellow]No files match the current filter.[/italic yellow]")

            console.print()
            try:
                cmd = console.input("[bold]> [/bold]").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not cmd:
                continue

            if cmd == "q":
                break

            if cmd == "a":
                self._filter_decision = None
                self._search_pattern = None
                continue

            if cmd == "k":
                self._filter_decision = "keep"
                continue

            if cmd == "d":
                self._filter_decision = "delete"
                continue

            if cmd == "u":
                self._filter_decision = "uncertain"
                continue

            if cmd == "e":
                selected = self._prompt_select(visible, "export")
                to_export.extend(selected)
                if selected:
                    console.print(f"[green]Marked {len(selected)} files for export.[/green]")
                    console.input("[dim]Press Enter to continue...[/dim]")
                continue

            if cmd == "t":
                selected = self._prompt_select(visible, "delete")
                if selected:
                    total_size = sum(
                        r.file_info.size for r in visible if r.classification in selected
                    )
                    console.print(
                        f"\n[yellow]Move {len(selected)} files ({_format_size(total_size)}) to Trash?[/yellow]"
                    )
                    confirm = console.input("Type 'yes' to confirm: ").strip().lower()
                    if confirm == "yes":
                        to_trash.extend(selected)
                        console.print(f"[green]Marked {len(selected)} files for Trash.[/green]")
                    else:
                        console.print("[dim]Cancelled.[/dim]")
                    console.input("[dim]Press Enter to continue...[/dim]")
                continue

            if cmd.startswith("s "):
                key = cmd[2:].strip().lower()
                if key in ("size", "confidence", "decision"):
                    self._sort_key = key
                else:
                    console.print("[red]Sort key must be: size, confidence, decision[/red]")
                    console.input("[dim]Press Enter...[/dim]")
                continue

            if cmd.startswith("/"):
                self._search_pattern = cmd[1:].strip() or None
                continue

            if cmd.startswith("x "):
                indices_str = cmd[2:].strip()
                indices = _parse_indices(indices_str, len(visible))
                if indices:
                    selected = [visible[i].classification for i in indices]
                    total_size = sum(visible[i].file_info.size for i in indices)
                    console.print(
                        f"\n[yellow]Move {len(selected)} files ({_format_size(total_size)}) to Trash?[/yellow]"
                    )
                    confirm = console.input("Type 'yes' to confirm: ").strip().lower()
                    if confirm == "yes":
                        to_trash.extend(selected)
                        console.print(f"[green]Marked {len(selected)} files for Trash.[/green]")
                    else:
                        console.print("[dim]Cancelled.[/dim]")
                    console.input("[dim]Press Enter to continue...[/dim]")
                continue

            console.print(f"[red]Unknown command: {cmd}[/red]")
            console.input("[dim]Press Enter...[/dim]")

        return to_trash, to_export

    def _prompt_select(
        self, visible: list[DisplayRow], action: str
    ) -> list[FileClassification]:
        """Prompt user to select rows by index."""
        txt = console.input(
            f"Select files to {action} (indices, e.g. '1 3 5' or '10-20', or 'all'): "
        ).strip()
        if txt.lower() == "all":
            return [r.classification for r in visible]
        indices = _parse_indices(txt, len(visible))
        return [visible[i].classification for i in indices]
