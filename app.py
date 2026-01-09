"""
EmailOps FastAPI Application
Enhanced email campaign automation with real-time tracking and analytics
"""

from fastapi import FastAPI, Request, BackgroundTasks, HTTPException, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
import os
import json
import asyncio
from datetime import datetime
import base64
from io import BytesIO
from PIL import Image
import pandas as pd
import glob
import uuid

# Import our email ops orchestrator and utilities
from agents.orchestrator_agent import EmailOpsOrchestrator
from agents.utils import get_default_llm_config
from agents.tracking_utils import (
    MetricsTracker, generate_tracking_urls, generate_open_tracking_pixel,
    create_tracking_pixel_html, inject_tracking_into_email, parse_tracking_data
)

# Pydantic Models
class CampaignRequest(BaseModel):
    campaign_brief: str = Field(..., min_length=1, description="Campaign brief description")

class SendEmailRequest(BaseModel):
    method: str = Field(..., description="Email sending method: 'sendgrid'")

class SendGridWebhookEvent(BaseModel):
    email: str
    event: str
    timestamp: int
    campaign_id: Optional[str] = None
    user_id: Optional[str] = None
    ip: Optional[str] = None
    useragent: Optional[str] = None
    url: Optional[str] = None

class SendGridWebhook(BaseModel):
    events: List[SendGridWebhookEvent]

# FastAPI App Setup
app = FastAPI(
    title="EmailOps API",
    description="AI-powered email campaign automation with real-time tracking",
    version="2.0.0"
)

# CORS Middleware - Restrict to allowed origins
from config.settings import settings

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

# Static Files and Templates
app.mount("/static", StaticFiles(directory="static", html=True), name="static")
templates = Jinja2Templates(directory="templates")

# Global instances
orchestrator = None
metrics_tracker = MetricsTracker()
active_connections: List[WebSocket] = []

def init_orchestrator():
    """Initialize the email orchestrator"""
    global orchestrator
    if orchestrator is None:
        llm_config = get_default_llm_config()
        data_path = "data"
        output_path = "outputs"
        orchestrator = EmailOpsOrchestrator(data_path=data_path, output_path=output_path, llm_config=llm_config)
    return orchestrator

def create_transparent_pixel() -> bytes:
    """Create a 1x1 transparent PNG pixel for tracking"""
    img = Image.new('RGBA', (1, 1), (255, 255, 255, 0))
    buffer = BytesIO()
    img.save(buffer, format='PNG')
    return buffer.getvalue()

async def broadcast_metrics_update(campaign_id: str, metrics: Dict[str, Any]):
    """Broadcast metrics update to all connected WebSocket clients"""
    for connection in active_connections:
        try:
            await connection.send_json({
                "type": "metrics_update",
                "campaign_id": campaign_id,
                "metrics": metrics,
                "timestamp": datetime.now().isoformat()
            })
        except Exception as e:
            print(f"Error broadcasting to client: {e}")
            active_connections.remove(connection)

# Session storage for campaign data (in production, use proper database)
campaign_sessions = {}

