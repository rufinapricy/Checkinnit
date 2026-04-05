"""
AI Code Reviewer - Diff Analyzer Module

Phase 1: Local commit diff extraction and parsing.
Phase 1.5: Enhanced metadata for RAG (chunk IDs, normalization, risk hints).
No LLM logic - pure Git analysis only.
"""

from .get_diff import CommitDiffExtractor
from .parser import (
    ChunkType,
    DiffParser,
    RISK_KEYWORDS,
    SemanticChunk,
    compute_chunk_id,
    detect_risk_tags,
    normalize_diff_content,
)

__all__ = [
    "CommitDiffExtractor",
    "DiffParser",
    "ChunkType",
    "SemanticChunk",
    "compute_chunk_id",
    "normalize_diff_content",
    "detect_risk_tags",
    "RISK_KEYWORDS",
]
