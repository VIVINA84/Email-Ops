import os
from autogen import AssistantAgent, UserProxyAgent
from typing import Dict, Any, List
import pandas as pd
from datetime import datetime, timedelta
from .utils import get_default_llm_config, safe_json_parse, MAX_CONSECUTIVE_REPLIES

class SegmentationAgent:
    """
    Optimized AutoGen-based Segmentation Agent for audience targeting.
    """

    SYSTEM_PROMPT = """You are an audience segmentation specialist. Analyze strategies and determine target segments.

Respond with JSON:
{
    "target_segment": "description",
    "criteria": {"field": "condition"},
    "reasoning": "why this segmentation works"
}"""

    DEFAULT_SEGMENTATION = {
        "target_segment": "Inactive users",
        "criteria": {"subscription_status": "Inactive"},
        "reasoning": "Target inactive users for re-engagement campaigns"
    }

    def __init__(self, llm_config: Dict[str, Any] = None, data_path: str = "data"):
        self.data_path = data_path
        self.llm_config = llm_config or get_default_llm_config(temperature=0.3)

        self.assistant = AssistantAgent(
            name="segmentation_agent",
            llm_config=self.llm_config,
            system_message=self.SYSTEM_PROMPT,
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=MAX_CONSECUTIVE_REPLIES,
            code_execution_config=False,
        )
    
    def load_campaign_brief(self):
        """Load campaign brief from CSV."""
        brief_path = os.path.join(self.data_path, "campaign_brief.csv")
        if os.path.exists(brief_path):
            df = pd.read_csv(brief_path)
            return df.iloc[0]['brief']
        return "Send discount offers to inactive users to re-engage them."
    
    def parse_date_criteria(self, date_series, condition: str):
        """
        Parse and apply date-based criteria to a pandas Series of dates.
        Supported formats include:
          - 'More than X days ago'
          - 'Within the last X days'
          - 'Never' (empty or NaT)
        """
        condition = condition.strip().lower()
        today = datetime.today()
        
        if condition == "never":
            # Return rows where date is missing or NaT
            return date_series.isnull() | (date_series == "")
        
        import re
        more_than_match = re.match(r"more than (\d+) days ago", condition)
        within_last_match = re.match(r"within the last (\d+) days", condition)
        
        date_parsed_series = pd.to_datetime(date_series, errors='coerce')
        
        if more_than_match:
            days = int(more_than_match.group(1))
            cutoff_date = today - timedelta(days=days)
            return date_parsed_series < cutoff_date
        elif within_last_match:
            days = int(within_last_match.group(1))
            cutoff_date = today - timedelta(days=days)
            return date_parsed_series >= cutoff_date
        else:
            # Unrecognized format, fallback to no filtering
            return pd.Series([True] * len(date_series))
    
    def segment_users(self, strategy: dict, campaign_brief: str) -> list:
        """
        Segment users based on campaign strategy using AutoGen.

        Args:
            strategy: Campaign strategy dict from StrategyAgent
            campaign_brief: Original campaign brief

        Returns:
            list: List of user dicts that match the target segment
        """
        # Load user data
        user_path = os.path.join(self.data_path, "user_data.csv")
        if not os.path.exists(user_path):
            print(f"Warning: {user_path} not found. Returning empty audience.")
            return []

        df = pd.read_csv(user_path)

        # Get segmentation criteria from AI
        message = f"Determine segmentation for: {campaign_brief}. Fields: {', '.join(df.columns.tolist())}"

        self.user_proxy.initiate_chat(
            self.assistant,
            message=message,
            clear_history=True,
        )

        # Extract and parse response
        chat_history = self.user_proxy.chat_messages[self.assistant]
        last_message = chat_history[-1]["content"]

        segmentation_logic = safe_json_parse(last_message, self.DEFAULT_SEGMENTATION)
        criteria = segmentation_logic.get("criteria", self.DEFAULT_SEGMENTATION["criteria"])
        
        # Apply segmentation
        filtered_df = df.copy()
        for field, value in criteria.items():
            if field not in filtered_df.columns:
                continue
            val = str(value).strip()
            # Handle date criteria
            if "date" in field.lower():
                mask = self.parse_date_criteria(filtered_df[field], val)
                filtered_df = filtered_df.loc[mask]
            else:
                # Handle string match with some negation support
                if val.lower() in ["inactive", "!= 'active'", "not active"]:
                    filtered_df = filtered_df.loc[filtered_df[field].astype(str).str.lower() != 'active']
                elif val.lower().startswith("!="):
                    neg_value = val[2:].strip().strip("'\"").lower()
                    filtered_df = filtered_df.loc[filtered_df[field].astype(str).str.lower() != neg_value]
                else:
                    filtered_df = filtered_df.loc[filtered_df[field].astype(str).str.lower() == val.lower()]
        
        audience = filtered_df.to_dict('records')
        print(f"Segmented {len(audience)} users based on criteria: {criteria}")

        # Fallback mechanism: if no audience found, use simpler criteria
        if len(audience) == 0:
            print("Warning: No audience found with AI-generated criteria. Using fallback criteria.")
            fallback_criteria = {"subscription_status": "Inactive"}
            filtered_df = df.copy()
            for field, value in fallback_criteria.items():
                if field not in filtered_df.columns:
                    continue
                val = str(value).strip()
                if val.lower() in ["inactive", "!= 'active'", "not active"]:
                    filtered_df = filtered_df[filtered_df[field].astype(str).str.lower() != 'active']
                else:
                    filtered_df = filtered_df[filtered_df[field].astype(str).str.lower() == val.lower()]

            audience = filtered_df.to_dict('records')
            print(f"Fallback segmentation: {len(audience)} users based on criteria: {fallback_criteria}")

        return audience
    
    def get_chat_history(self) -> list:
        """Get conversation history."""
        if self.assistant not in self.user_proxy.chat_messages:
            return []
        
        chat_history = self.user_proxy.chat_messages[self.assistant]
        formatted_history = []
        for msg in chat_history:
            role = "user" if msg["role"] == "user" else "assistant"
            formatted_history.append({
                "role": role,
                "content": msg["content"]
            })
        
        return formatted_history
