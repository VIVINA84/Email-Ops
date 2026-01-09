"""
Centralized Email Sender Service
Eliminates code duplication and provides unified email sending interface
"""

import logging
import csv
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

from config.settings import settings
from exceptions import SendGridError, EmailValidationError, EmailPersonalizationError
from utils.security import validate_email, sanitize_csv_field

logger = logging.getLogger(__name__)

# Streamlit UI compatibility wrapper
# Provides a simple functional interface expected by the UI
# Signature: send_email(to_email, subject, html_content, campaign_id, metadata)
# Returns a dict with optional message_id

def send_email(to_email: str, subject: str, html_content: str, campaign_id: str, metadata: Optional[Dict] = None) -> Dict:
    """
    Thin wrapper to send a single email using EmailSender.

    Args:
        to_email: recipient address
        subject: subject line
        html_content: HTML body
        campaign_id: campaign identifier
        metadata: optional dict containing user_id and chosen_version

    Returns:
        dict: { 'status': 'success'|'failed', 'message_id': str|None, 'error': str|None }
    """
    metadata = metadata or {}
    user_id = str(metadata.get('user_id', ''))
    variant = str(metadata.get('chosen_version', '')) or 'winner'

    sender = EmailSender()
    result = sender.send_email(
        to_email=to_email,
        subject=subject,
        body=html_content,
        campaign_id=campaign_id,
        user_id=user_id,
        variant=variant,
    )

    return {
        'status': result.status,
        'message_id': None,  # SendGrid helper does not expose message id on 202; keep None
        'error': result.error,
        'status_code': result.status_code,
    }


@dataclass
class EmailData:
    """Email data container"""

    to_email: str
    subject: str
    body: str
    campaign_id: str
    user_id: str
    variant: str
    user_data: Optional[Dict] = None


