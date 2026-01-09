"""
tracking_utils.py
-----------------
Utilities for tracking email campaign metrics and A/B testing analysis.

Handles real-time metrics collection from tracking server and SendGrid webhooks.
"""

import os
import json
import requests
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv

load_dotenv()  # Load environment variables

def generate_tracking_urls(campaign_id: str) -> Dict[str, Any]:
    """
    Generate tracking URLs for email campaign versions.

    Args:
        campaign_id: Campaign identifier

    Returns:
        dict: Tracking URLs for different versions
    """
    base_url = os.getenv('TRACKING_SERVER_URL', 'http://localhost:5000')

    return {
        'version_a': f"{base_url}/track/click/{{user_id}}/A/{campaign_id}/{{email}}",
        'version_b': f"{base_url}/track/click/{{user_id}}/B/{campaign_id}/{{email}}",
        'open_pixel_a': f"{base_url}/track/open?campaign_id={campaign_id}&version=A&user_id={{user_id}}",
        'open_pixel_b': f"{base_url}/track/open?campaign_id={campaign_id}&version=B&user_id={{user_id}}"
    }

def generate_open_tracking_pixel(campaign_id: str, user_id: str, version: str) -> str:
    """
    Generate HTML for open tracking pixel.

    Args:
        campaign_id: Campaign identifier
        user_id: User identifier
        version: Email version (A or B)

    Returns:
        str: HTML img tag for tracking pixel
    """
    base_url = os.getenv('TRACKING_SERVER_URL', 'http://localhost:5000')
    pixel_url = f"{base_url}/track/open?campaign_id={campaign_id}&user_id={user_id}&version={version}"

    return f'<img src="{pixel_url}" width="1" height="1" style="display:none;" alt="" />'

def create_tracking_pixel_html(campaign_id: str, user_id: str, version: str) -> str:
    """
    Create HTML snippet with tracking pixel.

    Args:
        campaign_id: Campaign identifier
        user_id: User identifier
        version: Email version

    Returns:
        str: HTML with tracking pixel
    """
    pixel = generate_open_tracking_pixel(campaign_id, user_id, version)
    return f'<div style="display:none;">{pixel}</div>'

def inject_tracking_into_email(email_html: str, tracking_urls: Dict[str, Any], campaign_id: str, user_id: str, version: str) -> str:
    """
    Inject tracking elements into email HTML.

    Args:
        email_html: Original email HTML
        tracking_urls: Dict containing tracking URLs for different versions
        campaign_id: Campaign identifier
        user_id: User identifier
        version: Email version (A or B)

    Returns:
        str: Modified HTML with tracking
    """
    base_url = os.getenv('TRACKING_SERVER_URL', 'http://localhost:5000')

    # Add tracking pixel at the end
    tracking_pixel = generate_open_tracking_pixel(campaign_id, user_id, version)
    email_html += f'\n{tracking_pixel}'

    # Replace links with tracking links using the correct endpoint format
    import re
    def replace_link(match):
        url = match.group(1)
        # URL encode the original URL for the redirect
        from urllib.parse import quote
        encoded_url = quote(url)
        # URL encode the email for the path parameter - use user_id as identifier
        encoded_email = quote(str(user_id))
        # Use the correct tracking endpoint format: /track/click/{user_id}/{variant}/{campaign_id}/{email}?redirect={original_url}
        tracking_url = f"{base_url}/track/click/{user_id}/{version}/{campaign_id}/{encoded_email}?redirect={encoded_url}"
        return f'href="{tracking_url}"'

    email_html = re.sub(r'href="([^"]*)"', replace_link, email_html)

    return email_html

