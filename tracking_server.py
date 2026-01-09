"""
Improved Email Tracking Server with Security Fixes
FastAPI-based tracking server for real-time email metrics collection
"""

import os
import csv
import logging
import platform
from datetime import datetime
from urllib.parse import unquote, urlparse
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, Response
from PIL import Image
from io import BytesIO

# fcntl is Unix-only, handle Windows
if platform.system() != 'Windows':
    import fcntl
else:
    # Dummy fcntl for Windows
    class DummyFcntl:
        LOCK_EX = None
        LOCK_UN = None
    fcntl = DummyFcntl()

from config.settings import settings
from config.logging_config import setup_logging
from utils.security import (
    validate_redirect_url,
    sanitize_csv_field,
    validate_campaign_id,
    validate_user_id,
)
from exceptions import InvalidRedirectError, TrackingDataError

# Setup logging
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Email Tracking Server",
    description="Real-time email tracking and metrics collection",
    version="2.0.0",
)

# Setup paths
BASE_DIR = Path(__file__).parent
LOG_DIR = Path(settings.log_path)
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "user_events_log.csv"

# Initialize CSV file if missing
if not LOG_FILE.exists():
    with open(LOG_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "event_id",
            "user_id",
            "email",
            "campaign_id",
            "event_type",
            "timestamp",
            "subject",
            "link_clicked",
            "email_variant",
        ])
    logger.info(f"Created tracking log file: {LOG_FILE}")


def create_transparent_pixel() -> bytes:
    """
    Create a 1x1 transparent PNG pixel for tracking.

    Returns:
        PNG pixel bytes
    """
    img = Image.new("RGBA", (1, 1), (255, 255, 255, 0))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def log_event(
    event_type: str,
    user_id: str,
    variant: str,
    campaign_id: str,
    email: str = "",
    link: str = "",
) -> None:
    """
    Log tracking event to CSV file with thread-safe file locking.

    Args:
        event_type: Type of event (click, open, conversion, etc.)
        user_id: User identifier
        variant: Email variant (A, B, winner)
        campaign_id: Campaign identifier
        email: User email address
        link: Link clicked or action taken

    Raises:
        TrackingDataError: If logging fails
    """
    try:
        # Validate inputs
        if not validate_campaign_id(campaign_id):
            logger.warning(f"Invalid campaign_id format: {campaign_id}")
            campaign_id = "unknown"

        if not validate_user_id(user_id):
            logger.warning(f"Invalid user_id format: {user_id}")
            user_id = "unknown"

        # Decode email
        email = unquote(email) if email else ""

        # Sanitize fields to prevent CSV injection
        event_id = int(datetime.now().timestamp() * 1000)  # Millisecond precision
        user_id_safe = sanitize_csv_field(user_id)
        email_safe = sanitize_csv_field(email)
        campaign_id_safe = sanitize_csv_field(campaign_id)
        event_type_safe = sanitize_csv_field(event_type)
        link_safe = sanitize_csv_field(link)
        variant_safe = sanitize_csv_field(variant)

        # Write to CSV with file locking (thread-safe on Unix)
        with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
            if fcntl.LOCK_EX is not None:
                # Acquire exclusive lock on Unix
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                writer = csv.writer(f)
                writer.writerow([
                    event_id,
                    user_id_safe,
                    email_safe,
                    campaign_id_safe,
                    event_type_safe,
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "",  # subject
                    link_safe,
                    variant_safe,
                ])
                logger.debug(
                    f"Logged {event_type} for {email} (variant {variant}, campaign {campaign_id})"
                )
            finally:
                if fcntl.LOCK_UN is not None:
                    # Release lock on Unix
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    except Exception as e:
        logger.error(f"Failed to log event: {e}", exc_info=True)
        raise TrackingDataError(f"Failed to log tracking event: {e}") from e


# ============================================================================
# Tracking Endpoints
# ============================================================================


