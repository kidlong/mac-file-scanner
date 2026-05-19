"""Tests for scanner.llm_client."""

from pathlib import Path

import pytest

from scanner.classification import FileClassification
from scanner.llm_client import _extract_json, _parse_classifications


class TestExtractJson:
    def test_direct_array(self) -> None:
        data = '[{"path": "/a", "decision": "delete"}]'
        result = _extract_json(data)
        assert isinstance(result, list)
        assert result[0]["path"] == "/a"

    def test_markdown_code_fence(self) -> None:
        data = '```json\n[{"path": "/a", "decision": "delete"}]\n```'
        result = _extract_json(data)
        assert result[0]["path"] == "/a"

    def test_text_with_embedded_array(self) -> None:
        data = 'Here is the result: [{"path": "/a", "decision": "delete"}] ok?'
        result = _extract_json(data)
        assert result[0]["path"] == "/a"

    def test_invalid_json_raises(self) -> None:
        from scanner.llm_client import LLMError

        with pytest.raises(LLMError):
            _extract_json("not json at all")


class TestParseClassifications:
    def test_valid_response(self) -> None:
        content = '[{"path": "/a", "decision": "delete", "reason": "old", "confidence": 0.9}]'
        expected = {"/a"}
        result = _parse_classifications(content, expected)
        assert len(result) == 1
        assert result[0].path == Path("/a")
        assert result[0].decision == "delete"
        assert result[0].confidence == 0.9

    def test_skips_unknown_paths(self) -> None:
        content = '[{"path": "/a", "decision": "delete"}, {"path": "/z", "decision": "keep"}]'
        result = _parse_classifications(content, {"/a"})
        assert len(result) == 1
        assert result[0].path == Path("/a")

    def test_invalid_decision_defaults_to_uncertain(self) -> None:
        content = '[{"path": "/a", "decision": "nope", "reason": "x", "confidence": 0.5}]'
        result = _parse_classifications(content, {"/a"})
        assert result[0].decision == "uncertain"

    def test_missing_confidence_defaults_to_zero(self) -> None:
        content = '[{"path": "/a", "decision": "keep", "reason": "x"}]'
        result = _parse_classifications(content, {"/a"})
        assert result[0].confidence == 0.0
