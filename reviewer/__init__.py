"""
Code Review Engine Module

Phase 3: AI-powered code review reasoning layer.

This module provides:
- Structured review generation from commit chunks
- Historical context integration from RAG memory
- Evidence-based issue detection with severity ratings

Components:
- ReviewEngine: Main entry point for generating reviews
- ReviewResult: Structured output schema
- PromptBuilder: Constructs prompts for LLM reasoning

Usage:
    from reviewer import ReviewEngine

    engine = ReviewEngine()
    result = engine.review_commit(
        chunks=current_chunks,
        historical_context=rag_results,
    )
    print(result.to_json())
"""

from .engine import (
    ReviewEngine,
    ReviewResult,
    Issue,
    PositiveChange,
)

from .prompt import (
    PromptBuilder,
    build_review_prompt,
)

__all__ = [
    "ReviewEngine",
    "ReviewResult",
    "Issue",
    "PositiveChange",
    "PromptBuilder",
    "build_review_prompt",
]
