"""
Review Engine Module

Core code review engine that orchestrates LLM reasoning over commit changes.

Phase 3: Evidence-based code review with structured output.

Uses Ollama for local LLM inference - no cloud dependency, no API keys required.
Install Ollama: https://ollama.ai/download
"""

import json
from dataclasses import dataclass, field
from typing import Literal, Optional

from .prompt import PromptBuilder, SYSTEM_PROMPT


# Default Ollama configuration
DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_MODEL = "llama3.2:3b"


# Type definitions
Severity = Literal["low", "medium", "high"]
IssueType = Literal["regression", "new_risk", "style", "performance", "security"]


@dataclass
class Evidence:
    """Evidence supporting an issue finding."""
    similarity: Optional[float] = None
    previous_commit: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "similarity": self.similarity,
            "previous_commit": self.previous_commit,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Evidence":
        return cls(
            similarity=data.get("similarity"),
            previous_commit=data.get("previous_commit"),
        )


@dataclass
class Issue:
    """A detected issue in the code review."""
    chunk_id: str
    file_path: str
    severity: Severity
    issue_type: IssueType
    summary: str
    suggestion: str
    evidence: Evidence = field(default_factory=Evidence)

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "file_path": self.file_path,
            "severity": self.severity,
            "issue_type": self.issue_type,
            "summary": self.summary,
            "evidence": self.evidence.to_dict(),
            "suggestion": self.suggestion,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Issue":
        return cls(
            chunk_id=data["chunk_id"],
            file_path=data["file_path"],
            severity=data["severity"],
            issue_type=data["issue_type"],
            summary=data["summary"],
            suggestion=data["suggestion"],
            evidence=Evidence.from_dict(data.get("evidence", {})),
        )


@dataclass
class PositiveChange:
    """A positive change noted in the review."""
    file_path: str
    summary: str

    def to_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PositiveChange":
        return cls(
            file_path=data["file_path"],
            summary=data["summary"],
        )


@dataclass
class ReviewResult:
    """
    Complete code review result.

    This is the main output of the review engine, containing:
    - Overall risk assessment
    - List of detected issues with evidence
    - Positive changes noted
    - Confidence score for the review
    """
    overall_risk: Severity
    issues: list[Issue]
    positive_changes: list[PositiveChange]
    confidence: float
    # Metadata
    commit_sha: Optional[str] = None
    chunks_reviewed: int = 0
    model_used: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "overall_risk": self.overall_risk,
            "issues": [i.to_dict() for i in self.issues],
            "positive_changes": [p.to_dict() for p in self.positive_changes],
            "confidence": self.confidence,
            "metadata": {
                "commit_sha": self.commit_sha,
                "chunks_reviewed": self.chunks_reviewed,
                "model_used": self.model_used,
            }
        }

    def to_json(self, indent: int = 2) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_dict(cls, data: dict, metadata: Optional[dict] = None) -> "ReviewResult":
        """Parse from dictionary (LLM output)."""
        meta = metadata or {}
        return cls(
            overall_risk=data.get("overall_risk", "medium"),
            issues=[Issue.from_dict(i) for i in data.get("issues", [])],
            positive_changes=[
                PositiveChange.from_dict(p)
                for p in data.get("positive_changes", [])
            ],
            confidence=data.get("confidence", 0.5),
            commit_sha=meta.get("commit_sha"),
            chunks_reviewed=meta.get("chunks_reviewed", 0),
            model_used=meta.get("model_used"),
        )

    @classmethod
    def from_json(cls, json_str: str, metadata: Optional[dict] = None) -> "ReviewResult":
        """Parse from JSON string."""
        data = json.loads(json_str)
        return cls.from_dict(data, metadata)

    def has_issues(self) -> bool:
        """Check if any issues were found."""
        return len(self.issues) > 0

    def has_high_severity(self) -> bool:
        """Check if any high-severity issues exist."""
        return any(i.severity == "high" for i in self.issues)

    def get_issues_by_severity(self, severity: Severity) -> list[Issue]:
        """Get issues filtered by severity."""
        return [i for i in self.issues if i.severity == severity]

    def get_issues_by_type(self, issue_type: IssueType) -> list[Issue]:
        """Get issues filtered by type."""
        return [i for i in self.issues if i.issue_type == issue_type]

    def get_regressions(self) -> list[Issue]:
        """Get all regression issues."""
        return self.get_issues_by_type("regression")

    def get_security_issues(self) -> list[Issue]:
        """Get all security issues."""
        return self.get_issues_by_type("security")


