"""
Test: Vertex AI with Codestral

Tests the review engine with GCP Vertex AI and Mistral Codestral.

Usage:
    python examples/test_bedrock.py

Prerequisites:
    - Google Cloud credentials available (via gcloud auth login or service account)
    - Vertex AI API enabled in your project
    - Set GOOGLE_CLOUD_PROJECT environment variable
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from reviewer import ReviewEngine


def main():
    print("Testing Vertex AI with Codestral...")
    print()

    # Get project ID from environment or use hardcoded value
    import os
    project_id = os.environ.get("GOOGLE_CLOUD_PROJECT", "project-7ddc8c2a-bd48-424b-871")

    engine = ReviewEngine(
        provider="vertex",
        model="codestral-2",
        vertex_project_id=project_id,
        vertex_region="us-central1"  # Codestral-2 available in us-central1
    )

    print(f"Provider: {engine.provider}")
    print(f"Model: {engine.model}")
    print()

    # Single small test chunk
    chunks = [
        {
            "chunk_id": "test_001",
            "file_path": "app.py",
            "chunk_type": "addition",
            "content": "+    query = f\"SELECT * FROM users WHERE id = '{id}'\"",
            "normalized_content": "query = f\"SELECT * FROM users WHERE id = '{id}'\"",
            "risk_tags": ["security"],
            "line_start": 10,
            "line_end": 10,
        }
    ]

    commit_info = {
        "sha": "abc123",
        "author": "dev",
        "message": "Add query"
    }

    print("Sending review request to Vertex AI (Codestral-2)...")
    print()

    result = engine.review_commit(
        chunks=chunks,
        historical_context={},
        commit_info=commit_info
    )

    print("=" * 60)
    print("REVIEW RESULT")
    print("=" * 60)
    print(f"Overall Risk: {result.overall_risk}")
    print(f"Confidence: {result.confidence:.2f}")
    print(f"Chunks Reviewed: {result.chunks_reviewed}")
    print(f"Model: {result.model_used}")
    print()

    print(f"Issues Found: {len(result.issues)}")
    for i, issue in enumerate(result.issues, 1):
        print(f"  [{i}] {issue.severity.upper()}: {issue.issue_type}")
        print(f"      File: {issue.file_path}")
        print(f"      Summary: {issue.summary}")
        print(f"      Suggestion: {issue.suggestion}")
        print()

    if result.positive_changes:
        print(f"Positive Changes: {len(result.positive_changes)}")
        for change in result.positive_changes:
            print(f"  - {change.file_path}: {change.summary}")

    print()
    print("=" * 60)
    print("TEST PASSED!" if result.issues else "Review complete (no issues found)")
    print("=" * 60)


if __name__ == "__main__":
    main()
