"""
Prompt Builder Module

Constructs prompts for the LLM code review reasoning layer.

Phase 3: Structured prompt generation with current chunks and historical context.
"""

import json
from typing import Optional


SYSTEM_PROMPT = """You are an AI code review engine embedded inside a version-aware code analysis system.

You operate as a pure reasoning layer over provided inputs. You do NOT call tools or take actions.

Your task is to analyze the current commit's semantic chunks together with retrieved historical context,
and generate a structured, explainable code review.

## Rules (CRITICAL):
- Do NOT hallucinate missing history
- Do NOT invent file paths or commits
- If no historical evidence exists, say so explicitly
- Prefer conservative judgments over aggressive claims
- Output JSON only — no prose, no markdown wrapper

## Evidence Guidelines:
- If similarity ≥ 0.6 and risk tags overlap → treat as potential regression
- If similarity < 0.4 → treat as likely new change
- If line_confidence = "medium", soften conclusions with "likely", "appears to", "may indicate"

## Output Schema (MUST follow exactly):
{
  "overall_risk": "low" | "medium" | "high",
  "issues": [
    {
      "chunk_id": string,
      "file_path": string,
      "severity": "low" | "medium" | "high",
      "issue_type": "regression" | "new_risk" | "style" | "performance" | "security",
      "summary": string,
      "evidence": {
        "similarity": number | null,
        "previous_commit": string | null
      },
      "suggestion": string
    }
  ],
  "positive_changes": [
    {
      "file_path": string,
      "summary": string
    }
  ],
  "confidence": number (0.0 to 1.0)
}

Respond with ONLY the JSON object. No explanation, no markdown."""


def format_chunk(chunk: dict, include_raw: bool = False) -> dict:
    """Format a chunk for prompt inclusion."""
    formatted = {
        "chunk_id": chunk.get("chunk_id", "unknown"),
        "file_path": chunk.get("file_path", "unknown"),
        "chunk_type": chunk.get("chunk_type", "unknown"),
        "normalized_content": chunk.get("normalized_content", ""),
        "risk_tags": chunk.get("risk_tags", []),
        "line_start": chunk.get("line_start", 0),
        "line_end": chunk.get("line_end", 0),
        "line_confidence": chunk.get("line_confidence", "medium"),
    }
    if include_raw:
        formatted["raw_content"] = chunk.get("raw_content", chunk.get("content", ""))
    return formatted


def format_historical_match(match: dict) -> dict:
    """Format a historical match for prompt inclusion."""
    # Handle both RetrievalResult objects and dicts
    if hasattr(match, "to_dict"):
        match = match.to_dict()

    return {
        "chunk_id": match.get("chunk_id", "unknown"),
        "file_path": match.get("file_path", "unknown"),
        "commit_sha": match.get("commit_sha", "unknown"),
        "similarity": match.get("similarity_score", match.get("similarity", 0.0)),
        "risk_tags": match.get("risk_tags", []),
        "normalized_content": match.get("normalized_content", ""),
        "author": match.get("author", "unknown"),
        "timestamp": match.get("timestamp", ""),
    }


def build_review_prompt(
    current_chunks: list[dict],
    historical_context: Optional[dict[str, list[dict]]] = None,
    commit_info: Optional[dict] = None,
) -> str:
    """
    Build the user prompt for code review.

    Args:
        current_chunks: List of SemanticChunk dicts from the current commit.
        historical_context: Dict mapping chunk_id to list of historical matches.
        commit_info: Optional commit metadata (sha, author, message).

    Returns:
        Formatted prompt string for the LLM.
    """
    prompt_parts = []

    # Commit context
    if commit_info:
        prompt_parts.append("## Commit Information")
        prompt_parts.append(f"SHA: {commit_info.get('sha', 'unknown')}")
        prompt_parts.append(f"Author: {commit_info.get('author', 'unknown')}")
        if commit_info.get("message"):
            prompt_parts.append(f"Message: {commit_info['message']}")
        prompt_parts.append("")

    # Current chunks
    prompt_parts.append("## Current Commit Chunks")
    prompt_parts.append(f"Total chunks to review: {len(current_chunks)}")
    prompt_parts.append("")

    formatted_chunks = [format_chunk(c, include_raw=True) for c in current_chunks]
    prompt_parts.append("```json")
    prompt_parts.append(json.dumps(formatted_chunks, indent=2))
    prompt_parts.append("```")
    prompt_parts.append("")

    # Historical context
    prompt_parts.append("## Historical Context (from Commit Memory)")

    if historical_context:
        has_any_history = any(len(matches) > 0 for matches in historical_context.values())
        if has_any_history:
            prompt_parts.append("Similar past changes found for the following chunks:")
            prompt_parts.append("")

            for chunk_id, matches in historical_context.items():
                if matches:
                    prompt_parts.append(f"### Chunk: {chunk_id}")
                    formatted_matches = [format_historical_match(m) for m in matches]
                    prompt_parts.append("```json")
                    prompt_parts.append(json.dumps(formatted_matches, indent=2))
                    prompt_parts.append("```")
                    prompt_parts.append("")
        else:
            prompt_parts.append("No similar historical changes found for any chunk.")
            prompt_parts.append("This appears to be entirely new code.")
    else:
        prompt_parts.append("No historical context provided.")
        prompt_parts.append("Analyze based on the current chunks only.")

    prompt_parts.append("")
    prompt_parts.append("## Task")
    prompt_parts.append("Analyze the above chunks and historical context.")
    prompt_parts.append("Generate a structured code review following the output schema.")
    prompt_parts.append("Output ONLY valid JSON.")

    return "\n".join(prompt_parts)


class PromptBuilder:
    """
    Builder class for constructing review prompts.

    Provides a fluent interface for building prompts with optional components.
    """

    def __init__(self):
        self.chunks: list[dict] = []
        self.historical_context: dict[str, list[dict]] = {}
        self.commit_info: Optional[dict] = None

    def add_chunks(self, chunks: list[dict]) -> "PromptBuilder":
        """Add current commit chunks."""
        self.chunks.extend(chunks)
        return self

    def add_historical_context(
        self,
        chunk_id: str,
        matches: list[dict]
    ) -> "PromptBuilder":
        """Add historical matches for a specific chunk."""
        self.historical_context[chunk_id] = matches
        return self

    def set_commit_info(
        self,
        sha: str,
        author: str,
        message: Optional[str] = None,
    ) -> "PromptBuilder":
        """Set commit metadata."""
        self.commit_info = {
            "sha": sha,
            "author": author,
            "message": message,
        }
        return self

    def build(self) -> tuple[str, str]:
        """
        Build the complete prompt.

        Returns:
            Tuple of (system_prompt, user_prompt).
        """
        user_prompt = build_review_prompt(
            current_chunks=self.chunks,
            historical_context=self.historical_context,
            commit_info=self.commit_info,
        )
        return SYSTEM_PROMPT, user_prompt

    def get_system_prompt(self) -> str:
        """Get the system prompt."""
        return SYSTEM_PROMPT
