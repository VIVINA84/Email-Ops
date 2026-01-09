"""
Security utilities for Email Operations System
Input validation, sanitization, and security checks
"""

import re
import logging
from typing import Optional
from urllib.parse import urlparse
from config.settings import settings

logger = logging.getLogger(__name__)


class SecurityValidator:
    """Security validation utilities"""

    @staticmethod
    def validate_campaign_brief(brief: str) -> bool:
        """
        Validate campaign brief for security and content issues.

        Args:
            brief: Campaign brief text

        Returns:
            True if valid, raises exception otherwise

        Raises:
            CampaignBriefValidationError: If validation fails
        """
        from exceptions import CampaignBriefValidationError

        if not brief or not isinstance(brief, str):
            raise CampaignBriefValidationError("Campaign brief must be a non-empty string")

        brief = brief.strip()

        # Check length
        if len(brief) < settings.min_campaign_brief_length:
            raise CampaignBriefValidationError(
                f"Campaign brief too short (minimum {settings.min_campaign_brief_length} characters)"
            )

        if len(brief) > settings.max_campaign_brief_length:
            raise CampaignBriefValidationError(
                f"Campaign brief too long (maximum {settings.max_campaign_brief_length} characters)"
            )

        # Check for injection attempts
        dangerous_patterns = [
            r"<script",
            r"javascript:",
            r"onerror=",
            r"onclick=",
            r"eval\(",
            r"exec\(",
        ]

        for pattern in dangerous_patterns:
            if re.search(pattern, brief, re.IGNORECASE):
                raise CampaignBriefValidationError(f"Invalid content detected in campaign brief")

        return True

    @staticmethod
    def validate_email(email: str) -> bool:
        """
        Validate email address format.

        Args:
            email: Email address to validate

        Returns:
            True if valid, False otherwise
        """
        if not email or not isinstance(email, str):
            return False

        # Simple email validation regex
        pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        return bool(re.match(pattern, email))

    @staticmethod
    def validate_redirect_url(url: str) -> bool:
        """
        Validate redirect URL for safety.

        Args:
            url: URL to validate

        Returns:
            True if safe, False otherwise

        Raises:
            InvalidRedirectError: If URL is unsafe
        """
        from exceptions import InvalidRedirectError

        if not url or not isinstance(url, str):
            raise InvalidRedirectError("Redirect URL must be a non-empty string")

        # Check for valid URL format
        if not url.startswith(("http://", "https://")):
            raise InvalidRedirectError("Redirect URL must start with http:// or https://")

        try:
            parsed = urlparse(url)
        except Exception as e:
            raise InvalidRedirectError(f"Invalid URL format: {e}")

        # Check domain against whitelist
        allowed_domains = settings.get_allowed_redirect_domains()

        if parsed.netloc not in allowed_domains:
            logger.warning(f"Redirect to untrusted domain blocked: {parsed.netloc}")
            raise InvalidRedirectError(f"Redirect domain not allowed: {parsed.netloc}")

        return True

    @staticmethod
    def sanitize_csv_field(field: str) -> str:
        """
        Sanitize CSV field to prevent injection attacks.

        Args:
            field: Field value to sanitize

        Returns:
            Sanitized field value
        """
        if not field:
            return ""

        field = str(field)

        # Prevent CSV injection by prefixing dangerous characters
        if field and field[0] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + field

        return field

    @staticmethod
    def sanitize_html(html: str) -> str:
        """
        Basic HTML sanitization (removes script tags and event handlers).

        Args:
            html: HTML content to sanitize

        Returns:
            Sanitized HTML

        Note:
            For production, use a library like bleach or nh3
        """
        if not html:
            return ""

        # Remove script tags
        html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.IGNORECASE | re.DOTALL)

        # Remove event handlers
        html = re.sub(r'\s*on\w+\s*=\s*["\'][^"\']*["\']', "", html, flags=re.IGNORECASE)
        html = re.sub(r'\s*on\w+\s*=\s*[^\s>]*', "", html, flags=re.IGNORECASE)

        return html

    @staticmethod
    def validate_user_id(user_id: str) -> bool:
        """
        Validate user ID format.

        Args:
            user_id: User ID to validate

        Returns:
            True if valid, False otherwise
        """
        if not user_id or not isinstance(user_id, str):
            return False

        # Allow alphanumeric, underscore, hyphen
        return bool(re.match(r"^[a-zA-Z0-9_-]+$", user_id))

    @staticmethod
    def validate_campaign_id(campaign_id: str) -> bool:
        """
        Validate campaign ID format.

        Args:
            campaign_id: Campaign ID to validate

        Returns:
            True if valid, False otherwise
        """
        if not campaign_id or not isinstance(campaign_id, str):
            return False

        # Allow alphanumeric, underscore, hyphen
        return bool(re.match(r"^[a-zA-Z0-9_-]+$", campaign_id))


# Convenience functions
def validate_campaign_brief(brief: str) -> bool:
    """Validate campaign brief"""
    return SecurityValidator.validate_campaign_brief(brief)


def validate_email(email: str) -> bool:
    """Validate email address"""
    return SecurityValidator.validate_email(email)


def validate_redirect_url(url: str) -> bool:
    """Validate redirect URL"""
    return SecurityValidator.validate_redirect_url(url)


def sanitize_csv_field(field: str) -> str:
    """Sanitize CSV field"""
    return SecurityValidator.sanitize_csv_field(field)


def sanitize_html(html: str) -> str:
    """Sanitize HTML"""
    return SecurityValidator.sanitize_html(html)


def validate_user_id(user_id: str) -> bool:
    """Validate user ID"""
    return SecurityValidator.validate_user_id(user_id)


def validate_campaign_id(campaign_id: str) -> bool:
    """Validate campaign ID"""
    return SecurityValidator.validate_campaign_id(campaign_id)
