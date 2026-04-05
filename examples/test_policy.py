"""
Test Policy Module (Phase 5)

Tests deterministic policy logic without requiring GitHub API calls.
All tests use mock review JSON data.

Usage:
    python examples/test_policy.py
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def test_merge_decision_types():
    """Test MergeDecision enum behavior."""
    print("\n" + "=" * 50)
    print("Test 1: MergeDecision Types")
    print("=" * 50)

    from policy import MergeDecision

    # Test enum values
    assert MergeDecision.PASS.value == "pass"
    assert MergeDecision.WARN.value == "warn"
    assert MergeDecision.FAIL.value == "fail"

    # Test blocking property
    assert not MergeDecision.PASS.is_blocking
    assert not MergeDecision.WARN.is_blocking
    assert MergeDecision.FAIL.is_blocking

    # Test string representation
    assert str(MergeDecision.PASS) == "PASS"
    assert str(MergeDecision.FAIL) == "FAIL"

    print("  PASS: MergeDecision types work correctly")


def test_confidence_calibration():
    """Test confidence calibration logic."""
    print("\n" + "=" * 50)
    print("Test 2: Confidence Calibration")
    print("=" * 50)

    from policy import calibrate_confidence

    # Test 1: Base confidence with no adjustments
    result = calibrate_confidence(
        base_confidence=0.9,
        issues=[],
        chunks=[],
        historical_context={},
    )
    print(f"  Base 0.9, no issues: {result.calibrated_confidence:.2f}")
    assert result.calibrated_confidence <= 0.9  # May be penalized for no context

    # Test 2: Confidence with high similarity evidence
    issues_with_evidence = [
        {
            "severity": "high",
            "issue_type": "security",
            "evidence": {"similarity": 0.85, "previous_commit": "abc123"},
        }
    ]
    result = calibrate_confidence(
        base_confidence=0.8,
        issues=issues_with_evidence,
        chunks=[{"line_confidence": "high"}],
        historical_context={"chunk1": []},
    )
    print(f"  Base 0.8, high similarity: {result.calibrated_confidence:.2f}")

    # Test 3: Confidence with low similarity
    issues_low_sim = [
        {
            "severity": "medium",
            "issue_type": "style",
            "evidence": {"similarity": 0.3},
        }
    ]
    result = calibrate_confidence(
        base_confidence=0.8,
        issues=issues_low_sim,
        chunks=[],
        historical_context={},
    )
    print(f"  Base 0.8, low similarity: {result.calibrated_confidence:.2f}")
    assert result.calibrated_confidence < 0.8  # Should be penalized

    # Test 4: Confidence with medium line confidence
    result = calibrate_confidence(
        base_confidence=0.9,
        issues=[],
        chunks=[
            {"line_confidence": "medium"},
            {"line_confidence": "medium"},
            {"line_confidence": "high"},
        ],
        historical_context={},
    )
    print(f"  Base 0.9, medium line conf: {result.calibrated_confidence:.2f}")

    print("  PASS: Confidence calibration works correctly")


def test_security_regression_fail():
    """Test: Security regression should FAIL."""
    print("\n" + "=" * 50)
    print("Test 3: Security Regression -> FAIL")
    print("=" * 50)

    from policy import evaluate_merge, MergeDecision

    # Mock review with security regression
    # Note: High confidence + high similarity + security = FAIL
    review_result = {
        "overall_risk": "high",
        "confidence": 0.95,  # High base confidence
        "issues": [
            {
                "chunk_id": "sec_001",
                "file_path": "auth/login.py",
                "severity": "high",
                "issue_type": "security",
                "summary": "SQL injection vulnerability similar to CVE-2024-1234",
                "evidence": {
                    "similarity": 0.85,
                    "previous_commit": "abc123def",
                },
                "suggestion": "Use parameterized queries",
            }
        ],
        "positive_changes": [],
    }

    # Provide chunks with high line confidence and historical context
    chunks = [{"chunk_id": "sec_001", "line_confidence": "high", "risk_tags": ["security"]}]
    historical_context = {"sec_001": [{"similarity": 0.85}]}

    result = evaluate_merge(review_result, chunks=chunks, historical_context=historical_context)

    print(f"  Decision: {result.decision}")
    print(f"  Reason: {result.reason}")
    print(f"  Confidence: {result.confidence_used:.2f}")
    print(f"  Blocking issues: {len(result.blocking_issues)}")

    assert result.decision == MergeDecision.FAIL, f"Expected FAIL, got {result.decision}"
    assert len(result.blocking_issues) > 0
    assert result.blocking_issues[0].issue_type == "security"

    print("  PASS: Security regression correctly results in FAIL")


def test_low_confidence_warn():
    """Test: Low confidence should WARN."""
    print("\n" + "=" * 50)
    print("Test 4: Low Confidence -> WARN")
    print("=" * 50)

    from policy import evaluate_merge, MergeDecision

    # Mock review with low confidence
    review_result = {
        "overall_risk": "medium",
        "confidence": 0.5,  # Low confidence
        "issues": [
            {
                "chunk_id": "style_001",
                "file_path": "utils.py",
                "severity": "low",
                "issue_type": "style",
                "summary": "Inconsistent naming",
                "evidence": {},
                "suggestion": "Use snake_case",
            }
        ],
        "positive_changes": [],
    }

    result = evaluate_merge(review_result)

    print(f"  Decision: {result.decision}")
    print(f"  Reason: {result.reason}")
    print(f"  Original confidence: {result.original_confidence:.2f}")
    print(f"  Calibrated confidence: {result.confidence_used:.2f}")

    assert result.decision == MergeDecision.WARN, f"Expected WARN, got {result.decision}"

    print("  PASS: Low confidence correctly results in WARN")


def test_clean_pr_pass():
    """Test: Clean PR should PASS."""
    print("\n" + "=" * 50)
    print("Test 5: Clean PR -> PASS")
    print("=" * 50)

    from policy import evaluate_merge, MergeDecision

    # Mock clean review
    review_result = {
        "overall_risk": "low",
        "confidence": 0.95,
        "issues": [],
        "positive_changes": [
            {"file_path": "tests/test_auth.py", "summary": "Added unit tests"},
        ],
    }

    result = evaluate_merge(review_result)

    print(f"  Decision: {result.decision}")
    print(f"  Reason: {result.reason}")
    print(f"  Confidence: {result.confidence_used:.2f}")

    assert result.decision == MergeDecision.PASS, f"Expected PASS, got {result.decision}"
    assert len(result.blocking_issues) == 0

    print("  PASS: Clean PR correctly results in PASS")


def test_override_fail_to_warn():
    """Test: Override should downgrade FAIL to WARN."""
    print("\n" + "=" * 50)
    print("Test 6: Override FAIL -> WARN")
    print("=" * 50)

    from policy import evaluate_merge, MergeDecision, OverrideInfo, OverrideReason

    # Mock review that would FAIL (high confidence, high similarity, security)
    review_result = {
        "overall_risk": "high",
        "confidence": 0.95,  # High base confidence
        "issues": [
            {
                "chunk_id": "sec_002",
                "file_path": "api/endpoint.py",
                "severity": "high",
                "issue_type": "security",
                "summary": "Potential XSS vulnerability",
                "evidence": {
                    "similarity": 0.80,
                    "previous_commit": "xyz789",
                },
                "suggestion": "Sanitize user input",
            }
        ],
        "positive_changes": [],
    }

    # Provide proper context to ensure high calibrated confidence
    chunks = [{"chunk_id": "sec_002", "line_confidence": "high", "risk_tags": ["security"]}]
    historical_context = {"sec_002": [{"similarity": 0.80}]}

    # First, verify it would FAIL without override
    result_no_override = evaluate_merge(review_result, chunks=chunks, historical_context=historical_context)
    print(f"  Without override: {result_no_override.decision}")
    print(f"  Confidence: {result_no_override.confidence_used:.2f}")

    # Now apply override
    override = OverrideInfo(
        reason=OverrideReason.LABEL_APPROVED,
        approved_by="admin",
    )

    result_with_override = evaluate_merge(
        review_result, chunks=chunks, historical_context=historical_context, override_info=override
    )

    print(f"  With override: {result_with_override.decision}")
    print(f"  Override applied: {result_with_override.override_applied}")
    print(f"  Override reason: {result_with_override.override_info.reason}")

    assert result_no_override.decision == MergeDecision.FAIL, f"Expected FAIL, got {result_no_override.decision}"
    assert result_with_override.decision == MergeDecision.WARN
    assert result_with_override.override_applied

    print("  PASS: Override correctly downgrades FAIL to WARN")


def test_override_detection():
    """Test: Override detection from labels and comments."""
    print("\n" + "=" * 50)
    print("Test 7: Override Detection")
    print("=" * 50)

    from policy import detect_override_from_labels_and_comments, OverrideReason

    # Test 1: Label override
    override = detect_override_from_labels_and_comments(
        labels=["ai-override-approved", "bug"],
        comments=[],
    )
    assert override is not None
    assert override.reason == OverrideReason.LABEL_APPROVED
    print("  Label override detected: OK")

    # Test 2: Comment override
    override = detect_override_from_labels_and_comments(
        labels=[],
        comments=[
            {
                "body": "/ai-approve false positive",
                "user": "developer",
                "created_at": "2024-01-15T10:00:00Z",
            }
        ],
    )
    assert override is not None
    assert override.reason == OverrideReason.FALSE_POSITIVE
    assert override.approved_by == "developer"
    print("  Comment override detected: OK")

    # Test 3: No override
    override = detect_override_from_labels_and_comments(
        labels=["enhancement"],
        comments=[{"body": "LGTM", "user": "reviewer", "created_at": ""}],
    )
    assert override is None
    print("  No override when not present: OK")

    print("  PASS: Override detection works correctly")


def test_gate_result_formatting():
    """Test: GateResult formatting for PR comment."""
    print("\n" + "=" * 50)
    print("Test 8: GateResult Formatting")
    print("=" * 50)

    from policy import evaluate_merge

    # Mock review
    review_result = {
        "overall_risk": "medium",
        "confidence": 0.75,
        "issues": [
            {
                "chunk_id": "perf_001",
                "file_path": "services/data.py",
                "severity": "medium",
                "issue_type": "performance",
                "summary": "N+1 query detected",
                "evidence": {},
                "suggestion": "Use batch query",
            }
        ],
        "positive_changes": [],
    }

    result = evaluate_merge(review_result)
    formatted = result.format_for_comment()

    print("  Formatted comment preview:")
    print("-" * 40)
    for line in formatted.split("\n")[:10]:
        print(f"  {line}")
    print("-" * 40)

    assert "Merge Decision" in formatted
    assert "Confidence" in formatted

    print("  PASS: GateResult formatting works correctly")


def test_non_security_high_severity_warn():
    """Test: Non-security high severity should WARN, not FAIL."""
    print("\n" + "=" * 50)
    print("Test 9: Non-Security High Severity -> WARN")
    print("=" * 50)

    from policy import evaluate_merge, MergeDecision, WarnReason

    # Mock review with high severity performance issue (not security)
    review_result = {
        "overall_risk": "high",
        "confidence": 0.8,
        "issues": [
            {
                "chunk_id": "perf_002",
                "file_path": "services/heavy.py",
                "severity": "high",
                "issue_type": "performance",  # Not security
                "summary": "O(n^2) algorithm in hot path",
                "evidence": {},
                "suggestion": "Optimize algorithm",
            }
        ],
        "positive_changes": [],
    }

    result = evaluate_merge(review_result)

    print(f"  Decision: {result.decision}")
    print(f"  Reason: {result.reason}")
    print(f"  Warn reasons: {[str(r) for r in result.warn_reasons]}")

    # Should WARN, not FAIL (because it's not security)
    assert result.decision == MergeDecision.WARN, f"Expected WARN, got {result.decision}"
    assert WarnReason.NON_SECURITY_HIGH in result.warn_reasons

    print("  PASS: Non-security high severity correctly results in WARN")


def test_determinism():
    """Test: Same input always produces same output."""
    print("\n" + "=" * 50)
    print("Test 10: Determinism Check")
    print("=" * 50)

    from policy import evaluate_merge

    review_result = {
        "overall_risk": "medium",
        "confidence": 0.75,
        "issues": [
            {
                "chunk_id": "test_001",
                "file_path": "app.py",
                "severity": "medium",
                "issue_type": "style",
                "summary": "Long function",
                "evidence": {"similarity": 0.5},
                "suggestion": "Refactor",
            }
        ],
        "positive_changes": [],
    }

    # Run multiple times
    results = [evaluate_merge(review_result) for _ in range(5)]

    # Check all results are identical
    first = results[0]
    for i, result in enumerate(results[1:], 2):
        assert result.decision == first.decision, f"Run {i} decision differs"
        assert result.confidence_used == first.confidence_used, f"Run {i} confidence differs"
        assert result.reason == first.reason, f"Run {i} reason differs"

    print(f"  Ran 5 times, all produced: {first.decision}")
    print("  PASS: Policy decisions are deterministic")


def main():
    """Run all tests."""
    print("\n" + "=" * 50)
    print("AI Code Reviewer - Phase 5 Policy Tests")
    print("=" * 50)

    tests = [
        test_merge_decision_types,
        test_confidence_calibration,
        test_security_regression_fail,
        test_low_confidence_warn,
        test_clean_pr_pass,
        test_override_fail_to_warn,
        test_override_detection,
        test_gate_result_formatting,
        test_non_security_high_severity_warn,
        test_determinism,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"  FAILED: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {e}")
            failed += 1

    print("\n" + "=" * 50)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 50)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
