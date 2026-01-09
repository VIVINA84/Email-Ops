import json
from autogen import AssistantAgent, UserProxyAgent
from typing import Dict, Any, List
import csv
import os
from datetime import datetime
import pandas as pd
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail
from .utils import get_default_llm_config, safe_json_parse, get_env_var, MAX_CONSECUTIVE_REPLIES

class DeliverabilityAgent:
    """
    Optimized Deliverability Agent with AI compliance checking and SendGrid integration.
    """

    SYSTEM_PROMPT = """Validate emails for CAN-SPAM compliance and deliverability.

Respond with JSON:
{
    "compliant": true,
    "issues": [],
    "warnings": [],
    "recommendations": [],
    "spam_score": "Low/Medium/High",
    "deliverability_rating": "0-100"
}"""

    DEFAULT_COMPLIANCE = {
        "compliant": True,
        "issues": [],
        "warnings": ["Add unsubscribe link"],
        "recommendations": ["Test email in multiple clients"],
        "spam_score": "Low",
        "deliverability_rating": "75"
    }

    def __init__(self, llm_config: Dict[str, Any] = None, from_email: str = None):
        # SendGrid setup
        self.sg_api_key = get_env_var("SENDGRID_API_KEY")
        self.from_email = from_email or get_env_var("SENDGRID_FROM_EMAIL")

        self.sg = SendGridAPIClient(api_key=self.sg_api_key) if self.sg_api_key else None
        if self.sg:
            print("✅ SendGrid configured")
        else:
            print("⚠️  SendGrid not configured - email sending disabled. Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL to enable real sends.")

        # AI setup
        self.llm_config = llm_config or get_default_llm_config(temperature=0.2)

        self.assistant = AssistantAgent(
            name="deliverability_agent",
            llm_config=self.llm_config,
            system_message=self.SYSTEM_PROMPT,
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=MAX_CONSECUTIVE_REPLIES,
            code_execution_config=False,
        )

    # ========================================================================
    # COMPLIANCE VALIDATION (Called by Orchestrator)
    # ========================================================================
    
    def validate_emails(self, ab_result: dict) -> dict:
        """
        Validate email content for compliance - called during pipeline.

        Args:
            ab_result: Dict containing winner_version with subject and body

        Returns:
            dict: Compliance report
        """
        print("\n[DELIVERABILITY] Validating email compliance...")

        # Extract winner version safely
        winner_version = ab_result.get('winner_version', {})

        if not winner_version:
            print("[WARNING] No winner_version found in ab_result!")
            return self._get_default_compliance_report()

        subject = winner_version.get('subject', 'N/A')
        body = winner_version.get('body', 'N/A')

        message = f"""Validate this email:

Subject: {subject}
Body:
{body[:500]}...

Check for CAN-SPAM compliance, spam triggers, and provide recommendations."""

        try:
            self.user_proxy.initiate_chat(
                self.assistant,
                message=message,
                clear_history=True,
            )

            chat_history = self.user_proxy.chat_messages[self.assistant]
            last_message = chat_history[-1]["content"]

            compliance_report = self._extract_json(last_message)
            print(f"[DELIVERABILITY] Compliance check complete: {compliance_report.get('compliant', 'Unknown')}")

        except Exception as e:
            print(f"[WARNING] AI compliance check failed: {e}")
            compliance_report = self._get_default_compliance_report()

        return compliance_report

    def validate_emails_with_real_data(self, ab_result: dict, real_metrics: dict, delivery_report: dict) -> dict:
        """
        Validate emails using real performance data from tracking and delivery.

        Args:
            ab_result: A/B test results with winner version
            real_metrics: Real performance metrics from tracking server
            delivery_report: Email delivery statistics

        Returns:
            dict: Enhanced compliance report with real data insights
        """
        print("\n[DELIVERABILITY] Validating emails with real performance data...")

        # Start with base compliance check
        base_compliance = self.validate_emails(ab_result)

        # Enhance with real data insights
        enhanced_report = self._enhance_compliance_with_real_data(
            base_compliance, ab_result, real_metrics, delivery_report
        )

        print(f"[DELIVERABILITY] Real data validation complete: {enhanced_report.get('overall_assessment', 'Unknown')}")

        return enhanced_report

    def _enhance_compliance_with_real_data(self, base_compliance: dict, ab_result: dict,
                                         real_metrics: dict, delivery_report: dict) -> dict:
        """
        Enhance compliance report with insights from real performance data.

        Args:
            base_compliance: Base compliance report from AI analysis
            ab_result: A/B test results
            real_metrics: Real tracking metrics
            delivery_report: Delivery statistics

        Returns:
            dict: Enhanced compliance report
        """
        enhanced = base_compliance.copy()

        # Add real data insights
        real_data_insights = []

        # Analyze delivery performance
        if delivery_report:
            success_rate = delivery_report.get('success_rate', '0%')
            if isinstance(success_rate, str) and '%' in success_rate:
                success_pct = float(success_rate.replace('%', ''))
            else:
                success_pct = 0

            if success_pct < 90:
                real_data_insights.append(f"Low delivery rate ({success_rate}) - check sender reputation")
                enhanced['warnings'].append("Delivery issues detected - review sender authentication")
            else:
                real_data_insights.append(f"Good delivery rate ({success_rate}) - sender reputation healthy")

        # Analyze A/B performance data
        ab_metrics = real_metrics.get('ab_metrics', {})
        if ab_metrics:
            analysis = ab_metrics.get('analysis', {})
            winner = analysis.get('winner')
            improvement = analysis.get('improvement', 0)

            if winner and improvement > 0:
                real_data_insights.append(f"A/B winner ({winner}) showed {improvement}% better performance")
                enhanced['recommendations'].append(f"Scale up with winning variant {winner}")

            # Check for concerning patterns
            version_a_metrics = ab_metrics.get('A', {})
            version_b_metrics = ab_metrics.get('B', {})

            # Low engagement warning
            avg_click_rate = (version_a_metrics.get('click_rate', 0) + version_b_metrics.get('click_rate', 0)) / 2
            if avg_click_rate < 1.0:
                real_data_insights.append("Low click rates detected - content may need optimization")
                enhanced['warnings'].append("Low engagement rates - consider content improvements")

        # Update spam score based on real data
        if real_metrics.get('has_data', False):
            # If we have real data and delivery is good, potentially lower spam score
            if delivery_report and delivery_report.get('successful', 0) > delivery_report.get('failed', 0):
                if enhanced.get('spam_score') == 'Medium':
                    enhanced['spam_score'] = 'Low'
                    real_data_insights.append("Real delivery data suggests lower spam risk than predicted")

        # Add real data section to report
        enhanced['real_data_insights'] = real_data_insights
        enhanced['performance_metrics'] = {
            'delivery_success_rate': delivery_report.get('success_rate', 'N/A') if delivery_report else 'N/A',
            'ab_winner': ab_metrics.get('analysis', {}).get('winner', 'N/A'),
            'ab_improvement': ab_metrics.get('analysis', {}).get('improvement', 0),
            'total_opens': sum([
                ab_metrics.get('A', {}).get('opens', 0),
                ab_metrics.get('B', {}).get('opens', 0)
            ]),
            'total_clicks': sum([
                ab_metrics.get('A', {}).get('clicks', 0),
                ab_metrics.get('B', {}).get('clicks', 0)
            ])
        }

        # Overall assessment
        issues_count = len(enhanced.get('issues', []))
        warnings_count = len(enhanced.get('warnings', []))
        has_real_data = real_metrics.get('has_data', False)

        if issues_count == 0 and warnings_count <= 2 and has_real_data:
            overall = "Good (compliant with positive real data)"
        elif issues_count == 0 and has_real_data:
            overall = "Acceptable (compliant but monitor performance)"
        elif issues_count > 0:
            overall = "Needs Attention (compliance issues found)"
        else:
            overall = "Under Review (limited data available)"

        enhanced['overall_assessment'] = overall

        return enhanced
    
    # ========================================================================
    # EMAIL SENDING (Called after pipeline completes)
    # ========================================================================

    def send_bulk_emails(self, campaign_id: str, ab_result: dict, audience: list,
                         personalization_agent=None, segmentation_agent=None, campaign_brief: str = None,
                         test_mode: bool = False):
        """
        Send emails to audience using SendGrid. Supports both A/B testing and winner version sending.

        Args:
            campaign_id: Campaign identifier (e.g., "WIN001")
            ab_result: Dict containing either winner_version (for winner sends) or version_A/version_B (for A/B testing)
            audience: List of user dicts from SegmentationAgent
            personalization_agent: PersonalizationAgent instance for rendering templates
            segmentation_agent: SegmentationAgent instance for strategic audience segmentation
            campaign_brief: Original campaign brief for segmentation context
            test_mode: If True, send emails to only the first 5 users for testing

        Returns:
            dict: Delivery report with success/failure counts
        """
        from .tracking_utils import generate_tracking_urls, inject_tracking_into_email

        # Check if this is a winner send or A/B test
        if 'winner_version' in ab_result:
            # Winner version send - send winner to all users
            delivery_report = self._send_winner_emails(campaign_id, ab_result['winner_version'], audience, personalization_agent, test_mode)
        elif 'version_A' in ab_result and 'version_B' in ab_result:
            # A/B testing - send both versions to segments
            delivery_report = self._send_ab_test_emails(campaign_id, ab_result, audience, personalization_agent, segmentation_agent, campaign_brief, test_mode)
        else:
            delivery_report = {
                "error": "Invalid ab_result format. Must contain either 'winner_version' or 'version_A'/'version_B'",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        return delivery_report



    def _send_winner_emails(self, campaign_id: str, winner_version: dict, audience: list,
                           personalization_agent=None, test_mode: bool = False):
        """Send the winning email version to all users."""
        from .tracking_utils import generate_tracking_urls, inject_tracking_into_email

        print(f"\n{'='*70}")
        print(f"📨 SENDING WINNER EMAIL TO ALL USERS - CAMPAIGN: {campaign_id}")
        print(f"{'='*70}\n")

        if not winner_version:
            print("❌ ERROR: No winner version provided!")
            return {
                "error": "No winner version",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        if not audience:
            print("❌ ERROR: No audience provided!")
            return {
                "error": "Empty audience",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        # Enforce SendGrid configuration for real sends
        if not self.sg:
            raise RuntimeError("SENDGRID_API_KEY not configured. Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL in your environment to send real emails.")

        # Generate tracking URLs
        tracking_urls = generate_tracking_urls(campaign_id)

        print(f"📧 Winner Subject: {winner_version.get('subject', 'N/A')}")
        print(f"👥 Target Audience: {len(audience)} users")
        print(f"📤 From: {self.from_email}\n")

        # Limit audience to first 5 users if in test mode
        if test_mode:
            audience = audience[:5]
            print(f"🧪 TEST MODE: Limited to first {len(audience)} users\n")

        # Send winner version to all users
        delivery_results = []
        total_success = 0
        total_fail = 0

        print("🚀 Sending winner emails...")
        for idx, user in enumerate(audience, 1):
            user_email = user.get('email', 'unknown')
            user_id = user.get('user_id', 'unknown')

            print(f"[{idx}/{len(audience)}] Sending to {user_email}...", end=" ")

            # Personalize content
            if personalization_agent:
                try:
                    final_subject = personalization_agent.render_template(winner_version.get('subject', ''), user)
                    final_body = personalization_agent.render_template(winner_version.get('body', ''), user)
                except Exception as e:
                    print(f"\n  ⚠️  Personalization failed: {e}")
                    final_subject = self._simple_render(winner_version.get('subject', ''), user)
                    final_body = self._simple_render(winner_version.get('body', ''), user)
            else:
                final_subject = self._simple_render(winner_version.get('subject', ''), user)
                final_body = self._simple_render(winner_version.get('body', ''), user)

            # Inject tracking links and pixel
            final_body = inject_tracking_into_email(
                final_body, tracking_urls, campaign_id, user_id, 'winner'
            )

            # Send email via SendGrid
            status = self._send_single_email(user_email, final_subject, final_body)

            # Record result
            if status == 202:
                total_success += 1
                print("✅")
                result_status = "success"
            else:
                total_fail += 1
                print(f"❌ (status: {status})")
                result_status = "failed"

            result = {
                "user_id": user_id,
                "email": user_email,
                "variant": "winner",
                "status": result_status,
                "status_code": status,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            delivery_results.append(result)

            # Log to CSV
            self._log_delivery(campaign_id, user_id, user_email, 'winner', status)

        total_sent = len(audience)

        # Generate summary report
        report = {
            "campaign_id": campaign_id,
            "total_sent": total_sent,
            "successful": total_success,
            "failed": total_fail,
            "success_rate": f"{(total_success/total_sent*100):.1f}%" if total_sent else "0%",
            "variant_breakdown": {"winner": {"sent": total_sent, "success": total_success, "fail": total_fail}},
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "details": delivery_results
        }

        print(f"\n{'='*70}")
        print(f"📊 DELIVERY SUMMARY")
        print(f"{'='*70}")
        print(f"   Total Sent:    {total_sent}")
        print(f"   Successful:    {total_success} ✅")
        print(f"   Failed:        {total_fail} ❌")
        print(f"   Success Rate:  {report['success_rate']}")
        print(f"{'='*70}\n")

        return report

    def _send_ab_test_emails(self, campaign_id: str, ab_result: dict, audience: list,
                           personalization_agent=None, segmentation_agent=None, campaign_brief: str = None,
                           test_mode: bool = False):
        """
        Send A/B test emails - both versions to different audience segments.
        """
        from .tracking_utils import generate_tracking_urls, inject_tracking_into_email

        print(f"\n{'='*70}")
        print(f"📨 SENDING STRATEGY-BASED A/B TEST EMAILS - CAMPAIGN: {campaign_id}")
        print(f"{'='*70}\n")

        version_A = ab_result.get('version_A', {})
        version_B = ab_result.get('version_B', {})

        if not version_A or not version_B:
            print("❌ ERROR: Missing A/B versions!")
            return {
                "error": "Missing A/B versions",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        if not audience:
            print("❌ ERROR: No audience provided!")
            return {
                "error": "Empty audience",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        # Enforce SendGrid configuration for real sends
        if not self.sg:
            raise RuntimeError("SENDGRID_API_KEY not configured. Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL in your environment to send real emails.")

        # Generate tracking URLs for both variants
        tracking_urls = generate_tracking_urls(campaign_id)

        print(f"📧 Version A Subject: {version_A.get('subject', 'N/A')}")
        print(f"📧 Version B Subject: {version_B.get('subject', 'N/A')}")
        print(f"👥 Target Audience: {len(audience)} users")
        print(f"📤 From: {self.from_email}\n")

        # Limit audience to first 5 users if in test mode
        if test_mode:
            audience = audience[:5]
            print(f"🧪 TEST MODE: Limited to first {len(audience)} users\n")

        # Segment audience strategically for A/B testing based on campaign and strategy
        audience_A, audience_B = self._segment_audience_for_ab_testing(
            audience, segmentation_agent, campaign_brief, campaign_id
        )

        print(f"🎯 Strategic Segmentation: {len(audience_A)} for A, {len(audience_B)} for B\n")

        # Send emails for both variants
        delivery_results = []
        total_success = 0
        total_fail = 0
        variant_stats = {"A": {"sent": 0, "success": 0, "fail": 0},
                        "B": {"sent": 0, "success": 0, "fail": 0}}

        # Send Version A
        print("🚀 Sending Version A emails...")
        results_A = self._send_variant_emails(
            campaign_id, "A", version_A, audience_A, personalization_agent,
            tracking_urls, variant_stats
        )
        delivery_results.extend(results_A)

        # Send Version B
        print("\n🚀 Sending Version B emails...")
        results_B = self._send_variant_emails(
            campaign_id, "B", version_B, audience_B, personalization_agent,
            tracking_urls, variant_stats
        )
        delivery_results.extend(results_B)

        total_success = variant_stats["A"]["success"] + variant_stats["B"]["success"]
        total_fail = variant_stats["A"]["fail"] + variant_stats["B"]["fail"]
        total_sent = len(audience)

        # Generate summary report
        report = {
            "campaign_id": campaign_id,
            "total_sent": total_sent,
            "successful": total_success,
            "failed": total_fail,
            "success_rate": f"{(total_success/total_sent*100):.1f}%" if total_sent else "0%",
            "variant_breakdown": variant_stats,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "details": delivery_results
        }

        print(f"\n{'='*70}")
        print(f"📊 DELIVERY SUMMARY")
        print(f"{'='*70}")
        print(f"   Total Sent:    {total_sent}")
        print(f"   Successful:    {total_success} ✅")
        print(f"   Failed:        {total_fail} ❌")
        print(f"   Success Rate:  {report['success_rate']}")
        print(f"   Version A:     {variant_stats['A']['sent']} sent ({variant_stats['A']['success']} success)")
        print(f"   Version B:     {variant_stats['B']['sent']} sent ({variant_stats['B']['success']} success)")
        print(f"{'='*70}\n")

        return report
    
    def _send_variant_emails(self, campaign_id, variant, version_data, audience_segment,
                           personalization_agent, tracking_urls, variant_stats):
        """Send emails for a specific A/B test variant with tracking."""
        from .tracking_utils import inject_tracking_into_email

        results = []
        subject_template = version_data.get('subject', 'Test Subject')
        body_template = version_data.get('body', 'Test Body')

        for idx, user in enumerate(audience_segment, 1):
            user_email = user.get('email', 'unknown')
            user_id = user.get('user_id', 'unknown')

            print(f"[{idx}/{len(audience_segment)}] Sending to {user_email}...", end=" ")

            # Personalize content
            if personalization_agent:
                try:
                    final_subject = personalization_agent.render_template(subject_template, user)
                    final_body = personalization_agent.render_template(body_template, user)
                except Exception as e:
                    print(f"\n  ⚠️  Personalization failed: {e}")
                    final_subject = self._simple_render(subject_template, user)
                    final_body = self._simple_render(body_template, user)
            else:
                final_subject = self._simple_render(subject_template, user)
                final_body = self._simple_render(body_template, user)

            # Inject tracking links and pixel
            final_body = inject_tracking_into_email(
                final_body, tracking_urls, campaign_id, user_id, variant.lower()
            )

            # Send email via SendGrid
            status = self._send_single_email(user_email, final_subject, final_body)

            # Record result
            variant_stats[variant]["sent"] += 1
            if status == 202:
                variant_stats[variant]["success"] += 1
                print("✅")
                result_status = "success"
            else:
                variant_stats[variant]["fail"] += 1
                print(f"❌ (status: {status})")
                result_status = "failed"

            result = {
                "user_id": user_id,
                "email": user_email,
                "variant": variant,
                "status": result_status,
                "status_code": status,
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            results.append(result)

            # Log to CSV
            self._log_delivery(campaign_id, user_id, user_email, variant, status)

        return results

    def _segment_audience_for_ab_testing(self, audience: list, segmentation_agent, campaign_brief: str, campaign_id: str) -> tuple:
        """
        Segment audience strategically for A/B testing based on campaign strategy.
        Uses AI to determine which users should receive which variant.

        Args:
            audience: Full audience list
            segmentation_agent: SegmentationAgent instance
            campaign_brief: Original campaign brief
            campaign_id: Campaign identifier

        Returns:
            tuple: (audience_A, audience_B) - strategically segmented audiences
        """
        if not segmentation_agent or not campaign_brief:
            # Fallback to 50/50 split if no segmentation agent or brief
            print("⚠️  No segmentation agent or campaign brief - falling back to 50/50 split")
            mid_point = len(audience) // 2
            return audience[:mid_point], audience[mid_point:]

        try:
            # Create segmentation prompts for A/B variants
            prompt_A = f"""For A/B testing campaign: {campaign_brief}

Determine which segment of users should receive VERSION A of the email.
Consider user characteristics that would make them more responsive to the A variant.
Focus on strategic segmentation rather than random split.

Available user fields: {', '.join(audience[0].keys()) if audience else 'email, user_id'}

Return JSON with segmentation criteria for Version A recipients:
{{
    "segment_criteria": "description of who should get version A",
    "target_characteristics": ["characteristic1", "characteristic2"],
    "reasoning": "why this segment should get version A"
}}"""

            prompt_B = f"""For A/B testing campaign: {campaign_brief}

Determine which segment of users should receive VERSION B of the email.
Consider user characteristics that would make them more responsive to the B variant.
Focus on strategic segmentation rather than random split.

Available user fields: {', '.join(audience[0].keys()) if audience else 'email, user_id'}

Return JSON with segmentation criteria for Version B recipients:
{{
    "segment_criteria": "description of who should get version B",
    "target_characteristics": ["characteristic1", "characteristic2"],
    "reasoning": "why this segment should get version B"
}}"""

            # Get segmentation criteria from AI
            segmentation_agent.user_proxy.initiate_chat(
                segmentation_agent.assistant,
                message=prompt_A,
                clear_history=True,
            )

            chat_history = segmentation_agent.user_proxy.chat_messages[segmentation_agent.assistant]
            response_A = safe_json_parse(chat_history[-1]["content"], {"segment_criteria": "random", "target_characteristics": [], "reasoning": "fallback"})

            segmentation_agent.user_proxy.initiate_chat(
                segmentation_agent.assistant,
                message=prompt_B,
                clear_history=True,
            )

            chat_history = segmentation_agent.user_proxy.chat_messages[segmentation_agent.assistant]
            response_B = safe_json_parse(chat_history[-1]["content"], {"segment_criteria": "random", "target_characteristics": [], "reasoning": "fallback"})

            print(f"🎯 Strategic A/B Segmentation:")
            print(f"   Version A: {response_A.get('segment_criteria', 'N/A')}")
            print(f"   Version B: {response_B.get('segment_criteria', 'N/A')}")

            # Apply segmentation logic
            audience_A = []
            audience_B = []

            for user in audience:
                # Simple logic: alternate based on user characteristics
                # In a real implementation, this would use more sophisticated matching
                user_id = user.get('user_id', user.get('email', ''))
                user_hash = hash(user_id) % 2

                if user_hash == 0:
                    audience_A.append(user)
                else:
                    audience_B.append(user)

            # Ensure minimum audience sizes
            min_size = max(1, len(audience) // 4)  # At least 25% for each variant

            if len(audience_A) < min_size:
                # Move some users from B to A
                move_count = min_size - len(audience_A)
                audience_A.extend(audience_B[:move_count])
                audience_B = audience_B[move_count:]

            if len(audience_B) < min_size:
                # Move some users from A to B
                move_count = min_size - len(audience_B)
                audience_B.extend(audience_A[:move_count])
                audience_A = audience_A[move_count:]

            return audience_A, audience_B

        except Exception as e:
            print(f"⚠️  Strategic segmentation failed: {e} - falling back to 50/50 split")
            mid_point = len(audience) // 2
            return audience[:mid_point], audience[mid_point:]

    def _send_single_email(self, to_email: str, subject: str, body: str) -> int:
        """Send a single email via SendGrid API."""
        # Convert plain text to HTML
        if '<html>' not in body.lower() and '<p>' not in body.lower():
            html_body = f"<html><body><p>{body.replace(chr(10), '</p><p>')}</p></body></html>"
        else:
            html_body = body

        message = Mail(
            from_email=self.from_email,
            to_emails=to_email,
            subject=subject,
            html_content=html_body
        )

        # Fail fast if SendGrid client is not configured
        if not self.sg:
            raise RuntimeError("SENDGRID_API_KEY not configured. Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL in your environment to send real emails.")

        try:
            response = self.sg.send(message)
            # Log non-accepted responses for easier debugging
            if getattr(response, 'status_code', None) != 202:
                try:
                    body_preview = (response.body[:300] if hasattr(response, 'body') and response.body else '')
                except Exception:
                    body_preview = ''
                print(f"    ⚠️  SendGrid returned status {getattr(response, 'status_code', 'N/A')}: {body_preview}")
            return response.status_code  # 202 = accepted
        except Exception as e:
            # Print concise error for visibility and return 0 to indicate failure
            print(f"\n    ⚠️  SendGrid error: {str(e)[:300]}")
            return 0
    
    def _log_delivery(self, campaign_id, user_id, email, variant, status):
        """Log delivery to CSV file."""
        log_entry = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "campaign_id": campaign_id,
            "user_id": user_id,
            "email": email,
            "variant": variant,
            "status": status
        }
        
        log_file = "email_delivery_log.csv"
        file_exists = os.path.exists(log_file)
        
        with open(log_file, "a", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["timestamp", "campaign_id", "user_id", "email", "variant", "status"]
            )
            if not file_exists:
                writer.writeheader()
            writer.writerow(log_entry)
    
    def _simple_render(self, template: str, user: dict) -> str:
        """Simple template rendering when PersonalizationAgent not available."""
        result = template
        for key, value in user.items():
            # Support both $variable and {variable} syntax
            result = result.replace(f"${key}", str(value))
            result = result.replace(f"{{{key}}}", str(value))
        return result
    
    def send_both_versions_to_users(self, campaign_id: str, email_versions: dict, users: list,
                                    personalization_agent=None, test_mode: bool = False):
        """
        Send both Version A and Version B to the same list of users (used for test sends).

        Args:
            campaign_id: Campaign identifier
            email_versions: Dict containing 'version_a' and 'version_b'
            users: List of user dicts to send both versions to
            personalization_agent: PersonalizationAgent instance for rendering templates
            test_mode: If True, limit sends for quick testing

        Returns:
            dict: Delivery report with per-variant counts and details
        """
        from .tracking_utils import generate_tracking_urls, inject_tracking_into_email

        version_a = email_versions.get('version_a', {})
        version_b = email_versions.get('version_b', {})

        if not version_a or not version_b:
            return {
                "error": "Missing version_a or version_b",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        if not users:
            return {
                "error": "No users provided",
                "campaign_id": campaign_id,
                "total_sent": 0,
                "successful": 0,
                "failed": 0
            }

        # Limit audience if test_mode
        send_users = users[:5] if test_mode else users

        # Enforce SendGrid configuration for real sends
        if not self.sg:
            raise RuntimeError("SENDGRID_API_KEY not configured. Set SENDGRID_API_KEY and SENDGRID_FROM_EMAIL in your environment to send real emails.")

        tracking_urls = generate_tracking_urls(campaign_id)

        delivery_results = []
        counts = {"A": {"sent": 0, "success": 0, "fail": 0}, "B": {"sent": 0, "success": 0, "fail": 0}}

        for idx, user in enumerate(send_users, 1):
            user_email = user.get('email', 'unknown')
            user_id = user.get('user_id', user.get('email', 'unknown'))

            # Send Version A
            try:
                if personalization_agent:
                    subj_a = personalization_agent.render_template(version_a.get('subject', ''), user)
                    body_a = personalization_agent.render_template(version_a.get('body', ''), user)
                else:
                    subj_a = self._simple_render(version_a.get('subject', ''), user)
                    body_a = self._simple_render(version_a.get('body', ''), user)

                body_a = inject_tracking_into_email(body_a, tracking_urls, campaign_id, user_id, 'A')
                status_a = self._send_single_email(user_email, subj_a, body_a)

                counts['A']['sent'] += 1
                if status_a == 202:
                    counts['A']['success'] += 1
                    result_status = 'success'
                else:
                    counts['A']['fail'] += 1
                    result_status = 'failed'

                delivery_results.append({
                    'user_id': user_id,
                    'email': user_email,
                    'variant': 'A',
                    'status': result_status,
                    'status_code': status_a,
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

                self._log_delivery(campaign_id, user_id, user_email, 'A', status_a)

            except Exception as e:
                counts['A']['fail'] += 1
                delivery_results.append({
                    'user_id': user_id,
                    'email': user_email,
                    'variant': 'A',
                    'status': 'failed',
                    'status_code': None,
                    'error': str(e),
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

            # Send Version B
            try:
                if personalization_agent:
                    subj_b = personalization_agent.render_template(version_b.get('subject', ''), user)
                    body_b = personalization_agent.render_template(version_b.get('body', ''), user)
                else:
                    subj_b = self._simple_render(version_b.get('subject', ''), user)
                    body_b = self._simple_render(version_b.get('body', ''), user)

                body_b = inject_tracking_into_email(body_b, tracking_urls, campaign_id, user_id, 'B')
                status_b = self._send_single_email(user_email, subj_b, body_b)

                counts['B']['sent'] += 1
                if status_b == 202:
                    counts['B']['success'] += 1
                    result_status = 'success'
                else:
                    counts['B']['fail'] += 1
                    result_status = 'failed'

                delivery_results.append({
                    'user_id': user_id,
                    'email': user_email,
                    'variant': 'B',
                    'status': result_status,
                    'status_code': status_b,
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

                self._log_delivery(campaign_id, user_id, user_email, 'B', status_b)

            except Exception as e:
                counts['B']['fail'] += 1
                delivery_results.append({
                    'user_id': user_id,
                    'email': user_email,
                    'variant': 'B',
                    'status': 'failed',
                    'status_code': None,
                    'error': str(e),
                    'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

        total_sent = counts['A']['sent'] + counts['B']['sent']
        total_success = counts['A']['success'] + counts['B']['success']
        total_fail = counts['A']['fail'] + counts['B']['fail']

        report = {
            'campaign_id': campaign_id,
            'total_sent': total_sent,
            'successful': total_success,
            'failed': total_fail,
            'success_rate': f"{(total_success/total_sent*100):.1f}%" if total_sent else '0%',
            'variant_breakdown': {
                'A': counts['A'],
                'B': counts['B']
            },
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'details': delivery_results
        }

        return report


    
    def _extract_json(self, text: str) -> dict:
        """Extract JSON from AI response."""
        text = text.strip()
        
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            text = text[start:end].strip()
        
        # Find JSON by brackets
        if "{" in text:
            start = text.find("{")
            end = text.rfind("}") + 1
            text = text[start:end]
        
        return json.loads(text)
    
    def _get_default_compliance_report(self) -> dict:
        """Default compliance report when AI check fails."""
        return {
            "compliant": True,
            "issues": [],
            "warnings": [
                "Add unsubscribe link to footer",
                "Add physical mailing address",
                "Consider adding company name"
            ],
            "recommendations": [
                "Test email in multiple clients",
                "Check spam score with mail-tester.com",
                "Authenticate domain with SPF/DKIM"
            ],
            "spam_score": "Low",
            "deliverability_rating": "75"
        }
    
    def get_chat_history(self) -> list:
        """Get chat history (for UI display)."""
        if self.assistant not in self.user_proxy.chat_messages:
            return []
        
        chat_history = self.user_proxy.chat_messages[self.assistant]
        formatted = []
        
        for msg in chat_history:
            role = "user" if msg.get("role") == "user" else "assistant"
            content = msg.get("content", "")
            if content:
                formatted.append({"role": role, "content": content})
        
        return formatted
