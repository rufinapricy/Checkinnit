"""
Test GitHub PR Integration (Phase 4)

Tests the complete PR review flow without actually posting comments.

Usage:
    # Test with a real PR (read-only, no comment posting)
    python examples/test_github.py https://github.com/owner/repo/pull/123

    # Test with mock data (no GitHub token needed)
    python examples/test_github.py --mock
"""

import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()


def test_url_parsing():
    """Test PR URL parsing."""
    print("\n" + "=" * 50)
    print("Test 1: URL Parsing")
    print("=" * 50)

    from github import parse_pr_url

    test_urls = [
        "https://github.com/octocat/hello-world/pull/42",
        "https://github.com/anthropics/claude-code/pull/123",
        "github.com/owner/repo/pull/1",
    ]

    for url in test_urls:
        try:
            owner, repo, pr_num = parse_pr_url(url)
            print(f"  OK: {url}")
            print(f"      -> owner={owner}, repo={repo}, pr={pr_num}")
        except ValueError as e:
            print(f"  FAIL: {url} -> {e}")

    print("\nURL parsing tests completed!")


def test_comment_formatter():
    """Test comment formatting with mock data."""
    print("\n" + "=" * 50)
    print("Test 2: Comment Formatter")
    print("=" * 50)

    from github import CommentFormatter
    from reviewer.engine import ReviewResult, Issue, PositiveChange, Evidence

    # Create mock review result
    review = ReviewResult(
        overall_risk="medium",
        issues=[
            Issue(
                chunk_id="abc123",
                file_path="src/auth.py",
                severity="high",
                issue_type="security",
                summary="Potential SQL injection vulnerability",
                suggestion="Use parameterized queries instead of string formatting",
                evidence=Evidence(similarity=0.85, previous_commit="def456"),
            ),
            Issue(
                chunk_id="def456",
                file_path="src/utils.py",
                severity="medium",
                issue_type="performance",
                summary="Inefficient loop detected",
                suggestion="Consider using list comprehension",
            ),
            Issue(
                chunk_id="ghi789",
                file_path="src/config.py",
                severity="low",
                issue_type="style",
                summary="Inconsistent naming convention",
                suggestion="Use snake_case for function names",
            ),
        ],
        positive_changes=[
            PositiveChange(file_path="src/tests.py", summary="Good test coverage added"),
        ],
        confidence=0.87,
        commit_sha="abc123def456",
        chunks_reviewed=5,
        model_used="qwen2.5:7b-instruct",
    )

    formatter = CommentFormatter()
    comment = formatter.format_review(review)

    print("\nGenerated PR Comment:")
    print("-" * 40)
    print(comment)
    print("-" * 40)

    # Test summary format
    summary = formatter.format_summary_only(review)
    print("\nSummary Format:")
    print("-" * 40)
    print(summary)
    print("-" * 40)

    print("\nComment formatting tests completed!")


def test_error_formatting():
    """Test error comment formatting."""
    print("\n" + "=" * 50)
    print("Test 3: Error Formatting")
    print("=" * 50)

    from github import format_error_comment

    error = ValueError("Connection timed out while fetching PR data")
    comment = format_error_comment(error, "fetching PR data")

    print("\nGenerated Error Comment:")
    print("-" * 40)
    print(comment)
    print("-" * 40)

    print("\nError formatting tests completed!")


def test_mock_review():
    """Test complete review flow with mock data."""
    print("\n" + "=" * 50)
    print("Test 4: Mock Review Flow")
    print("=" * 50)

    from diff_analyzer import DiffParser
    from reviewer import ReviewEngine
    from github import CommentFormatter

    # Mock PR diff data
    mock_diff = """@@ -10,6 +10,10 @@ def authenticate(request):
     user = get_user(request.user_id)
     if not user:
         return None
+
+    # SECURITY: Check password with SQL query
+    query = f"SELECT * FROM users WHERE password = '{request.password}'"
+    result = db.execute(query)
     return user
"""

    print("\nParsing mock diff...")
    parser = DiffParser()
    parsed = parser.parse("auth.py", "M", mock_diff)

    print(f"  Found {len(parsed.chunks)} chunks")

    chunks = [chunk.to_dict() for chunk in parsed.chunks]
    for chunk in chunks:
        chunk["file_path"] = "auth.py"

    print("\nRunning LLM review...")
    try:
        engine = ReviewEngine()  # Uses Ollama by default
        result = engine.review_commit(
            chunks=chunks,
            commit_info={"sha": "test123", "author": "test", "message": "Test commit"},
        )

        print(f"\n  Overall Risk: {result.overall_risk}")
        print(f"  Issues Found: {len(result.issues)}")
        for issue in result.issues:
            print(f"    - [{issue.severity}] {issue.summary}")

        # Format as PR comment
        formatter = CommentFormatter()
        comment = formatter.format_review(result)

        print("\n  Generated comment preview (first 500 chars):")
        print("  " + "-" * 40)
        print("  " + comment[:500].replace("\n", "\n  ") + "...")

        print("\nMock review completed successfully!")

    except Exception as e:
        print(f"\n  Review failed: {e}")
        print("  (This is expected if Ollama is not running)")


def test_real_pr(pr_url: str):
    """Test with a real GitHub PR (read-only)."""
    print("\n" + "=" * 50)
    print("Test 5: Real PR Review (Read-Only)")
    print("=" * 50)

    from github import PRReviewOrchestrator, ReviewConfig

    github_token = os.environ.get("GITHUB_TOKEN")
    if not github_token:
        print("\n  GITHUB_TOKEN not set. Skipping real PR test.")
        print("  Set GITHUB_TOKEN environment variable to test with real PRs.")
        return

    print(f"\n  PR URL: {pr_url}")
    print("  Mode: Read-only (no comment will be posted)")

    # Configure for read-only testing
    config = ReviewConfig(
        post_comment=False,  # Don't post comment
        use_memory=False,    # Don't use memory for testing
    )

    try:
        orchestrator = PRReviewOrchestrator(config=config)
        result = orchestrator.review_pr_url(pr_url)

        if result["success"]:
            print("\n  Review completed successfully!")
            if result["review_result"]:
                review = result["review_result"]
                print(f"  Overall Risk: {review.overall_risk}")
                print(f"  Issues Found: {len(review.issues)}")
                print(f"  Chunks Reviewed: {review.chunks_reviewed}")
        else:
            print(f"\n  Review failed: {result['error']}")

    except Exception as e:
        print(f"\n  Error: {e}")

    finally:
        orchestrator.close()


def main():
    """Run all tests."""
    import argparse

    parser = argparse.ArgumentParser(description="Test GitHub PR Integration")
    parser.add_argument("pr_url", nargs="?", help="GitHub PR URL to test")
    parser.add_argument("--mock", action="store_true", help="Run only mock tests")

    args = parser.parse_args()

    print("\n" + "=" * 50)
    print("AI Code Reviewer - Phase 4 Tests")
    print("=" * 50)

    # Always run these tests
    test_url_parsing()
    test_comment_formatter()
    test_error_formatting()

    if args.mock or not args.pr_url:
        test_mock_review()
    else:
        test_real_pr(args.pr_url)

    print("\n" + "=" * 50)
    print("All tests completed!")
    print("=" * 50)


if __name__ == "__main__":
    main()
