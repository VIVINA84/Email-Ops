"""
Custom exceptions for Email Operations System
Hierarchical exception structure for better error handling
"""


class EmailOpsException(Exception):
    """Base exception for all Email Operations errors"""

    def __init__(self, message: str, error_code: str = None, details: dict = None):
        """
        Initialize exception.

        Args:
            message: Error message
            error_code: Machine-readable error code
            details: Additional error details
        """
        self.message = message
        self.error_code = error_code or "UNKNOWN_ERROR"
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict:
        """Convert exception to dictionary"""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "error_code": self.error_code,
            "details": self.details,
        }


# ============================================================================
# Agent Exceptions
# ============================================================================


class AgentException(EmailOpsException):
    """Base exception for agent-related errors"""

    pass


class AgentInitializationError(AgentException):
    """Raised when agent initialization fails"""

    pass


class AgentExecutionError(AgentException):
    """Raised when agent execution fails"""

    pass


class AgentTimeoutError(AgentException):
    """Raised when agent execution times out"""

    pass


class LLMError(AgentException):
    """Raised when LLM API call fails"""

    pass


class JSONParsingError(AgentException):
    """Raised when JSON parsing from LLM response fails"""

    pass


# ============================================================================
# Email Sending Exceptions
# ============================================================================


class EmailSendingException(EmailOpsException):
    """Base exception for email sending errors"""

    pass


class SendGridError(EmailSendingException):
    """Raised when SendGrid API call fails"""

    pass


class EmailValidationError(EmailSendingException):
    """Raised when email validation fails"""

    pass


class EmailPersonalizationError(EmailSendingException):
    """Raised when email personalization fails"""

    pass


# ============================================================================
# Tracking Exceptions
# ============================================================================


class TrackingException(EmailOpsException):
    """Base exception for tracking-related errors"""

    pass


class TrackingDataError(TrackingException):
    """Raised when tracking data is invalid"""

    pass


class MetricsCalculationError(TrackingException):
    """Raised when metrics calculation fails"""

    pass


# ============================================================================
# Configuration Exceptions
# ============================================================================


class ConfigurationException(EmailOpsException):
    """Base exception for configuration errors"""

    pass


class MissingConfigurationError(ConfigurationException):
    """Raised when required configuration is missing"""

    pass


class InvalidConfigurationError(ConfigurationException):
    """Raised when configuration is invalid"""

    pass


# ============================================================================
# Security Exceptions
# ============================================================================


class SecurityException(EmailOpsException):
    """Base exception for security-related errors"""

    pass


class InvalidRedirectError(SecurityException):
    """Raised when redirect URL is invalid or unsafe"""

    pass


class CSVInjectionError(SecurityException):
    """Raised when CSV injection is detected"""

    pass


# ============================================================================
# Validation Exceptions
# ============================================================================


class ValidationException(EmailOpsException):
    """Base exception for validation errors"""

    pass


class CampaignBriefValidationError(ValidationException):
    """Raised when campaign brief validation fails"""

    pass


class UserDataValidationError(ValidationException):
    """Raised when user data validation fails"""

    pass


# ============================================================================
# Pipeline Exceptions
# ============================================================================


class PipelineException(EmailOpsException):
    """Base exception for pipeline-related errors"""

    pass


class PipelineExecutionError(PipelineException):
    """Raised when pipeline execution fails"""

    pass


class PipelineStepError(PipelineException):
    """Raised when a pipeline step fails"""

    pass
