"""File classification result dataclass."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FileClassification:
    """Immutable classification result for a single file."""

    path: Path
    """Absolute path to the file."""

    decision: str
    """One of: 'keep', 'delete', 'uncertain'."""

    reason: str
    """Human-readable explanation for the decision."""

    confidence: float
    """Confidence score between 0.0 and 1.0."""

    def __post_init__(self) -> None:
        """Validate decision and confidence values."""
        if self.decision not in ("keep", "delete", "uncertain"):
            raise ValueError(f"Invalid decision: {self.decision!r}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be in [0.0, 1.0], got {self.confidence}")
