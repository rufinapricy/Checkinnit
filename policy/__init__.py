"""
Policy Module

Phase 5: Deterministic trust logic for merge decisions.

This module provides:
- Merge decision logic (PASS / WARN / FAIL)
- Confidence calibration based on evidence quality
- Human override handling
- Explainable, testable decision outcomes

All decisions are:
- Deterministic (same input = same output)
- Explainable (clear reasons for every decision)
- Testable (no external dependencies)

NO LLM CALLS ARE MADE IN THIS MODULE.
Policy > AI. Human control > autonomy.

Usage:
    from policy import evaluate_merge, MergeDecision

    # Evaluate a review result
    gate_result = evaluate_merge(review_result, chunks, historical_context)

    if gate_result.decision == MergeDecision.FAIL:
        print(f"Merge blocked: {gate_result.reason}")
        for issue in gate_result.blocking_issues:
            print(f"  - {issue.file_path}: {issue.summary}")

    # Check for overrides
    from policy import detect_override, PRContext
    context = PRContext(labels=["ai-override-approved"], comments=[], author="dev")
    override = detect_override(context)
"""

from .types import (
    MergeDecision,
    OverrideReason,
    FailureReason,
    WarnReason,
    BlockingIssue,
    OverrideInfo,
    GateResult,
)

from .confidence import (
    ConfidenceCalibrator,
    CalibrationFactors,
    CalibrationResult,
    calibrate_confidence,
)

from .gates import (
    MergeGate,
    evaluate_merge,
)

from .overrides import (
    OverrideDetector,
    PRContext,
    detect_override,
    detect_override_from_labels_and_comments,
    OVERRIDE_LABEL,
    ADMIN_OVERRIDE_LABEL,
)

__all__ = [
    # Types
    "MergeDecision",
    "OverrideReason",
    "FailureReason",
    "WarnReason",
    "BlockingIssue",
    "OverrideInfo",
    "GateResult",
    # Confidence
    "ConfidenceCalibrator",
    "CalibrationFactors",
    "CalibrationResult",
    "calibrate_confidence",
    # Gates
    "MergeGate",
    "evaluate_merge",
    # Overrides
    "OverrideDetector",
    "PRContext",
    "detect_override",
    "detect_override_from_labels_and_comments",
    "OVERRIDE_LABEL",
    "ADMIN_OVERRIDE_LABEL",
]