@app.get("/track/click/{user_id}/{variant}/{campaign_id}/{email}")
async def track_click(
    user_id: str,
    variant: str,
    campaign_id: str,
    email: str,
    redirect: str = None,
):
    """
    Track email click with optional redirect.

    Args:
        user_id: User identifier
        variant: Email variant (A, B, winner)
        campaign_id: Campaign identifier
        email: User email (URL encoded)
        redirect: URL to redirect to (optional)

    Returns:
        Redirect response or JSON status
    """
    try:
        # Log the click event
        log_event("click", user_id, variant, campaign_id, email=email, link=redirect or "clicked_link")

        # Handle redirect if provided
        if redirect:
            try:
                redirect_url = unquote(redirect)
                # Validate redirect URL for safety
                validate_redirect_url(redirect_url)
                logger.info(f"Redirecting to: {redirect_url}")
                return RedirectResponse(url=redirect_url)
            except InvalidRedirectError as e:
                logger.warning(f"Blocked unsafe redirect: {e}")
                return {"status": "click logged", "redirect_blocked": True}

        return {"status": "click logged"}

    except Exception as e:
        logger.error(f"Error tracking click: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to track click")


@app.get("/track/click")
async def track_click_query(
    campaign_id: str,
    version: str,
    tid: str = None,
    redirect: str = None,
):
    """
    Handle click tracking with query parameters (alternative format).

    Args:
        campaign_id: Campaign identifier
        version: Email version (A or B)
        tid: Tracking ID / user ID
        redirect: URL to redirect to

    Returns:
        Redirect response or JSON status
    """
    try:
        # Validate inputs
        if not validate_campaign_id(campaign_id):
            raise HTTPException(status_code=400, detail="Invalid campaign_id format")

        # Use tid as user_id if provided
        user_id = tid if tid and validate_user_id(tid) else "unknown"
        variant = version.upper() if version in ["a", "b", "A", "B"] else "unknown"

        log_event(
            "click",
            user_id,
            variant,
            campaign_id,
            email=f"user_{user_id}@example.com",
            link=redirect or "clicked_link",
        )

        # Handle redirect
        if redirect:
            try:
                redirect_url = unquote(redirect)
                validate_redirect_url(redirect_url)
                return RedirectResponse(url=redirect_url)
            except InvalidRedirectError as e:
                logger.warning(f"Blocked unsafe redirect: {e}")
                return {"status": "click logged", "redirect_blocked": True}

        return {"status": "click logged"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error tracking click: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to track click")


@app.get("/track/open")
async def track_open(campaign_id: str, user_id: str, version: str):
    """
    Track email open with transparent pixel.

    Args:
        campaign_id: Campaign identifier
        user_id: User identifier
        version: Email version (A or B)

    Returns:
        Transparent PNG pixel
    """
    try:
        # Validate inputs
        if not validate_campaign_id(campaign_id):
            logger.warning(f"Invalid campaign_id: {campaign_id}")
            campaign_id = "unknown"

        if not validate_user_id(user_id):
            logger.warning(f"Invalid user_id: {user_id}")
            user_id = "unknown"

        # Log the open event
        log_event("open", user_id, version, campaign_id)

        # Return transparent pixel
        pixel_data = create_transparent_pixel()
        return Response(content=pixel_data, media_type="image/png")

    except Exception as e:
        logger.error(f"Error tracking open: {e}", exc_info=True)
        # Still return pixel even on error
        pixel_data = create_transparent_pixel()
        return Response(content=pixel_data, media_type="image/png")


@app.get("/track/convert/{user_id}/{variant}/{campaign_id}/{email}")
async def track_convert(user_id: str, variant: str, campaign_id: str, email: str):
    """
    Track email conversion/redemption.

    Args:
        user_id: User identifier
        variant: Email variant
        campaign_id: Campaign identifier
        email: User email

    Returns:
        JSON status
    """
    try:
        log_event("conversion", user_id, variant, campaign_id, email=email, link="offer_redeemed")
        return {"status": "conversion logged"}
    except Exception as e:
        logger.error(f"Error tracking conversion: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to track conversion")


@app.post("/")
async def sendgrid_webhook(request: Request):
    """
    Handle SendGrid webhook events for email tracking.

    Args:
        request: FastAPI request object

    Returns:
        JSON status
    """
    try:
        request_data = await request.json()
        logger.debug(f"Received SendGrid webhook")

        # SendGrid sends arrays of events
        if isinstance(request_data, list):
            for event in request_data:
                process_sendgrid_event(event)
        else:
            process_sendgrid_event(request_data)

        return {"status": "webhook processed"}

    except Exception as e:
        logger.error(f"Error processing webhook: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


def process_sendgrid_event(event: dict) -> None:
    """
    Process individual SendGrid event data.

    Args:
        event: SendGrid event dictionary
    """
    try:
        event_type = event.get("event")
        email = event.get("email", "")
        user_id = event.get("user_id")
        campaign_id = event.get("campaign_id")
        variant = event.get("variant", "unknown")

        # For click events, parse the URL to extract tracking data
        if event_type == "click":
            url = event.get("url", "")
            if url:
                try:
                    parsed = urlparse(url)
                    path_parts = parsed.path.strip("/").split("/")

                    if len(path_parts) >= 6 and path_parts[0] == "track" and path_parts[1] == "click":
                        try:
                            user_id = int(path_parts[2])
                        except (ValueError, IndexError):
                            pass

                        if len(path_parts) > 3:
                            variant = path_parts[3]
                        if len(path_parts) > 4:
                            campaign_id = path_parts[4]
                        if len(path_parts) > 5:
                            parsed_email = unquote(path_parts[5])
                            if parsed_email and not parsed_email.startswith("{"):
                                email = parsed_email
                except Exception as e:
                    logger.warning(f"Failed to parse click URL: {e}")

        # Extract from custom_args if not in main event
        custom_args = event.get("custom_args", {})
        if not user_id:
            user_id = custom_args.get("user_id")
        if not campaign_id:
            campaign_id = custom_args.get("campaign_id")

        # Convert user_id to string if possible
        user_id = str(user_id) if user_id else "unknown"

        # Map SendGrid events to our tracking events
        if event_type in ["delivered", "bounce", "spamreport", "unsubscribe", "click"]:
            event_name = event_type if event_type == "click" else f"sendgrid_{event_type}"
            link = event.get("url") if event_type == "click" else event_type

            log_event(
                event_name,
                user_id,
                variant,
                campaign_id or "unknown",
                email=email,
                link=link,
            )

            logger.debug(f"Processed SendGrid event: {event_type} for {email}")

    except Exception as e:
        logger.error(f"Error processing SendGrid event: {e}", exc_info=True)


# ============================================================================
# Health Check Endpoints
# ============================================================================


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "log_file": str(LOG_FILE),
        "log_file_exists": LOG_FILE.exists(),
    }


@app.get("/metrics")
async def get_metrics():
    """Get basic metrics from tracking log"""
    try:
        if not LOG_FILE.exists():
            return {"error": "Log file not found"}

        with open(LOG_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            events = list(reader)

        # Calculate metrics
        total_events = len(events)
        event_types = {}
        campaigns = {}

        for event in events:
            event_type = event.get("event_type", "unknown")
            campaign_id = event.get("campaign_id", "unknown")

            event_types[event_type] = event_types.get(event_type, 0) + 1
            campaigns[campaign_id] = campaigns.get(campaign_id, 0) + 1

        return {
            "total_events": total_events,
            "event_types": event_types,
            "campaigns": campaigns,
            "timestamp": datetime.now().isoformat(),
        }

    except Exception as e:
        logger.error(f"Error calculating metrics: {e}", exc_info=True)
        return {"error": str(e)}


# ============================================================================
# Startup and Shutdown
# ============================================================================


@app.on_event("startup")
async def startup_event():
    """Startup event handler"""
    logger.info("Email Tracking Server starting...")
    logger.info(f"Tracking log file: {LOG_FILE}")
    logger.info(f"Server running on: {settings.tracking_server_url}")


@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown event handler"""
    logger.info("Email Tracking Server shutting down...")


# ============================================================================
# Main Entry Point
# ============================================================================


if __name__ == "__main__":
    import uvicorn

    logger.info("Starting Email Tracking Server...")
    logger.info(f"Logs will be saved to: {LOG_FILE}")
    logger.info(f"Server will run on: http://0.0.0.0:{settings.tracking_server_port}")
    logger.info("Press Ctrl+C to stop the server\n")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.tracking_server_port,
        log_level=settings.log_level.lower(),
    )
