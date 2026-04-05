"""
Confidence Calibration Module

Adjusts LLM confidence based on evidence quality.

All calibration is deterministic and rule-based.
No LLM calls are made in this module.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class CalibrationFactors:
    """
    Factors used in confidence calibration.

    Each factor is a multiplier applied to base confidence.
    """
    line_confidence_factor: float = 1.0
    similarity_factor: float = 1.0
    evidence_factor: float = 1.0
    regression_factor: float = 1.0
    risk_tag_factor: float = 1.0

    @property
    def total_adjustment(self) -> float:
        """Calculate total adjustment multiplier."""
        return (
            self.line_confidence_factor *
            self.similarity_factor *
            self.evidence_factor *
            self.regression_factor *
            self.risk_tag_factor
        )


@dataclass
class CalibrationResult:
    """
    Result of confidence calibration.
    """
    original_confidence: float
    calibrated_confidence: float
    factors: CalibrationFactors
    explanation: str

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "original_confidence": self.original_confidence,
            "calibrated_confidence": self.calibrated_confidence,
            "factors": {
                "line_confidence": self.factors.line_confidence_factor,
                "similarity": self.factors.similarity_factor,
                "evidence": self.factors.evidence_factor,
                "regression": self.factors.regression_factor,
                "risk_tag": self.factors.risk_tag_factor,
            },
            "explanation": self.explanation,
        }


class ConfidenceCalibrator:
    """
    Calibrates LLM confidence based on evidence quality.

    Rules:
    - Penalize if line_confidence == "medium"
    - Penalize if similarity < 0.6
    - Penalize if missing historical evidence
    - Boost if repeated regressions detected
    - Boost if high similarity + overlapping risk tags

    All rules are explicit and deterministic.
    """

    # Calibration thresholds
    SIMILARITY_THRESHOLD = 0.6
    HIGH_SIMILARITY_THRESHOLD = 0.8
    MIN_CONFIDENCE = 0.1
    MAX_CONFIDENCE = 1.0

    # Penalty factors (multiply confidence)
    MEDIUM_LINE_CONFIDENCE_PENALTY = 0.9
    LOW_SIMILARITY_PENALTY = 0.85
    MISSING_EVIDENCE_PENALTY = 0.8
    NO_HISTORICAL_CONTEXT_PENALTY = 0.75

    # Boost factors (multiply confidence)
    REPEATED_REGRESSION_BOOST = 1.15
    HIGH_SIMILARITY_RISK_BOOST = 1.1
    STRONG_EVIDENCE_BOOST = 1.05

    def calibrate(
        self,
        base_confidence: float,
        issues: list[dict],
        chunks: Optional[list[dict]] = None,
        historical_context: Optional[dict] = None,
    ) -> CalibrationResult:
        """
        Calibrate confidence based on evidence quality.

        Args:
            base_confidence: Raw confidence from LLM (0.0 to 1.0).
            issues: List of issues from review result.
            chunks: Optional list of chunks reviewed.
            historical_context: Optional historical context used.

        Returns:
            CalibrationResult with adjusted confidence.
        """
        factors = CalibrationFactors()
        explanations = []

        # Ensure base confidence is valid
        base_confidence = max(0.0, min(1.0, base_confidence))

        # Factor 1: Line confidence from chunks
        if chunks:
            factors.line_confidence_factor = self._calc_line_confidence_factor(chunks)
            if factors.line_confidence_factor < 1.0:
                explanations.append("Reduced due to medium line confidence")

        # Factor 2: Similarity scores from issues
        factors.similarity_factor = self._calc_similarity_factor(issues)
        if factors.similarity_factor < 1.0:
            explanations.append("Reduced due to low similarity scores")

        # Factor 3: Evidence availability
        factors.evidence_factor = self._calc_evidence_factor(issues, historical_context)
        if factors.evidence_factor < 1.0:
            explanations.append("Reduced due to missing evidence")

        # Factor 4: Regression detection (boost)
        factors.regression_factor = self._calc_regression_factor(issues)
        if factors.regression_factor > 1.0:
            explanations.append("Boosted due to repeated regression pattern")

        # Factor 5: Risk tag correlation (boost)
        factors.risk_tag_factor = self._calc_risk_tag_factor(issues, chunks)
        if factors.risk_tag_factor > 1.0:
            explanations.append("Boosted due to correlated risk indicators")

        # Calculate calibrated confidence
        calibrated = base_confidence * factors.total_adjustment

        # Clamp to valid range
        calibrated = max(self.MIN_CONFIDENCE, min(self.MAX_CONFIDENCE, calibrated))

        # Build explanation
        if not explanations:
            explanation = "No calibration adjustments applied"
        else:
            explanation = "; ".join(explanations)

        return CalibrationResult(
            original_confidence=base_confidence,
            calibrated_confidence=calibrated,
            factors=factors,
            explanation=explanation,
        )

    def _calc_line_confidence_factor(self, chunks: list[dict]) -> float:
        """
        Calculate factor based on line confidence in chunks.

        Penalizes if many chunks have medium line confidence.
        """
        if not chunks:
            return 1.0

        medium_count = sum(
            1 for chunk in chunks
            if chunk.get("line_confidence") == "medium"
        )

        # Penalize proportionally to medium confidence ratio
        ratio = medium_count / len(chunks)
        if ratio > 0.5:
            return self.MEDIUM_LINE_CONFIDENCE_PENALTY
        elif ratio > 0.2:
            return 0.95  # Slight penalty
        return 1.0

    def _calc_similarity_factor(self, issues: list[dict]) -> float:
        """
        Calculate factor based on similarity scores.

        Penalizes if similarity scores are low.
        """
        if not issues:
            return 1.0

        similarities = []
        for issue in issues:
            evidence = issue.get("evidence", {})
            if isinstance(evidence, dict):
                sim = evidence.get("similarity")
                if sim is not None:
                    similarities.append(sim)

        if not similarities:
            return 1.0  # No similarity data, no penalty

        avg_similarity = sum(similarities) / len(similarities)

        if avg_similarity < 0.4:
            return self.LOW_SIMILARITY_PENALTY * 0.9  # Strong penalty
        elif avg_similarity < self.SIMILARITY_THRESHOLD:
            return self.LOW_SIMILARITY_PENALTY
        elif avg_similarity >= self.HIGH_SIMILARITY_THRESHOLD:
            return self.STRONG_EVIDENCE_BOOST  # Boost for high similarity
        return 1.0

    def _calc_evidence_factor(
        self,
        issues: list[dict],
        historical_context: Optional[dict],
    ) -> float:
        """
        Calculate factor based on evidence availability.

        Penalizes if historical evidence is missing, but only if there are issues
        that could benefit from evidence.
        """
        # If issues already have evidence, don't penalize for missing context
        issues_with_evidence = 0
        for issue in issues:
            evidence = issue.get("evidence", {})
            if isinstance(evidence, dict):
                if evidence.get("similarity") or evidence.get("previous_commit"):
                    issues_with_evidence += 1

        # If we have issues with evidence, context is available
        if issues_with_evidence > 0:
            if not issues:
                return 1.0
            evidence_ratio = issues_with_evidence / len(issues)
            if evidence_ratio >= 0.5:
                return self.STRONG_EVIDENCE_BOOST  # Boost for good evidence
            return 1.0

        # No historical context and no evidence in issues - minor penalty
        if not historical_context and not issues:
            return 0.95  # Only slight penalty for empty review

        # No evidence at all
        if not historical_context and issues:
            return self.MISSING_EVIDENCE_PENALTY

        return 1.0

    def _calc_regression_factor(self, issues: list[dict]) -> float:
        """
        Calculate boost factor for repeated regressions.

        Boosts confidence if same issues have regressed before.
        """
        regression_count = sum(
            1 for issue in issues
            if issue.get("issue_type") == "regression"
        )

        if regression_count >= 2:
            return self.REPEATED_REGRESSION_BOOST
        elif regression_count == 1:
            return 1.05  # Slight boost
        return 1.0

    def _calc_risk_tag_factor(
        self,
        issues: list[dict],
        chunks: Optional[list[dict]],
    ) -> float:
        """
        Calculate boost for correlated risk indicators.

        Boosts if high similarity issues have matching risk tags.
        """
        if not issues or not chunks:
            return 1.0

        # Get risk tags from chunks
        chunk_risk_tags = set()
        for chunk in chunks:
            tags = chunk.get("risk_tags", [])
            chunk_risk_tags.update(tags)

        if not chunk_risk_tags:
            return 1.0

        # Check for security issues with high similarity
        high_sim_security = 0
        for issue in issues:
            if issue.get("issue_type") == "security":
                evidence = issue.get("evidence", {})
                if isinstance(evidence, dict):
                    sim = evidence.get("similarity", 0)
                    if sim >= self.HIGH_SIMILARITY_THRESHOLD:
                        high_sim_security += 1

        # Boost if security risks are corroborated
        if high_sim_security > 0 and "security" in chunk_risk_tags:
            return self.HIGH_SIMILARITY_RISK_BOOST

        return 1.0


def calibrate_confidence(
    base_confidence: float,
    issues: list[dict],
    chunks: Optional[list[dict]] = None,
    historical_context: Optional[dict] = None,
) -> CalibrationResult:
    """
    Convenience function to calibrate confidence.

    Args:
        base_confidence: Raw confidence from LLM.
        issues: List of issues from review.
        chunks: Optional chunks reviewed.
        historical_context: Optional historical context.

    Returns:
        CalibrationResult with adjusted confidence.
    """
    calibrator = ConfidenceCalibrator()
    return calibrator.calibrate(
        base_confidence=base_confidence,
        issues=issues,
        chunks=chunks,
        historical_context=historical_context,
    )
