"""
Human Override Module

Handles detection and validation of human overrides.

Override mechanisms:
1. GitHub PR label: "ai-override-approved"
2. GitHub comment: "/ai-approve"

All override logic is explicit and auditable.
"""

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from .types import OverrideInfo, OverrideReason

logger = logging.getLogger(__name__)


# Override detection patterns
OVERRIDE_LABEL = "ai-override-approved"
OVERRIDE_COMMENT_PATTERN = re.compile(
    r"^\s*/ai-approve\s*(?P<reason>.*)?\s*$",
    re.IGNORECASE | re.MULTILINE
)
ADMIN_OVERRIDE_LABEL = "ai-admin-override"


@dataclass
class PRContext:
    """
    Context from a GitHub PR for override detection.

    This is a simplified representation of PR data
    for override checking without requiring full API access.
    """
    labels: list[str]
    comments: list[dict]  # List of {"body": str, "user": str, "created_at": str}
    author: str
    reviewers: list[str] = None  # Approved reviewers

    @classmethod
    def from_github_data(
        cls,
        pr_data: dict,
        comments: list[dict],
        reviews: Optional[list[dict]] = None,
    ) -> "PRContext":
        """
        Create PRContext from GitHub API data.

        Args:
            pr_data: PR data from GitHub API.
            comments: List of comments from GitHub API.
            reviews: Optional list of reviews.

        Returns:
            PRContext instance.
        """
        labels = [label.get("name", "") for label in pr_data.get("labels", [])]

        formatted_comments = []
        for comment in comments:
            formatted_comments.append({
                "body": comment.get("body", ""),
                "user": comment.get("user", {}).get("login", ""),
                "created_at": comment.get("created_at", ""),
            })

        reviewers = []
        if reviews:
            for review in reviews:
                if review.get("state") == "APPROVED":
                    reviewers.append(review.get("user", {}).get("login", ""))

        return cls(
            labels=labels,
            comments=formatted_comments,
            author=pr_data.get("user", {}).get("login", ""),
            reviewers=reviewers,
        )


class OverrideDetector:
    """
    Detects human overrides from PR context.

    Override sources (in priority order):
    1. Admin override label
    2. Standard override label
    3. /ai-approve comment

    All overrides are logged for audit.
    """

    def __init__(
        self,
        allowed_approvers: Optional[list[str]] = None,
        require_reviewer: bool = False,
    ):
        """
        Initialize the override detector.

        Args:
            allowed_approvers: List of users allowed to approve overrides.
                              If None, any user can approve.
            require_reviewer: If True, override must come from a reviewer.
        """
        self.allowed_approvers = allowed_approvers
        self.require_reviewer = require_reviewer

    def detect_override(self, pr_context: PRContext) -> Optional[OverrideInfo]:
        """
        Detect if a valid override exists.

        Args:
            pr_context: PR context with labels and comments.

        Returns:
            OverrideInfo if valid override found, None otherwise.
        """
        # Check admin override label first (highest priority)
        if ADMIN_OVERRIDE_LABEL in pr_context.labels:
            logger.info("Admin override label detected")
            return OverrideInfo(
                reason=OverrideReason.ADMIN_OVERRIDE,
                approved_by="admin",
                timestamp=datetime.now().isoformat(),
            )

        # Check standard override label
        if OVERRIDE_LABEL in pr_context.labels:
            logger.info("Override label detected")
            return OverrideInfo(
                reason=OverrideReason.LABEL_APPROVED,
                approved_by="label",
                timestamp=datetime.now().isoformat(),
            )

        # Check comments for /ai-approve
        override_from_comment = self._check_comments(pr_context)
        if override_from_comment:
            return override_from_comment

        return None

    def _check_comments(self, pr_context: PRContext) -> Optional[OverrideInfo]:
        """
        Check comments for /ai-approve command.

        Returns the most recent valid override comment.
        """
        # Process comments in reverse chronological order
        sorted_comments = sorted(
            pr_context.comments,
            key=lambda c: c.get("created_at", ""),
            reverse=True,
        )

        for comment in sorted_comments:
            body = comment.get("body", "")
            user = comment.get("user", "")
            created_at = comment.get("created_at", "")

            # Check for override command
            match = OVERRIDE_COMMENT_PATTERN.search(body)
            if not match:
                continue

            # Validate approver
            if not self._is_valid_approver(user, pr_context):
                logger.warning(f"Override comment from non-authorized user: {user}")
                continue

            # Extract optional reason
            reason_text = match.group("reason")
            if reason_text:
                reason_text = reason_text.strip()

            # Determine override reason based on comment content
            override_reason = self._parse_override_reason(reason_text)

            logger.info(f"Valid override comment from {user}: {override_reason}")

            return OverrideInfo(
                reason=override_reason,
                approved_by=user,
                timestamp=created_at,
                comment=reason_text or None,
            )

        return None

    def _is_valid_approver(self, user: str, pr_context: PRContext) -> bool:
        """Check if user is allowed to approve overrides."""
        # If no restrictions, anyone can approve
        if not self.allowed_approvers and not self.require_reviewer:
            return True

        # Check allowed approvers list
        if self.allowed_approvers and user in self.allowed_approvers:
            return True

        # Check if user is a reviewer
        if self.require_reviewer:
            if pr_context.reviewers and user in pr_context.reviewers:
                return True
            return False

        return True

    def _parse_override_reason(self, reason_text: Optional[str]) -> OverrideReason:
        """Parse override reason from comment text."""
        if not reason_text:
            return OverrideReason.COMMENT_APPROVED

        reason_lower = reason_text.lower()

        if "false positive" in reason_lower or "fp" in reason_lower:
            return OverrideReason.FALSE_POSITIVE

        if "accept" in reason_lower and "risk" in reason_lower:
            return OverrideReason.ACCEPTED_RISK

        return OverrideReason.COMMENT_APPROVED


def detect_override(
    pr_context: PRContext,
    allowed_approvers: Optional[list[str]] = None,
) -> Optional[OverrideInfo]:
    """
    Convenience function to detect overrides.

    Args:
        pr_context: PR context with labels and comments.
        allowed_approvers: Optional list of allowed approvers.

    Returns:
        OverrideInfo if valid override found.
    """
    detector = OverrideDetector(allowed_approvers=allowed_approvers)
    return detector.detect_override(pr_context)


def detect_override_from_labels_and_comments(
    labels: list[str],
    comments: list[dict],
) -> Optional[OverrideInfo]:
    """
    Simple override detection from raw labels and comments.

    Args:
        labels: List of PR label names.
        comments: List of comment dicts with "body", "user", "created_at".

    Returns:
        OverrideInfo if valid override found.
    """
    context = PRContext(
        labels=labels,
        comments=comments,
        author="",
    )
    return detect_override(context)
