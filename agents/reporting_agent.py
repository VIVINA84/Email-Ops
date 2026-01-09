"""
Reporting Agent for Email Campaign Analytics
Generates comprehensive PDF reports with A/B test results and insights
"""

import pandas as pd
import json
import os
from datetime import datetime
from typing import Dict, Any
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from .utils import get_default_llm_config
from autogen import AssistantAgent, UserProxyAgent

class ReportingAgent:
    """
    Advanced Reporting Agent for Email Campaign Performance Analysis
    Generates comprehensive PDF reports with A/B test results and AI-powered insights
    """

    def __init__(self, llm_config: Dict[str, Any] = None, data_path: str = None):
        self.llm_config = llm_config or get_default_llm_config(temperature=0.4)
        self.data_path = data_path  # Store for potential future use

        self.assistant = AssistantAgent(
            name="reporting_agent",
            llm_config=self.llm_config,
            system_message="""You are an expert Email Marketing Analyst. Analyze campaign performance data and provide actionable insights.
            Focus on:
            - Key performance metrics interpretation
            - A/B test winner analysis
            - Statistical significance assessment
            - Actionable recommendations for future campaigns
            - Business impact analysis""",
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=5,
            code_execution_config=False,
        )

        print("📊 Reporting & Analytics Agent Initialized.")

    def _load_campaign_data(self, campaign_id: str = None) -> pd.DataFrame:
        """
        Load campaign data from user_events_log.csv

        Args:
            campaign_id: Specific campaign to analyze (optional)

        Returns:
            DataFrame: Campaign user events data
        """
        log_file = "log/user_events_log.csv"

        if not os.path.exists(log_file):
            raise FileNotFoundError(f"Campaign log file {log_file} not found")

        # Read user events log
        df = pd.read_csv(log_file)

        # Filter by campaign if specified
        if campaign_id:
            df = df[df['campaign_id'] == campaign_id]

        # Convert timestamp to datetime
        df['timestamp'] = pd.to_datetime(df['timestamp'])

        return df

    def _load_kpi_data(self) -> pd.DataFrame:
        """
        Load KPI data from KPI_data.csv

        Returns:
            DataFrame: KPI metrics data
        """
        kpi_file = "KPI_data.csv"

        if not os.path.exists(kpi_file):
            raise FileNotFoundError(f"KPI data file {kpi_file} not found")

        # Read KPI data
        df = pd.read_csv(kpi_file)

        return df

    def _calculate_delivery_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate delivery performance metrics by variant

        Args:
            df: Campaign delivery data

        Returns:
            DataFrame: Metrics by variant
        """
        if df.empty:
            return pd.DataFrame()

        # Group by variant and calculate metrics
        metrics = (
            df.groupby("variant_group")
            .agg(
                total_sent=("user_id", "count"),
                successful_deliveries=("status", lambda x: (x == 202).sum()),
                failed_deliveries=("status", lambda x: (x != 202).sum())
            )
            .reset_index()
        )

        # Calculate rates
        metrics["delivery_success_rate"] = (metrics["successful_deliveries"] / metrics["total_sent"] * 100).round(2)
        metrics["delivery_failure_rate"] = (metrics["failed_deliveries"] / metrics["total_sent"] * 100).round(2)

        return metrics

    def _get_campaign_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Generate campaign summary statistics

        Args:
            df: Campaign delivery data

        Returns:
            dict: Campaign summary
        """
        if df.empty:
            return {}

        total_sent = len(df)
        total_successful = (df['status'] == 202).sum()
        total_failed = total_sent - total_successful
        overall_success_rate = (total_successful / total_sent * 100) if total_sent > 0 else 0

        # Time period
        start_date = df['timestamp'].min()
        end_date = df['timestamp'].max()
        duration = end_date - start_date

        return {
            "total_emails_sent": total_sent,
            "successful_deliveries": total_successful,
            "failed_deliveries": total_failed,
            "overall_success_rate": round(overall_success_rate, 2),
            "campaign_start": start_date.strftime("%Y-%m-%d %H:%M:%S"),
            "campaign_end": end_date.strftime("%Y-%m-%d %H:%M:%S"),
            "campaign_duration": str(duration),
            "unique_recipients": df['user_id'].nunique()
        }

    def _determine_winner(self, metrics_df: pd.DataFrame) -> str:
        """
        Determine winning variant based on delivery success rate

        Args:
            metrics_df: Metrics by variant

        Returns:
            str: Winning variant
        """
        if metrics_df.empty:
            return "N/A"

        return metrics_df.sort_values(by="delivery_success_rate", ascending=False).iloc[0]["variant_group"]

    def _calculate_kpi_metrics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Calculate comprehensive KPI metrics from KPI data

        Args:
            df: KPI data

        Returns:
            dict: Calculated KPI metrics
        """
        if df.empty:
            return {}

        # Calculate aggregate metrics
        total_requests = df['Requests'].sum()
        total_delivered = df['Delivered'].sum()
        total_opens = df['Opens'].sum()
        total_clicks = df['Clicks'].sum()
        total_bounces = df['Bounces'].sum()
        total_spam = df['Spam'].sum()

        # Calculate rates
        delivery_rate = (total_delivered / total_requests * 100) if total_requests > 0 else 0
        open_rate = (total_opens / total_delivered * 100) if total_delivered > 0 else 0
        click_rate = (total_clicks / total_delivered * 100) if total_delivered > 0 else 0
        bounce_rate = (total_bounces / total_requests * 100) if total_requests > 0 else 0
        spam_rate = (total_spam / total_requests * 100) if total_requests > 0 else 0
        click_through_rate = (total_clicks / total_opens * 100) if total_opens > 0 else 0

        # Calculate averages and percentiles
        avg_delivery_rate = df['Delivery'].mean()
        median_delivery_rate = df['Delivery'].median()
        max_delivery_rate = df['Delivery'].max()
        min_delivery_rate = df['Delivery'].min()

        return {
            "total_requests": int(total_requests),
            "total_delivered": int(total_delivered),
            "total_opens": int(total_opens),
            "total_clicks": int(total_clicks),
            "total_bounces": int(total_bounces),
            "total_spam": int(total_spam),
            "delivery_rate": round(delivery_rate, 2),
            "open_rate": round(open_rate, 2),
            "click_rate": round(click_rate, 2),
            "bounce_rate": round(bounce_rate, 2),
            "spam_rate": round(spam_rate, 2),
            "click_through_rate": round(click_through_rate, 2),
            "avg_delivery_rate": round(avg_delivery_rate, 2),
            "median_delivery_rate": round(median_delivery_rate, 2),
            "max_delivery_rate": round(max_delivery_rate, 2),
            "min_delivery_rate": round(min_delivery_rate, 2),
            "total_records": len(df)
        }

    def _generate_kpi_insights(self, kpi_metrics: Dict[str, Any]) -> str:
        """
        Generate AI-powered insights for KPI data

        Args:
            kpi_metrics: Calculated KPI metrics

        Returns:
            str: AI-generated insights
        """
        prompt = f"""
        You are an expert Email Marketing Analyst. Analyze this comprehensive KPI performance data and provide actionable insights.

        EMAIL CAMPAIGN KPI METRICS:

        📊 VOLUME METRICS:
        - Total Email Requests: {kpi_metrics.get('total_requests', 0):,}
        - Total Delivered: {kpi_metrics.get('total_delivered', 0):,}
        - Total Opens: {kpi_metrics.get('total_opens', 0):,}
        - Total Clicks: {kpi_metrics.get('total_clicks', 0):,}
        - Total Bounces: {kpi_metrics.get('total_bounces', 0):,}
        - Total Spam Reports: {kpi_metrics.get('total_spam', 0):,}

        📈 PERFORMANCE RATES:
        - Delivery Rate: {kpi_metrics.get('delivery_rate', 0)}%
        - Open Rate: {kpi_metrics.get('open_rate', 0)}%
        - Click Rate: {kpi_metrics.get('click_rate', 0)}%
        - Bounce Rate: {kpi_metrics.get('bounce_rate', 0)}%
        - Spam Rate: {kpi_metrics.get('spam_rate', 0)}%
        - Click-through Rate (CTR): {kpi_metrics.get('click_through_rate', 0)}%

        📉 DELIVERY STATISTICS:
        - Average Delivery Rate: {kpi_metrics.get('avg_delivery_rate', 0)}%
        - Median Delivery Rate: {kpi_metrics.get('median_delivery_rate', 0)}%
        - Best Delivery Rate: {kpi_metrics.get('max_delivery_rate', 0)}%
        - Worst Delivery Rate: {kpi_metrics.get('min_delivery_rate', 0)}%

        ANALYSIS SCOPE:
        - Total Records Analyzed: {kpi_metrics.get('total_records', 0)}

        Please provide comprehensive analysis covering:

        📊 OVERALL PERFORMANCE ASSESSMENT
        - Evaluate delivery infrastructure effectiveness
        - Assess engagement quality and user interaction
        - Identify potential deliverability issues

        📈 RATE ANALYSIS & BENCHMARKING
        - Compare rates against email marketing industry standards
        - Identify strengths and areas for improvement
        - Analyze bounce and spam patterns

        🎯 ENGAGEMENT INSIGHTS
        - Open rate effectiveness analysis
        - Click-through rate optimization opportunities
        - User behavior patterns and implications

        🚨 ISSUES & RECOMMENDATIONS
        - Critical deliverability problems to address
        - Spam and bounce rate reduction strategies
        - Infrastructure and list quality improvements

        💡 OPTIMIZATION STRATEGIES
        - Specific actionable recommendations for rate improvement
        - Technical and content optimization suggestions
        - Monitoring and maintenance best practices

        🎯 BUSINESS IMPACT
        - Overall campaign effectiveness assessment
        - ROI implications and optimization potential

        Keep the analysis professional, data-driven, and focused on actionable insights with specific metrics and recommendations.
        """

        self.user_proxy.initiate_chat(
            self.assistant,
            message=prompt,
            clear_history=True,
        )

        chat_history = self.user_proxy.chat_messages[self.assistant]
        if chat_history:
            return chat_history[-1]["content"]
        else:
            return "AI insights generation failed."

    def _generate_ai_insights(self, campaign_id: str, metrics_df: pd.DataFrame, summary: Dict[str, Any]) -> str:
        """
        Generate AI-powered insights using LLM

        Args:
            campaign_id: Campaign identifier
            metrics_df: Performance metrics
            summary: Campaign summary

        Returns:
            str: AI-generated insights
        """
        prompt = f"""
        You are an expert Email Marketing Analyst. Analyze this campaign performance data and provide actionable insights.

        CAMPAIGN ID: {campaign_id}

        OVERALL PERFORMANCE:
        - Total Emails Sent: {summary.get('total_emails_sent', 0)}
        - Successful Deliveries: {summary.get('successful_deliveries', 0)}
        - Failed Deliveries: {summary.get('failed_deliveries', 0)}
        - Overall Success Rate: {summary.get('overall_success_rate', 0)}%
        - Campaign Duration: {summary.get('campaign_duration', 'N/A')}
        - Unique Recipients: {summary.get('unique_recipients', 0)}

        VARIANT PERFORMANCE:
        {metrics_df.to_dict(orient='records')}

        Please provide:

        📊 KEY METRICS SUMMARY
        - Overall campaign performance assessment
        - Delivery success analysis

        🏆 A/B TEST ANALYSIS
        - Clear identification of winning variant
        - Statistical significance assessment
        - Performance comparison between variants

        💡 INSIGHTS & RECOMMENDATIONS
        - Why the winning variant performed better
        - Specific actionable recommendations for future campaigns
        - Potential improvements to delivery rates

        🎯 BUSINESS IMPACT
        - Assessment of campaign effectiveness
        - Suggestions for optimization

        Keep the analysis professional, data-driven, and focused on actionable insights.
        """

        self.user_proxy.initiate_chat(
            self.assistant,
            message=prompt,
            clear_history=True,
        )

        chat_history = self.user_proxy.chat_messages[self.assistant]
        if chat_history:
            return chat_history[-1]["content"]
        else:
            return "AI insights generation failed."

    def _create_pdf_report(self, campaign_id: str, summary: Dict[str, Any], metrics_df: pd.DataFrame, winner: str, insights: str) -> str:
        """
        Create comprehensive PDF report

        Args:
            campaign_id: Campaign identifier
            summary: Campaign summary
            metrics_df: Performance metrics
            winner: Winning variant
            insights: AI-generated insights

        Returns:
            str: Path to generated PDF report
        """
        # Create reports directory
        os.makedirs("reports", exist_ok=True)
        report_path = f"reports/campaign_report_{campaign_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        # Create PDF document
        doc = SimpleDocTemplate(report_path, pagesize=letter)
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=20,
            textColor=colors.darkgreen
        )

        normal_style = styles['Normal']
        insights_style = ParagraphStyle(
            'Insights',
            parent=styles['Normal'],
            fontSize=11,
            leftIndent=20,
            spaceAfter=10
        )

        # Build PDF content
        content = []

        # Title
        content.append(Paragraph(f"Email Campaign Performance Report", title_style))
        content.append(Paragraph(f"Campaign ID: {campaign_id}", subtitle_style))
        content.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        content.append(Spacer(1, 20))

        # Executive Summary
        content.append(Paragraph("📊 Executive Summary", subtitle_style))

        summary_data = [
            ["Metric", "Value"],
            ["Total Emails Sent", str(summary.get('total_emails_sent', 0))],
            ["Successful Deliveries", str(summary.get('successful_deliveries', 0))],
            ["Failed Deliveries", str(summary.get('failed_deliveries', 0))],
            ["Overall Success Rate", f"{summary.get('overall_success_rate', 0)}%"],
            ["Campaign Duration", summary.get('campaign_duration', 'N/A')],
            ["Unique Recipients", str(summary.get('unique_recipients', 0))],
            ["Winning Variant", winner.upper()]
        ]

        summary_table = Table(summary_data, colWidths=[2*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(summary_table)
        content.append(Spacer(1, 20))

        # Variant Performance
        content.append(Paragraph("📈 Variant Performance Analysis", subtitle_style))

        if not metrics_df.empty:
            perf_data = [["Variant", "Sent", "Successful", "Failed", "Success Rate"]]
            for _, row in metrics_df.iterrows():
                perf_data.append([
                    row['variant_group'].upper(),
                    str(row['total_sent']),
                    str(row['successful_deliveries']),
                    str(row['failed_deliveries']),
                    f"{row['delivery_success_rate']}%"
                ])

            perf_table = Table(perf_data, colWidths=[1*inch, 0.8*inch, 1*inch, 0.8*inch, 1.2*inch])
            perf_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightgreen),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))

            content.append(perf_table)
        else:
            content.append(Paragraph("No performance data available", normal_style))

        content.append(Spacer(1, 20))

        # AI Insights
        content.append(Paragraph("🤖 AI-Powered Insights & Recommendations", subtitle_style))

        # Split insights into paragraphs for better formatting
        insight_paragraphs = insights.split('\n\n')
        for para in insight_paragraphs:
            if para.strip():
                content.append(Paragraph(para.strip(), insights_style))
                content.append(Spacer(1, 5))

        # Build PDF
        doc.build(content)

        return report_path

    def _create_kpi_pdf_report(self, kpi_metrics: Dict[str, Any], insights: str) -> str:
        """
        Create comprehensive PDF report for KPI data

        Args:
            kpi_metrics: Calculated KPI metrics
            insights: AI-generated insights

        Returns:
            str: Path to generated PDF report
        """
        # Create reports directory
        os.makedirs("reports", exist_ok=True)
        report_path = f"reports/kpi_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        # Create PDF document
        doc = SimpleDocTemplate(report_path, pagesize=letter)
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=20,
            textColor=colors.darkgreen
        )

        normal_style = styles['Normal']
        insights_style = ParagraphStyle(
            'Insights',
            parent=styles['Normal'],
            fontSize=11,
            leftIndent=20,
            spaceAfter=10
        )

        # Build PDF content
        content = []

        # Title
        content.append(Paragraph("Email Campaign KPI Performance Report", title_style))
        content.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        content.append(Spacer(1, 20))

        # Executive Summary
        content.append(Paragraph("📊 Executive Summary", subtitle_style))

        summary_data = [
            ["Metric", "Value"],
            ["Total Email Requests", f"{kpi_metrics.get('total_requests', 0):,}"],
            ["Total Delivered", f"{kpi_metrics.get('total_delivered', 0):,}"],
            ["Total Opens", f"{kpi_metrics.get('total_opens', 0):,}"],
            ["Total Clicks", f"{kpi_metrics.get('total_clicks', 0):,}"],
            ["Total Bounces", f"{kpi_metrics.get('total_bounces', 0):,}"],
            ["Total Spam Reports", f"{kpi_metrics.get('total_spam', 0):,}"],
            ["Records Analyzed", str(kpi_metrics.get('total_records', 0))]
        ]

        summary_table = Table(summary_data, colWidths=[2*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(summary_table)
        content.append(Spacer(1, 20))

        # Performance Rates
        content.append(Paragraph("📈 Performance Rates", subtitle_style))

        rates_data = [
            ["Rate Type", "Percentage"],
            ["Delivery Rate", f"{kpi_metrics.get('delivery_rate', 0)}%"],
            ["Open Rate", f"{kpi_metrics.get('open_rate', 0)}%"],
            ["Click Rate", f"{kpi_metrics.get('click_rate', 0)}%"],
            ["Bounce Rate", f"{kpi_metrics.get('bounce_rate', 0)}%"],
            ["Spam Rate", f"{kpi_metrics.get('spam_rate', 0)}%"],
            ["Click-through Rate", f"{kpi_metrics.get('click_through_rate', 0)}%"]
        ]

        rates_table = Table(rates_data, colWidths=[2*inch, 2*inch])
        rates_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgreen),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(rates_table)
        content.append(Spacer(1, 20))

        # Delivery Statistics
        content.append(Paragraph("📉 Delivery Statistics", subtitle_style))

        stats_data = [
            ["Statistic", "Value"],
            ["Average Delivery Rate", f"{kpi_metrics.get('avg_delivery_rate', 0)}%"],
            ["Median Delivery Rate", f"{kpi_metrics.get('median_delivery_rate', 0)}%"],
            ["Best Delivery Rate", f"{kpi_metrics.get('max_delivery_rate', 0)}%"],
            ["Worst Delivery Rate", f"{kpi_metrics.get('min_delivery_rate', 0)}%"]
        ]

        stats_table = Table(stats_data, colWidths=[2*inch, 2*inch])
        stats_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(stats_table)
        content.append(Spacer(1, 20))

        # AI Insights
        content.append(Paragraph("🤖 AI-Powered Insights & Recommendations", subtitle_style))

        # Split insights into paragraphs for better formatting
        insight_paragraphs = insights.split('\n\n')
        for para in insight_paragraphs:
            if para.strip():
                content.append(Paragraph(para.strip(), insights_style))
                content.append(Spacer(1, 5))

        # Build PDF
        doc.build(content)

        return report_path

    def generate_campaign_report(self, campaign_id: str) -> Dict[str, Any]:
        """
        Generate comprehensive campaign report

        Args:
            campaign_id: Campaign identifier

        Returns:
            dict: Report data
        """
        try:
            # Load and process data
            campaign_df = self._load_campaign_data(campaign_id)
            metrics_df = self._calculate_delivery_metrics(campaign_df)
            summary = self._get_campaign_summary(campaign_df)
            winner = self._determine_winner(metrics_df)

            # Generate AI insights
            insights = self._generate_ai_insights(campaign_id, metrics_df, summary)

            # Create PDF report
            pdf_path = self._create_pdf_report(campaign_id, summary, metrics_df, winner, insights)

            # Prepare return data
            report_data = {
                "campaign_id": campaign_id,
                "summary": summary,
                "variant_performance": metrics_df.to_dict(orient="records") if not metrics_df.empty else [],
                "winner": winner,
                "insights": insights,
                "pdf_report_path": pdf_path,
                "generated_at": datetime.now().isoformat()
            }

            print(f"📄 PDF Report generated → {pdf_path}")
            print(f"🏆 Winning Variant: {winner.upper()}")
            print(f"📊 Overall Success Rate: {summary.get('overall_success_rate', 0)}%")

            return report_data

        except Exception as e:
            print(f"❌ Report generation failed: {str(e)}")
            raise

    def generate_kpi_report(self) -> Dict[str, Any]:
        """
        Generate comprehensive KPI-based report

        Returns:
            dict: KPI report data
        """
        try:
            # Load and process KPI data
            kpi_df = self._load_kpi_data()
            kpi_metrics = self._calculate_kpi_metrics(kpi_df)

            # Generate AI insights
            insights = self._generate_kpi_insights(kpi_metrics)

            # Create PDF report
            pdf_path = self._create_kpi_pdf_report(kpi_metrics, insights)

            # Prepare return data
            report_data = {
                "report_type": "kpi_analysis",
                "kpi_metrics": kpi_metrics,
                "insights": insights,
                "pdf_report_path": pdf_path,
                "generated_at": datetime.now().isoformat()
            }

            print(f"📄 KPI PDF Report generated → {pdf_path}")
            print(f"📊 Delivery Rate: {kpi_metrics.get('delivery_rate', 0)}%")
            print(f"📧 Open Rate: {kpi_metrics.get('open_rate', 0)}%")
            print(f"👆 Click Rate: {kpi_metrics.get('click_rate', 0)}%")

            return report_data

        except Exception as e:
            print(f"❌ KPI Report generation failed: {str(e)}")
            raise

    def _determine_winner_from_real_metrics(self, real_metrics: dict, email_versions: dict) -> Dict[str, Any]:
        """
        Determine winner strictly from real metrics data using a metric hierarchy.

        Returns dict with keys: winner (A|B or None), analysis (confidence, improvement, reasoning),
        winner_version (payload) if available.
        """
        ab = real_metrics.get('ab_metrics', {}) if real_metrics else {}
        A = ab.get('A', {})
        B = ab.get('B', {})

        # If insufficient data, return undecided
        if not A and not B:
            return {"winner": None, "analysis": {"confidence": "N/A", "reasoning": "No real metrics available"}}

        delivered_a, delivered_b = A.get('delivered', 0), B.get('delivered', 0)
        opens_a, opens_b = A.get('opens', 0), B.get('opens', 0)
        clicks_a, clicks_b = A.get('clicks', 0), B.get('clicks', 0)

        click_rate_a = (clicks_a / delivered_a * 100) if delivered_a > 0 else 0.0
        click_rate_b = (clicks_b / delivered_b * 100) if delivered_b > 0 else 0.0
        open_rate_a = (opens_a / delivered_a * 100) if delivered_a > 0 else 0.0
        open_rate_b = (opens_b / delivered_b * 100) if delivered_b > 0 else 0.0

        # Primary criterion: click rate
        if click_rate_a > click_rate_b:
            winner_key = 'A'
            winner_metrics, loser_metrics = A, B
        elif click_rate_b > click_rate_a:
            winner_key = 'B'
            winner_metrics, loser_metrics = B, A
        else:
            # Tie-breaker 1: open rate
            if open_rate_a > open_rate_b:
                winner_key = 'A'
                winner_metrics, loser_metrics = A, B
            elif open_rate_b > open_rate_a:
                winner_key = 'B'
                winner_metrics, loser_metrics = B, A
            else:
                # Tie-breaker 2: delivered volume
                if delivered_a > delivered_b:
                    winner_key = 'A'
                    winner_metrics, loser_metrics = A, B
                elif delivered_b > delivered_a:
                    winner_key = 'B'
                    winner_metrics, loser_metrics = B, A
                else:
                    # Still tied -> undecided
                    return {"winner": None, "analysis": {"confidence": "Low", "reasoning": "Insufficient difference between variants"}}

        improvement = (winner_metrics.get('click_rate', 0) - loser_metrics.get('click_rate', 0))
        # Confidence heuristic
        total_delivered = winner_metrics.get('delivered', 0) + loser_metrics.get('delivered', 0)
        total_clicks = winner_metrics.get('clicks', 0) + loser_metrics.get('clicks', 0)
        if total_delivered < 50:
            confidence = "Low (small sample size)"
        elif total_clicks < 10:
            confidence = "Medium (few conversions)"
        elif abs(improvement) > 2.0:
            confidence = "High (significant difference)"
        else:
            confidence = "Medium (moderate difference)"

        winner_version = email_versions.get(f"version_{winner_key.lower()}", {}) if email_versions else {}
        reasoning = f"Winner selected based on real metrics. Click rate prioritized, with open rate and delivered as tiebreakers."
        analysis = {
            "winner": winner_key,
            "confidence": confidence,
            "improvement": round(improvement, 2),
            "reasoning": reasoning,
        }
        return {"winner": winner_key, "analysis": analysis, "winner_version": winner_version}

    def generate_campaign_report_with_real_data(self, ab_result: dict, real_metrics: dict,
                                              delivery_report: dict, campaign_brief: str = None,
                                              sendgrid_analytics: dict = None) -> Dict[str, Any]:
        """
        Generate comprehensive campaign report using real performance data from tracking, delivery, and SendGrid analytics.

        Args:
            ab_result: A/B test results with winner version
            real_metrics: Real performance metrics from tracking server
            delivery_report: Email delivery statistics
            campaign_brief: Original campaign brief for context
            sendgrid_analytics: SendGrid analytics data from dashboard display

        Returns:
            dict: Comprehensive report with real data insights
        """
        print("\n📊 Generating comprehensive campaign report with real performance data...")

        try:
            # Extract campaign ID from delivery report or generate one
            campaign_id = delivery_report.get('campaign_id', f"campaign_{datetime.now().strftime('%Y%m%d_%H%M%S')}")

            # Build comprehensive report data
            report_data = {
                "campaign_id": campaign_id,
                "report_type": "real_data_campaign_report",
                "generated_at": datetime.now().isoformat(),
                "campaign_brief": campaign_brief,
                "ab_test_results": ab_result,
                "real_metrics": real_metrics,
                "delivery_report": delivery_report,
                "sendgrid_analytics": sendgrid_analytics
            }

            # Add enhanced analysis sections
            report_data.update(self._analyze_real_data_performance(ab_result, real_metrics, delivery_report))
            report_data.update(self._generate_real_data_insights(ab_result, real_metrics, delivery_report, campaign_brief))

            # Add SendGrid analytics insights if available
            if sendgrid_analytics:
                report_data.update(self._analyze_sendgrid_analytics(sendgrid_analytics, ab_result, real_metrics))

            # Create enhanced PDF report
            pdf_path = self._create_real_data_pdf_report(report_data)

            report_data["pdf_report_path"] = pdf_path

            print(f"📄 Enhanced PDF Report generated → {pdf_path}")
            print(f"🏆 A/B Winner: {ab_result.get('winner', 'N/A')}")
            print(f"📊 Real Data Used: {real_metrics.get('has_data', False)}")
            print(f"📈 SendGrid Analytics Included: {sendgrid_analytics is not None}")

            return report_data

        except Exception as e:
            print(f"❌ Real data report generation failed: {str(e)}")
            raise

    def _analyze_real_data_performance(self, ab_result: dict, real_metrics: dict, delivery_report: dict) -> Dict[str, Any]:
        """
        Analyze performance using real tracking data.

        Args:
            ab_result: A/B test results
            real_metrics: Real metrics data
            delivery_report: Delivery statistics

        Returns:
            dict: Performance analysis
        """
        analysis = {
            "performance_summary": {},
            "ab_analysis": {},
            "delivery_analysis": {},
            "engagement_analysis": {}
        }

        # Performance summary
        ab_metrics = real_metrics.get('ab_metrics', {})
        analysis['performance_summary'] = {
            "total_emails_sent": delivery_report.get('total_sent', 0),
            "successful_deliveries": delivery_report.get('successful', 0),
            "delivery_success_rate": delivery_report.get('success_rate', '0%'),
            "ab_winner": ab_result.get('winner', 'N/A'),
            "winner_confidence": ab_result.get('analysis', {}).get('confidence', 'N/A'),
            "improvement_percentage": ab_metrics.get('analysis', {}).get('improvement', 0),
            "data_source": "real_tracking_data"
        }

        # A/B analysis
        version_a_metrics = ab_metrics.get('A', {})
        version_b_metrics = ab_metrics.get('B', {})

        analysis['ab_analysis'] = {
            "version_a_performance": {
                "opens": version_a_metrics.get('opens', 0),
                "clicks": version_a_metrics.get('clicks', 0),
                "open_rate": version_a_metrics.get('open_rate', 0),
                "click_rate": version_a_metrics.get('click_rate', 0),
                "delivered": version_a_metrics.get('delivered', 0)
            },
            "version_b_performance": {
                "opens": version_b_metrics.get('opens', 0),
                "clicks": version_b_metrics.get('clicks', 0),
                "open_rate": version_b_metrics.get('open_rate', 0),
                "click_rate": version_b_metrics.get('click_rate', 0),
                "delivered": version_b_metrics.get('delivered', 0)
            },
            "winner_selection_criteria": "click_rate_priority",
            "statistical_significance": self._assess_statistical_significance(version_a_metrics, version_b_metrics)
        }

        # Delivery analysis
        analysis['delivery_analysis'] = {
            "overall_delivery_rate": delivery_report.get('success_rate', '0%'),
            "variant_breakdown": delivery_report.get('variant_breakdown', {}),
            "delivery_health_score": self._calculate_delivery_health_score(delivery_report),
            "recommendations": self._generate_delivery_recommendations(delivery_report)
        }

        # Engagement analysis
        total_opens = sum([version_a_metrics.get('opens', 0), version_b_metrics.get('opens', 0)])
        total_clicks = sum([version_a_metrics.get('clicks', 0), version_b_metrics.get('clicks', 0)])
        total_delivered = sum([version_a_metrics.get('delivered', 0), version_b_metrics.get('delivered', 0)])

        analysis['engagement_analysis'] = {
            "overall_open_rate": (total_opens / total_delivered * 100) if total_delivered > 0 else 0,
            "overall_click_rate": (total_clicks / total_delivered * 100) if total_delivered > 0 else 0,
            "click_through_rate": (total_clicks / total_opens * 100) if total_opens > 0 else 0,
            "engagement_segments": self._analyze_engagement_segments(ab_metrics),
            "content_effectiveness": self._assess_content_effectiveness(ab_result, ab_metrics)
        }

        return analysis

    def _generate_real_data_insights(self, ab_result: dict, real_metrics: dict,
                                   delivery_report: dict, campaign_brief: str = None) -> Dict[str, Any]:
        """
        Generate AI-powered insights using real data.

        Args:
            ab_result: A/B test results
            real_metrics: Real metrics data
            delivery_report: Delivery statistics
            campaign_brief: Campaign brief for context

        Returns:
            dict: AI-generated insights
        """
        prompt = f"""
        You are an expert Email Marketing Analyst. Analyze this comprehensive real-world campaign performance data and provide actionable insights.

        CAMPAIGN OVERVIEW:
        {f"Brief: {campaign_brief}" if campaign_brief else "No campaign brief provided"}

        A/B TEST RESULTS:
        - Winner: Version {ab_result.get('winner', 'N/A')}
        - Confidence: {ab_result.get('analysis', {}).get('confidence', 'N/A')}
        - Reasoning: {ab_result.get('analysis', {}).get('reasoning', 'N/A')}

        REAL PERFORMANCE METRICS:
        {json.dumps(real_metrics.get('ab_metrics', {}), indent=2)}

        DELIVERY STATISTICS:
        - Total Sent: {delivery_report.get('total_sent', 0)}
        - Successful: {delivery_report.get('successful', 0)}
        - Failed: {delivery_report.get('failed', 0)}
        - Success Rate: {delivery_report.get('success_rate', '0%')}

        Please provide comprehensive analysis covering:

        📊 PERFORMANCE ASSESSMENT
        - Overall campaign effectiveness with real data
        - A/B test winner validation and performance analysis
        - Delivery infrastructure effectiveness

        🎯 ENGAGEMENT ANALYSIS
        - Open rate and click rate effectiveness
        - User behavior patterns from real data
        - Content performance validation

        🏆 WINNER INSIGHTS
        - Why the winning variant performed better
        - Specific elements that drove success
        - Statistical significance assessment

        🚨 ISSUES & OPPORTUNITIES
        - Delivery problems identified
        - Engagement optimization opportunities
        - List quality and sender reputation insights

        💡 ACTIONABLE RECOMMENDATIONS
        - Specific improvements for future campaigns
        - Content optimization strategies
        - Technical and deliverability enhancements

        🎯 BUSINESS IMPACT
        - ROI implications from real performance data
        - Scalability recommendations
        - Next campaign optimization priorities

        Focus on data-driven insights with specific metrics and actionable recommendations.
        """

        self.user_proxy.initiate_chat(
            self.assistant,
            message=prompt,
            clear_history=True,
        )

        chat_history = self.user_proxy.chat_messages[self.assistant]
        insights = chat_history[-1]["content"] if chat_history else "AI insights generation failed."

        return {
            "ai_insights": insights,
            "key_takeaways": self._extract_key_takeaways(insights),
            "next_steps": self._generate_next_steps_recommendations(ab_result, real_metrics, delivery_report)
        }

    def _assess_statistical_significance(self, metrics_a: dict, metrics_b: dict) -> str:
        """
        Assess statistical significance of A/B test results.

        Args:
            metrics_a: Metrics for version A
            metrics_b: Metrics for version B

        Returns:
            str: Significance assessment
        """
        clicks_a = metrics_a.get('clicks', 0)
        clicks_b = metrics_b.get('clicks', 0)
        delivered_a = metrics_a.get('delivered', 0)
        delivered_b = metrics_b.get('delivered', 0)

        if delivered_a < 30 or delivered_b < 30:
            return "Low (small sample size)"

        rate_a = clicks_a / delivered_a if delivered_a > 0 else 0
        rate_b = clicks_b / delivered_b if delivered_b > 0 else 0
        rate_diff = abs(rate_a - rate_b)

        if rate_diff > 0.05:  # 5% difference
            return "High (significant difference)"
        elif rate_diff > 0.02:  # 2% difference
            return "Medium (moderate difference)"
        else:
            return "Low (minimal difference)"

    def _calculate_delivery_health_score(self, delivery_report: dict) -> int:
        """
        Calculate delivery health score (0-100).

        Args:
            delivery_report: Delivery statistics

        Returns:
            int: Health score
        """
        success_rate = delivery_report.get('success_rate', '0%')
        if isinstance(success_rate, str):
            success_pct = float(success_rate.replace('%', ''))
        else:
            success_pct = 0

        # Base score on success rate
        base_score = success_pct

        # Adjust for volume (higher volume = more reliable)
        total_sent = delivery_report.get('total_sent', 0)
        if total_sent > 1000:
            base_score += 5
        elif total_sent > 100:
            base_score += 2

        return min(100, max(0, int(base_score)))

    def _generate_delivery_recommendations(self, delivery_report: dict) -> list:
        """
        Generate delivery optimization recommendations.

        Args:
            delivery_report: Delivery statistics

        Returns:
            list: Recommendations
        """
        recommendations = []
        success_rate = delivery_report.get('success_rate', '0%')

        if isinstance(success_rate, str):
            success_pct = float(success_rate.replace('%', ''))
        else:
            success_pct = 0

        if success_pct < 95:
            recommendations.append("Review sender authentication (SPF/DKIM/DMARC)")
        if success_pct < 90:
            recommendations.append("Check IP reputation and warm up sending")
        if success_pct < 80:
            recommendations.append("Clean email list and remove inactive subscribers")

        return recommendations

    def _analyze_engagement_segments(self, ab_metrics: dict) -> dict:
        """
        Analyze engagement by different segments.

        Args:
            ab_metrics: A/B metrics data

        Returns:
            dict: Engagement segment analysis
        """
        # This is a simplified analysis - in real implementation would segment by time, device, etc.
        return {
            "high_engagement": "Top 25% of recipients",
            "medium_engagement": "Middle 50% of recipients",
            "low_engagement": "Bottom 25% of recipients",
            "insights": "Further segmentation analysis would require additional user data"
        }

    def _assess_content_effectiveness(self, ab_result: dict, ab_metrics: dict) -> dict:
        """
        Assess content effectiveness based on real data.

        Args:
            ab_result: A/B test results
            ab_metrics: A/B metrics data

        Returns:
            dict: Content effectiveness assessment
        """
        winner = ab_result.get('winner')
        winner_metrics = ab_metrics.get(winner, {})

        return {
            "winning_elements": ab_result.get('analysis', {}).get('reasoning', 'N/A'),
            "performance_score": winner_metrics.get('click_rate', 0),
            "content_strengths": f"Version {winner} demonstrated superior engagement",
            "optimization_opportunities": "A/B test validation complete"
        }

    def _extract_key_takeaways(self, insights: str) -> list:
        """
        Extract key takeaways from AI insights.

        Args:
            insights: Full AI insights text

        Returns:
            list: Key takeaways
        """
        # Simple extraction - split by major sections
        takeaways = []
        sections = insights.split('\n\n')

        for section in sections:
            if any(keyword in section.lower() for keyword in ['key', 'main', 'important', 'critical']):
                takeaways.append(section.strip())

        return takeaways[:5]  # Limit to top 5

    def _generate_next_steps_recommendations(self, ab_result: dict, real_metrics: dict, delivery_report: dict) -> list:
        """
        Generate next steps recommendations.

        Args:
            ab_result: A/B test results
            real_metrics: Real metrics data
            delivery_report: Delivery statistics

        Returns:
            list: Next steps recommendations
        """
        recommendations = []

        # Based on winner
        winner = ab_result.get('winner')
        if winner:
            recommendations.append(f"Scale up with winning Version {winner} for full audience")

        # Based on delivery performance
        success_rate = delivery_report.get('success_rate', '0%')
        if isinstance(success_rate, str):
            success_pct = float(success_rate.replace('%', ''))
        else:
            success_pct = 0

        if success_pct < 95:
            recommendations.append("Address delivery issues before next campaign")

        # Based on engagement
        ab_metrics = real_metrics.get('ab_metrics', {})
        total_clicks = sum([
            ab_metrics.get('A', {}).get('clicks', 0),
            ab_metrics.get('B', {}).get('clicks', 0)
        ])

        if total_clicks < 10:
            recommendations.append("Focus on improving content engagement in next campaign")

        return recommendations

    def _create_real_data_pdf_report(self, report_data: dict) -> str:
        """
        Create comprehensive PDF report with real data.

        Args:
            report_data: Complete report data

        Returns:
            str: Path to generated PDF
        """
        # Create reports directory
        os.makedirs("reports", exist_ok=True)
        campaign_id = report_data.get('campaign_id', 'unknown')
        report_path = f"reports/real_data_report_{campaign_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        # Create PDF document
        doc = SimpleDocTemplate(report_path, pagesize=letter)
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=20,
            textColor=colors.darkgreen
        )

        normal_style = styles['Normal']
        insights_style = ParagraphStyle(
            'Insights',
            parent=styles['Normal'],
            fontSize=11,
            leftIndent=20,
            spaceAfter=10
        )

        # Build PDF content
        content = []

        # Title
        content.append(Paragraph("Real Data Campaign Performance Report", title_style))
        content.append(Paragraph(f"Campaign ID: {campaign_id}", subtitle_style))
        content.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        content.append(Paragraph("📊 Based on Real Tracking & Delivery Data", subtitle_style))
        content.append(Spacer(1, 20))

        # Executive Summary
        content.append(Paragraph("📊 Executive Summary", subtitle_style))

        perf_summary = report_data.get('performance_summary', {})
        summary_data = [
            ["Metric", "Value"],
            ["Total Emails Sent", str(perf_summary.get('total_emails_sent', 0))],
            ["Successful Deliveries", str(perf_summary.get('successful_deliveries', 0))],
            ["Delivery Success Rate", perf_summary.get('delivery_success_rate', '0%')],
            ["A/B Test Winner", f"Version {perf_summary.get('ab_winner', 'N/A')}"],
            ["Winner Confidence", perf_summary.get('winner_confidence', 'N/A')],
            ["Improvement", f"{perf_summary.get('improvement_percentage', 0)}%"],
            ["Data Source", perf_summary.get('data_source', 'N/A')]
        ]
        # Add fallback reason/method used to select winner (from ab_result)
        fallback_reason = report_data.get('ab_test_results', {}).get('fallback_reason') or report_data.get('ab_test_results', {}).get('method', 'N/A')
        summary_data.append(["Winner Selected By", str(fallback_reason)])

        summary_table = Table(summary_data, colWidths=[2*inch, 2*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(summary_table)
        content.append(Spacer(1, 20))

        # A/B Performance Comparison
        content.append(Paragraph("🏆 A/B Test Performance Comparison", subtitle_style))

        ab_analysis = report_data.get('ab_analysis', {})
        version_a = ab_analysis.get('version_a_performance', {})
        version_b = ab_analysis.get('version_b_performance', {})

        ab_data = [
            ["Metric", "Version A", "Version B"],
            ["Opens", str(version_a.get('opens', 0)), str(version_b.get('opens', 0))],
            ["Clicks", str(version_a.get('clicks', 0)), str(version_b.get('clicks', 0))],
            ["Open Rate", f"{version_a.get('open_rate', 0):.1f}%", f"{version_b.get('open_rate', 0):.1f}%"],
            ["Click Rate", f"{version_a.get('click_rate', 0):.1f}%", f"{version_b.get('click_rate', 0):.1f}%"],
            ["Delivered", str(version_a.get('delivered', 0)), str(version_b.get('delivered', 0))]
        ]

        ab_table = Table(ab_data, colWidths=[1.5*inch, 1.25*inch, 1.25*inch])
        ab_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgreen),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(ab_table)
        content.append(Spacer(1, 20))

        # Engagement Analysis
        content.append(Paragraph("🎯 Engagement Analysis", subtitle_style))

        engagement = report_data.get('engagement_analysis', {})
        engagement_data = [
            ["Engagement Metric", "Rate"],
            ["Overall Open Rate", f"{engagement.get('overall_open_rate', 0):.1f}%"],
            ["Overall Click Rate", f"{engagement.get('overall_click_rate', 0):.1f}%"],
            ["Click-through Rate", f"{engagement.get('click_through_rate', 0):.1f}%"]
        ]

        engagement_table = Table(engagement_data, colWidths=[2*inch, 2*inch])
        engagement_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(engagement_table)
        content.append(Spacer(1, 20))

        # AI Insights
        content.append(Paragraph("🤖 AI-Powered Insights & Recommendations", subtitle_style))

        insights = report_data.get('ai_insights', 'No insights available')
        insight_paragraphs = insights.split('\n\n')
        for para in insight_paragraphs:
            if para.strip():
                content.append(Paragraph(para.strip(), insights_style))
                content.append(Spacer(1, 5))

        # Next Steps
        content.append(Paragraph("🎯 Next Steps & Recommendations", subtitle_style))

        next_steps = report_data.get('next_steps', [])
        for step in next_steps:
            content.append(Paragraph(f"• {step}", insights_style))

        # Build PDF
        doc.build(content)

        return report_path

    def generate_comprehensive_report(self, campaign_id: str = None) -> Dict[str, Any]:
        """
        Generate comprehensive report combining KPI data and user events analysis
        This is the final step in the email campaign pipeline

        Args:
            campaign_id: Optional campaign identifier for filtering

        Returns:
            dict: Comprehensive report data
        """
        print("📊 Generating comprehensive final report with SendGrid KPI data and user events analysis...")

        try:
            # Load and process KPI data
            kpi_df = self._load_kpi_data()
            kpi_metrics = self._calculate_kpi_metrics(kpi_df)

            # Load and process user events data
            user_events_df = self._load_campaign_data(campaign_id)
            events_metrics = self._calculate_user_events_metrics(user_events_df)

            # Generate comprehensive insights combining both data sources
            insights = self._generate_comprehensive_insights(kpi_metrics, events_metrics, campaign_id)

            # Create comprehensive PDF report
            pdf_path = self._create_comprehensive_pdf_report(kpi_metrics, events_metrics, insights, campaign_id)

            # Prepare return data
            report_data = {
                "report_type": "comprehensive_final_report",
                "campaign_id": campaign_id,
                "kpi_metrics": kpi_metrics,
                "user_events_metrics": events_metrics,
                "insights": insights,
                "pdf_report_path": pdf_path,
                "generated_at": datetime.now().isoformat(),
                "data_sources": ["KPI_data.csv", "user_events_log.csv"]
            }

            print(f"📄 Comprehensive Final Report generated → {pdf_path}")
            print(f"📊 SendGrid Delivery Rate: {kpi_metrics.get('delivery_rate', 0)}%")
            print(f"📧 SendGrid Open Rate: {kpi_metrics.get('open_rate', 0)}%")
            print(f"🎯 User Events Analyzed: {events_metrics.get('total_events', 0)}")

            return report_data

        except Exception as e:
            print(f"❌ Comprehensive report generation failed: {str(e)}")
            raise

    def _calculate_user_events_metrics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Calculate comprehensive metrics from user events data

        Args:
            df: User events DataFrame

        Returns:
            dict: User events metrics
        """
        if df.empty:
            return {"total_events": 0, "unique_users": 0, "event_types": {}}

        # Basic metrics
        total_events = len(df)
        unique_users = df['user_id'].nunique()
        event_types = df['event_type'].value_counts().to_dict()

        # Time-based analysis
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        df['hour'] = df['timestamp'].dt.hour
        df['day_of_week'] = df['timestamp'].dt.day_name()

        # Event distribution by hour
        hourly_distribution = df.groupby('hour')['event_type'].count().to_dict()

        # Event distribution by day
        daily_distribution = df.groupby('day_of_week')['event_type'].count().to_dict()

        # User engagement patterns
        user_engagement = df.groupby('user_id').agg({
            'event_type': 'count',
            'timestamp': ['min', 'max']
        }).reset_index()
        user_engagement.columns = ['user_id', 'event_count', 'first_event', 'last_event']
        user_engagement['engagement_duration'] = (user_engagement['last_event'] - user_engagement['first_event']).dt.total_seconds() / 3600  # hours

        # Calculate engagement segments
        high_engagement_users = (user_engagement['event_count'] >= 5).sum()
        medium_engagement_users = ((user_engagement['event_count'] >= 2) & (user_engagement['event_count'] < 5)).sum()
        low_engagement_users = (user_engagement['event_count'] == 1).sum()

        return {
            "total_events": total_events,
            "unique_users": unique_users,
            "event_types": event_types,
            "hourly_distribution": hourly_distribution,
            "daily_distribution": daily_distribution,
            "engagement_segments": {
                "high_engagement": int(high_engagement_users),
                "medium_engagement": int(medium_engagement_users),
                "low_engagement": int(low_engagement_users)
            },
            "avg_events_per_user": round(total_events / unique_users, 2) if unique_users > 0 else 0,
            "avg_engagement_duration_hours": round(user_engagement['engagement_duration'].mean(), 2)
        }

    def _generate_comprehensive_insights(self, kpi_metrics: Dict[str, Any], events_metrics: Dict[str, Any], campaign_id: str = None) -> str:
        """
        Generate comprehensive AI-powered insights combining KPI and user events data

        Args:
            kpi_metrics: SendGrid KPI metrics
            events_metrics: User events metrics
            campaign_id: Campaign identifier

        Returns:
            str: Comprehensive AI insights
        """
        prompt = f"""
        You are an expert Email Marketing Analyst. Analyze this comprehensive campaign performance data combining SendGrid analytics and user behavior tracking.

        CAMPAIGN ID: {campaign_id or 'N/A'}

        SENDGRID GLOBAL ANALYTICS (KPI DATA):
        📊 VOLUME METRICS:
        - Total Email Requests: {kpi_metrics.get('total_requests', 0):,}
        - Total Delivered: {kpi_metrics.get('total_delivered', 0):,}
        - Total Opens: {kpi_metrics.get('total_opens', 0):,}
        - Total Clicks: {kpi_metrics.get('total_clicks', 0):,}
        - Total Bounces: {kpi_metrics.get('total_bounces', 0):,}
        - Total Spam Reports: {kpi_metrics.get('total_spam', 0):,}

        📈 PERFORMANCE RATES:
        - Delivery Rate: {kpi_metrics.get('delivery_rate', 0)}%
        - Open Rate: {kpi_metrics.get('open_rate', 0)}%
        - Click Rate: {kpi_metrics.get('click_rate', 0)}%
        - Bounce Rate: {kpi_metrics.get('bounce_rate', 0)}%
        - Spam Rate: {kpi_metrics.get('spam_rate', 0)}%
        - Click-through Rate: {kpi_metrics.get('click_through_rate', 0)}%

        USER BEHAVIOR TRACKING (EVENTS DATA):
        🎯 ENGAGEMENT METRICS:
        - Total User Events: {events_metrics.get('total_events', 0):,}
        - Unique Users: {events_metrics.get('unique_users', 0):,}
        - Average Events per User: {events_metrics.get('avg_events_per_user', 0)}
        - Average Engagement Duration: {events_metrics.get('avg_engagement_duration_hours', 0)} hours

        👥 USER SEGMENTS:
        - High Engagement Users (5+ events): {events_metrics.get('engagement_segments', {}).get('high_engagement', 0)}
        - Medium Engagement Users (2-4 events): {events_metrics.get('engagement_segments', {}).get('medium_engagement', 0)}
        - Low Engagement Users (1 event): {events_metrics.get('engagement_segments', {}).get('low_engagement', 0)}

        📊 EVENT TYPES:
        {json.dumps(events_metrics.get('event_types', {}), indent=2)}

        ANALYSIS SCOPE:
        - KPI Records Analyzed: {kpi_metrics.get('total_records', 0)}
        - User Events Analyzed: {events_metrics.get('total_events', 0)}

        Please provide comprehensive analysis covering:

        📊 OVERALL CAMPAIGN PERFORMANCE
        - Integration of SendGrid delivery metrics with user engagement data
        - Effectiveness assessment across the entire email pipeline
        - Identification of performance bottlenecks and success factors

        📈 DELIVERABILITY & ENGAGEMENT CORRELATION
        - How SendGrid delivery rates correlate with user engagement
        - Analysis of bounce/spam rates impact on overall campaign success
        - Infrastructure effectiveness evaluation

        🎯 USER BEHAVIOR INSIGHTS
        - Deep analysis of user engagement patterns and event sequences
        - Identification of high-value user segments and behaviors
        - Time-based engagement analysis (hourly/daily patterns)

        🏆 SEGMENTATION & TARGETING ANALYSIS
        - Effectiveness of different user engagement segments
        - Recommendations for future audience targeting
        - Personalization opportunities based on behavior patterns

        🚨 ISSUES & OPTIMIZATION OPPORTUNITIES
        - Critical deliverability problems requiring immediate attention
        - User engagement barriers and conversion obstacles
        - Technical and content optimization recommendations

        💡 ACTIONABLE STRATEGIES
        - Specific recommendations for improving delivery rates
        - User engagement enhancement strategies
        - Campaign optimization tactics based on data insights

        🎯 BUSINESS IMPACT & ROI
        - Overall campaign effectiveness assessment
        - ROI implications and optimization potential
        - Strategic recommendations for future campaigns

        📋 NEXT CAMPAIGN RECOMMENDATIONS
        - Prioritized list of improvements for the next email campaign
        - Technical enhancements and content optimizations
        - Measurement and tracking improvements

        Focus on data-driven insights with specific metrics, actionable recommendations, and clear prioritization for the next campaign iteration.
        """

        self.user_proxy.initiate_chat(
            self.assistant,
            message=prompt,
            clear_history=True,
        )

        chat_history = self.user_proxy.chat_messages[self.assistant]
        if chat_history:
            return chat_history[-1]["content"]
        else:
            return "Comprehensive AI insights generation failed."

    def _create_comprehensive_pdf_report(self, kpi_metrics: Dict[str, Any], events_metrics: Dict[str, Any], insights: str, campaign_id: str = None) -> str:
        """
        Create comprehensive PDF report combining KPI and user events data

        Args:
            kpi_metrics: SendGrid KPI metrics
            events_metrics: User events metrics
            insights: AI-generated insights
            campaign_id: Campaign identifier

        Returns:
            str: Path to generated PDF report
        """
        # Create reports directory
        os.makedirs("reports", exist_ok=True)
        campaign_suffix = f"_{campaign_id}" if campaign_id else ""
        report_path = f"reports/comprehensive_final_report{campaign_suffix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"

        # Create PDF document
        doc = SimpleDocTemplate(report_path, pagesize=letter)
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        )

        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=20,
            textColor=colors.darkgreen
        )

        section_title_style = ParagraphStyle(
            'SectionTitle',
            parent=styles['Heading3'],
            fontSize=14,
            spaceAfter=15,
            textColor=colors.darkred
        )

        normal_style = styles['Normal']
        insights_style = ParagraphStyle(
            'Insights',
            parent=styles['Normal'],
            fontSize=11,
            leftIndent=20,
            spaceAfter=10
        )

        # Build PDF content
        content = []

        # Title
        content.append(Paragraph("Comprehensive Email Campaign Final Report", title_style))
        content.append(Paragraph(f"Campaign ID: {campaign_id or 'All Campaigns'}", subtitle_style))
        content.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        content.append(Paragraph("📊 SendGrid Analytics + User Behavior Tracking", subtitle_style))
        content.append(Spacer(1, 20))

        # Executive Summary
        content.append(Paragraph("📊 Executive Summary", subtitle_style))

        summary_data = [
            ["Metric", "SendGrid KPI", "User Events"],
            ["Total Volume", f"{kpi_metrics.get('total_requests', 0):,}", f"{events_metrics.get('total_events', 0):,}"],
            ["Delivery Rate", f"{kpi_metrics.get('delivery_rate', 0)}%", f"{events_metrics.get('unique_users', 0):,} users"],
            ["Engagement Rate", f"{kpi_metrics.get('open_rate', 0)}%", f"{events_metrics.get('avg_events_per_user', 0)} events/user"],
            ["Click Rate", f"{kpi_metrics.get('click_rate', 0)}%", "N/A"],
            ["Bounce Rate", f"{kpi_metrics.get('bounce_rate', 0)}%", "N/A"]
        ]

        summary_table = Table(summary_data, colWidths=[1.5*inch, 1.25*inch, 1.25*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightblue),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(summary_table)
        content.append(Spacer(1, 20))

        # SendGrid Performance Section
        content.append(Paragraph("📈 SendGrid Global Analytics", section_title_style))

        sendgrid_data = [
            ["KPI Metric", "Value"],
            ["Total Email Requests", f"{kpi_metrics.get('total_requests', 0):,}"],
            ["Total Delivered", f"{kpi_metrics.get('total_delivered', 0):,}"],
            ["Total Opens", f"{kpi_metrics.get('total_opens', 0):,}"],
            ["Total Clicks", f"{kpi_metrics.get('total_clicks', 0):,}"],
            ["Delivery Rate", f"{kpi_metrics.get('delivery_rate', 0)}%"],
            ["Open Rate", f"{kpi_metrics.get('open_rate', 0)}%"],
            ["Click Rate", f"{kpi_metrics.get('click_rate', 0)}%"],
            ["Bounce Rate", f"{kpi_metrics.get('bounce_rate', 0)}%"],
            ["Spam Rate", f"{kpi_metrics.get('spam_rate', 0)}%"]
        ]

        sendgrid_table = Table(sendgrid_data, colWidths=[2*inch, 2*inch])
        sendgrid_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightgreen),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(sendgrid_table)
        content.append(Spacer(1, 20))

        # User Behavior Section
        content.append(Paragraph("🎯 User Behavior Analysis", section_title_style))

        user_data = [
            ["Behavior Metric", "Value"],
            ["Total User Events", f"{events_metrics.get('total_events', 0):,}"],
            ["Unique Users", f"{events_metrics.get('unique_users', 0):,}"],
            ["Avg Events per User", f"{events_metrics.get('avg_events_per_user', 0)}"],
            ["Avg Engagement Duration", f"{events_metrics.get('avg_engagement_duration_hours', 0)} hours"],
            ["High Engagement Users", f"{events_metrics.get('engagement_segments', {}).get('high_engagement', 0)}"],
            ["Medium Engagement Users", f"{events_metrics.get('engagement_segments', {}).get('medium_engagement', 0)}"],
            ["Low Engagement Users", f"{events_metrics.get('engagement_segments', {}).get('low_engagement', 0)}"]
        ]

        user_table = Table(user_data, colWidths=[2*inch, 2*inch])
        user_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.lightyellow),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))

        content.append(user_table)
        content.append(Spacer(1, 20))

        # Event Types Breakdown
        content.append(Paragraph("📋 Event Types Distribution", section_title_style))

        event_types = events_metrics.get('event_types', {})
        if event_types:
            event_data = [["Event Type", "Count"]]
            for event_type, count in event_types.items():
                event_data.append([event_type, str(count)])

            event_table = Table(event_data, colWidths=[2*inch, 2*inch])
            event_table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.lightcyan),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.black),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('GRID', (0, 0), (-1, -1), 1, colors.black)
            ]))

            content.append(event_table)
        else:
            content.append(Paragraph("No event type data available", normal_style))

        content.append(Spacer(1, 20))

        # AI Insights
        content.append(Paragraph("🤖 AI-Powered Comprehensive Insights & Recommendations", subtitle_style))

        # Split insights into paragraphs for better formatting
        insight_paragraphs = insights.split('\n\n')
        for para in insight_paragraphs:
            if para.strip():
                content.append(Paragraph(para.strip(), insights_style))
                content.append(Spacer(1, 5))

        # Build PDF
        doc.build(content)

        return report_path

    def generate_report(self, campaign_id: str) -> Dict[str, Any]:
        """
        Legacy method for backward compatibility
        """
        return self.generate_campaign_report(campaign_id)
