"""
Policy Types Module

Defines core types for Phase 5 policy decisions.

All decisions are deterministic and explainable.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class MergeDecision(Enum):
    """
    Merge decision outcome.

    PASS: PR is safe to merge
    WARN: PR has concerns, human review recommended
    FAIL: PR should not be merged without override
    """
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"

    def __str__(self) -> str:
        return self.value.upper()

    @property
    def is_blocking(self) -> bool:
        """Check if this decision blocks merge."""
        return self == MergeDecision.FAIL

    @property
    def emoji(self) -> str:
        """Get emoji for display."""
        return {
            MergeDecision.PASS: "\u2705",   # Green check
            MergeDecision.WARN: "\u26a0\ufe0f",   # Warning
            MergeDecision.FAIL: "\u274c",   # Red X
        }[self]


class OverrideReason(Enum):
    """
    Reasons for human override.

    Used to track why a blocking decision was overridden.
    """
    LABEL_APPROVED = "label_approved"           # ai-override-approved label
    COMMENT_APPROVED = "comment_approved"       # /ai-approve comment
    ADMIN_OVERRIDE = "admin_override"           # Repository admin override
    FALSE_POSITIVE = "false_positive"           # Marked as false positive
    ACCEPTED_RISK = "accepted_risk"             # Risk explicitly accepted

    def __str__(self) -> str:
        return self.value.replace("_", " ").title()


class FailureReason(Enum):
    """
    Specific reasons for FAIL decision.

    Enables precise explanations for blocking decisions.
    """
    SECURITY_REGRESSION = "security_regression"
    HIGH_SEVERITY_SECURITY = "high_severity_security"
    HIGH_CONFIDENCE_RISK = "high_confidence_risk"
    REPEATED_REGRESSION = "repeated_regression"
    CRITICAL_FILE_CHANGED = "critical_file_changed"

    def __str__(self) -> str:
        return self.value.replace("_", " ").title()

    @property
    def description(self) -> str:
        """Human-readable description."""
        descriptions = {
            FailureReason.SECURITY_REGRESSION: "Security issue similar to a previous vulnerability",
            FailureReason.HIGH_SEVERITY_SECURITY: "High severity security issue detected",
            FailureReason.HIGH_CONFIDENCE_RISK: "High confidence risk requiring review",
            FailureReason.REPEATED_REGRESSION: "Issue has regressed multiple times",
            FailureReason.CRITICAL_FILE_CHANGED: "Changes to critical security file",
        }
        return descriptions.get(self, str(self))


class WarnReason(Enum):
    """
    Specific reasons for WARN decision.
    """
    MEDIUM_RISK = "medium_risk"
    LOW_CONFIDENCE = "low_confidence"
    NON_SECURITY_HIGH = "non_security_high_severity"
    MISSING_EVIDENCE = "missing_evidence"
    POTENTIAL_REGRESSION = "potential_regression"

    def __str__(self) -> str:
        return self.value.replace("_", " ").title()

    @property
    def description(self) -> str:
        """Human-readable description."""
        descriptions = {
            WarnReason.MEDIUM_RISK: "Overall risk assessed as medium",
            WarnReason.LOW_CONFIDENCE: "Review confidence below threshold",
            WarnReason.NON_SECURITY_HIGH: "High severity non-security issue",
            WarnReason.MISSING_EVIDENCE: "Insufficient historical evidence",
            WarnReason.POTENTIAL_REGRESSION: "Possible regression detected",
        }
        return descriptions.get(self, str(self))


@dataclass
class BlockingIssue:
    """
    An issue that contributes to a blocking decision.

    Contains all relevant information for explanation.
    """
    chunk_id: str
    file_path: str
    severity: str
    issue_type: str
    summary: str
    failure_reason: FailureReason
    similarity: Optional[float] = None
    previous_commit: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "chunk_id": self.chunk_id,
            "file_path": self.file_path,
            "severity": self.severity,
            "issue_type": self.issue_type,
            "summary": self.summary,
            "failure_reason": self.failure_reason.value,
            "similarity": self.similarity,
            "previous_commit": self.previous_commit,
        }


@dataclass
class OverrideInfo:
    """
    Information about a human override.
    """
    reason: OverrideReason
    approved_by: Optional[str] = None
    timestamp: Optional[str] = None
    comment: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "reason": self.reason.value,
            "approved_by": self.approved_by,
            "timestamp": self.timestamp,
            "comment": self.comment,
        }


@dataclass
class GateResult:
    """
    Result of policy gate evaluation.

    This is the primary output of Phase 5.

    Attributes:
        decision: PASS, WARN, or FAIL
        reason: Human-readable explanation
        blocking_issues: List of issues causing FAIL/WARN
        confidence_used: Calibrated confidence value used
        original_confidence: Raw confidence from LLM
        warn_reasons: List of reasons for WARN decision
        fail_reasons: List of reasons for FAIL decision
        override_applied: Whether human override was applied
        override_info: Details of override if applied
    """
    decision: MergeDecision
    reason: str
    blocking_issues: list[BlockingIssue] = field(default_factory=list)
    confidence_used: float = 0.0
    original_confidence: float = 0.0
    warn_reasons: list[WarnReason] = field(default_factory=list)
    fail_reasons: list[FailureReason] = field(default_factory=list)
    override_applied: bool = False
    override_info: Optional[OverrideInfo] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "decision": self.decision.value,
            "reason": self.reason,
            "blocking_issues": [i.to_dict() for i in self.blocking_issues],
            "confidence_used": self.confidence_used,
            "original_confidence": self.original_confidence,
            "warn_reasons": [r.value for r in self.warn_reasons],
            "fail_reasons": [r.value for r in self.fail_reasons],
            "override_applied": self.override_applied,
            "override_info": self.override_info.to_dict() if self.override_info else None,
        }

    @property
    def is_blocking(self) -> bool:
        """Check if this result blocks merge."""
        return self.decision.is_blocking and not self.override_applied

    @property
    def summary(self) -> str:
        """Get a one-line summary."""
        emoji = self.decision.emoji
        status = str(self.decision)

        if self.override_applied:
            return f"{emoji} {status} (Override Applied) - {self.reason}"
        return f"{emoji} {status} - {self.reason}"

    def format_for_comment(self) -> str:
        """Format as markdown for PR comment."""
        lines = [
            f"### {self.decision.emoji} Merge Decision: **{self.decision}**",
            "",
            f"**Reason:** {self.reason}",
            f"**Confidence:** {self.confidence_used:.0%}",
        ]

        if self.override_applied and self.override_info:
            lines.append("")
            lines.append(f"\u2139\ufe0f **Override Applied:** {self.override_info.reason}")
            if self.override_info.approved_by:
                lines.append(f"   Approved by: @{self.override_info.approved_by}")

        if self.blocking_issues:
            lines.append("")
            lines.append("**Blocking Issues:**")
            for issue in self.blocking_issues[:5]:  # Limit to 5
                lines.append(f"- `{issue.file_path}`: {issue.summary}")
            if len(self.blocking_issues) > 5:
                lines.append(f"- *...and {len(self.blocking_issues) - 5} more*")

        return "\n".join(lines)


# Type aliases for clarity
Confidence = float  # 0.0 to 1.0
Similarity = float  # 0.0 to 1.0