def parse_tracking_data(request_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse tracking data from request.

    Args:
        request_data: Request parameters

    Returns:
        dict: Parsed tracking data
    """
    return {
        'campaign_id': request_data.get('campaign_id'),
        'user_id': request_data.get('user_id'),
        'version': request_data.get('version'),
        'event_type': request_data.get('event_type', 'unknown'),
        'timestamp': datetime.now().isoformat(),
        'metadata': request_data
    }

class MetricsTracker:
    """
    Tracks email campaign metrics from various sources including tracking server and SendGrid.
    """

    def __init__(self, tracking_server_url: str = None):
        """
        Initialize metrics tracker.

        Args:
            tracking_server_url: URL of the tracking server (defaults to env var)
        """
        self.tracking_server_url = tracking_server_url or os.getenv('TRACKING_SERVER_URL', 'http://localhost:5000')
        self.sendgrid_api_key = os.getenv('SENDGRID_API_KEY')

    def get_campaign_metrics_from_tracking_server(self, campaign_id: str) -> Dict[str, Any]:
        """
        Fetch campaign metrics from the tracking server.

        Args:
            campaign_id: Campaign identifier

        Returns:
            dict: Metrics data from tracking server
        """
        try:
            url = f"{self.tracking_server_url}/api/campaigns/{campaign_id}/metrics"
            response = requests.get(url, timeout=10)

            if response.status_code == 200:
                return response.json()
            else:
                print(f"Warning: Failed to fetch metrics from tracking server (status: {response.status_code})")
                return {}

        except requests.RequestException as e:
            print(f"Warning: Could not connect to tracking server: {e}")
            return {}

    def get_sendgrid_campaign_stats(self, campaign_id: str, start_date: str = None, end_date: str = None) -> Dict[str, Any]:
        """
        Get SendGrid statistics for a specific campaign.

        Args:
            campaign_id: Campaign identifier
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            dict: SendGrid campaign statistics
        """
        if not self.sendgrid_api_key:
            print("Warning: SendGrid API key not configured")
            return {}

        if not start_date:
            start_date = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')

        try:
            url = "https://api.sendgrid.com/v3/stats"
            headers = {
                'Authorization': f'Bearer {self.sendgrid_api_key}',
                'Content-Type': 'application/json'
            }
            params = {
                'start_date': start_date,
                'end_date': end_date,
                'aggregated_by': 'day'
            }

            response = requests.get(url, headers=headers, params=params, timeout=10)

            if response.status_code == 200:
                stats = response.json()
                # Filter stats that might be related to our campaign
                return self._process_sendgrid_stats(stats, campaign_id)
            else:
                print(f"Warning: Failed to fetch SendGrid stats (status: {response.status_code})")
                return {}

        except requests.RequestException as e:
            print(f"Warning: Could not fetch SendGrid stats: {e}")
            return {}

    def _process_sendgrid_stats(self, stats: List[Dict], campaign_id: str) -> Dict[str, Any]:
        """
        Process and aggregate SendGrid statistics.

        Args:
            stats: Raw SendGrid statistics
            campaign_id: Campaign identifier

        Returns:
            dict: Processed statistics
        """
        if not stats:
            return {}

        # Aggregate stats across all days
        totals = {
            'requests': 0,
            'delivered': 0,
            'unique_opens': 0,
            'unique_clicks': 0,
            'bounces': 0,
            'spam_reports': 0,
            'invalid_emails': 0
        }

        for day_stat in stats:
            metrics = day_stat.get('metrics', {})
            totals['requests'] += metrics.get('requests', 0)
            totals['delivered'] += metrics.get('delivered', 0)
            totals['unique_opens'] += metrics.get('unique_opens', 0)
            totals['unique_clicks'] += metrics.get('unique_clicks', 0)
            totals['bounces'] += metrics.get('bounces', 0)
            totals['spam_reports'] += metrics.get('spam_reports', 0)
            totals['invalid_emails'] += metrics.get('invalid_emails', 0)

        # Calculate rates
        rates = {}
        if totals['requests'] > 0:
            rates['delivery_rate'] = (totals['delivered'] / totals['requests']) * 100
        if totals['delivered'] > 0:
            rates['open_rate'] = (totals['unique_opens'] / totals['delivered']) * 100
            rates['click_rate'] = (totals['unique_clicks'] / totals['delivered']) * 100
            rates['bounce_rate'] = (totals['bounces'] / totals['delivered']) * 100
            rates['spam_rate'] = (totals['spam_reports'] / totals['delivered']) * 100

        return {
            'totals': totals,
            'rates': rates,
            'campaign_id': campaign_id
        }

    def calculate_real_ab_metrics(self, campaign_id: str, email_versions: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate real A/B testing metrics from tracking data.

        Args:
            campaign_id: Campaign identifier
            email_versions: Email version configurations

        Returns:
            dict: A/B testing metrics with real data
        """
        print(f"📊 Calculating real A/B metrics for campaign {campaign_id}...")

        # Get metrics from tracking server
        tracking_metrics = self.get_campaign_metrics_from_tracking_server(campaign_id)

        # Get SendGrid stats as fallback/supplement
        sendgrid_stats = self.get_sendgrid_campaign_stats(campaign_id)

        # Combine and process metrics
        combined_metrics = self._combine_metrics_sources(tracking_metrics, sendgrid_stats)

        if not combined_metrics or not combined_metrics.get('has_data', False):
            return {'has_data': False, 'error': 'No metrics data available'}

        # Calculate A/B metrics for each version
        ab_metrics = self._calculate_ab_performance(combined_metrics, email_versions)

        return {
            'has_data': True,
            'campaign_id': campaign_id,
            'combined_metrics': combined_metrics,
            'ab_metrics': ab_metrics,
            'timestamp': datetime.now().isoformat()
        }

    def _combine_metrics_sources(self, tracking: Dict, sendgrid: Dict) -> Dict[str, Any]:
        """
        Combine metrics from tracking server and SendGrid.

        Args:
            tracking: Metrics from tracking server
            sendgrid: Metrics from SendGrid

        Returns:
            dict: Combined metrics
        """
        combined = {
            'has_data': False,
            'total_sent': 0,
            'total_delivered': 0,
            'total_opens': 0,
            'total_clicks': 0,
            'version_metrics': {}
        }

        # Process tracking server data
        if tracking and tracking.get('metrics'):
            tracking_data = tracking['metrics']
            combined['total_sent'] = tracking_data.get('sent', 0)
            combined['total_delivered'] = tracking_data.get('delivered', 0)
            combined['total_opens'] = tracking_data.get('opens', 0)
            combined['total_clicks'] = tracking_data.get('clicks', 0)
            combined['version_metrics'] = tracking_data.get('versions', {})
            combined['has_data'] = True

        # Supplement with SendGrid data if tracking data is incomplete
        if sendgrid and sendgrid.get('totals'):
            sg_totals = sendgrid['totals']
            if combined['total_delivered'] == 0:
                combined['total_delivered'] = sg_totals.get('delivered', 0)
            if combined['total_opens'] == 0:
                combined['total_opens'] = sg_totals.get('unique_opens', 0)
            if combined['total_clicks'] == 0:
                combined['total_clicks'] = sg_totals.get('unique_clicks', 0)
            combined['has_data'] = True

        return combined

    def _calculate_ab_performance(self, metrics: Dict, email_versions: Dict) -> Dict[str, Any]:
        """
        Calculate A/B testing performance metrics.

        Args:
            metrics: Combined metrics data
            email_versions: Email version configurations

        Returns:
            dict: A/B performance analysis
        """
        version_metrics = metrics.get('version_metrics', {})
        ab_results = {}

        for version_key, version_data in email_versions.items():
            if version_key.startswith('version_'):
                version_name = version_key.replace('version_', '').upper()

                # Get metrics for this version
                v_metrics = version_metrics.get(version_key, {})
                sent = v_metrics.get('sent', 0)
                delivered = v_metrics.get('delivered', 0)
                opens = v_metrics.get('opens', 0)
                clicks = v_metrics.get('clicks', 0)

                # Calculate rates
                delivery_rate = (delivered / sent * 100) if sent > 0 else 0
                open_rate = (opens / delivered * 100) if delivered > 0 else 0
                click_rate = (clicks / delivered * 100) if delivered > 0 else 0
                click_to_open_rate = (clicks / opens * 100) if opens > 0 else 0

                ab_results[version_name] = {
                    'sent': sent,
                    'delivered': delivered,
                    'opens': opens,
                    'clicks': clicks,
                    'delivery_rate': round(delivery_rate, 2),
                    'open_rate': round(open_rate, 2),
                    'click_rate': round(click_rate, 2),
                    'click_to_open_rate': round(click_to_open_rate, 2),
                    'approach': version_data.get('approach', 'N/A')
                }

        # Determine winner based on click rate (primary metric)
        if len(ab_results) >= 2:
            winner = max(ab_results.keys(), key=lambda k: ab_results[k]['click_rate'])
            winner_metrics = ab_results[winner]
            loser_metrics = ab_results[list(ab_results.keys())[0] if list(ab_results.keys())[0] != winner else list(ab_results.keys())[1]]

            improvement = winner_metrics['click_rate'] - loser_metrics['click_rate']

            ab_results['analysis'] = {
                'winner': winner,
                'improvement': round(improvement, 2),
                'confidence': self._calculate_confidence(winner_metrics, loser_metrics),
                'recommendation': f"Use {winner} version - {round(improvement, 1)}% better click rate"
            }

        return ab_results

    def _calculate_confidence(self, winner_metrics: Dict, loser_metrics: Dict) -> str:
        """
        Calculate statistical confidence in A/B test results.

        Args:
            winner_metrics: Metrics for winning version
            loser_metrics: Metrics for losing version

        Returns:
            str: Confidence level description
        """
        # Simple confidence calculation based on sample size and difference
        winner_clicks = winner_metrics['clicks']
        loser_clicks = loser_metrics['clicks']
        winner_delivered = winner_metrics['delivered']
        loser_delivered = loser_metrics['delivered']

        total_clicks = winner_clicks + loser_clicks
        total_delivered = winner_delivered + loser_delivered

        if total_delivered < 50:
            return "Low (small sample size)"
        elif total_clicks < 10:
            return "Medium (few conversions)"
        elif abs(winner_metrics['click_rate'] - loser_metrics['click_rate']) > 2.0:
            return "High (significant difference)"
        else:
            return "Medium (moderate difference)"

    def calculate_winner_metrics(self, campaign_id: str, winner_version: Dict[str, Any], winner: str) -> Dict[str, Any]:
        """
        Calculate metrics specifically for the winning email version.

        Args:
            campaign_id: Campaign identifier
            winner_version: The winning email version data
            winner: Winner identifier ('A' or 'B')

        Returns:
            dict: Metrics for the winner version
        """
        print(f"📊 Calculating winner metrics for campaign {campaign_id}, version {winner}...")

        # Get metrics from tracking server
        tracking_metrics = self.get_campaign_metrics_from_tracking_server(campaign_id)

        # Get SendGrid stats as fallback/supplement
        sendgrid_stats = self.get_sendgrid_campaign_stats(campaign_id)

        # Focus on winner version metrics
        winner_metrics = {
            'has_data': False,
            'campaign_id': campaign_id,
            'winner_version': winner,
            'summary': f"Winner version {winner} performance analysis"
        }

        # Process tracking server data for winner
        if tracking_metrics and tracking_metrics.get('metrics'):
            tracking_data = tracking_metrics['metrics']
            version_metrics = tracking_data.get('versions', {}).get(f'version_{winner.lower()}', {})

            if version_metrics:
                sent = version_metrics.get('sent', 0)
                delivered = version_metrics.get('delivered', 0)
                opens = version_metrics.get('opens', 0)
                clicks = version_metrics.get('clicks', 0)

                # Calculate rates
                delivery_rate = (delivered / sent * 100) if sent > 0 else 0
                open_rate = (opens / delivered * 100) if delivered > 0 else 0
                click_rate = (clicks / delivered * 100) if delivered > 0 else 0

                winner_metrics.update({
                    'has_data': True,
                    'sent': sent,
                    'delivered': delivered,
                    'opens': opens,
                    'clicks': clicks,
                    'delivery_rate': round(delivery_rate, 2),
                    'open_rate': round(open_rate, 2),
                    'click_rate': round(click_rate, 2),
                    'approach': winner_version.get('approach', 'N/A')
                })

                winner_metrics['summary'] = (
                    f"Sent: {sent}, Delivered: {delivered} ({delivery_rate:.1f}%), "
                    f"Opens: {opens} ({open_rate:.1f}%), Clicks: {clicks} ({click_rate:.1f}%)"
                )

        # Supplement with SendGrid data if tracking data is incomplete
        if not winner_metrics.get('has_data', False) and sendgrid_stats:
            sg_totals = sendgrid_stats.get('totals', {})
            winner_metrics.update({
                'has_data': True,
                'sent': sg_totals.get('requests', 0),
                'delivered': sg_totals.get('delivered', 0),
                'opens': sg_totals.get('unique_opens', 0),
                'clicks': sg_totals.get('unique_clicks', 0),
                'source': 'sendgrid_fallback'
            })

        return winner_metrics

    def get_campaign_insights(self, campaign_id: str) -> Dict[str, Any]:
        """
        Generate insights and recommendations based on campaign metrics.

        Args:
            campaign_id: Campaign identifier

        Returns:
            dict: Campaign insights and recommendations
        """
        metrics = self.calculate_real_ab_metrics(campaign_id, {})

        if not metrics.get('has_data', False):
            return {'insights': [], 'recommendations': []}

        insights = []
        recommendations = []

        ab_metrics = metrics.get('ab_metrics', {})
        combined = metrics.get('combined_metrics', {})

        # Generate insights
        if combined.get('total_delivered', 0) > 0:
            delivery_rate = (combined['total_delivered'] / combined['total_sent']) * 100 if combined['total_sent'] > 0 else 0
            if delivery_rate > 95:
                insights.append("Excellent delivery rate - good sender reputation")
            elif delivery_rate < 90:
                insights.append("Delivery rate could be improved - check sender reputation")

        if len(ab_metrics) >= 2:
            analysis = ab_metrics.get('analysis', {})
            winner = analysis.get('winner')
            improvement = analysis.get('improvement', 0)

            if winner and improvement > 1.0:
                insights.append(f"Version {winner} outperformed by {improvement}% in click rate")
                recommendations.append(f"Scale up with {winner} version for full campaign")

        # Add more insights based on metrics...

        return {
            'insights': insights,
            'recommendations': recommendations,
            'metrics_summary': combined
        }
