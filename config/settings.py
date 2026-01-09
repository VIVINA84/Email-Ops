"""
Configuration management for Email Operations System
Centralized settings with validation and environment variable support
"""

import os
import logging
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Application settings with validation"""

    # ========================================================================
    # LLM Configuration
    # ========================================================================
    openai_api_key: str = Field(..., description="OpenAI API key")
    openai_model: str = Field(default="gpt-4o-mini", description="OpenAI model to use")
    openai_temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="LLM temperature")

    # ========================================================================
    # SendGrid Configuration
    # ========================================================================
    sendgrid_api_key: Optional[str] = Field(default=None, description="SendGrid API key")
    sendgrid_from_email: Optional[str] = Field(default=None, description="SendGrid from email")

    # ========================================================================
    # Tracking Configuration
    # ========================================================================
    tracking_server_url: str = Field(
        default="http://localhost:5000",
        description="Tracking server URL"
    )
    tracking_server_port: int = Field(default=5000, ge=1024, le=65535)

    # ========================================================================
    # Agent Configuration
    # ========================================================================
    max_consecutive_replies: int = Field(default=5, ge=1, le=20)
    agent_timeout: int = Field(default=300, ge=30, le=3600, description="Agent timeout in seconds")
    agent_retry_attempts: int = Field(default=3, ge=1, le=10)

    # ========================================================================
    # Application Configuration
    # ========================================================================
    debug: bool = Field(default=False, description="Debug mode")
    log_level: str = Field(default="INFO", description="Logging level")
    environment: str = Field(default="development", description="Environment (development/staging/production)")

    # ========================================================================
    # Data Configuration
    # ========================================================================
    data_path: str = Field(default="data", description="Path to data directory")
    output_path: str = Field(default="outputs", description="Path to output directory")
    log_path: str = Field(default="log", description="Path to log directory")

    # ========================================================================
    # Security Configuration
    # ========================================================================
    allowed_origins: str = Field(
        default="http://localhost:3000,http://localhost:8000",
        description="Comma-separated list of allowed CORS origins"
    )
    allowed_redirect_domains: str = Field(
        default="example.com",
        description="Comma-separated list of allowed redirect domains"
    )
    max_campaign_brief_length: int = Field(default=5000, ge=100)
    min_campaign_brief_length: int = Field(default=10, ge=1)

    # ========================================================================
    # Feature Flags
    # ========================================================================
    enable_real_email_sending: bool = Field(default=False, description="Enable real email sending")
    enable_tracking_server: bool = Field(default=True, description="Enable tracking server")
    enable_sendgrid_webhooks: bool = Field(default=True, description="Enable SendGrid webhooks")

    # ========================================================================
    # Data Retention
    # ========================================================================
    tracking_data_retention_days: int = Field(default=90, ge=1, le=365)
    cleanup_schedule_hour: int = Field(default=2, ge=0, le=23)

    class Config:
        env_file = ".env"
        case_sensitive = False
        env_file_encoding = "utf-8"
        extra = 'ignore'

    @field_validator("openai_api_key")
    @classmethod
    def validate_openai_key(cls, v: str) -> str:
        """Validate OpenAI API key format"""
        if not v or not v.startswith("sk-"):
            raise ValueError("Invalid OpenAI API key format (should start with 'sk-')")
        return v

    @field_validator("sendgrid_api_key")
    @classmethod
    def validate_sendgrid_key(cls, v: Optional[str]) -> Optional[str]:
        """Validate SendGrid API key format"""
        if v and not v.startswith("SG."):
            logger.warning("SendGrid API key format may be invalid (should start with 'SG.')")
        return v

    @field_validator("sendgrid_from_email")
    @classmethod
    def validate_from_email(cls, v: Optional[str]) -> Optional[str]:
        """Validate from email format"""
        if v and "@" not in v:
            raise ValueError("Invalid email format for sendgrid_from_email")
        return v

    @field_validator("allowed_origins")
    @classmethod
    def parse_allowed_origins(cls, v: str) -> list:
        """Parse comma-separated origins"""
        return [origin.strip() for origin in v.split(",")]

    @field_validator("allowed_redirect_domains")
    @classmethod
    def parse_allowed_domains(cls, v: str) -> list:
        """Parse comma-separated domains"""
        return [domain.strip() for domain in v.split(",")]

    def get_allowed_origins(self) -> list:
        """Get list of allowed CORS origins"""
        if isinstance(self.allowed_origins, str):
            return [o.strip() for o in self.allowed_origins.split(",")]
        return self.allowed_origins

    def get_allowed_redirect_domains(self) -> list:
        """Get list of allowed redirect domains"""
        if isinstance(self.allowed_redirect_domains, str):
            return [d.strip() for d in self.allowed_redirect_domains.split(",")]
        return self.allowed_redirect_domains

    def is_sendgrid_configured(self) -> bool:
        """Check if SendGrid is properly configured"""
        return bool(self.sendgrid_api_key and self.sendgrid_from_email)

    def is_production(self) -> bool:
        """Check if running in production"""
        return self.environment.lower() == "production"


# Global settings instance
try:
    settings = Settings()
    logger.info(f"Settings loaded successfully (environment: {settings.environment})")
except Exception as e:
    logger.error(f"Failed to load settings: {e}")
    raise
