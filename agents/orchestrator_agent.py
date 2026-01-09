"""
orchestrator_agent.py
--------------------
Controls the sequential workflow between all Email Ops Agents using AutoGen.

All agents now properly use AutoGen's conversation patterns with LLM integration.
"""

import os
import json
import csv
import subprocess
import time
import signal
import sys
from datetime import datetime, timedelta
from typing import Dict, Any

from dotenv import load_dotenv
load_dotenv()

# Import utilities
from .utils import get_default_llm_config, validate_config

# Import AutoGen-based agents
from .strategy_agent import StrategyAgent
from .segmentation_agent import SegmentationAgent
from .personalization_agent import PersonalizationAgent
from .AB_Testing_agent import ABTestingAgent
from .deliverability_agent import DeliverabilityAgent
from .reporting_agent import ReportingAgent
from .sendgrid_analytics import SendGridAnalytics


class EmailOpsOrchestrator:
    """
    Orchestrates the complete email campaign automation pipeline using AutoGen agents.
    
    Pipeline Flow:
    1. StrategyAgent - Generate campaign strategy
    2. SegmentationAgent - Identify target audience
    3. PersonalizationAgent - Create email content variations
    4. ABTestingAgent - Select winning email version
    5. DeliverabilityAgent - Validate compliance
    6. ReportingAgent - Generate final report
    """
    
    def __init__(self, data_path: str = "data", output_path: str = "outputs", llm_config: Dict[str, Any] = None):
        """
        Initialize orchestrator with all AutoGen agents.

        Args:
            data_path: Path to data directory
            output_path: Path to save outputs
            llm_config: LLM configuration dict (model, api_key, etc.)
        """
        self.data_path = data_path
        self.output_path = output_path
        os.makedirs(self.output_path, exist_ok=True)
        self.logs = []

        # Use optimized default configuration
        self.llm_config = llm_config or get_default_llm_config()
        if not validate_config(self.llm_config):
            raise ValueError("Invalid LLM configuration")
        
        # Initialize all agents with AutoGen configuration
        print("Initializing AutoGen agents...")
        
        self.strategy_agent = StrategyAgent(llm_config=self.llm_config)
        print("✓ StrategyAgent initialized")
        
        self.segmentation_agent = SegmentationAgent(
            llm_config=self.llm_config, 
            data_path=self.data_path
        )
        print("✓ SegmentationAgent initialized")
        
        self.personalization_agent = PersonalizationAgent(llm_config=self.llm_config)
        print("✓ PersonalizationAgent initialized")
        
        self.ab_test_agent = ABTestingAgent(llm_config=self.llm_config)
        print("✓ ABTestingAgent initialized")
        
        self.deliverability_agent = DeliverabilityAgent(llm_config=self.llm_config)
        print("✓ DeliverabilityAgent initialized")
        
        self.reporting_agent = ReportingAgent(
            llm_config=self.llm_config,
            data_path=self.data_path
        )
        print("✓ ReportingAgent initialized")

        self.sendgrid_analytics = SendGridAnalytics()
        print("✓ SendGridAnalytics initialized")

        # Initialize tracking server process
        self.tracking_server_process = None

        print("All agents ready!\n")

    def is_port_in_use(self, port: int) -> bool:
        """
        Check if a port is already in use.

        Args:
            port: Port number to check

        Returns:
            bool: True if port is in use, False otherwise
        """
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('localhost', port))
                return False
            except socket.error:
                return True

    def start_tracking_server(self):
        """
        Start the tracking server in the background for collecting real email metrics.
        """
        # Check if port 5000 is already in use
        if self.is_port_in_use(5000):
            print("✓ Tracking server already running on port 5000")
            return True

        if self.tracking_server_process and self.tracking_server_process.poll() is None:
            print("✓ Tracking server already running")
            return True

        try:
            print("🚀 Starting tracking server for real-time metrics collection...")
            # Start tracking server as background process
            self.tracking_server_process = subprocess.Popen(
                [sys.executable, "tracking_server.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.getcwd()
            )

            # Wait a moment for server to start
            time.sleep(2)

            # Check if process is still running
            if self.tracking_server_process.poll() is None:
                print("✓ Tracking server started successfully on http://localhost:5000")
                return True
            else:
                stdout, stderr = self.tracking_server_process.communicate()
                print(f"❌ Failed to start tracking server: {stderr.decode()}")
                return False

        except Exception as e:
            print(f"❌ Error starting tracking server: {e}")
            return False

    def stop_tracking_server(self):
        """
        Stop the tracking server if it's running.
        """
        if self.tracking_server_process and self.tracking_server_process.poll() is None:
            print("🛑 Stopping tracking server...")
            try:
                # Send SIGTERM first
                self.tracking_server_process.terminate()
                # Wait up to 5 seconds for graceful shutdown
                self.tracking_server_process.wait(timeout=5)
                print("✓ Tracking server stopped successfully")
            except subprocess.TimeoutExpired:
                # Force kill if it doesn't respond
                self.tracking_server_process.kill()
                self.tracking_server_process.wait()
                print("✓ Tracking server force-stopped")
        else:
            print("✓ Tracking server not running")

    def wait_for_user_interactions(self, wait_minutes: int = 5):
        """
        Wait for user interactions with a progress indicator.

        Args:
            wait_minutes: Minutes to wait for user interactions
        """
        print(f"⏳ Waiting {wait_minutes} minutes for real user interactions...")
        print("   Users can now open emails and click links to generate real metrics")
        print("   Press Ctrl+C to skip waiting and proceed with current metrics")

        try:
            total_seconds = wait_minutes * 60
            for i in range(total_seconds):
                remaining_minutes = (total_seconds - i - 1) // 60
                remaining_seconds = (total_seconds - i - 1) % 60

                # Update progress every 10 seconds
                if i % 10 == 0:
                    print(f"   ⏱️  Time remaining: {remaining_minutes:02d}:{remaining_seconds:02d} "
                          f"(Progress: {i*100//total_seconds:3d}%)", end='\r')

                time.sleep(1)

            print(f"\n✓ Wait period completed - collecting final metrics")

        except KeyboardInterrupt:
            print(f"\n⏭️  Wait interrupted by user - proceeding with current metrics")

    def log(self, step, data):
        """Store intermediate results for debugging & audit trail."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = {"timestamp": timestamp, "step": step, "data": data}
        self.logs.append(log_entry)
        print(f"[{timestamp}] {step} completed")
        return data
    
    def run_pipeline(self, campaign_brief: str, test_mode: bool = True, wait_minutes: int = 5):
        """
        Run the complete email campaign automation pipeline with real A/B testing.

        Args:
            campaign_brief: Description of the campaign goals
            test_mode: If True, send to first 5 users only to conserve credits
            wait_minutes: Minutes to wait for metrics collection before A/B testing

        Returns:
            dict: Final campaign report
        """
        print("\n" + "="*70)
        print("🚀 STARTING EMAIL CAMPAIGN AUTOMATION PIPELINE")
        print("="*70 + "\n")

        # ====================================================================
        # STEP 1: Strategy Generation
        # ====================================================================
        print("📋 STEP 1: Generating Campaign Strategy...")
        print("-" * 70)
        strategy = self.strategy_agent.generate_strategy(campaign_brief)
        self.log("StrategyAgent", strategy)
        strategy_chat = self.strategy_agent.get_chat_history()

        print(f"✓ Strategy Type: {strategy.get('campaign_type', 'N/A')}")
        print(f"✓ Timing: {strategy.get('timing', 'N/A')}")
        print(f"✓ CTA: {strategy.get('cta', 'N/A')}\n")

        # ====================================================================
        # STEP 2: Audience Segmentation
        # ====================================================================
        print("👥 STEP 2: Segmenting Target Audience...")
        print("-" * 70)
        audience = self.segmentation_agent.segment_users(strategy, campaign_brief)
        self.log("SegmentationAgent", f"{len(audience)} users selected")
        segmentation_chat = self.segmentation_agent.get_chat_history()

        print(f"✓ Target Audience: {len(audience)} users\n")

        # ====================================================================
        # STEP 3: Email Personalization
        # ====================================================================
        print("✉️  STEP 3: Creating Personalized Email Versions...")
        print("-" * 70)
        email_versions = self.personalization_agent.generate_emails(strategy, audience)
        self.log("PersonalizationAgent", f"{len(email_versions)} versions created")
        personalization_chat = self.personalization_agent.get_chat_history()

        print(f"✓ Version A: {email_versions.get('version_a', {}).get('approach', 'N/A')}")
        print(f"✓ Version B: {email_versions.get('version_b', {}).get('approach', 'N/A')}\n")

        # ====================================================================
        # STEP 4: Prepare for Real A/B Testing
        # ====================================================================
        print("🔬 STEP 4: Preparing for Real A/B Testing...")
        print("-" * 70)

        # Generate campaign ID for tracking
        campaign_id = f"C{datetime.now().strftime('%Y%m%d%H%M%S')}"

        print("✓ Campaign ID generated for real A/B testing")
        print("✓ Both A/B versions will be sent to collect real user data\n")

        # ====================================================================
        # STEP 5: Start Tracking Server for Real Metrics Collection
        # ====================================================================
        print("🚀 STEP 5: Starting Tracking Server for Real Metrics...")
        print("-" * 70)

        # Start tracking server for collecting real email metrics
        if not self.start_tracking_server():
            print("⚠️  Warning: Could not start tracking server - proceeding without real-time metrics")
        else:
            print("✓ Tracking server ready for real-time email tracking\n")

        # ====================================================================
        # STEP 6: Send Both A/B Versions for Real Testing
        # ====================================================================
        print("📤 STEP 6: Sending Both A/B Versions for Real Testing...")
        print("-" * 70)

        # Prepare email versions for sending (both versions for real A/B testing)
        test_audience = audience[:5]  # First 5 users for A/B testing (2-3 each)
        print(f"✓ Sending both A/B versions to first {len(test_audience)} users for real A/B testing")

        # Store campaign data for sending
        self.campaign_data = {
            'campaign_id': campaign_id,
            'email_versions': email_versions,  # Both versions for A/B testing
            'audience': test_audience,
            'personalization_agent': self.personalization_agent,
            'segmentation_agent': self.segmentation_agent,
            'strategy': strategy,
            'campaign_brief': campaign_brief
        }

        # Send both A/B versions to test audience (both variants to the same recipients)
        delivery_report = self.deliverability_agent.send_both_versions_to_users(
            campaign_id=campaign_id,
            email_versions=email_versions,
            users=test_audience,
            personalization_agent=self.personalization_agent,
            test_mode=True
        )
        self.log("ABTestEmailDelivery", delivery_report)

        if delivery_report:
            sent_count = delivery_report.get('total_sent', 0)
            success_rate = delivery_report.get('success_rate', 'N/A')
            variant_breakdown = delivery_report.get('variant_breakdown', {})
            version_a_sent = variant_breakdown.get('A', {}).get('sent', 0)
            version_b_sent = variant_breakdown.get('B', {}).get('sent', 0)
            print(f"✓ A/B test emails sent: {sent_count} total")
            print(f"✓ Version A sent to: {version_a_sent} users")
            print(f"✓ Version B sent to: {version_b_sent} users")
            print(f"✓ Success rate: {success_rate}")
        else:
            print("❌ A/B test email sending failed")
            return None

        print(f"✓ Campaign ID: {campaign_id}")
        print("✓ A/B test emails sent with tracking enabled\n")

        # ====================================================================
        # STEP 6.5: Theoretical Winner Selection & Test Send
        # This step uses the ABTestingAgent with strategy fallback to select
        # a theoretical winner immediately after A/B test sends, then
        # sends the winner version to the same first 5 users for validation.
        # ====================================================================
        print("📤 STEP 6.5: Theoretical Winner Selection & Sending Winner to First 5 Users (Test)...")
        try:
            ab_result = self.ab_test_agent.run_ab_test(email_versions, test_audience, strategy)
            self.log("ABTestTheoretical", ab_result)

            # Determine winner version key
            winner_theory = ab_result.get('winner', 'A')
            winner_version_key = f"version_{winner_theory.lower()}"
            winner_version = email_versions.get(winner_version_key, email_versions.get('version_a', {}))

            # Send winner version to first 5 users as a test
            winner_test_report = self.deliverability_agent._send_winner_emails(
                campaign_id=f"{campaign_id}_WINNER_TEST_THEORY",
                winner_version=winner_version,
                audience=test_audience,
                personalization_agent=self.personalization_agent,
                test_mode=True
            )
            self.log("WinnerTheoryTestSend", winner_test_report)

            if winner_test_report:
                print(f"✓ Theoretical winner test send complete: {winner_theory}")
                print(f"  - Total Sent: {winner_test_report.get('total_sent', 0)}")
                print(f"  - Successful: {winner_test_report.get('successful', 0)}")
                print(f"  - Failed: {winner_test_report.get('failed', 0)}")
                print(f"  - Success Rate: {winner_test_report.get('success_rate', 'N/A')}")
            else:
                print("⚠️  Theoretical winner test send report unavailable")

        except Exception as e:
            print(f"⚠️  Theoretical winner test send failed: {str(e)}")
            winner_test_report = None


        # ====================================================================
        # STEP 7: Skip Waiting for User Interactions (Real-time metrics collection)
        # ====================================================================
        print("⏳ STEP 7: Skipping wait period - proceeding with available metrics...")
        print("-" * 70)
        print("✓ Proceeding immediately with current metrics\n")

        # ====================================================================
        # STEP 8: Analyze Real A/B Test Results and Select Winner
        # ====================================================================
        print("🔬 STEP 8: Analyzing Real A/B Test Results and Selecting Winner...")
        print("-" * 70)

        # Get actual metrics from tracking data for both versions
        from agents.tracking_utils import MetricsTracker
        metrics_tracker = MetricsTracker()

        # Calculate metrics for both A and B versions
        real_metrics = metrics_tracker.calculate_real_ab_metrics(campaign_id, email_versions)

        if real_metrics and real_metrics.get('has_data', False):
            print("✓ Real performance data collected for both A/B versions")

            # Determine real metrics winner (non-binding) for reporting and comparison, but DO NOT override
            # the AB test winner chosen earlier. We'll compute a 'real_winner' and mark mismatch if present.
            real_winner = real_metrics.get('winner')
            real_winner_stats = real_metrics.get('winner_stats', {})
            real_loser_stats = real_metrics.get('loser_stats', {})

            print(f"✓ Real winner (non-binding): {real_winner.upper() if real_winner else 'N/A'}")
            print(f"✓ Real winner stats: {real_winner_stats.get('summary', 'N/A')}")
            print(f"✓ Real loser stats: {real_loser_stats.get('summary', 'N/A')}")
        else:
            print("⚠️  No real metrics collected yet - selecting winner theoretically")
            # If we computed an ab_result earlier (theoretical), reuse it; otherwise re-run
            if 'ab_result' not in locals() or not ab_result:
                ab_result = self.ab_test_agent.run_ab_test(email_versions, test_audience, strategy)
            winner = ab_result.get('winner', 'A')

        # Create or update A/B result structure for downstream processing; keep original AB test winner as canonical
        if 'ab_result' not in locals() or not ab_result:
            ab_result = {
                # Preserve the original AB selection method if available (user_events/strategy). If none,
                # store how this analysis was sourced via 'analysis_data_source'. Do not override 'method'.
                'analysis_data_source': 'real_data' if real_metrics and real_metrics.get('has_data', False) else 'theoretical',
                'real_metrics': real_metrics,
                'email_versions': email_versions
            }
        else:
            # Update existing ab_result from Step 6.5 to include real metrics and method without overriding fallback_reason
            ab_result['real_metrics'] = real_metrics
            ab_result['analysis_data_source'] = 'real_data' if real_metrics and real_metrics.get('has_data', False) else ab_result.get('analysis_data_source', 'theoretical')
            ab_result['email_versions'] = email_versions

        # Annotate whether real metrics find a different winner
        if real_metrics and real_metrics.get('has_data', False) and real_metrics.get('winner'):
            real_w = str(real_metrics.get('winner')).upper()
            if real_w != str(ab_result.get('winner')).upper():
                ab_result['real_winner'] = real_w
                ab_result['winner_mismatch'] = True
                print(f"⚠️ Winner mismatch: ABTest winner is {ab_result.get('winner')}, real metrics suggest {real_w}")
            else:
                ab_result['winner_mismatch'] = False

        self.log("RealABTestAnalysis", ab_result)

        # Derive a safe winner label from ab_result; do not assume a local 'winner' exists
        safe_winner = str(ab_result.get('winner', 'N/A')).upper()
        print(f"✓ A/B testing analysis complete - Winner: {safe_winner}\n")

        # NOTE: We intentionally skip an additional winner test send here because
        # a theoretical winner test was already executed in Step 6.5 immediately
        # after the A/B test send. This avoids duplicate test sends.

        # ====================================================================
        # STEP 9: Compliance Check (With Real Data)
        # ====================================================================
        print("✅ STEP 9: Validating Email Deliverability & Compliance...")
        print("-" * 70)

        # Include real delivery metrics in compliance check
        compliance_report = self.deliverability_agent.validate_emails_with_real_data(
            ab_result, real_metrics, delivery_report
        )
        self.log("RealDeliverabilityAgent", compliance_report)

        compliant = compliance_report.get('compliant', False)
        spam_score = compliance_report.get('spam_score', 'N/A')
        print(f"✓ Compliant: {compliant}")
        print(f"✓ Spam Score: {spam_score}\n")

        # ====================================================================
        # STEP 10: Analytics & Insights
        # ====================================================================
        print("📊 STEP 10: Generating Analytics & Insights...")
        print("-" * 70)

        # Generate analytics with real data
        analytics_report = self.sendgrid_analytics.generate_campaign_analytics(
            campaign_id, real_metrics, delivery_report, ab_result
        )
        self.log("AnalyticsAgent", analytics_report)

        print("✓ Analytics generated with real performance data\n")

        # ====================================================================
        # STEP 11: Generate Comprehensive Campaign Report
        # ====================================================================
        print("📋 STEP 11: Generating Final Campaign Report...")
        print("-" * 70)

        # Generate PDF report with all real data
        final_report = self.reporting_agent.generate_campaign_report_with_real_data(
            ab_result, real_metrics, delivery_report, campaign_brief
        )
        self.log("FinalReportingAgent", final_report)

        pdf_path = final_report.get('pdf_report_path', 'N/A')
        winner = final_report.get('winner', 'N/A')
        overall_success = final_report.get('summary', {}).get('overall_success_rate', 'N/A')
        print(f"✓ PDF Report: {pdf_path}")
        print(f"✓ Winning Variant: {winner.upper()}")
        print(f"✓ Overall Success Rate: {overall_success}%\n")

        # ====================================================================
        # STEP 12: Campaign Complete
        # ====================================================================
        print("🎉 STEP 12: Campaign Complete")
        print("-" * 70)
        print("✅ Campaign completed with real A/B testing and analytics")
        print()

        # ====================================================================
        # Save Complete Pipeline Results
        # ====================================================================
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_file = os.path.join(
            self.output_path,
            f"campaign_report_{timestamp}.json"
        )

        pipeline_results = {
            "campaign_brief": campaign_brief,
            "strategy": strategy,
            "strategy_chat": strategy_chat,
            "audience": audience,
            "segmentation_chat": segmentation_chat,
            "audience_size": len(audience),
            "test_audience_size": len(test_audience),  # First 10 users who received A/B test
            "email_versions": email_versions,
            "personalization_chat": personalization_chat,
            "delivery_report": delivery_report,
            "winner_test_report": winner_test_report,  # Winner version sent to first 5 users
            "real_metrics": real_metrics,
            "ab_result": ab_result,
            "compliance_report": compliance_report,
            "analytics_report": analytics_report,
            "final_report": final_report,
            "logs": self.logs,
            "timestamp": timestamp,
            "test_mode": test_mode,
            "wait_minutes": wait_minutes
        }

        with open(output_file, "w") as f:
            json.dump(pipeline_results, f, indent=4)

        print("="*70)
        print(f"✅ PIPELINE COMPLETED SUCCESSFULLY")
        print(f"📁 Report saved to: {output_file}")
        print("="*70 + "\n")

        return json.dumps(final_report, indent=2)

    def display_sendgrid_dashboard(self, days: int = 7):
        """
        Display SendGrid analytics dashboard after email campaign completion.

        Args:
            days: Number of days to look back for statistics (default: 7)
        """
        print("\n" + "="*70)
        print("📊 SENDGRID ANALYTICS DASHBOARD")
        print("="*70)

        # Get SendGrid stats for specified period
        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

        print(f"📅 Analyzing data from {start_date} to {end_date}")
        print("-" * 70)

        sendgrid_stats = self.sendgrid_analytics.get_email_stats(start_date, end_date)

        if sendgrid_stats:
            # Calculate and display insights
            insights = self.sendgrid_analytics.get_campaign_insights(sendgrid_stats)

            print("📈 SendGrid Performance Overview:")
            print("-" * 50)

            # Display key metrics
            totals = insights.get('metrics', {}).get('totals', {})
            rates = insights.get('metrics', {}).get('rates', {})

            print(f"📧 Requests: {totals.get('requests', 0):,}")
            print(f"✅ Delivered: {totals.get('delivered', 0):,} ({rates.get('delivery_rate', 0):.1f}%)")
            print(f"👁️  Opens: {totals.get('unique_opens', 0):,} ({rates.get('open_rate', 0):.1f}%)")
            print(f"👆 Clicks: {totals.get('unique_clicks', 0):,} ({rates.get('click_rate', 0):.1f}%)")
            print(f"🚫 Bounces: {totals.get('bounces', 0):,} ({rates.get('bounce_rate', 0):.1f}%)")
            print(f"🚫 Spam: {totals.get('spam_reports', 0):,} ({rates.get('spam_rate', 0):.1f}%)")

            print("\n💡 Key Insights:")
            for insight in insights.get('insights', []):
                print(f"   • {insight}")

            if insights.get('recommendations'):
                print("\n🔧 Recommendations:")
                for rec in insights.get('recommendations', []):
                    print(f"   • {rec}")

            # Generate graph
            try:
                import plotly.graph_objects as go

                # Prepare data for bar chart
                metrics = ['Requests', 'Delivered', 'Opens', 'Clicks', 'Bounces', 'Spam Reports']
                values = [
                    totals.get('requests', 0),
                    totals.get('delivered', 0),
                    totals.get('unique_opens', 0),
                    totals.get('unique_clicks', 0),
                    totals.get('bounces', 0),
                    totals.get('spam_reports', 0)
                ]

                # Create bar chart
                fig = go.Figure(data=[go.Bar(
                    x=metrics,
                    y=values,
                    marker_color=['blue', 'green', 'orange', 'red', 'purple', 'gray']
                )])

                fig.update_layout(
                    title=f"SendGrid Analytics Dashboard ({start_date} to {end_date})",
                    xaxis_title="Metrics",
                    yaxis_title="Count",
                    template="plotly_white"
                )

                # Save to reports directory
                os.makedirs("reports", exist_ok=True)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                graph_path = f"reports/sendgrid_dashboard_{timestamp}.png"
                fig.write_image(graph_path)

                print(f"\n📊 Graph saved to: {graph_path}")

            except ImportError:
                print("\n⚠️  Plotly not available for graph generation")
            except Exception as e:
                print(f"\n⚠️  Error generating graph: {e}")

            print("\n✅ Dashboard displayed successfully")
        else:
            print("⚠️  Unable to retrieve SendGrid statistics. Check API key configuration.")

        print("="*70 + "\n")



    def send_emails_via_sendgrid(self, limit_users: int = None):
        """
        Send prepared emails via SendGrid (production).

        Args:
            limit_users: If specified, send to only the first N users (for testing)
        """
        if not hasattr(self, 'campaign_data'):
            print("❌ No campaign data prepared. Run pipeline first.")
            return None

        print("\n" + "="*70)
        print("🚀 SENDING EMAILS VIA SENDGRID (PRODUCTION)")
        print("="*70)

        campaign_data = self.campaign_data

        # Limit audience if specified (for testing)
        audience = campaign_data['audience']
        if limit_users and limit_users < len(audience):
            audience = audience[:limit_users]
            print(f"✓ Test mode: Sending to first {limit_users} users only")

        delivery_report = self.deliverability_agent.send_bulk_emails(
            campaign_id=campaign_data['campaign_id'],
            ab_result=campaign_data.get('email_versions', campaign_data.get('ab_result')),
            audience=audience,
            personalization_agent=campaign_data['personalization_agent'],
            segmentation_agent=campaign_data['segmentation_agent'],
            campaign_brief=campaign_data['campaign_brief']
        )

        return delivery_report

    def prompt_email_sending(self):
        """
        Prompt user to choose email sending method.
        """
        if not hasattr(self, 'campaign_data'):
            print("❌ No campaign data prepared.")
            return

        print("\n" + "="*70)
        print("📧 EMAIL SENDING OPTIONS")
        print("="*70)
        print("Choose how to send emails:")
        print("1. Send via SendGrid (Production - uses API credits)")
        print("2. Skip sending (just generate report)")
        print("="*70)

        while True:
            try:
                choice = input("Enter your choice (1-2): ").strip()

                if choice == "1":
                    report = self.send_emails_via_sendgrid()
                    if report:
                        self.log("EmailDelivery", report)
                    break
                elif choice == "2":
                    print("⏭️  Skipping email sending...")
                    report = {
                        "method": "skipped",
                        "campaign_id": self.campaign_data['campaign_id'],
                        "total_sent": 0,
                        "successful": 0,
                        "failed": 0,
                        "success_rate": "N/A"
                    }
                    self.log("EmailDelivery", report)
                    break
                else:
                    print("❌ Invalid choice. Please enter 1 or 2.")

            except KeyboardInterrupt:
                print("\n⏭️  Email sending cancelled.")
                break
            except Exception as e:
                print(f"❌ Error: {e}")
                break

        return report if 'report' in locals() else None

    def send_ab_test_emails(self, limit_users: int = None):
        """
        Send both A and B versions to the first N users for A/B testing.

        Args:
            limit_users: Number of users to send to (default: all in campaign_data audience)
        """
        if not hasattr(self, 'campaign_data'):
            print("❌ No campaign data prepared. Run pipeline first.")
            return None

        print("\n" + "="*70)
        print("📤 SENDING A/B TEST EMAILS TO FIRST USERS")
        print("="*70)

        campaign_data = self.campaign_data
        audience = campaign_data['audience']
        email_versions = campaign_data['email_versions']

        # Limit audience if specified
        if limit_users and limit_users < len(audience):
            audience = audience[:limit_users]
            print(f"✓ Test mode: Sending to first {limit_users} users only")

        # Split audience for A/B testing (50/50 split)
        mid_point = len(audience) // 2
        audience_a = audience[:mid_point]
        audience_b = audience[mid_point:]

        print(f"✓ Audience A: {len(audience_a)} users")
        print(f"✓ Audience B: {len(audience_b)} users")

        # Send version A to first half
        delivery_report_a = self.deliverability_agent.send_bulk_emails(
            campaign_id=campaign_data['campaign_id'],
            ab_result={'version_a': email_versions['version_a']},
            audience=audience_a,
            personalization_agent=campaign_data['personalization_agent'],
            segmentation_agent=campaign_data['segmentation_agent'],
            campaign_brief=campaign_data['campaign_brief']
        )

        # Send version B to second half
        delivery_report_b = self.deliverability_agent.send_bulk_emails(
            campaign_id=campaign_data['campaign_id'],
            ab_result={'version_b': email_versions['version_b']},
            audience=audience_b,
            personalization_agent=campaign_data['personalization_agent'],
            segmentation_agent=campaign_data['segmentation_agent'],
            campaign_brief=campaign_data['campaign_brief']
        )

        # Combine delivery reports
        combined_report = {
            "method": "SendGrid",
            "campaign_id": campaign_data['campaign_id'],
            "total_sent": (delivery_report_a.get('total_sent', 0) + delivery_report_b.get('total_sent', 0)),
            "successful": (delivery_report_a.get('successful', 0) + delivery_report_b.get('successful', 0)),
            "failed": (delivery_report_a.get('failed', 0) + delivery_report_b.get('failed', 0)),
            "success_rate": f"{((delivery_report_a.get('successful', 0) + delivery_report_b.get('successful', 0)) / max(1, delivery_report_a.get('total_sent', 0) + delivery_report_b.get('total_sent', 0))) * 100:.1f}%",
            "version_a_sent": delivery_report_a.get('total_sent', 0),
            "version_b_sent": delivery_report_b.get('total_sent', 0)
        }

        return combined_report

    def send_winner_to_first_five(self, ab_result, audience):
        """
        Send the winning version to the specified audience.

        Args:
            ab_result: A/B testing result containing winner
            audience: List of users to send to
        """
        if not hasattr(self, 'campaign_data'):
            print("❌ No campaign data prepared.")
            return None

        winner = ab_result.get('winner', 'A').lower()
        winner_version = self.campaign_data['email_versions'].get(f'version_{winner}', {})

        print(f"✓ Sending winner version {winner.upper()} to {len(audience)} users")

        delivery_report = self.deliverability_agent.send_bulk_emails(
            campaign_id=self.campaign_data['campaign_id'],
            ab_result={f'version_{winner}': winner_version},
            audience=audience,
            personalization_agent=self.campaign_data['personalization_agent'],
            segmentation_agent=self.campaign_data['segmentation_agent'],
            campaign_brief=self.campaign_data['campaign_brief']
        )

        return delivery_report


# ============================================================================
# Helper Functions
# ============================================================================

def load_campaign_briefs(data_path: str = "data") -> list:
    """
    Load campaign briefs from CSV file.

    Args:
        data_path: Path to data directory

    Returns:
        list: List of campaign brief dictionaries
    """
    csv_path = os.path.join(data_path, "campaign_brief.csv")
    campaigns = []

    try:
        with open(csv_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            for row in reader:
                campaigns.append(row)
    except FileNotFoundError:
        print(f"Warning: Campaign brief file not found at {csv_path}")
        return []
    except Exception as e:
        print(f"Error reading campaign brief file: {e}")
        return []

    return campaigns


# ============================================================================
# Example Usage
# ============================================================================

if __name__ == "__main__":
    # Use optimized LLM configuration
    llm_config = get_default_llm_config()

    # Create orchestrator with correct data path when running from agents directory
    # When running from agents/, data is in parent directory
    data_path = "../data" if os.path.basename(os.getcwd()) == "agents" else "data"
    orchestrator = EmailOpsOrchestrator(data_path=data_path, llm_config=llm_config)

    # Load all campaign briefs from CSV
    campaigns = load_campaign_briefs(data_path)

    if not campaigns:
        print("No campaigns found. Please check your campaign_brief.csv file.")
        exit(1)

    print(f"Found {len(campaigns)} campaigns in CSV file.")
    print("=" * 70)

    # Process each campaign dynamically
    for i, campaign in enumerate(campaigns, 1):
        campaign_id = campaign.get('campaign_id', f'C{i:03d}')
        campaign_name = campaign.get('campaign_name', 'Unknown Campaign')
        campaign_brief = campaign.get('brief', 'Default campaign brief')

        print(f"\n🎯 Processing Campaign {i}/{len(campaigns)}:")
        print(f"   ID: {campaign_id}")
        print(f"   Name: {campaign_name}")
        print(f"   Brief: {campaign_brief}")
        print("-" * 70)

        # Run the pipeline for this campaign
        # LLM agents will generate all required campaign details from the brief
        report = orchestrator.run_pipeline(campaign_brief)

        print(f"\n📊 CAMPAIGN {campaign_id} REPORT:")
        print("="*70)
        print(report)
        print("\n" + "="*70 + "\n")

        # Prompt user to send emails via SendGrid (production)
        delivery_report = orchestrator.prompt_email_sending()

        # Display SendGrid dashboard after campaign completion (only if emails were sent via SendGrid)
        if delivery_report and delivery_report.get('method') == 'SendGrid':
            print("📊 Displaying SendGrid Analytics Dashboard...")
            orchestrator.display_sendgrid_dashboard(days=7)

    print("🎉 All campaigns processed successfully!")
    print(f"Check the 'outputs' directory for detailed reports.")
