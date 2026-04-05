"""
Merge Gates Module

Deterministic policy logic for merge decisions.

All decisions are:
- Deterministic (same input = same output)
- Explainable (clear reasons for every decision)
- Testable (no external dependencies)

NO LLM CALLS ARE MADE IN THIS MODULE.
"""

import logging
from typing import Optional

from .types import (
    MergeDecision,
    GateResult,
    BlockingIssue,
    FailureReason,
    WarnReason,
    OverrideInfo,
)
from .confidence import calibrate_confidence, CalibrationResult

logger = logging.getLogger(__name__)


class MergeGate:
    """
    Evaluates merge decisions based on deterministic policy rules.

    Decision Rules:

    FAIL (Block merge) when ANY of:
    - severity == "high" AND issue_type == "security" AND
      evidence.similarity >= 0.6 AND calibrated_confidence >= 0.7
    - Repeated regression pattern detected

    WARN when ANY of:
    - overall_risk == "medium"
    - confidence < 0.7
    - Non-security high severity issues

    PASS when ALL of:
    - overall_risk == "low"
    - No high severity issues
    - confidence >= 0.8
    """

    # Policy thresholds
    CONFIDENCE_WARN_THRESHOLD = 0.7
    CONFIDENCE_PASS_THRESHOLD = 0.8
    SIMILARITY_BLOCK_THRESHOLD = 0.6
    CONFIDENCE_BLOCK_THRESHOLD = 0.7

    def evaluate(
        self,
        review_result,
        chunks: Optional[list[dict]] = None,
        historical_context: Optional[dict] = None,
        override_info: Optional[OverrideInfo] = None,
    ) -> GateResult:
        """
        Evaluate merge decision for a review result.

        Args:
            review_result: ReviewResult from Phase 3.
            chunks: Optional list of chunks reviewed.
            historical_context: Optional historical context.
            override_info: Optional override if human approved.

        Returns:
            GateResult with decision and explanation.
        """
        # Convert review result to dict if needed
        if hasattr(review_result, "to_dict"):
            review_dict = review_result.to_dict()
        else:
            review_dict = review_result

        # Extract data
        overall_risk = review_dict.get("overall_risk", "medium")
        issues = review_dict.get("issues", [])
        raw_confidence = review_dict.get("confidence", 0.5)

        # Calibrate confidence
        calibration = calibrate_confidence(
            base_confidence=raw_confidence,
            issues=issues,
            chunks=chunks,
            historical_context=historical_context,
        )
        calibrated_confidence = calibration.calibrated_confidence

        logger.debug(
            f"Confidence calibration: {raw_confidence:.2f} -> {calibrated_confidence:.2f}"
        )

        # Evaluate blocking issues
        blocking_issues = []
        fail_reasons = []
        warn_reasons = []

        # Check each issue against FAIL criteria
        for issue in issues:
            blocking_issue = self._check_blocking_criteria(
                issue, calibrated_confidence
            )
            if blocking_issue:
                blocking_issues.append(blocking_issue)
                if blocking_issue.failure_reason not in fail_reasons:
                    fail_reasons.append(blocking_issue.failure_reason)

        # Check for WARN criteria
        warn_reasons = self._check_warn_criteria(
            overall_risk=overall_risk,
            issues=issues,
            calibrated_confidence=calibrated_confidence,
            has_blocking=len(blocking_issues) > 0,
        )

        # Determine decision
        decision, reason = self._make_decision(
            overall_risk=overall_risk,
            calibrated_confidence=calibrated_confidence,
            blocking_issues=blocking_issues,
            fail_reasons=fail_reasons,
            warn_reasons=warn_reasons,
        )

        # Apply override if present
        if override_info and decision == MergeDecision.FAIL:
            decision = MergeDecision.WARN
            reason = f"Override applied: {reason}"
            logger.info(f"Override applied, FAIL -> WARN: {override_info.reason}")

        return GateResult(
            decision=decision,
            reason=reason,
            blocking_issues=blocking_issues,
            confidence_used=calibrated_confidence,
            original_confidence=raw_confidence,
            warn_reasons=warn_reasons,
            fail_reasons=fail_reasons,
            override_applied=override_info is not None and decision != MergeDecision.FAIL,
            override_info=override_info,
        )

    def _check_blocking_criteria(
        self,
        issue: dict,
        calibrated_confidence: float,
    ) -> Optional[BlockingIssue]:
        """
        Check if an issue meets blocking criteria.

        FAIL criteria:
        - severity == "high"
        - issue_type == "security"
        - evidence.similarity >= 0.6
        - calibrated_confidence >= 0.7
        """
        severity = issue.get("severity", "")
        issue_type = issue.get("issue_type", "")
        evidence = issue.get("evidence", {})

        if isinstance(evidence, dict):
            similarity = evidence.get("similarity", 0) or 0
            previous_commit = evidence.get("previous_commit")
        else:
            similarity = 0
            previous_commit = None

        # Rule 1: High severity security with evidence
        if (
            severity == "high" and
            issue_type == "security" and
            similarity >= self.SIMILARITY_BLOCK_THRESHOLD and
            calibrated_confidence >= self.CONFIDENCE_BLOCK_THRESHOLD
        ):
            return BlockingIssue(
                chunk_id=issue.get("chunk_id", ""),
                file_path=issue.get("file_path", "unknown"),
                severity=severity,
                issue_type=issue_type,
                summary=issue.get("summary", ""),
                failure_reason=FailureReason.SECURITY_REGRESSION,
                similarity=similarity,
                previous_commit=previous_commit,
            )

        # Rule 2: High severity security without full evidence but high confidence
        if (
            severity == "high" and
            issue_type == "security" and
            calibrated_confidence >= 0.85
        ):
            return BlockingIssue(
                chunk_id=issue.get("chunk_id", ""),
                file_path=issue.get("file_path", "unknown"),
                severity=severity,
                issue_type=issue_type,
                summary=issue.get("summary", ""),
                failure_reason=FailureReason.HIGH_SEVERITY_SECURITY,
                similarity=similarity,
                previous_commit=previous_commit,
            )

        # Rule 3: Regression type with high confidence
        if (
            issue_type == "regression" and
            similarity >= self.SIMILARITY_BLOCK_THRESHOLD and
            calibrated_confidence >= self.CONFIDENCE_BLOCK_THRESHOLD
        ):
            return BlockingIssue(
                chunk_id=issue.get("chunk_id", ""),
                file_path=issue.get("file_path", "unknown"),
                severity=severity,
                issue_type=issue_type,
                summary=issue.get("summary", ""),
                failure_reason=FailureReason.REPEATED_REGRESSION,
                similarity=similarity,
                previous_commit=previous_commit,
            )

        return None

    def _check_warn_criteria(
        self,
        overall_risk: str,
        issues: list[dict],
        calibrated_confidence: float,
        has_blocking: bool,
    ) -> list[WarnReason]:
        """
        Check for WARN criteria.

        WARN criteria:
        - overall_risk == "medium"
        - confidence < 0.7
        - Non-security high severity issues
        """
        warn_reasons = []

        # Medium overall risk
        if overall_risk == "medium":
            warn_reasons.append(WarnReason.MEDIUM_RISK)

        # Low confidence
        if calibrated_confidence < self.CONFIDENCE_WARN_THRESHOLD:
            warn_reasons.append(WarnReason.LOW_CONFIDENCE)

        # Non-security high severity
        for issue in issues:
            if (
                issue.get("severity") == "high" and
                issue.get("issue_type") != "security"
            ):
                if WarnReason.NON_SECURITY_HIGH not in warn_reasons:
                    warn_reasons.append(WarnReason.NON_SECURITY_HIGH)
                break

        # Potential regression (lower threshold than blocking)
        for issue in issues:
            if issue.get("issue_type") == "regression":
                evidence = issue.get("evidence", {})
                similarity = evidence.get("similarity") if isinstance(evidence, dict) else 0
                similarity = similarity if similarity is not None else 0
                if 0.4 <= similarity < self.SIMILARITY_BLOCK_THRESHOLD:
                    if WarnReason.POTENTIAL_REGRESSION not in warn_reasons:
                        warn_reasons.append(WarnReason.POTENTIAL_REGRESSION)
                    break

        return warn_reasons

    def _make_decision(
        self,
        overall_risk: str,
        calibrated_confidence: float,
        blocking_issues: list[BlockingIssue],
        fail_reasons: list[FailureReason],
        warn_reasons: list[WarnReason],
    ) -> tuple[MergeDecision, str]:
        """
        Make final decision based on all criteria.

        Returns:
            Tuple of (decision, reason string)
        """
        # FAIL if any blocking issues
        if blocking_issues:
            primary_reason = fail_reasons[0] if fail_reasons else FailureReason.HIGH_CONFIDENCE_RISK
            return (
                MergeDecision.FAIL,
                f"{primary_reason.description} ({len(blocking_issues)} blocking issue(s))"
            )

        # WARN if any warn criteria met
        if warn_reasons:
            reasons_str = ", ".join(r.description.lower() for r in warn_reasons[:2])
            return (
                MergeDecision.WARN,
                f"Review recommended: {reasons_str}"
            )

        # PASS criteria: low risk + high confidence + no high severity
        if (
            overall_risk == "low" and
            calibrated_confidence >= self.CONFIDENCE_PASS_THRESHOLD
        ):
            return (
                MergeDecision.PASS,
                f"Low risk with high confidence ({calibrated_confidence:.0%})"
            )

        # Default to WARN if not clearly passing
        if overall_risk == "low":
            return (
                MergeDecision.PASS,
                f"Low risk ({calibrated_confidence:.0%} confidence)"
            )

        return (
            MergeDecision.WARN,
            "Review recommended before merging"
        )


def evaluate_merge(
    review_result,
    chunks: Optional[list[dict]] = None,
    historical_context: Optional[dict] = None,
    override_info: Optional[OverrideInfo] = None,
) -> GateResult:
    """
    Convenience function to evaluate merge decision.

    Args:
        review_result: ReviewResult from Phase 3.
        chunks: Optional list of chunks reviewed.
        historical_context: Optional historical context.
        override_info: Optional override information.

    Returns:
        GateResult with decision.
    """
    gate = MergeGate()
    return gate.evaluate(
        review_result=review_result,
        chunks=chunks,
        historical_context=historical_context,
        override_info=override_info,
    )
