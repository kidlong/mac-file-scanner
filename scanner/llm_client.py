"""LM Studio API client for batch file classification."""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

from rich.progress import Progress, SpinnerColumn, TextColumn

from scanner.classification import FileClassification
from scanner.file_info import FileInfo

import os

LLM_HOST = os.getenv("NINE_ROUTER_HOST", "localhost:20128")
API_URL = f"http://{LLM_HOST}/v1/chat/completions"
DEFAULT_MODEL = os.getenv("NINE_ROUTER_MODEL", "ocg/kimi-k2.6")
API_KEY = os.getenv("NINE_ROUTER_API_KEY", "not-needed")
REQUEST_TIMEOUT = int(os.getenv("NINE_ROUTER_TIMEOUT", "120"))

SYSTEM_PROMPT = (
    "You are a macOS file system cleanup expert. "
    "Your task is to classify files as 'keep', 'delete', or 'uncertain'.\n"
    "- 'delete': Files that are safe to remove (old downloads, caches, duplicates, installers, logs, temp files).\n"
    "- 'keep': Important user documents, photos, code projects, config files.\n"
    "- 'uncertain': When you cannot confidently decide.\n"
    "Respond ONLY with a JSON array. No markdown, no explanation outside JSON.\n"
    'Format: [{"path": "/absolute/path", "decision": "delete", "reason": "...", "confidence": 0.95}, ...]\n'
    "Confidence must be between 0.0 and 1.0."
)


class LLMError(Exception):
    """Raised when LLM communication or parsing fails."""

    pass


def _build_user_message(file_infos: list[FileInfo]) -> str:
    """Serialize file metadata into a JSON string for the LLM."""
    data = []
    for fi in file_infos:
        data.append(
            {
                "path": str(fi.path),
                "size_bytes": fi.size,
                "extension": fi.extension,
                "modified": fi.mtime.isoformat(),
                "created": fi.ctime.isoformat(),
            }
        )
    return json.dumps(data, indent=2)


def _decode_json(body: str) -> dict:
    """Decode response body, handling SSE data: prefixes and trailing data: [DONE]."""
    body = body.strip()
    # SSE streaming format: lines starting with "data: "
    if body.startswith("data:"):
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                payload = line[5:].strip()
                if payload == "[DONE]":
                    continue
                try:
                    return json.loads(payload)
                except json.JSONDecodeError:
                    continue
        raise LLMError("No valid JSON found in SSE stream")
    # Non-SSE: may have JSON object followed by extra text (e.g. data: [DONE])
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(body)
    if not isinstance(obj, dict):
        raise LLMError(f"Expected JSON object, got {type(obj).__name__}")
    return obj


def _call_llm(messages: list[dict], retrying: bool = False) -> str:
    """Send a chat-completion request to LM Studio and return the content string."""
    payload = {
        "model": DEFAULT_MODEL,
        "messages": messages,
        "temperature": 0.2,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        API_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            body = resp.read().decode("utf-8")
            result = _decode_json(body)
            return str(result["choices"][0]["message"]["content"])
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        raise LLMError(f"9Router HTTP error {e.code}: {body}") from e
    except urllib.error.URLError as e:
        raise LLMError(
            f"9Router not running at {LLM_HOST} — please start 9Router and configure a provider"
        ) from e
    except (KeyError, json.JSONDecodeError) as e:
        raise LLMError(f"Invalid response from 9Router: {e}") from e


def _extract_json(content: str) -> list[dict]:
    """Extract a JSON array from raw LLM text, handling markdown wrappers."""
    content = content.strip()
    # Direct parse attempt
    try:
        parsed = json.loads(content)
        if isinstance(parsed, list):
            return parsed
    except json.JSONDecodeError:
        pass

    # Strip markdown code fences
    cleaned = re.sub(r"^```(?:json)?\s*", "", content)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return parsed
    except json.JSONDecodeError:
        pass

    # Regex fallback: grab the first JSON array
    match = re.search(r"(\[.*\])", content, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

    raise LLMError("Could not extract JSON array from LLM response")


def _parse_classifications(content: str, expected_paths: set[str]) -> list[FileClassification]:
    """Parse LLM response into FileClassification objects."""
    data = _extract_json(content)
    results = []
    for item in data:
        if not isinstance(item, dict):
            continue
        path_str = item.get("path")
        if path_str not in expected_paths:
            continue
        decision = item.get("decision", "uncertain")
        if decision not in ("keep", "delete", "uncertain"):
            decision = "uncertain"
        reason = item.get("reason", "No reason provided")
        try:
            confidence = float(item.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        results.append(
            FileClassification(
                path=Path(path_str),
                decision=decision,
                reason=reason,
                confidence=confidence,
            )
        )
    return results


def classify_files(
    file_infos: list[FileInfo],
    batch_size: int = 50,
    verbose: bool = False,
) -> list[FileClassification]:
    """Classify files in batches using LM Studio.

    Returns a list of FileClassification in the same order as *file_infos*.
    Missing classifications are filled with 'uncertain' decisions.
    """
    if not file_infos:
        return []

    path_to_result: dict[str, FileClassification] = {}

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        transient=not verbose,
    ) as progress:
        total_batches = (len(file_infos) + batch_size - 1) // batch_size
        task = progress.add_task("Classifying files...", total=len(file_infos))

        for batch_idx in range(0, len(file_infos), batch_size):
            batch = file_infos[batch_idx : batch_idx + batch_size]
            batch_paths = {str(fi.path) for fi in batch}
            batch_num = batch_idx // batch_size + 1

            if verbose:
                progress.console.print(
                    f"[dim]Sending batch {batch_num}/{total_batches} ({len(batch)} files) to 9Router..."
                    f" (model: {DEFAULT_MODEL})[/dim]"
                )

            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(batch)},
            ]

            batch_results: list[FileClassification] = []
            error_msg = ""

            try:
                content = _call_llm(messages)
                batch_results = _parse_classifications(content, batch_paths)
            except LLMError as e:
                error_msg = str(e)
                if verbose:
                    progress.console.print(
                        f"[yellow]Batch {batch_num}/{total_batches} failed: {e} — retrying once[/yellow]"
                    )
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            "Your previous response was invalid. "
                            "Respond ONLY with a valid JSON array in the exact format requested. "
                            "No markdown, no explanations."
                        ),
                    }
                )
                try:
                    content = _call_llm(messages, retrying=True)
                    batch_results = _parse_classifications(content, batch_paths)
                except LLMError as e2:
                    error_msg = str(e2)
                    if verbose:
                        progress.console.print(
                            f"[red]Batch {batch_num}/{total_batches} retry failed: {e2}[/red]"
                        )

            # Store results
            for r in batch_results:
                path_to_result[str(r.path)] = r

            # Fallback for missing paths
            for fi in batch:
                p = str(fi.path)
                if p not in path_to_result:
                    path_to_result[p] = FileClassification(
                        path=fi.path,
                        decision="uncertain",
                        reason=f"LLM classification failed: {error_msg}" if error_msg else "No classification returned",
                        confidence=0.0,
                    )

            progress.update(task, advance=len(batch))
            progress.update(
                task,
                description=f"Classifying batch {batch_num}/{total_batches}...",
            )

    # Preserve input order
    return [path_to_result[str(fi.path)] for fi in file_infos]
