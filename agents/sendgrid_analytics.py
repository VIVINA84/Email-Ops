"""
SendGrid Analytics Integration
Fetches and analyzes email campaign performance data from SendGrid API
"""

import os
import requests
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class SendGridAnalytics:
    """
    SendGrid Analytics Client for fetching email campaign metrics
    """

    def __init__(self):
        self.api_key = os.getenv("SENDGRID_API_KEY")
        self.base_url = "https://api.sendgrid.com/v3"

        if not self.api_key:
            print("⚠️  SENDGRID_API_KEY not found in environment")
        else:
            print("✅ SendGrid Analytics initialized")

    def get_email_stats(self, start_date: str, end_date: str) -> Optional[List[Dict]]:
        """
        ✅ Fetch FULL SendGrid Daily Stats (Official-Dashboard Compatible)
        Metrics Returned:
        - requests
        - delivered
        - opens
        - unique_opens
        - clicks
        - unique_clicks
        - bounces
        - spam_reports
        - blocks
        """

        if not self.api_key:
            print("❌ SENDGRID_API_KEY not found in environment")
            return None

        url = f"{self.base_url}/stats"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        params = {
            "start_date": start_date,
            "end_date": end_date,
            "aggregated_by": "day"
        }

        try:
            response = requests.get(url, headers=headers, params=params)

            if response.status_code != 200:
                print("❌ SendGrid API Error:", response.text)
                return None

            raw_data = response.json()

            # ✅ Standardize & sanitize response for Streamlit
            cleaned_data = []

            for entry in raw_data:
                date = entry.get("date", "NA")
                metrics = entry.get("stats", [{}])[0].get("metrics", {})

                cleaned_data.append({
                    "date": date,
                    "requests": metrics.get("requests", 0),
                    "delivered": metrics.get("delivered", 0),
                    "opens": metrics.get("opens", 0),
                    "unique_opens": metrics.get("unique_opens", 0),
                    "clicks": metrics.get("clicks", 0),
                    "unique_clicks": metrics.get("unique_clicks", 0),
                    "bounces": metrics.get("bounces", 0),
                    "spam_reports": metrics.get("spam_reports", 0),
                    "blocks": metrics.get("blocked", 0)
                })

            return cleaned_data

        except Exception as e:
            print("❌ SendGrid API Exception:", str(e))
            return None

    def calculate_derived_metrics(self, stats_data: List[Dict]) -> Dict:
        """
        Calculate derived metrics from raw SendGrid data

        Args:
            stats_data: Raw stats from SendGrid API

        Returns:
            Dictionary with calculated metrics
        """
        if not stats_data:
            return {}

        # Aggregate totals
        totals = {
            "requests": sum(day["requests"] for day in stats_data),
            "delivered": sum(day["delivered"] for day in stats_data),
            "opens": sum(day["opens"] for day in stats_data),
            "unique_opens": sum(day["unique_opens"] for day in stats_data),
            "clicks": sum(day["clicks"] for day in stats_data),
            "unique_clicks": sum(day["unique_clicks"] for day in stats_data),
            "bounces": sum(day["bounces"] for day in stats_data),
            "spam_reports": sum(day["spam_reports"] for day in stats_data),
            "blocks": sum(day["blocks"] for day in stats_data)
        }

        # Calculate rates
        rates = {}
        if totals["requests"] > 0:
            rates["delivery_rate"] = (totals["delivered"] / totals["requests"]) * 100
            rates["bounce_rate"] = (totals["bounces"] / totals["requests"]) * 100
            rates["spam_rate"] = (totals["spam_reports"] / totals["requests"]) * 100
            rates["block_rate"] = (totals["blocks"] / totals["requests"]) * 100

        if totals["delivered"] > 0:
            rates["open_rate"] = (totals["unique_opens"] / totals["delivered"]) * 100
            rates["click_rate"] = (totals["unique_clicks"] / totals["delivered"]) * 100

        if totals["unique_opens"] > 0:
            rates["click_to_open_rate"] = (totals["unique_clicks"] / totals["unique_opens"]) * 100

        return {
            "totals": totals,
            "rates": rates,
            "daily_data": stats_data
        }

    def get_campaign_insights(self, stats_data: List[Dict]) -> Dict:
        """
        Generate campaign insights and recommendations

        Args:
            stats_data: Raw stats data

        Returns:
            Dictionary with insights and recommendations
        """
        metrics = self.calculate_derived_metrics(stats_data)

        if not metrics:
            return {"insights": [], "recommendations": []}

        totals = metrics["totals"]
        rates = metrics["rates"]

        insights = []
        recommendations = []

        # Delivery insights
        delivery_rate = rates.get("delivery_rate", 0)
        if delivery_rate >= 95:
            insights.append("🎯 Excellent delivery rate - your sender reputation is strong")
        elif delivery_rate >= 90:
            insights.append("✅ Good delivery rate - performing above industry average")
        elif delivery_rate >= 80:
            insights.append("⚠️ Moderate delivery rate - room for improvement")
        else:
            insights.append("❌ Poor delivery rate - investigate sender reputation issues")

        # Engagement insights
        open_rate = rates.get("open_rate", 0)
        click_rate = rates.get("click_rate", 0)

        if open_rate >= 25:
            insights.append("📈 High open rate - subject lines are effective")
        elif open_rate >= 15:
            insights.append("✅ Average open rate - performing at industry standard")
        else:
            insights.append("📉 Low open rate - consider A/B testing subject lines")

        if click_rate >= 3:
            insights.append("🎯 Strong click rate - content is engaging")
        elif click_rate >= 1.5:
            insights.append("✅ Good click rate - content resonates with audience")
        else:
            insights.append("📊 Low click rate - review call-to-action and content")

        # Problem area recommendations
        if rates.get("bounce_rate", 0) > 2:
            recommendations.append("🔧 High bounce rate detected - clean your email list")

        if rates.get("spam_rate", 0) > 0.1:
            recommendations.append("🚫 Spam complaints detected - review content and sending practices")

        if rates.get("block_rate", 0) > 1:
            recommendations.append("🚫 High block rate - check IP reputation and sending patterns")

        return {
            "insights": insights,
            "recommendations": recommendations,
            "metrics": metrics
        }

    def generate_campaign_analytics(self, campaign_id: str, real_metrics: dict, delivery_report: dict, ab_result: dict) -> dict:
        """
        Generate comprehensive campaign analytics combining real metrics, delivery data, and A/B test results.

        Args:
            campaign_id: Campaign identifier
            real_metrics: Real performance metrics from tracking server
            delivery_report: Email delivery statistics
            ab_result: A/B testing results

        Returns:
            dict: Comprehensive analytics report
        """
        print(f"\n[ANALYTICS] Generating campaign analytics for {campaign_id}...")

        analytics_report = {
            "campaign_id": campaign_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "data_sources": {
                "has_real_metrics": real_metrics.get('has_data', False),
                "has_delivery_data": bool(delivery_report),
                "has_ab_results": bool(ab_result)
            }
        }

        # Delivery Analytics
        if delivery_report:
            analytics_report["delivery_analytics"] = {
                "total_sent": delivery_report.get('total_sent', 0),
                "successful": delivery_report.get('successful', 0),
                "failed": delivery_report.get('failed', 0),
                "success_rate": delivery_report.get('success_rate', '0%'),
                "variant_breakdown": delivery_report.get('variant_breakdown', {})
            }

        # Real Metrics Analytics (from tracking server)
        if real_metrics and real_metrics.get('has_data', False):
            ab_metrics = real_metrics.get('ab_metrics', {})
            analytics_report["engagement_analytics"] = {
                "total_opens": sum([
                    ab_metrics.get('A', {}).get('opens', 0),
                    ab_metrics.get('B', {}).get('opens', 0)
                ]),
                "total_clicks": sum([
                    ab_metrics.get('A', {}).get('clicks', 0),
                    ab_metrics.get('B', {}).get('clicks', 0)
                ]),
                "total_conversions": sum([
                    ab_metrics.get('A', {}).get('conversions', 0),
                    ab_metrics.get('B', {}).get('conversions', 0)
                ]),
                "variant_performance": ab_metrics,
                "time_window": real_metrics.get('time_window', 'N/A')
            }

            # Calculate engagement rates
            total_sent = delivery_report.get('total_sent', 0) if delivery_report else 0
            if total_sent > 0:
                analytics_report["engagement_analytics"]["open_rate"] = f"{(analytics_report['engagement_analytics']['total_opens'] / total_sent * 100):.1f}%"
                analytics_report["engagement_analytics"]["click_rate"] = f"{(analytics_report['engagement_analytics']['total_clicks'] / total_sent * 100):.1f}%"
                analytics_report["engagement_analytics"]["conversion_rate"] = f"{(analytics_report['engagement_analytics']['total_conversions'] / total_sent * 100):.1f}%"

        # A/B Test Analytics
        if ab_result:
            winner = ab_result.get('winner', 'N/A')
            analysis = ab_result.get('analysis', {})

            analytics_report["ab_analytics"] = {
                "winner": winner,
                "confidence": analysis.get('confidence', 'N/A'),
                "improvement": analysis.get('improvement', 0),
                "reasoning": analysis.get('reasoning', 'N/A'),
                "test_type": "real_performance" if real_metrics.get('has_data', False) else "theoretical"
            }

        # Overall Campaign Performance
        analytics_report["campaign_performance"] = self._calculate_overall_performance(
            analytics_report, real_metrics, delivery_report, ab_result
        )

        # Generate insights and recommendations
        analytics_report["insights"] = self._generate_analytics_insights(analytics_report)

        print(f"[ANALYTICS] Analytics generation complete for campaign {campaign_id}")
        return analytics_report

    def _calculate_overall_performance(self, analytics_report: dict, real_metrics: dict,
                                     delivery_report: dict, ab_result: dict) -> dict:
        """
        Calculate overall campaign performance metrics.

        Args:
            analytics_report: Current analytics report
            real_metrics: Real metrics data
            delivery_report: Delivery data
            ab_result: A/B test results

        Returns:
            dict: Overall performance metrics
        """
        performance = {
            "delivery_score": 0,
            "engagement_score": 0,
            "ab_effectiveness": 0,
            "overall_score": 0,
            "grade": "F"
        }

        # Delivery Score (0-100)
        if delivery_report:
            success_rate = delivery_report.get('success_rate', '0%')
            if isinstance(success_rate, str) and '%' in success_rate:
                delivery_pct = float(success_rate.replace('%', ''))
                performance["delivery_score"] = delivery_pct

        # Engagement Score (0-100)
        if analytics_report.get("engagement_analytics"):
            engagement = analytics_report["engagement_analytics"]
            open_rate = engagement.get("open_rate", "0%")
            click_rate = engagement.get("click_rate", "0%")

            if isinstance(open_rate, str) and '%' in open_rate:
                open_pct = float(open_rate.replace('%', ''))
            else:
                open_pct = 0

            if isinstance(click_rate, str) and '%' in click_rate:
                click_pct = float(click_rate.replace('%', ''))
            else:
                click_pct = 0

            # Weighted engagement score
            performance["engagement_score"] = (open_pct * 0.6) + (click_pct * 0.4)

        # A/B Effectiveness Score (0-100)
        if ab_result:
            confidence = ab_result.get('analysis', {}).get('confidence', 'Low')
            improvement = ab_result.get('analysis', {}).get('improvement', 0)

            confidence_scores = {"High": 100, "Medium": 70, "Low": 40}
            confidence_score = confidence_scores.get(confidence, 40)

            # Bonus for improvement
            improvement_bonus = min(improvement * 10, 30)  # Max 30 points for improvement

            performance["ab_effectiveness"] = confidence_score + improvement_bonus

        # Overall Score (weighted average)
        weights = {"delivery": 0.4, "engagement": 0.4, "ab": 0.2}
        performance["overall_score"] = (
            performance["delivery_score"] * weights["delivery"] +
            performance["engagement_score"] * weights["engagement"] +
            performance["ab_effectiveness"] * weights["ab"]
        )

        # Grade based on overall score
        score = performance["overall_score"]
        if score >= 90:
            performance["grade"] = "A"
        elif score >= 80:
            performance["grade"] = "B"
        elif score >= 70:
            performance["grade"] = "C"
        elif score >= 60:
            performance["grade"] = "D"
        else:
            performance["grade"] = "F"

        return performance

    def _generate_analytics_insights(self, analytics_report: dict) -> dict:
        """
        Generate insights and recommendations based on analytics data.

        Args:
            analytics_report: Complete analytics report

        Returns:
            dict: Insights and recommendations
        """
        insights = []
        recommendations = []

        performance = analytics_report.get("campaign_performance", {})
        delivery = analytics_report.get("delivery_analytics", {})
        engagement = analytics_report.get("engagement_analytics", {})
        ab_analytics = analytics_report.get("ab_analytics", {})

        # Delivery insights
        delivery_score = performance.get("delivery_score", 0)
        if delivery_score >= 95:
            insights.append("Excellent delivery performance - sender reputation is strong")
        elif delivery_score >= 90:
            insights.append("Good delivery rates - performing above industry average")
        elif delivery_score >= 80:
            insights.append("Moderate delivery - room for sender reputation improvement")
        else:
            insights.append("Poor delivery rates - investigate sender reputation and list quality")
            recommendations.append("Review sender authentication (SPF/DKIM/DMARC)")
            recommendations.append("Clean email list and remove inactive subscribers")

        # Engagement insights
        engagement_score = performance.get("engagement_score", 0)
        if engagement_score >= 20:
            insights.append("Strong audience engagement - content resonates well")
        elif engagement_score >= 10:
            insights.append("Moderate engagement - content is performing adequately")
        else:
            insights.append("Low engagement rates - content optimization needed")
            recommendations.append("A/B test subject lines for better open rates")
            recommendations.append("Review call-to-action placement and messaging")

        # A/B testing insights
        ab_effectiveness = performance.get("ab_effectiveness", 0)
        winner = ab_analytics.get("winner", "N/A")
        improvement = ab_analytics.get("improvement", 0)

        if ab_effectiveness >= 80:
            insights.append(f"Highly effective A/B testing - {winner} variant shows clear superiority")
            if improvement > 0:
                insights.append(f"Winner shows {improvement}% improvement over loser")
        elif ab_effectiveness >= 60:
            insights.append(f"Moderately effective A/B testing - {winner} variant preferred")
        else:
            insights.append("A/B test results inconclusive - consider testing different variables")
            recommendations.append("Test more distinct variations (subject, content, timing)")

        # Overall grade insights
        grade = performance.get("grade", "F")
        if grade in ["A", "B"]:
            insights.append(f"Campaign performance grade: {grade} - Excellent results!")
        elif grade == "C":
            insights.append(f"Campaign performance grade: {grade} - Good performance with room for improvement")
        else:
            insights.append(f"Campaign performance grade: {grade} - Significant optimization needed")
            recommendations.append("Review entire campaign strategy and execution")

        return {
            "key_insights": insights,
            "recommendations": recommendations,
            "performance_summary": f"Overall Grade: {grade} (Score: {performance.get('overall_score', 0):.1f}/100)"
        }
