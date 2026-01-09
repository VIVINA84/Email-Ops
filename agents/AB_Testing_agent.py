from autogen import AssistantAgent, UserProxyAgent
from typing import Dict, Any
from .utils import get_default_llm_config, safe_json_parse, extract_json_from_response, MAX_CONSECUTIVE_REPLIES
import json
import random
import csv
import os
from datetime import datetime, timedelta

class ABTestingAgent:
    """
    Optimized AutoGen-based A/B Testing Agent for email optimization.
    """

    SYSTEM_PROMPT = """Analyze two email versions and predict the winner.

Respond with JSON:
{
    "winner": "A or B",
    "confidence": "percentage",
    "reasoning": "explanation",
    "predicted_metrics": {
        "version_A": {"open_rate": "X%", "click_rate": "Y%"},
        "version_B": {"open_rate": "X%", "click_rate": "Y%"}
    }
}"""



    def __init__(self, llm_config: Dict[str, Any] = None):
        self.llm_config = llm_config or get_default_llm_config(temperature=0.3)

        self.assistant = AssistantAgent(
            name="ab_testing_agent",
            llm_config=self.llm_config,
            system_message=self.SYSTEM_PROMPT,
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=MAX_CONSECUTIVE_REPLIES,
            code_execution_config=False,
        )
    
    def run_ab_test(self, email_versions: dict, audience: list, strategy: dict = None) -> dict:
        """
        Run A/B test starting with data-driven analysis from user events log.

        Args:
            email_versions: Dict with version_a and version_b
            audience: List of users
            strategy: Campaign strategy dict (optional)

        Returns:
            dict: A/B test results with winner
        """
        version_A = email_versions.get('version_a', {})
        version_B = email_versions.get('version_b', {})

        # Try data-driven analysis first
        try:
            print("🔬 Attempting data-driven A/B analysis from user events log...")
            analysis_result = self.analyze_user_events_log(hours_back=24)

            if analysis_result and analysis_result.get('winner'):
                winner_key = analysis_result['winner'].upper()
                winner_version_key = f'version_{winner_key.lower()}'
                winner_version = email_versions.get(winner_version_key, version_A)
                return {
                    "winner": winner_key,
                    "winner_version": winner_version,
                    "analysis": analysis_result,
                    "version_A": version_A,
                    "version_B": version_B,
                    "data_driven": True,
                    "method": "user_events",
                    "fallback_reason": "user_events"
                }
        except Exception as e:
            print(f"⚠️  Data-driven analysis failed: {e}. Falling back to strategy-based selection.")

        # If data-driven analysis didn't return a winner, fallback to strategy-based selection
        if strategy:
            winner_version_key = self._select_winner_based_on_strategy(email_versions, audience, strategy)
            winner_key = winner_version_key.replace('version_', '')
            winner_version = email_versions.get(winner_version_key, version_A)
            analysis = {
                "winner": winner_key,
                "confidence": "75%",
                "reasoning": self._generate_strategy_based_reasoning(winner_key, email_versions, audience, strategy),
                "predicted_metrics": {}
            }
            return {
                "winner": winner_key.upper(),
                "winner_version": winner_version,
                "analysis": analysis,
                "version_A": version_A,
                "version_B": version_B,
                "data_driven": False,
                "method": "strategy",
                "fallback_reason": "strategy"
            }

        # No user_events data and no strategy provided; cannot pick a winner
        raise RuntimeError("Cannot determine winner: no user_events data available and no strategy provided for fallback.")

    def _ensure_winner(self, email_versions: dict, strategy: dict = None) -> tuple:
        """
        Ensure a winner is selected by falling back to user_events analysis, then strategy-based selection.

        Returns:
            tuple: (winner_key 'A'/'B', winner_version dict)
        """
        # First fallback: analyze user_events_log for winner
        try:
            print("🔎 Fallback: analyzing user events log for winner...")
            events_analysis = self.analyze_user_events_log(hours_back=72)
            if events_analysis and events_analysis.get('winner'):
                w = str(events_analysis['winner']).upper()[0]
                key = 'version_a' if w == 'A' else 'version_b'
                winner_version = email_versions.get(key, email_versions.get('version_a', {}))
                return w, winner_version
        except Exception as e:
            print(f"⚠️  User events log analysis fallback failed: {e}")

        # Second fallback: use strategy-based selection
        if strategy:
            print("🔎 Fallback: selecting winner based on campaign strategy...")
            winner_version_key = self._select_winner_based_on_strategy(email_versions, [], strategy)
            winner_key = winner_version_key.replace('version_', '')
            winner_version = email_versions.get(winner_version_key, email_versions.get('version_a', {}))
            return winner_key.upper(), winner_version

        # If both user_events and strategy fail, raise an error
        raise RuntimeError("Cannot determine winner: user_events_log analysis failed and no strategy provided. Ensure user_events_log.csv has data or provide a campaign strategy.")

    def _select_winner_based_on_strategy(self, email_versions: dict, audience: list, strategy: dict = None) -> str:
        """
        Select winner based on strategy alignment when LLM parsing fails.

        Args:
            email_versions: Dict with version_a and version_b
            audience: List of users
            strategy: Campaign strategy dict

        Returns:
            str: Winner version key ('version_a' or 'version_b')
        """
        if not strategy:
            return random.choice(['version_a', 'version_b'])

        version_A = email_versions.get('version_a', {})
        version_B = email_versions.get('version_b', {})

        # Strategy-based scoring
        score_A = 0
        score_B = 0

        campaign_type = strategy.get('campaign_type', '').lower()
        audience_size = len(audience)

        # Score based on campaign type alignment
        if campaign_type in ['win-back', 'reactivation']:
            # For win-back campaigns, prefer more personalized approaches
            if 'personal' in version_A.get('approach', '').lower():
                score_A += 2
            if 'personal' in version_B.get('approach', '').lower():
                score_B += 2

        elif campaign_type in ['promotional', 'engagement']:
            # For promotional campaigns, prefer direct approaches
            if 'direct' in version_A.get('approach', '').lower():
                score_A += 2
            if 'direct' in version_B.get('approach', '').lower():
                score_B += 2

        # Score based on audience size (larger audience favors simpler versions)
        if audience_size > 1000:
            # For large audiences, prefer version B (assuming it's more scalable)
            score_B += 1
        else:
            # For smaller audiences, prefer version A (more personalized)
            score_A += 1

        # Score based on personalization elements
        personalization = strategy.get('personalization', {})
        if personalization:
            elements = personalization.get('elements', [])
            if any('personal' in str(element).lower() for element in elements):
                # If personalization is important, check which version has more personalization tokens
                body_A = version_A.get('body', '')
                body_B = version_B.get('body', '')
                tokens_A = body_A.count('$')  # Count personalization tokens
                tokens_B = body_B.count('$')

                if tokens_A > tokens_B:
                    score_A += 1
                elif tokens_B > tokens_A:
                    score_B += 1

        # Determine winner based on scores
        if score_A > score_B:
            return 'version_a'
        elif score_B > score_A:
            return 'version_b'
        else:
            # Tie - deterministic fallback to version A to avoid randomness
            return 'version_a'

    def _generate_strategy_based_reasoning(self, winner_key: str, email_versions: dict, audience: list, strategy: dict = None) -> str:
        """
        Generate reasoning based on strategy alignment for the winner selection.

        Args:
            winner_key: Winner version key ('A' or 'B')
            email_versions: Dict with version_a and version_b
            audience: List of users
            strategy: Campaign strategy dict

        Returns:
            str: Reasoning explanation
        """
        if not strategy:
            return f"Version {winner_key.upper()} selected as winner based on default strategy alignment."

        campaign_type = strategy.get('campaign_type', 'General')
        audience_size = len(audience)
        winner_version = email_versions.get(f'version_{winner_key.lower()}', {})

        reasoning_parts = [f"Version {winner_key.upper()} selected as winner based on strategy alignment for {campaign_type} campaign."]

        # Add campaign type specific reasoning
        if campaign_type.lower() in ['win-back', 'reactivation']:
            if 'personal' in winner_version.get('approach', '').lower():
                reasoning_parts.append("Selected for superior personalization approach suitable for re-engagement campaigns.")
        elif campaign_type.lower() in ['promotional', 'engagement']:
            if 'direct' in winner_version.get('approach', '').lower():
                reasoning_parts.append("Selected for direct approach optimal for promotional campaigns.")

        # Add audience size reasoning
        if audience_size > 1000:
            reasoning_parts.append(f"Optimized for large audience size ({audience_size} users).")
        else:
            reasoning_parts.append(f"Tailored for targeted audience size ({audience_size} users).")

        # Add personalization reasoning
        personalization = strategy.get('personalization', {})
        if personalization:
            elements = personalization.get('elements', [])
            if elements:
                reasoning_parts.append(f"Incorporates key personalization elements: {', '.join(elements[:2])}.")

        return " ".join(reasoning_parts)

    def analyze_user_events_log(self, campaign_id: str = None, hours_back: int = 24) -> dict:
        """
        Analyze user_events_log.csv for recent click performance data and select winner.

        Args:
            campaign_id: Specific campaign to analyze (optional)
            hours_back: Hours to look back for data

        Returns:
            dict: Analysis results with winner based on click data
        """
        log_file = os.path.join("log", "user_events_log.csv")

        if not os.path.exists(log_file):
            raise FileNotFoundError(f"User events log file {log_file} not found")

        # Read user events log
        events_data = []
        cutoff_time = datetime.now() - timedelta(hours=hours_back)

        try:
            with open(log_file, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Parse timestamp - handle different formats
                    try:
                        # Try MM/DD/YYYY format first
                        row_time = datetime.strptime(row['timestamp'], "%m/%d/%Y %H:%M")
                        if row_time >= cutoff_time:
                            # Filter by campaign if specified
                            if campaign_id and row.get('campaign_id') != campaign_id:
                                continue
                            events_data.append(row)
                    except ValueError:
                        try:
                            # Try YYYY-MM-DD format
                            row_time = datetime.strptime(row['timestamp'], "%Y-%m-%d %H:%M:%S")
                            if row_time >= cutoff_time:
                                if campaign_id and row.get('campaign_id') != campaign_id:
                                    continue
                                events_data.append(row)
                        except ValueError:
                            continue  # Skip invalid timestamps
        except Exception as e:
            raise Exception(f"Error reading user events log: {e}")

        if not events_data:
            raise Exception(f"No recent event data found in the last {hours_back} hours")

        # Analyze performance by variant (only click events)
        variant_stats = {}
        total_clicks = 0

        for row in events_data:
            event_type = row.get('event_type', '')
            if event_type != 'click':
                continue  # Only analyze clicks

            variant = row.get('email_variant', '').upper()
            if not variant or variant not in ['A', 'B']:
                continue  # Skip invalid variants

            total_clicks += 1

            if variant not in variant_stats:
                variant_stats[variant] = {
                    'clicks': 0,
                    'unique_users': set()
                }

            variant_stats[variant]['clicks'] += 1
            user_id = row.get('user_id', '')
            if user_id:
                variant_stats[variant]['unique_users'].add(str(user_id))

        if not variant_stats:
            raise Exception("No click data found for A/B variants")

        # Calculate click rates and performance
        variant_performance = {}
        for variant, stats in variant_stats.items():
            unique_clicks = len(stats['unique_users'])
            variant_performance[variant] = {
                'total_clicks': stats['clicks'],
                'unique_clicks': unique_clicks,
                'click_rate': (unique_clicks / total_clicks * 100) if total_clicks > 0 else 0
            }

        # Determine winner (highest click rate)
        if len(variant_performance) >= 2:
            winner_variant = max(variant_performance.keys(),
                               key=lambda v: variant_performance[v]['click_rate'])
            winner_rate = variant_performance[winner_variant]['click_rate']

            # Calculate confidence based on sample size and rate difference
            confidence = self._calculate_click_confidence(variant_performance)

            analysis = {
                "winner": winner_variant,
                "confidence": confidence,
                "reasoning": f"Winner selected based on click rate analysis from user events. {winner_variant} had {winner_rate:.1f}% of total clicks.",
                "click_metrics": variant_performance,
                "total_clicks": total_clicks,
                "time_period": f"Last {hours_back} hours",
                "data_source": "user_events_log"
            }
        else:
            # Only one variant has clicks
            winner_variant = list(variant_performance.keys())[0]
            analysis = {
                "winner": winner_variant,
                "confidence": "Low (only one variant has click data)",
                "reasoning": f"Only variant {winner_variant} has click data in the analyzed period.",
                "click_metrics": variant_performance,
                "total_clicks": total_clicks,
                "time_period": f"Last {hours_back} hours",
                "data_source": "user_events_log"
            }

        return analysis

    def _calculate_click_confidence(self, variant_performance: dict) -> str:
        """Calculate confidence level based on click performance data."""
        if len(variant_performance) < 2:
            return "Low (insufficient variant data)"

        # Get click counts
        clicks = [stats['unique_clicks'] for stats in variant_performance.values()]
        total_clicks = sum(clicks)

        # Low confidence for small samples
        if total_clicks < 10:
            return "Low (very few clicks)"
        elif total_clicks < 50:
            return "Medium (limited click data)"

        # Check for significant difference
        rates = [stats['click_rate'] for stats in variant_performance.values()]
        if len(rates) == 2:
            rate_diff = abs(rates[0] - rates[1])

            if rate_diff > 20.0 and total_clicks > 100:
                return "High (significant difference, good sample)"
            elif rate_diff > 10.0 and total_clicks > 50:
                return "High (good difference, adequate sample)"
            elif rate_diff > 5.0:
                return "Medium (moderate difference)"
            else:
                return "Low (minimal difference)"

        return "Medium (multiple variants, adequate data)"

    def analyze_delivery_log(self, campaign_id: str = None, hours_back: int = 24) -> dict:
        """
        Analyze email_delivery_log.csv for recent performance data and select winner.

        Args:
            campaign_id: Specific campaign to analyze (optional)
            hours_back: Hours to look back for data

        Returns:
            dict: Analysis results with winner based on actual delivery data
        """
        log_file = "email_delivery_log.csv"

        if not os.path.exists(log_file):
            raise FileNotFoundError(f"Delivery log file {log_file} not found")

        # Read delivery log
        delivery_data = []
        cutoff_time = datetime.now() - timedelta(hours=hours_back)

        try:
            with open(log_file, 'r', newline='') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    # Parse timestamp
                    try:
                        row_time = datetime.strptime(row['timestamp'], "%Y-%m-%d %H:%M:%S")
                        if row_time >= cutoff_time:
                            # Filter by campaign if specified
                            if campaign_id and row.get('campaign_id') != campaign_id:
                                continue
                            delivery_data.append(row)
                    except ValueError:
                        continue  # Skip invalid timestamps
        except Exception as e:
            raise Exception(f"Error reading delivery log: {e}")

        if not delivery_data:
            raise Exception(f"No recent delivery data found in the last {hours_back} hours")

        # Analyze performance by variant
        variant_stats = {}
        total_sends = len(delivery_data)

        for row in delivery_data:
            variant = row.get('variant_group', 'unknown')
            status = row.get('status', '')

            if variant not in variant_stats:
                variant_stats[variant] = {
                    'total': 0,
                    'successful': 0,
                    'failed': 0
                }

            variant_stats[variant]['total'] += 1

            # Consider status 202 as successful (SendGrid accepted)
            if str(status) == '202':
                variant_stats[variant]['successful'] += 1
            else:
                variant_stats[variant]['failed'] += 1

        # Calculate success rates
        variant_performance = {}
        for variant, stats in variant_stats.items():
            success_rate = (stats['successful'] / stats['total']) * 100 if stats['total'] > 0 else 0
            variant_performance[variant] = {
                'success_rate': success_rate,
                'total_sends': stats['total'],
                'successful': stats['successful'],
                'failed': stats['failed']
            }

        # Determine winner (highest success rate)
        if variant_performance:
            winner_variant = max(variant_performance.keys(),
                               key=lambda v: variant_performance[v]['success_rate'])
            winner_rate = variant_performance[winner_variant]['success_rate']

            # Calculate confidence based on sample size and rate difference
            confidence = self._calculate_confidence(variant_performance)

            analysis = {
                "winner": winner_variant.upper() if winner_variant in ['a', 'b'] else winner_variant,
                "confidence": f"{confidence:.1f}%",
                "reasoning": f"Winner selected based on delivery success rate analysis. {winner_variant.upper()} had {winner_rate:.1f}% success rate.",
                "actual_metrics": variant_performance,
                "data_points": total_sends,
                "time_period": f"Last {hours_back} hours"
            }
        else:
            raise Exception("No variant performance data available for analysis")

        return analysis

    def run_real_ab_test(self, real_metrics: dict, email_versions: dict, strategy: dict = None) -> dict:
        """
        Run A/B test analysis using real performance metrics from tracking data.

        Args:
            real_metrics: Real metrics data from tracking server/SendGrid
            email_versions: Dict with version_a and version_b
            strategy: Campaign strategy dict (optional)

        Returns:
            dict: A/B test results with winner based on real data
        """
        print("🔬 Running A/B test analysis with real performance data...")

        # Extract A/B metrics from real data
        ab_metrics = real_metrics.get('ab_metrics', {})

        if not ab_metrics:
            print("⚠️  No A/B metrics found in real data, falling back to theoretical analysis")
            return self.run_ab_test(email_versions, [], strategy)

        # Check if we have analysis from metrics tracker
        analysis = ab_metrics.get('analysis', {})

        if analysis and analysis.get('winner'):
            winner_key = analysis['winner']
            winner_version_key = f'version_{winner_key.lower()}'
            winner_version = email_versions.get(winner_version_key, {})

            # Build comprehensive analysis
            real_analysis = {
                "winner": winner_key,
                "confidence": analysis.get('confidence', 'High'),
                "reasoning": f"Winner determined by real performance data. {analysis.get('recommendation', '')}",
                "real_metrics": ab_metrics,
                "improvement": analysis.get('improvement', 0),
                "data_source": "real_tracking_data"
            }

            return {
                "winner": winner_key,
                "winner_version": winner_version,
                "analysis": real_analysis,
                "version_A": email_versions.get('version_a', {}),
                "version_B": email_versions.get('version_b', {}),
                "real_data_used": True
            }

        # Fallback: analyze metrics manually if no pre-computed analysis
        version_a_metrics = ab_metrics.get('A', {})
        version_b_metrics = ab_metrics.get('B', {})

        if not version_a_metrics or not version_b_metrics:
            print("⚠️  Insufficient A/B metrics, falling back to theoretical analysis")
            return self.run_ab_test(email_versions, [], strategy)

        # Determine winner based on click rate (primary metric)
        click_rate_a = version_a_metrics.get('click_rate', 0)
        click_rate_b = version_b_metrics.get('click_rate', 0)

        if click_rate_a > click_rate_b:
            winner_key = 'A'
            winner_version_key = 'version_a'
            improvement = click_rate_a - click_rate_b
        elif click_rate_b > click_rate_a:
            winner_key = 'B'
            winner_version_key = 'version_b'
            improvement = click_rate_b - click_rate_a
        else:
            # Tie - use open rate as secondary metric
            open_rate_a = version_a_metrics.get('open_rate', 0)
            open_rate_b = version_b_metrics.get('open_rate', 0)

            if open_rate_a >= open_rate_b:
                winner_key = 'A'
                winner_version_key = 'version_a'
                improvement = open_rate_a - open_rate_b
            else:
                winner_key = 'B'
                winner_version_key = 'version_b'
                improvement = open_rate_b - open_rate_a

        winner_version = email_versions.get(winner_version_key, {})

        # Calculate confidence based on real data
        confidence = self._calculate_real_data_confidence(version_a_metrics, version_b_metrics)

        real_analysis = {
            "winner": winner_key,
            "confidence": confidence,
            "reasoning": f"Winner {winner_key} selected based on real click rate data (+{improvement:.1f}% improvement). Total opens: {version_a_metrics.get('opens', 0) + version_b_metrics.get('opens', 0)}, clicks: {version_a_metrics.get('clicks', 0) + version_b_metrics.get('clicks', 0)}",
            "real_metrics": {
                "version_A": version_a_metrics,
                "version_B": version_b_metrics
            },
            "improvement": round(improvement, 2),
            "data_source": "real_tracking_data"
        }

        return {
            "winner": winner_key,
            "winner_version": winner_version,
            "analysis": real_analysis,
            "version_A": email_versions.get('version_a', {}),
            "version_B": email_versions.get('version_b', {}),
            "real_data_used": True
        }

    def _calculate_real_data_confidence(self, metrics_a: dict, metrics_b: dict) -> str:
        """
        Calculate confidence level based on real A/B test data.

        Args:
            metrics_a: Metrics for version A
            metrics_b: Metrics for version B

        Returns:
            str: Confidence level description
        """
        # Check sample sizes
        total_a = metrics_a.get('delivered', 0)
        total_b = metrics_b.get('delivered', 0)
        clicks_a = metrics_a.get('clicks', 0)
        clicks_b = metrics_b.get('clicks', 0)

        total_sample = total_a + total_b
        total_clicks = clicks_a + clicks_b

        # Low confidence for small samples
        if total_sample < 100:
            return "Low (small sample size)"
        elif total_clicks < 5:
            return "Low (few conversions)"

        # Check for significant difference
        rate_a = metrics_a.get('click_rate', 0)
        rate_b = metrics_b.get('click_rate', 0)
        rate_diff = abs(rate_a - rate_b)

        if rate_diff > 5.0 and total_sample > 500:
            return "High (significant difference, large sample)"
        elif rate_diff > 2.0 and total_sample > 200:
            return "High (good difference, adequate sample)"
        elif rate_diff > 1.0:
            return "Medium (moderate difference)"
        else:
            return "Low (minimal difference)"

    def _calculate_confidence(self, variant_performance: dict) -> float:
        """Calculate confidence level based on performance data."""
        if len(variant_performance) < 2:
            return 50.0

        # Simple confidence calculation based on sample sizes and rate differences
        rates = [stats['success_rate'] for stats in variant_performance.values()]
        samples = [stats['total_sends'] for stats in variant_performance.values()]

        if len(rates) == 2:
            rate_diff = abs(rates[0] - rates[1])
            avg_sample = sum(samples) / len(samples)

            # Higher confidence with larger sample sizes and bigger differences
            confidence = min(95.0, 50.0 + (rate_diff * 2) + (avg_sample * 0.1))
            return confidence

        return 50.0
