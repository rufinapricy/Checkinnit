"""
Test: Phase 3 Code Review Engine

Tests the complete Phase 3 workflow:
1. Build prompts from chunks and historical context
2. Call LLM for reasoning
3. Parse structured review output

Prerequisites:
    pip install -r requirements.txt
    Add OPENAI_API_KEY to .env file

Usage:
    python examples/test_reviewer.py
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Load environment variables
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

from reviewer import ReviewEngine, ReviewResult
from reviewer.prompt import PromptBuilder, build_review_prompt


# =============================================================================
# Test Data
# =============================================================================

# Current commit chunks (simulating Phase 1 output)
CURRENT_CHUNKS = [
    {
        "chunk_id": "current_auth_001",
        "file_path": "auth/login.py",
        "chunk_type": "modification",
        "content": "-    password = request.json['password']\n---\n+    password = request.form.get('password', '')",
        "normalized_content": "password = request.form.get('password', '')",
        "risk_tags": ["security", "injection"],
        "line_start": 42,
        "line_end": 42,
        "line_confidence": "medium",
    },
    {
        "chunk_id": "current_db_001",
        "file_path": "database/queries.py",
        "chunk_type": "addition",
        "content": "+    query = f\"SELECT * FROM users WHERE name = '{name}'\"",
        "normalized_content": "query = f\"SELECT * FROM users WHERE name = '{name}'\"",
        "risk_tags": ["injection", "security"],
        "line_start": 88,
        "line_end": 88,
        "line_confidence": "high",
    },
    {
        "chunk_id": "current_util_001",
        "file_path": "utils/helpers.py",
        "chunk_type": "addition",
        "content": "+def format_date(dt):\n+    return dt.strftime('%Y-%m-%d')",
        "normalized_content": "def format_date(dt):\n    return dt.strftime('%Y-%m-%d')",
        "risk_tags": [],
        "line_start": 15,
        "line_end": 16,
        "line_confidence": "high",
    },
]

# Historical context (simulating Phase 2 RAG output)
HISTORICAL_CONTEXT = {
    "current_auth_001": [
        {
            "chunk_id": "hist_auth_001",
            "file_path": "auth/login.py",
            "commit_sha": "a1b2c3d4",
            "similarity_score": 0.72,
            "risk_tags": ["security", "injection"],
            "normalized_content": "password = request.json.get('password', '')",
            "author": "Alice Developer",
            "timestamp": "2024-11-15T10:30:00",
        },
    ],
    "current_db_001": [
        {
            "chunk_id": "hist_db_001",
            "file_path": "database/queries.py",
            "commit_sha": "e5f6g7h8",
            "similarity_score": 0.85,
            "risk_tags": ["injection"],
            "normalized_content": "query = f\"DELETE FROM logs WHERE id = '{log_id}'\"",
            "author": "Bob Engineer",
            "timestamp": "2024-10-20T14:45:00",
        },
        {
            "chunk_id": "hist_db_002",
            "file_path": "database/old_queries.py",
            "commit_sha": "i9j0k1l2",
            "similarity_score": 0.68,
            "risk_tags": ["injection", "security"],
            "normalized_content": "cursor.execute(f\"UPDATE users SET status = '{status}'\")",
            "author": "Charlie Admin",
            "timestamp": "2024-09-05T09:15:00",
        },
    ],
}

COMMIT_INFO = {
    "sha": "abc123def456",
    "author": "New Developer",
    "message": "Update auth and add date formatting utility",
}


# =============================================================================
# Tests
# =============================================================================

def test_prompt_building():
    """Test: Prompt construction from chunks and history."""
    print("\n" + "=" * 60)
    print("TEST 1: Prompt Building")
    print("=" * 60)

    # Build prompt
    system_prompt, user_prompt = PromptBuilder() \
        .add_chunks(CURRENT_CHUNKS) \
        .add_historical_context("current_auth_001", HISTORICAL_CONTEXT["current_auth_001"]) \
        .add_historical_context("current_db_001", HISTORICAL_CONTEXT["current_db_001"]) \
        .set_commit_info(**COMMIT_INFO) \
        .build()

    print("\n--- System Prompt (first 500 chars) ---")
    print(system_prompt[:500] + "...")

    print("\n--- User Prompt (first 1000 chars) ---")
    print(user_prompt[:1000] + "...")

    print(f"\nSystem prompt length: {len(system_prompt)} chars")
    print(f"User prompt length: {len(user_prompt)} chars")

    return True


def test_review_engine():
    """Test: Full review engine with LLM call."""
    print("\n" + "=" * 60)
    print("TEST 2: Review Engine (LLM Call)")
    print("=" * 60)

    try:
        # Using Gemini by default (set GEMINI_API_KEY in .env)
        # For OpenAI: ReviewEngine(provider="openai")
        engine = ReviewEngine()

        print(f"\nUsing provider: {engine.provider}")
        print(f"Model: {engine.model}")
        print("\nGenerating review...")
        result = engine.review_commit(
            chunks=CURRENT_CHUNKS,
            historical_context=HISTORICAL_CONTEXT,
            commit_info=COMMIT_INFO,
        )

        print("\n--- Review Result ---")
        print(f"Overall Risk: {result.overall_risk}")
        print(f"Confidence: {result.confidence:.2f}")
        print(f"Chunks Reviewed: {result.chunks_reviewed}")
        print(f"Model Used: {result.model_used}")

        print(f"\nIssues Found: {len(result.issues)}")
        for i, issue in enumerate(result.issues, 1):
            print(f"\n  [{i}] {issue.severity.upper()}: {issue.issue_type}")
            print(f"      File: {issue.file_path}")
            print(f"      Chunk: {issue.chunk_id}")
            print(f"      Summary: {issue.summary}")
            if issue.evidence.similarity:
                print(f"      Evidence: {issue.evidence.similarity:.2f} similarity to {issue.evidence.previous_commit}")
            print(f"      Suggestion: {issue.suggestion}")

        print(f"\nPositive Changes: {len(result.positive_changes)}")
        for change in result.positive_changes:
            print(f"  - {change.file_path}: {change.summary}")

        # Validate structure
        print("\n--- Validation ---")
        print(f"Has issues: {result.has_issues()}")
        print(f"Has high severity: {result.has_high_severity()}")
        print(f"Security issues: {len(result.get_security_issues())}")
        print(f"Regressions: {len(result.get_regressions())}")

        return True

    except ValueError as e:
        print(f"\nError: {e}")
        print("Make sure GEMINI_API_KEY is set in .env file")
        print("(Or use provider='openai' with OPENAI_API_KEY)")
        return False
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        return False


def test_json_serialization():
    """Test: Result serialization and parsing."""
    print("\n" + "=" * 60)
    print("TEST 3: JSON Serialization")
    print("=" * 60)

    # Create a mock result
    from reviewer.engine import Issue, Evidence, PositiveChange

    result = ReviewResult(
        overall_risk="medium",
        issues=[
            Issue(
                chunk_id="test_001",
                file_path="test.py",
                severity="high",
                issue_type="security",
                summary="SQL injection vulnerability",
                suggestion="Use parameterized queries",
                evidence=Evidence(similarity=0.85, previous_commit="abc123"),
            ),
        ],
        positive_changes=[
            PositiveChange(
                file_path="utils.py",
                summary="Added helpful utility function",
            ),
        ],
        confidence=0.78,
        commit_sha="def456",
        chunks_reviewed=3,
        model_used="gpt-4o-mini",
    )

    # Serialize
    json_str = result.to_json()
    print("\n--- Serialized JSON ---")
    print(json_str)

    # Parse back
    parsed = json.loads(json_str)
    print("\n--- Parsed Structure ---")
    print(f"Overall risk: {parsed['overall_risk']}")
    print(f"Issue count: {len(parsed['issues'])}")
    print(f"Positive changes: {len(parsed['positive_changes'])}")

    return True


def test_offline_prompt():
    """Test: Generate prompt without LLM call (for inspection)."""
    print("\n" + "=" * 60)
    print("TEST 4: Offline Prompt Generation")
    print("=" * 60)

    prompt = build_review_prompt(
        current_chunks=CURRENT_CHUNKS,
        historical_context=HISTORICAL_CONTEXT,
        commit_info=COMMIT_INFO,
    )

    # Save to file for inspection (use utf-8 encoding for special chars)
    output_path = Path(__file__).parent.parent / "examples" / "sample_prompt.txt"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("=== SYSTEM PROMPT ===\n\n")
        f.write(PromptBuilder().get_system_prompt())
        f.write("\n\n=== USER PROMPT ===\n\n")
        f.write(prompt)

    print(f"\nFull prompt saved to: {output_path}")
    print(f"Total prompt length: {len(prompt)} chars")

    return True


# =============================================================================
# Main
# =============================================================================

def main():
    """Run all tests."""
    print("\n" + "=" * 60)
    print("PHASE 3: CODE REVIEW ENGINE TESTS")
    print("=" * 60)

    tests = [
        ("Prompt Building", test_prompt_building),
        ("JSON Serialization", test_json_serialization),
        ("Offline Prompt", test_offline_prompt),
        ("Review Engine (LLM)", test_review_engine),
    ]

    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed, None))
        except Exception as e:
            results.append((name, False, str(e)))

    # Summary
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, p, _ in results if p)
    total = len(results)

    for name, p, error in results:
        status = "PASS" if p else "FAIL"
        print(f"  {status}: {name}")
        if error:
            print(f"         Error: {error}")

    print(f"\nTotal: {passed}/{total} tests passed")

    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