# Routes

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Main dashboard page"""
    # Check API keys status
    openai_key = os.getenv("OPENAI_API_KEY")
    sendgrid_key = os.getenv("SENDGRID_API_KEY")

    config_status = {
        "openai_configured": bool(openai_key),
        "sendgrid_configured": bool(sendgrid_key)
    }

    return templates.TemplateResponse("index.html", {
        "request": request,
        "config_status": config_status
    })

@app.post("/upload/campaign_brief")
async def upload_campaign_brief(file: UploadFile = File(...)):
    """Upload campaign brief CSV file"""
    try:
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are allowed")

        # Read and validate CSV
        content = await file.read()
        df = pd.read_csv(BytesIO(content))

        # Validate required columns
        required_cols = ['campaign_id', 'brief', 'campaign_name', 'campaign_type', 'cta']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise HTTPException(status_code=400, detail=f"Missing required columns: {missing_cols}")

        # Save file
        os.makedirs('data', exist_ok=True)
        file_path = 'data/campaign_brief.csv'
        with open(file_path, 'wb') as f:
            f.write(content)

        # Store in session
        session_id = str(uuid.uuid4())
        campaign_sessions[session_id] = {
            'campaign_brief_df': df.to_dict('records'),
            'campaign_brief_file': file_path,
            'uploaded_at': datetime.now().isoformat()
        }

        return {
            "success": True,
            "session_id": session_id,
            "campaigns": df.to_dict('records'),
            "message": f"Uploaded {len(df)} campaign briefs"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload/user_data")
async def upload_user_data(file: UploadFile = File(...)):
    """Upload user data CSV file"""
    try:
        if not file.filename.endswith('.csv'):
            raise HTTPException(status_code=400, detail="Only CSV files are allowed")

        # Read and validate CSV
        content = await file.read()
        df = pd.read_csv(BytesIO(content))

        # Basic validation - check for email column
        if 'email' not in df.columns:
            raise HTTPException(status_code=400, detail="CSV must contain an 'email' column")

        # Save file
        os.makedirs('data', exist_ok=True)
        file_path = 'data/user_data.csv'
        with open(file_path, 'wb') as f:
            f.write(content)

        # Analyze user data
        analysis = {
            "total_users": len(df),
            "columns": list(df.columns),
            "subscription_status": None,
            "location_distribution": None
        }

        if 'subscription_status' in df.columns:
            status_counts = df['subscription_status'].value_counts().to_dict()
            analysis["subscription_status"] = status_counts

        if 'location' in df.columns:
            location_counts = df['location'].value_counts().head(5).to_dict()
            analysis["location_distribution"] = location_counts

        return {
            "success": True,
            "analysis": analysis,
            "preview": df.head(10).to_dict('records'),
            "message": f"Uploaded {len(df)} user records"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/campaigns/list")
async def list_campaigns():
    """List available campaigns from uploaded brief"""
    try:
        if os.path.exists('data/campaign_brief.csv'):
            df = pd.read_csv('data/campaign_brief.csv')
            return {"campaigns": df.to_dict('records')}
        else:
            return {"campaigns": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/run_campaign_pipeline")
async def run_campaign_pipeline(request: dict):
    """Run campaign pipeline for selected campaign"""
    try:
        campaign_id = request.get('campaign_id')
        if not campaign_id:
            raise HTTPException(status_code=400, detail="Campaign ID is required")

        # Load campaign brief
        if not os.path.exists('data/campaign_brief.csv'):
            raise HTTPException(status_code=400, detail="Campaign brief not uploaded")

        df = pd.read_csv('data/campaign_brief.csv').reset_index(drop=True)
        campaign_row = df[df['campaign_id'] == campaign_id]
        if campaign_row.empty:
            raise HTTPException(status_code=404, detail="Campaign not found")

        campaign_data = campaign_row.iloc[0]
        campaign_brief = campaign_data['brief']

        # Initialize orchestrator and run pipeline
        orch = init_orchestrator()
        report = orch.run_pipeline(campaign_brief)

        # Load latest results
        output_files = glob.glob('outputs/campaign_report_*.json')
        results = {}
        if output_files:
            latest_file = max(output_files, key=os.path.getctime)
            with open(latest_file, 'r') as f:
                results = json.load(f)

        # Store results in session
        session_id = str(uuid.uuid4())
        campaign_sessions[session_id] = {
            'campaign_id': campaign_id,
            'campaign_data': campaign_data.to_dict(),
            'results': results,
            'timestamp': datetime.now().isoformat()
        }

        return {
            "success": True,
            "session_id": session_id,
            "message": "Pipeline completed successfully"
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/results/{session_id}")
async def show_results(session_id: str, request: Request):
    """Display campaign results"""
    try:
        if session_id not in campaign_sessions:
            raise HTTPException(status_code=404, detail="Session not found")

        session_data = campaign_sessions[session_id]
        results = session_data['results']

        return templates.TemplateResponse("results.html", {
            "request": request,
            "session_id": session_id,
            "campaign_data": session_data['campaign_data'],
            "results": results
        })

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/campaigns", response_class=HTMLResponse)
async def campaigns(request: Request):
    """Campaign management page"""
    return templates.TemplateResponse("campaigns.html", {"request": request})

@app.post("/run_campaign")
async def run_campaign(campaign: CampaignRequest, background_tasks: BackgroundTasks):
    """Run a new campaign pipeline"""
    try:
        if not campaign.campaign_brief.strip():
            raise HTTPException(status_code=400, detail="Campaign brief is required")

        # Initialize orchestrator
        orch = init_orchestrator()

        # Run the pipeline (this will prepare but not send emails)
        report = orch.run_pipeline(campaign.campaign_brief)

        # Get the campaign data for display
        # Load the latest results to get the email_versions from personalization agent
        import glob
        output_files = glob.glob('outputs/campaign_report_*.json')
        email_versions = {}
        if output_files:
            latest_file = max(output_files, key=os.path.getctime)
            with open(latest_file, 'r') as f:
                latest_results = json.load(f)
                email_versions = latest_results.get('email_versions', {})

        campaign_data = {
            'campaign_id': orch.campaign_data['campaign_id'],
            'campaign_brief': campaign.campaign_brief,
            'strategy': orch.campaign_data['strategy'],
            'audience_size': len(orch.campaign_data['audience']),
            'audience': orch.campaign_data['audience'][:5],  # Show first 5 users
            'email_versions': email_versions,  # Use actual generated email versions
            'compliance_report': orch.campaign_data['compliance_report'],
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }

        # Generate tracking URLs for the campaign
        tracking_urls = generate_tracking_urls(campaign_data['campaign_id'])
        campaign_data['tracking_urls'] = tracking_urls

        return {
            'success': True,
            'campaign_data': campaign_data,
            'report': json.loads(report) if report else None
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/send_emails")
async def send_emails(send_request: SendEmailRequest, background_tasks: BackgroundTasks):
    """Send emails using background tasks"""
    try:
        if send_request.method not in ['sendgrid']:
            raise HTTPException(status_code=400, detail="Invalid sending method")

        orch = init_orchestrator()
        if not hasattr(orch, 'campaign_data'):
            raise HTTPException(status_code=400, detail="No campaign prepared. Run a campaign first.")

        # Add email sending to background tasks
        if send_request.method == 'sendgrid':
            background_tasks.add_task(send_emails_via_sendgrid_background, orch)

        return {"success": True, "message": f"Email sending started via {send_request.method.upper()}"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/analytics", response_class=HTMLResponse)
async def analytics(request: Request):
    """SendGrid analytics dashboard"""
    try:
        orch = init_orchestrator()
        return templates.TemplateResponse("analytics.html", {"request": request})
    except Exception as e:
        return templates.TemplateResponse("error.html", {"request": request, "error": str(e)})

@app.get("/logs", response_class=HTMLResponse)
async def view_logs(request: Request):
    """View user events log CSV"""
    try:
        log_file = "log/user_events_log.csv"
        if os.path.exists(log_file):
            df = pd.read_csv(log_file)
            logs = df.to_dict('records')
            columns = list(df.columns)
        else:
            logs = []
            columns = []

        return templates.TemplateResponse("logs.html", {
            "request": request,
            "logs": logs,
            "columns": columns
        })
    except Exception as e:
        return templates.TemplateResponse("error.html", {"request": request, "error": str(e)})

# Tracking Endpoints

@app.get("/track/open")
async def track_open(campaign_id: str, user_id: str, version: str, background_tasks: BackgroundTasks):
    """Track email opens with transparent pixel"""
    try:
        # Record the open event
        metrics_tracker.record_open(campaign_id, user_id, version)

        # Broadcast metrics update
        metrics = metrics_tracker.calculate_metrics(campaign_id, 100, 100)  # Placeholder totals
        background_tasks.add_task(broadcast_metrics_update, campaign_id, metrics)

        # Return transparent pixel
        pixel_data = create_transparent_pixel()
        return Response(content=pixel_data, media_type="image/png")

    except Exception as e:
        print(f"Error tracking open: {e}")
        pixel_data = create_transparent_pixel()
        return Response(content=pixel_data, media_type="image/png")

@app.get("/track/click")
async def track_click(
    campaign_id: str,
    user_id: str,
    version: str,
    tid: str,
    redirect: str,
    background_tasks: BackgroundTasks
):
    """Track email clicks and redirect"""
    try:
        # Record the click event
        metrics_tracker.record_click(campaign_id, user_id, version, tid)

        # Broadcast metrics update
        metrics = metrics_tracker.calculate_metrics(campaign_id, 100, 100)  # Placeholder totals
        background_tasks.add_task(broadcast_metrics_update, campaign_id, metrics)

        # Redirect to original URL
        return RedirectResponse(url=redirect)

    except Exception as e:
        print(f"Error tracking click: {e}")
        return RedirectResponse(url=redirect)

# SendGrid Webhook Endpoint

@app.post("/webhooks/sendgrid")
async def sendgrid_webhook(webhook: SendGridWebhook, background_tasks: BackgroundTasks):
    """Handle SendGrid webhook events"""
    try:
        for event in webhook.events:
            if event.event == "open":
                metrics_tracker.record_open(
                    event.campaign_id or "unknown",
                    event.user_id or event.email,
                    "unknown"  # Version not available in webhook
                )
            elif event.event == "click":
                # For clicks, we'd need additional tracking ID logic
                pass

        # Broadcast updated metrics
        background_tasks.add_task(broadcast_metrics_update, "global", {})

        return {"status": "received"}

    except Exception as e:
        print(f"Error processing webhook: {e}")
        raise HTTPException(status_code=500, detail="Webhook processing failed")

# WebSocket Endpoint for Real-time Analytics

@app.websocket("/ws/analytics")
async def websocket_analytics(websocket: WebSocket):
    """WebSocket endpoint for real-time analytics updates"""
    await websocket.accept()
    active_connections.append(websocket)

    try:
        while True:
            # Keep connection alive and wait for client messages
            data = await websocket.receive_text()
            # Could handle client requests for specific metrics here

    except WebSocketDisconnect:
        if websocket in active_connections:
            active_connections.remove(websocket)

# API Endpoints for Metrics

@app.get("/api/metrics/{campaign_id}")
async def get_campaign_metrics(campaign_id: str):
    """Get metrics for a specific campaign"""
    try:
        metrics = metrics_tracker.calculate_metrics(campaign_id, 100, 100)  # Placeholder totals
        return metrics
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sendgrid/stats")
async def get_sendgrid_stats(days: int = 7):
    """Get SendGrid analytics stats"""
    try:
        orch = init_orchestrator()
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now().replace(day=datetime.now().day - days)).strftime('%Y-%m-%d')

        stats = orch.sendgrid_analytics.get_email_stats(start_date, end_date)
        insights = orch.sendgrid_analytics.get_campaign_insights(stats) if stats else None

        return {
            "stats": stats,
            "insights": insights,
            "date_range": {"start": start_date, "end": end_date}
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Background Task Functions

async def send_emails_via_sendgrid_background(orch: EmailOpsOrchestrator):
    """Background task for SendGrid email sending"""
    try:
        result = orch.send_emails_via_sendgrid()
        print(f"SendGrid sending completed: {result}")
    except Exception as e:
        print(f"Error in SendGrid sending: {e}")

# Health Check
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

# NOTE: Do not start the server from this module. Use `run_web_ui.py` or the uvicorn CLI
# to start the app (for example: `uvicorn app:app --reload`).
# This file exposes the FastAPI `app` object so other tools (e.g., Streamlit) can import it
# without starting the server automatically. Starting Uvicorn here can cause signal
# registration errors when the module is executed in a non-main thread (e.g., Streamlit).
