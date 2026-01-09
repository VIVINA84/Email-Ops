import json
import os
from autogen import AssistantAgent, UserProxyAgent
from typing import Dict, Any, List
from .utils import get_default_llm_config, extract_json_from_response, safe_json_parse, MAX_CONSECUTIVE_REPLIES

class StrategyAgent:
    """
    Optimized AutoGen-based Strategy Agent for email campaign planning.
    """

    # Optimized system prompt with clear instructions and examples
    SYSTEM_PROMPT = """You are an email marketing strategist. Analyze campaign briefs and generate strategies.

Respond with JSON:
{
    "campaign_type": "Win-back|Promotional|Engagement|Feedback",
    "timing": "email schedule",
    "cta": "action phrase",
    "metrics": ["open_rate", "click_rate", "conversions"],
    "offers": [{"discount": {"offer_detail": "details", "conditions": "terms", "expiry": "date"}}],
    "personalization": {
        "elements": ["personalization approaches"],
        "user_data_usage": "how data is used",
        "dynamic_content": "adaptation logic"
    }
}

Be concise, specific, and actionable."""

    DEFAULT_STRATEGY = {
        "campaign_type": "Win-back",
        "timing": "3 emails over 9 days",
        "cta": "Come back and save!",
        "metrics": ["Open Rate", "Click Rate", "Reactivation Rate"],
        "offers": [{"discount": {"offer_detail": "10% off", "conditions": "Returning customers", "expiry": "30 days"}}],
        "personalization": {
            "elements": ["Reference last purchase", "Personalized discount"],
            "user_data_usage": "Use last_purchase_date and lifetime_value",
            "dynamic_content": "Adapt offers based on engagement score"
        }
    }

    def __init__(self, llm_config: Dict[str, Any] = None):
        """Initialize Strategy Agent with optimized configuration."""
        self.llm_config = llm_config or get_default_llm_config(temperature=0.5)

        self.assistant = AssistantAgent(
            name="strategy_agent",
            llm_config=self.llm_config,
            system_message=self.SYSTEM_PROMPT,
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=MAX_CONSECUTIVE_REPLIES,
            code_execution_config=False,
        )
    
    def generate_strategy(self, campaign_brief: str) -> Dict[str, Any]:
        """
        Generate a campaign strategy using AutoGen conversation.

        Args:
            campaign_brief: Description of the campaign goals and context

        Returns:
            dict: Parsed strategy JSON with campaign_brief included
        """
        message = f"Generate strategy for: {campaign_brief}"

        self.user_proxy.initiate_chat(
            self.assistant,
            message=message,
            clear_history=True,
        )

        # Extract and parse response
        chat_history = self.user_proxy.chat_messages[self.assistant]
        last_message = chat_history[-1]["content"]

        strategy = safe_json_parse(last_message, self.DEFAULT_STRATEGY)

        # Add the campaign brief to the strategy for downstream agents
        strategy['campaign_brief'] = campaign_brief

        return strategy
    
    def get_chat_history(self) -> list:
        """
        Get the full conversation history.
        
        Returns:
            list: Chat history in format [{"role": "user/assistant", "content": "..."}]
        """
        if self.assistant not in self.user_proxy.chat_messages:
            return []
        
        chat_history = self.user_proxy.chat_messages[self.assistant]
        
        # Convert AutoGen format to simpler format
        formatted_history = []
        for msg in chat_history:
            role = "user" if msg["role"] == "user" else "assistant"
            formatted_history.append({
                "role": role,
                "content": msg["content"]
            })
        
        return formatted_history


# Example usage and testing
if __name__ == "__main__":
    # Test the agent
    llm_config = {
        "model": "gpt-4o-mini",
        "api_key": os.getenv("OPENAI_API_KEY"),
        "temperature": 0.7,
    }
    
    agent = StrategyAgent(llm_config=llm_config)
    
    # Test campaign brief
    brief = "Send discount offers to inactive users to re-engage them."
    
    print("Generating strategy...")
    strategy = agent.generate_strategy(brief)
    
    print("\n=== Generated Strategy ===")
    print(json.dumps(strategy, indent=2))
    
    print("\n=== Chat History ===")
    history = agent.get_chat_history()
    for msg in history:
        print(f"\n{msg['role'].upper()}:")
        print(msg['content'])