class ReviewEngine:
    """
    Code review engine that orchestrates LLM reasoning using Ollama.

    This is the main entry point for Phase 3. It:
    1. Builds prompts from chunks and historical context
    2. Calls Ollama for local LLM inference
    3. Parses and validates the structured output

    No cloud dependency - runs entirely local with Ollama.

    Usage:
        # Basic usage with default model
        engine = ReviewEngine()

        # Custom model
        engine = ReviewEngine(model="codellama:7b")

        # With historical context
        result = engine.review_commit(
            chunks=current_chunks,
            historical_context={"chunk_id": [matches]},
            commit_info={"sha": "abc123", "author": "dev"},
        )

        # Check results
        if result.has_high_severity():
            print("High severity issues found!")

        print(result.to_json())

    Requirements:
        - Ollama installed: https://ollama.ai/download
        - Ollama running: ollama serve
        - Model pulled: ollama pull llama3.2:3b
    """

    def __init__(
        self,
        model: Optional[str] = None,
        temperature: float = 0.0,
        ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
    ):
        """
        Initialize the review engine with Ollama.

        Args:
            model: Ollama model name (default: llama3.2:3b).
            temperature: LLM temperature (lower = more deterministic).
            ollama_base_url: Base URL for Ollama API (default: http://localhost:11434).
        """
        self.model = model or DEFAULT_MODEL
        self.temperature = temperature
        self.ollama_base_url = ollama_base_url

    def _call_ollama(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama API for local LLM inference."""
        import requests

        url = f"{self.ollama_base_url}/api/chat"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": self.temperature,
            },
        }

        try:
            response = requests.post(url, json=payload, timeout=300)
            response.raise_for_status()
        except requests.exceptions.ConnectionError:
            raise RuntimeError(
                "Could not connect to Ollama. Please ensure Ollama is running.\n\n"
                "Quick start:\n"
                "  1. Install: https://ollama.ai/download\n"
                "  2. Start:   ollama serve\n"
                f"  3. Pull:    ollama pull {self.model}\n"
            )
        except requests.exceptions.HTTPError as e:
            if "404" in str(e) or "model" in str(e).lower():
                raise RuntimeError(
                    f"Model '{self.model}' not found. Pull it first:\n\n"
                    f"  ollama pull {self.model}\n"
                )
            raise

        result = response.json()
        return result["message"]["content"]

    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama for LLM inference."""
        return self._call_ollama(system_prompt, user_prompt)

    def _parse_response(
        self,
        response: str,
        metadata: dict,
    ) -> ReviewResult:
        """
        Parse and validate the LLM response.

        Args:
            response: Raw JSON string from LLM.
            metadata: Additional metadata to attach.

        Returns:
            Validated ReviewResult.

        Raises:
            ValueError: If response cannot be parsed.
        """
        try:
            # Parse JSON
            data = json.loads(response)

            # Validate required fields
            if "overall_risk" not in data:
                data["overall_risk"] = "medium"
            if "issues" not in data:
                data["issues"] = []
            if "positive_changes" not in data:
                data["positive_changes"] = []
            if "confidence" not in data:
                data["confidence"] = 0.5

            # Validate severity values
            valid_severities = {"low", "medium", "high"}
            if data["overall_risk"] not in valid_severities:
                data["overall_risk"] = "medium"

            # Validate issue structure
            for issue in data["issues"]:
                if issue.get("severity") not in valid_severities:
                    issue["severity"] = "medium"
                if "evidence" not in issue:
                    issue["evidence"] = {}

            return ReviewResult.from_dict(data, metadata)

        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse LLM response as JSON: {e}")

    def review_commit(
        self,
        chunks: list[dict],
        historical_context: Optional[dict[str, list]] = None,
        commit_info: Optional[dict] = None,
    ) -> ReviewResult:
        """
        Generate a code review for commit chunks.

        Args:
            chunks: List of SemanticChunk dicts from the current commit.
            historical_context: Dict mapping chunk_id to list of historical matches.
            commit_info: Optional commit metadata (sha, author, message).

        Returns:
            ReviewResult with structured review output.
        """
        # Build prompts
        builder = PromptBuilder()
        builder.add_chunks(chunks)

        if historical_context:
            for chunk_id, matches in historical_context.items():
                builder.add_historical_context(chunk_id, matches)

        if commit_info:
            builder.set_commit_info(
                sha=commit_info.get("sha", "unknown"),
                author=commit_info.get("author", "unknown"),
                message=commit_info.get("message"),
            )

        system_prompt, user_prompt = builder.build()

        # Call LLM
        response = self._call_llm(system_prompt, user_prompt)

        # Parse response
        metadata = {
            "commit_sha": commit_info.get("sha") if commit_info else None,
            "chunks_reviewed": len(chunks),
            "model_used": self.model,
        }

        return self._parse_response(response, metadata)

    def review_with_memory(
        self,
        chunks: list[dict],
        retriever,  # ChunkRetriever from memory module
        commit_info: Optional[dict] = None,
        similarity_threshold: float = 0.3,
        top_k: int = 3,
    ) -> ReviewResult:
        """
        Review chunks with automatic historical context retrieval.

        Convenience method that fetches historical context from the
        memory module before generating the review.

        Args:
            chunks: List of SemanticChunk dicts.
            retriever: ChunkRetriever instance from memory module.
            commit_info: Optional commit metadata.
            similarity_threshold: Minimum similarity for historical matches.
            top_k: Number of historical matches per chunk.

        Returns:
            ReviewResult with historical evidence integrated.
        """
        # Build historical context
        historical_context = {}

        for chunk in chunks:
            chunk_id = chunk.get("chunk_id", "")
            if not chunk_id:
                continue

            # Find similar historical chunks
            similar = retriever.find_similar_to_chunk(
                chunk=chunk,
                top_k=top_k,
            )

            # Filter by threshold and convert to dicts
            matches = [
                m.to_dict() if hasattr(m, "to_dict") else m
                for m in similar
                if (m.similarity_score if hasattr(m, "similarity_score")
                    else m.get("similarity_score", 0)) >= similarity_threshold
            ]

            if matches:
                historical_context[chunk_id] = matches

        # Generate review with context
        return self.review_commit(
            chunks=chunks,
            historical_context=historical_context,
            commit_info=commit_info,
        )


def create_engine(
    model: Optional[str] = None,
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL,
) -> ReviewEngine:
    """
    Factory function for creating a ReviewEngine.

    Args:
        model: Ollama model name (default: llama3.2:3b).
        ollama_base_url: Base URL for Ollama API.

    Returns:
        Configured ReviewEngine instance.
    """
    return ReviewEngine(model=model, ollama_base_url=ollama_base_url)
