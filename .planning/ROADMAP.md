# mac-file-scanner Roadmap

**Generated:** 2026-04-14
**Based on:** REQUIREMENTS.md (v1, 31 requirements) + research/SUMMARY.md

## Phase Overview

| Phase | Name | Goal | Requirements Covered | Success Criteria |
|-------|------|------|---------------------|------------------|
| 1 | Core Scanner | 2/2 | Complete    | 2026-04-15 |
| 2 | LM Studio Integration | API client, batch analyzer, LLM classification | LLM-01..07, SCAN-06 | 5 |
| 3 | Rich TUI | Interactive table, color-coded results, filtering, sorting, progress | TUI-01..08 | 5 |
| 4 | Delete Actions + Export | Move to trash, shell export | DEL-01..05, EXPT-01..02 | 5 |

**Total:** 31 v1 requirements across 4 phases

---

## Phase 1: Core Scanner

**Goal:** CLI entry point with file system scanning, metadata collection, system blacklist, and dry-run enforcement.

**Plans:** 2/2 plans complete

Plans:
- [x] 01-01-PLAN.md -- Scanner foundation: FileInfo dataclass, ProtectedPath blacklist, scan_path generator
- [x] 01-02-PLAN.md -- CLI wiring: Typer scan command with --batch-size, --verbose, --force flags

### Requirements Covered

| ID | Requirement |
|----|-------------|
| CLI-01 | User can specify scan path via CLI argument (`scan <path>`) |
| CLI-02 | User can specify batch size via `--batch-size` flag (default: 50) |
| CLI-03 | User can enable verbose output via `--verbose` flag |
| CLI-04 | Tool exits gracefully with clear error if LM Studio is unreachable at `localhost:1234` |
| PROT-01 | Blacklist enforced: `/System`, `/bin`, `/sbin`, `/usr`, `/var`, `/tmp` are always protected |
| PROT-02 | User home blacklist: `~/Library`, `~/System` are protected by default |
| PROT-03 | User can override blacklist with `--force` flag (with prominent warning) |
| PROT-04 | Protected path attempt produces amber warning, does not halt scan |
| SCAN-01 | Tool recursively walks specified directory using `pathlib` / `os.scandir` |
| SCAN-02 | Collected metadata per file: absolute path, size (bytes), extension, last modified, created date |
| SCAN-03 | Files are streamed to analyzer in batches (configurable batch size, default 50) |
| SCAN-04 | Permission errors on restricted directories are logged at debug level, not fatal |
| SCAN-05 | Symlinks are detected and skipped to prevent loops (do not follow symlinks) |

### Success Criteria

1. `mac-file-scanner scan ~/Downloads --verbose` recursively scans ~/Downloads and prints per-directory file counts in real time
2. Metadata (path, size, extension, mtime, ctime) is correctly collected for every non-symlink file
3. Scanning `/System` or `~/Library` triggers an amber warning and skips the path without halting
4. `mac-file-scanner scan / --force` overrides blacklist and scans system directories after prominent warning
5. Symlinks are never followed; cyclic symlink directories (e.g., ~/Library/Containers) do not cause hangs

**Status:** ✅ COMPLETE (2026-04-15)

---

## Phase 2: LM Studio Integration

**Goal:** Connect to local LLM via LM Studio, classify files in batches, handle JSON parsing failures gracefully.

### Requirements Covered

| ID | Requirement |
|----|-------------|
| SCAN-06 | Progress bar shows scan progress (directories scanned, files found) |
| LLM-01 | API client connects to `http://localhost:1234/v1/chat/completions` (OpenAI-compatible) |
| LLM-02 | API key set to `"not-needed"` (LM Studio doesn't require auth) |
| LLM-03 | System prompt defines role as "macOS file system expert" with classification criteria |
| LLM-04 | Each batch request includes file metadata array in user message |
| LLM-05 | LLM response parsed as JSON: `[{path, decision: "keep"|"delete"|"uncertain", reason, confidence: 0.0-1.0}]` |
| LLM-06 | Non-JSON responses are logged as errors and the batch is retried once |
| LLM-07 | Connection errors trigger graceful exit with user-friendly message |

### Success Criteria

1. With LM Studio running and a model loaded, batches of ~30 files are sent and classified without token overflow errors
2. Non-JSON responses (e.g., reasoning model `<think>` blocks) are recovered via `jsonrepair` fallback or retry, not silently dropped
3. When `localhost:1234` is unreachable, the tool exits with message "LM Studio not running at localhost:1234 — please start LM Studio and load a model"
4. Progress bar updates as each batch completes: "Classifying batch 3/12..."
5. LLM confidence scores are returned in 0.0–1.0 range with a reason string for each file

**Status:** PENDING

---

## Phase 3: Rich TUI

**Goal:** Interactive terminal UI with color-coded results, filtering, sorting, and confirmation dialogs.

### Requirements Covered

| ID | Requirement |
|----|-------------|
| TUI-01 | Rich TUI launches after scan + classification completes |
| TUI-02 | Files displayed in Rich table: Path, Size, Decision, Confidence, Reason |
| TUI-03 | Decision column color-coded: green=keep, red=delete, amber=uncertain |
| TUI-04 | User can filter table by decision (show all / keep only / delete only / uncertain only) |
| TUI-05 | User can sort table by column (size, decision, confidence) |
| TUI-06 | User can search/filter table by path pattern |
| TUI-07 | Confirmation prompt before any delete action: shows file count and total size |
| TUI-08 | Progress bar during batch LLM classification (batches processed / total) |

### Success Criteria

1. After classification, a Rich table renders with all 5 columns; color coding is visible in terminal (green/red/amber)
2. Typing `d` in the TUI filters to show only files classified as "delete"
3. Clicking the "Size" column header re-sorts the table by size descending
4. Typing a path pattern (e.g., `*.mp4`) filters rows to matching paths
5. Selecting 3 files for deletion and pressing `D` shows confirmation: "Delete 3 files (1.2 GB)?"

**Status:** PENDING

---

## Phase 4: Delete Actions + Export

**Goal:** Allow users to act on LLM findings — move files to Trash or export a shell script for manual review.

### Requirements Covered

| ID | Requirement |
|----|-------------|
| DEL-01 | Delete action moves file(s) to Trash (using `trash` CLI or `osascript`), not permanent delete |
| DEL-02 | User can select individual files for deletion in TUI |
| DEL-03 | User can select multiple files (range select) for batch deletion |
| DEL-04 | After deletion, table updates to reflect remaining files |
| DEL-05 | Deletion summary shown: files deleted, space freed |
| EXPT-01 | User can export deletable file list to shell script (`rm` commands commented out for safety) |
| EXPT-02 | Export includes file paths, sizes, and LLM reasons for each file |

### Success Criteria

1. Selecting a file and pressing `D` moves it to Trash (recoverable via Finder)
2. Range-selecting files 10–20 and pressing `D` shows "Delete 11 files (3.4 GB)?"
3. After deletion, the TUI table updates to remove the deleted files with no restart required
4. Typing `export` generates `mac-file-scanner-deletions-YYYY-MM-DD.sh` with commented `rm` commands
5. Export script header lists total files, total size, and each file's LLM reason in comments

**Status:** PENDING

---

## Coverage Summary

| Phase | Requirements | Success Criteria |
|-------|-------------|-----------------|
| Phase 1 | 13 | 5 |
| Phase 2 | 8 | 5 |
| Phase 3 | 8 | 5 |
| Phase 4 | 7 | 5 |
| **Total** | **31** | **20** |

**v1 requirements → phases: 31/31 (100%)**