@dataclass
class SendResult:
    """Email send result"""

    user_id: str
    email: str
    variant: str
    status: str  # 'success' or 'failed'
    status_code: Optional[int] = None
    error: Optional[str] = None
    timestamp: str = None

    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class EmailSender:
    """
    Centralized email sending service with SendGrid integration.

    Handles:
    - Email validation
    - Template rendering
    - Tracking injection
    - SendGrid API calls
    - Delivery logging
    - Error handling
    """

    def __init__(self, from_email: Optional[str] = None):
        """
        Initialize email sender.

        Args:
            from_email: Sender email address (defaults to settings)

        Raises:
            SendGridError: If SendGrid is not configured
        """
        self.from_email = from_email or settings.sendgrid_from_email
        self.sg_api_key = settings.sendgrid_api_key

        if not self.sg_api_key:
            raise SendGridError("SendGrid API key not configured")

        if not self.from_email:
            raise SendGridError("SendGrid from_email not configured")

        try:
            self.sg = SendGridAPIClient(api_key=self.sg_api_key)
            logger.info("SendGrid client initialized successfully")
        except Exception as e:
            raise SendGridError(f"Failed to initialize SendGrid client: {e}") from e

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        campaign_id: str,
        user_id: str,
        variant: str,
        personalization_agent=None,
        tracking_urls: Optional[Dict] = None,
    ) -> SendResult:
        """
        Send a single email with optional personalization and tracking.

        Args:
            to_email: Recipient email address
            subject: Email subject
            body: Email body (HTML or plain text)
            campaign_id: Campaign identifier
            user_id: User identifier
            variant: Email variant (A, B, winner)
            personalization_agent: Optional personalization agent for template rendering
            tracking_urls: Optional tracking URLs for injection

        Returns:
            SendResult with status and details

        Raises:
            EmailValidationError: If email validation fails
            EmailPersonalizationError: If personalization fails
            SendGridError: If SendGrid API call fails
        """
        try:
            # Validate email
            if not validate_email(to_email):
                raise EmailValidationError(f"Invalid email address: {to_email}")

            # Personalize content if agent provided
            if personalization_agent:
                try:
                    user_data = {"email": to_email, "user_id": user_id}
                    subject = personalization_agent.render_template(subject, user_data)
                    body = personalization_agent.render_template(body, user_data)
                except Exception as e:
                    logger.warning(f"Personalization failed for {to_email}: {e}")
                    # Continue with non-personalized content

            # Inject tracking if URLs provided
            if tracking_urls:
                from agents.tracking_utils import inject_tracking_into_email

                body = inject_tracking_into_email(body, tracking_urls, campaign_id, user_id, variant)

            # Convert plain text to HTML if needed
            if "<html>" not in body.lower() and "<p>" not in body.lower():
                html_body = f"<html><body><p>{body.replace(chr(10), '</p><p>')}</p></body></html>"
            else:
                html_body = body

            # Create and send message
            message = Mail(
                from_email=self.from_email,
                to_emails=to_email,
                subject=subject,
                html_content=html_body,
            )

            response = self.sg.send(message)

            # Check response
            if response.status_code == 202:
                logger.debug(f"Email sent successfully to {to_email}")
                result = SendResult(
                    user_id=user_id,
                    email=to_email,
                    variant=variant,
                    status="success",
                    status_code=202,
                )
            else:
                logger.warning(f"SendGrid returned status {response.status_code} for {to_email}")
                result = SendResult(
                    user_id=user_id,
                    email=to_email,
                    variant=variant,
                    status="failed",
                    status_code=response.status_code,
                    error=f"SendGrid returned status {response.status_code}",
                )

            return result

        except EmailValidationError as e:
            logger.error(f"Email validation failed: {e}")
            return SendResult(
                user_id=user_id,
                email=to_email,
                variant=variant,
                status="failed",
                error=str(e),
            )
        except Exception as e:
            logger.error(f"Failed to send email to {to_email}: {e}", exc_info=True)
            return SendResult(
                user_id=user_id,
                email=to_email,
                variant=variant,
                status="failed",
                error=str(e),
            )

    def send_batch(
        self,
        emails: List[EmailData],
        personalization_agent=None,
        tracking_urls: Optional[Dict] = None,
        show_progress: bool = True,
    ) -> Tuple[List[SendResult], Dict]:
        """
        Send batch of emails.

        Args:
            emails: List of EmailData objects
            personalization_agent: Optional personalization agent
            tracking_urls: Optional tracking URLs
            show_progress: Whether to show progress

        Returns:
            Tuple of (results list, summary dict)
        """
        results = []
        summary = {
            "total": len(emails),
            "successful": 0,
            "failed": 0,
            "success_rate": "0%",
        }

        for idx, email_data in enumerate(emails, 1):
            if show_progress:
                print(f"[{idx}/{len(emails)}] Sending to {email_data.to_email}...", end=" ")

            result = self.send_email(
                to_email=email_data.to_email,
                subject=email_data.subject,
                body=email_data.body,
                campaign_id=email_data.campaign_id,
                user_id=email_data.user_id,
                variant=email_data.variant,
                personalization_agent=personalization_agent,
                tracking_urls=tracking_urls,
            )

            results.append(result)

            if result.status == "success":
                summary["successful"] += 1
                if show_progress:
                    print("✅")
            else:
                summary["failed"] += 1
                if show_progress:
                    print(f"❌ ({result.error})")

            # Log to CSV
            self._log_delivery(result)

        # Calculate success rate
        if summary["total"] > 0:
            summary["success_rate"] = f"{(summary['successful'] / summary['total'] * 100):.1f}%"

        return results, summary

    def _log_delivery(self, result: SendResult) -> None:
        """
        Log delivery result to CSV file.

        Args:
            result: SendResult object
        """
        try:
            log_file = "email_delivery_log.csv"
            file_exists = os.path.exists(log_file)

            with open(log_file, "a", newline="") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "timestamp",
                        "user_id",
                        "email",
                        "variant",
                        "status",
                        "status_code",
                        "error",
                    ],
                )

                if not file_exists:
                    writer.writeheader()

                writer.writerow({
                    "timestamp": result.timestamp,
                    "user_id": sanitize_csv_field(result.user_id),
                    "email": sanitize_csv_field(result.email),
                    "variant": sanitize_csv_field(result.variant),
                    "status": result.status,
                    "status_code": result.status_code or "",
                    "error": sanitize_csv_field(result.error or ""),
                })

        except Exception as e:
            logger.error(f"Failed to log delivery: {e}", exc_info=True)

    def get_delivery_report(self, results: List[SendResult]) -> Dict:
        """
        Generate delivery report from results.

        Args:
            results: List of SendResult objects

        Returns:
            Delivery report dictionary
        """
        if not results:
            return {
                "total_sent": 0,
                "successful": 0,
                "failed": 0,
                "success_rate": "0%",
                "details": [],
            }

        successful = sum(1 for r in results if r.status == "success")
        failed = sum(1 for r in results if r.status == "failed")
        total = len(results)

        # Group by variant
        variant_breakdown = {}
        for result in results:
            if result.variant not in variant_breakdown:
                variant_breakdown[result.variant] = {"sent": 0, "success": 0, "fail": 0}

            variant_breakdown[result.variant]["sent"] += 1
            if result.status == "success":
                variant_breakdown[result.variant]["success"] += 1
            else:
                variant_breakdown[result.variant]["fail"] += 1

        return {
            "total_sent": total,
            "successful": successful,
            "failed": failed,
            "success_rate": f"{(successful / total * 100):.1f}%" if total > 0 else "0%",
            "variant_breakdown": variant_breakdown,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "details": [
                {
                    "user_id": r.user_id,
                    "email": r.email,
                    "variant": r.variant,
                    "status": r.status,
                    "status_code": r.status_code,
                    "error": r.error,
                    "timestamp": r.timestamp,
                }
                for r in results
            ],
        }
