"""
PR Comment Formatter

Formats review results as GitHub PR comments with proper markdown formatting.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


# Severity emoji mapping
SEVERITY_EMOJI = {
    "high": "\u274c",      # Red X
    "medium": "\u26a0\ufe0f",   # Warning
    "low": "\U0001f535",       # Blue circle
}

# Issue type emoji mapping
ISSUE_TYPE_EMOJI = {
    "regression": "\U0001f504",     # Arrows
    "new_risk": "\U0001f6a8",       # Siren
    "style": "\U0001f3a8",          # Palette
    "performance": "\U0001f680",    # Rocket
    "security": "\U0001f512",       # Lock
}

# Overall risk badges
RISK_BADGES = {
    "high": "\U0001f534 **HIGH RISK**",
    "medium": "\U0001f7e1 **MEDIUM RISK**",
    "low": "\U0001f7e2 **LOW RISK**",
}


class CommentFormatter:
    """
    Formats review results as GitHub PR comments.

    Creates well-structured markdown comments with:
    - Overall risk summary
    - Categorized issues with evidence
    - Positive changes
    - Actionable suggestions

    Usage:
        formatter = CommentFormatter()
        comment = formatter.format_review(review_result)
        client.post_pr_comment(owner, repo, pr_number, comment)
    """

    def __init__(
        self,
        include_positive: bool = True,
        include_evidence: bool = True,
        max_issues: int = 20,
    ):
        """
        Initialize the formatter.

        Args:
            include_positive: Include positive changes section.
            include_evidence: Include evidence details.
            max_issues: Maximum issues to show (prevents huge comments).
        """
        self.include_positive = include_positive
        self.include_evidence = include_evidence
        self.max_issues = max_issues

    def format_review(self, review_result, pr_url: Optional[str] = None) -> str:
        """
        Format a review result as a PR comment.

        Args:
            review_result: ReviewResult from the review engine.
            pr_url: Optional PR URL for links.

        Returns:
            Formatted markdown comment.
        """
        sections = []

        # Header
        sections.append(self._format_header(review_result))

        # Summary
        sections.append(self._format_summary(review_result))

        # Issues by severity
        if review_result.issues:
            sections.append(self._format_issues(review_result))

        # Positive changes
        if self.include_positive and review_result.positive_changes:
            sections.append(self._format_positive_changes(review_result))

        # Footer
        sections.append(self._format_footer(review_result))

        return "\n\n".join(sections)

    def _format_header(self, review_result) -> str:
        """Format the header section."""
        risk_badge = RISK_BADGES.get(review_result.overall_risk, RISK_BADGES["medium"])

        header = f"## \U0001f916 AI Code Review\n\n{risk_badge}"

        return header

    def _format_summary(self, review_result) -> str:
        """Format the summary section."""
        lines = ["### Summary\n"]

        # Count by severity
        high_count = len(review_result.get_issues_by_severity("high"))
        medium_count = len(review_result.get_issues_by_severity("medium"))
        low_count = len(review_result.get_issues_by_severity("low"))

        lines.append(f"| Metric | Value |")
        lines.append(f"|--------|-------|")
        lines.append(f"| \u274c High Severity | {high_count} |")
        lines.append(f"| \u26a0\ufe0f Medium Severity | {medium_count} |")
        lines.append(f"| \U0001f535 Low Severity | {low_count} |")
        lines.append(f"| Chunks Reviewed | {review_result.chunks_reviewed} |")
        lines.append(f"| Confidence | {review_result.confidence:.0%} |")

        return "\n".join(lines)

    def _format_issues(self, review_result) -> str:
        """Format the issues section."""
        lines = ["### Issues Found\n"]

        # Group by severity
        for severity in ["high", "medium", "low"]:
            issues = review_result.get_issues_by_severity(severity)
            if not issues:
                continue

            emoji = SEVERITY_EMOJI.get(severity, "\u2022")
            lines.append(f"\n#### {emoji} {severity.upper()} Severity\n")

            for i, issue in enumerate(issues[:self.max_issues], 1):
                lines.append(self._format_issue(issue))

                if i >= self.max_issues:
                    remaining = len(issues) - self.max_issues
                    if remaining > 0:
                        lines.append(f"\n*...and {remaining} more {severity} severity issues*\n")
                    break

        return "\n".join(lines)

    def _format_issue(self, issue) -> str:
        """Format a single issue."""
        type_emoji = ISSUE_TYPE_EMOJI.get(issue.issue_type, "\U0001f4cb")

        lines = [
            f"<details>",
            f"<summary>{type_emoji} <b>{issue.summary}</b></summary>\n",
            f"**File:** `{issue.file_path}`",
            f"**Type:** {issue.issue_type}",
        ]

        if issue.chunk_id:
            lines.append(f"**Chunk ID:** `{issue.chunk_id}`")

        lines.append(f"\n**Suggestion:**\n> {issue.suggestion}")

        # Evidence
        if self.include_evidence and issue.evidence:
            evidence = issue.evidence
            if evidence.similarity is not None or evidence.previous_commit:
                lines.append("\n**Evidence:**")
                if evidence.similarity is not None:
                    lines.append(f"- Similarity to past issue: {evidence.similarity:.0%}")
                if evidence.previous_commit:
                    lines.append(f"- Previous commit: `{evidence.previous_commit}`")

        lines.append("\n</details>\n")

        return "\n".join(lines)

    def _format_positive_changes(self, review_result) -> str:
        """Format the positive changes section."""
        lines = ["### \u2705 Positive Changes\n"]

        for change in review_result.positive_changes[:5]:  # Limit to 5
            lines.append(f"- **{change.file_path}**: {change.summary}")

        if len(review_result.positive_changes) > 5:
            remaining = len(review_result.positive_changes) - 5
            lines.append(f"\n*...and {remaining} more positive changes*")

        return "\n".join(lines)

    def _format_footer(self, review_result) -> str:
        """Format the footer section."""
        lines = [
            "---",
            f"*Generated by AI Code Reviewer using `{review_result.model_used or 'unknown'}`*",
        ]

        return "\n".join(lines)

    def format_inline_comment(self, issue) -> str:
        """
        Format an issue as an inline review comment.

        Shorter format suitable for line-level comments.

        Args:
            issue: Issue object.

        Returns:
            Formatted inline comment.
        """
        type_emoji = ISSUE_TYPE_EMOJI.get(issue.issue_type, "\U0001f4cb")
        severity_emoji = SEVERITY_EMOJI.get(issue.severity, "\u2022")

        lines = [
            f"{severity_emoji} **{issue.severity.upper()}** | {type_emoji} {issue.issue_type}",
            "",
            f"**{issue.summary}**",
            "",
            f"> {issue.suggestion}",
        ]

        return "\n".join(lines)

    def format_summary_only(self, review_result) -> str:
        """
        Format a short summary for quick feedback.

        Args:
            review_result: ReviewResult object.

        Returns:
            Short summary string.
        """
        risk_badge = RISK_BADGES.get(review_result.overall_risk, RISK_BADGES["medium"])

        high = len(review_result.get_issues_by_severity("high"))
        medium = len(review_result.get_issues_by_severity("medium"))
        low = len(review_result.get_issues_by_severity("low"))

        summary = f"{risk_badge}\n\n"
        summary += f"Found **{high}** high, **{medium}** medium, **{low}** low severity issues "
        summary += f"across {review_result.chunks_reviewed} code chunks."

        if high > 0:
            summary += "\n\n\u26a0\ufe0f **Please address high severity issues before merging.**"

        return summary


def format_error_comment(error: Exception, context: Optional[str] = None) -> str:
    """
    Format an error as a PR comment.

    Used when the review fails gracefully.

    Args:
        error: The exception that occurred.
        context: Optional context about what was being done.

    Returns:
        Formatted error comment.
    """
    lines = [
        "## \U0001f916 AI Code Review\n",
        "\u26a0\ufe0f **Review could not be completed**\n",
    ]

    if context:
        lines.append(f"While {context}:\n")

    lines.append(f"```\n{str(error)}\n```\n")

    lines.append("---")
    lines.append("*Please try again or review manually.*")

    return "\n".join(lines)
