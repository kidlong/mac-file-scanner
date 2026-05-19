# mac-file-scanner

macOS CLI tool that scans directories and uses **9Router AI** to identify safe-to-delete files.

## Requirements

- macOS (uses Finder AppleScript for Trash)
- Python >= 3.11
- [9Router](https://github.com/decolua/9router) running locally

## Install

```bash
pip install -e .
```

Or run directly:
```bash
python -m scanner <path>
```

## Setup 9Router

1. Install and start 9Router:
```bash
npm install -g 9router
9router
```
2. Open dashboard at `http://localhost:20128` and connect a provider (e.g., OpenCode Free).
3. Default model: `oc/nemotron-3-super-free`. Override via env if needed.

## Usage

```bash
# Scan a directory
mac-file-scanner scan ~/Downloads --verbose

# Use a specific model via 9Router
NINE_ROUTER_MODEL="glm/glm-5.1" mac-file-scanner scan ~/Downloads

# Override protected paths (DANGEROUS)
mac-file-scanner scan /System --force
```

### CLI Options

| Option | Description |
|--------|-------------|
| `PATH` | Directory to scan |
| `--batch-size, -b` | Files per AI batch (default: 50) |
| `--verbose, -v` | Print progress and metadata |
| `--force, -f` | Override blacklist and scan system dirs |

### Interactive TUI Commands

After AI classification, an interactive table opens:

| Key | Action |
|-----|--------|
| `a` | Show all files |
| `k` | Show only "keep" |
| `d` | Show only "delete" |
| `u` | Show only "uncertain" |
| `s size` / `s confidence` / `s decision` | Sort column |
| `/pattern` | Filter by path pattern |
| `x 1 3 5` | Select files by index to delete |
| `t` | Trash selected files (requires confirmation) |
| `e` | Export deletion script |
| `q` | Quit |

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `NINE_ROUTER_HOST` | `localhost:20128` | 9Router endpoint host |
| `NINE_ROUTER_MODEL` | `oc/nemotron-3-super-free` | Model to use |
| `NINE_ROUTER_API_KEY` | `not-needed` | API key if required |

## Safety

- **Protected paths** are skipped by default: `/System`, `/bin`, `/sbin`, `/usr`, `/var`, `/tmp`, `~/Library`, `~/System`
- Use `--force` to override (prominent warning shown)
- Delete actions move files to **macOS Trash** (recoverable), never `rm`
- Export generates a `.sh` script with commented-out `rm` commands for manual review

## Project Structure

```
scanner/
  cli.py           # Typer CLI entry point
  scanner.py       # Recursive filesystem scanner
  file_info.py     # File metadata dataclass
  protected_paths.py # System path blacklist
  llm_client.py    # 9Router API client
  classification.py # AI result dataclass
  tui.py           # Rich interactive table
  actions.py       # Trash + shell export
```

## License

MIT
