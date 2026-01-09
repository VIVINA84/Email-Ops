import json
from autogen import AssistantAgent, UserProxyAgent
from typing import Dict, Any
from string import Template
from .utils import get_default_llm_config, safe_json_parse, MAX_CONSECUTIVE_REPLIES
from .tracking_utils import generate_tracking_urls

class PersonalizationAgent:
    """
    Optimized AutoGen-based Personalization Agent for generating email content.
    """

    SYSTEM_PROMPT = """You are an expert email copywriter specializing in personalized campaigns.

Your task is to create compelling, personalized email content that drives engagement based on the chosen campaign type.

Given a campaign strategy, create TWO email versions (A and B) for A/B testing:
- Version A: More direct/promotional approach
- Version B: More story-driven/emotional approach with emojis

Each version should include:
- Subject line with personalization tokens (e.g., $first_name)
- Email body in HTML format with personalization tokens, including a clickable link to the offer for tracking click rates
- Clear call-to-action with a link
- Offer details integrated naturally

IMPORTANT: Tailor the content based on the campaign type:
- For "Feedback" campaigns: Ask for feedback on their last purchase, reference $last_product, be polite and appreciative
- For "Promotional" campaigns: Highlight offers and discounts, be enthusiastic about new products
- For "Win-back" campaigns: Welcome them back, reference their absence, offer incentives to return
- For "Engagement" campaigns: Build relationship, share valuable content, encourage interaction

Use these personalization tokens:
- $first_name - User's first name
- $last_name - User's last name
- $email - User's email
- $user_id - User ID
- $last_product - Their last purchased product (for feedback campaigns)

IMPORTANT: Respond ONLY with a valid JSON object. Do not include any other text, explanations, code blocks, or formatting. Your response must be parseable JSON starting with { and ending with }.

Example response format:
{
    "version_a": {
        "subject": "subject line with $tokens",
        "body": "HTML email body with $tokens and tracking link",
        "approach": "description"
    },
    "version_b": {
        "subject": "subject line with $tokens",
        "body": "HTML email body with $tokens and tracking link",
        "approach": "description"
    }
}"""

    DEFAULT_EMAILS = {
        "version_a": {
            "subject": "Hi $first_name!",
            "body": "<p>Hello $first_name, check out our offer!</p>",
            "approach": "Direct promotional"
        },
        "version_b": {
            "subject": "We miss you $first_name! 🎉",
            "body": "<p>Hi $first_name, we've been thinking of you...</p>",
            "approach": "Emotional with emojis"
        }
    }

    def __init__(self, llm_config: Dict[str, Any] = None):
        self.llm_config = llm_config or get_default_llm_config(temperature=0.8)

        self.assistant = AssistantAgent(
            name="personalization_agent",
            llm_config=self.llm_config,
            system_message=self.SYSTEM_PROMPT,
        )

        self.user_proxy = UserProxyAgent(
            name="user_proxy",
            human_input_mode="NEVER",
            max_consecutive_auto_reply=MAX_CONSECUTIVE_REPLIES,
            code_execution_config=False,
        )
    
    def generate_emails(self, strategy: dict, audience: list) -> dict:
        """
        Generate personalized email versions using AutoGen.

        Args:
            strategy: Campaign strategy dict
            audience: List of user dicts

        Returns:
            dict: Email versions for A/B testing
        """
        # Generate tracking URLs for this campaign
        campaign_id = f"CAMPAIGN_{hash(str(strategy)) % 10000:04d}"  # Simple campaign ID
        tracking_urls = generate_tracking_urls(campaign_id)

        offers = strategy.get('offers', [])
        offer_text = ""
        if offers:
            first_offer = offers[0]
            offer_key = list(first_offer.keys())[0]
            offer_dict = first_offer[offer_key]
            offer_text = f"{offer_dict.get('offer_detail', '')} (Conditions: {offer_dict.get('conditions', '')}, Expires: {offer_dict.get('expiry', '')})"
        
        # Extract personalization elements
        personalization = strategy.get('personalization', {})
        personalization_elements = personalization.get('elements', [])
        user_data_usage = personalization.get('user_data_usage', '')
        dynamic_content = personalization.get('dynamic_content', '')

        # Get campaign brief from strategy or use a default
        campaign_brief = strategy.get('campaign_brief', 'Send an email campaign to engage users')

        message = f"""Create two email versions for A/B testing based on this campaign brief:

Campaign Brief: {campaign_brief}

Campaign Type: {strategy.get('campaign_type', 'Unknown')}
CTA: {strategy.get('cta', 'Act now!')}
Offer: {offer_text}
Timing: {strategy.get('timing', 'Single email')}

Personalization Elements: {', '.join(personalization_elements)}
User Data Usage: {user_data_usage}
Dynamic Content: {dynamic_content}

IMPORTANT: Include tracking URLs in the email bodies for A/B testing metrics:
- Version A tracking URL: {tracking_urls['version_a']}
- Version B tracking URL: {tracking_urls['version_b']}

Remember to tailor the email content to the campaign type and brief{campaign_brief}. For feedback campaigns, ask for feedback on their last purchase ($last_product). For promotional campaigns, include offers. For re-engagement campaigns, focus on welcoming back users. Use personalization tokens ($first_name, $last_name, etc.) and make both versions compelling but different in approach."""

        # Try multiple times to get a valid JSON response
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                self.user_proxy.initiate_chat(
                    self.assistant,
                    message=message,
                    clear_history=True,
                )

                # Extract email versions - find the message containing JSON
                chat_history = self.user_proxy.chat_messages[self.assistant]

                # Find any message containing JSON with version_a and version_b
                json_str = ""
                for msg in reversed(chat_history):
                    content = msg["content"].strip()
                    # Look for JSON object directly
                    if content.startswith("{") and "version_a" in content and "version_b" in content:
                        # Extract just the JSON part
                        brace_count = 0
                        json_end = 0
                        for i, char in enumerate(content):
                            if char == '{':
                                brace_count += 1
                            elif char == '}':
                                brace_count -= 1
                                if brace_count == 0:
                                    json_end = i + 1
                                    break
                        if json_end > 0:
                            json_str = content[:json_end]
                            break
                    # Look for JSON in code blocks
                    elif "```json" in content:
                        json_start = content.find("```json") + 7
                        json_end = content.find("```", json_start)
                        if json_end > json_start:
                            json_str = content[json_start:json_end].strip()
                            if json_str.startswith("{") and "version_a" in json_str and "version_b" in json_str:
                                break
                    elif "```" in content and "{" in content:
                        json_start = content.find("```") + 3
                        json_end = content.find("```", json_start)
                        if json_end > json_start:
                            json_str = content[json_start:json_end].strip()
                            if json_str.startswith("{") and "version_a" in json_str and "version_b" in json_str:
                                break
                    # Try to parse the entire content as JSON if it looks like JSON
                    elif content.startswith("{") and content.endswith("}"):
                        json_str = content
                        break
                    elif "```" in content and "{" in content:
                                break

                if json_str:
                    try:
                        email_versions = json.loads(json_str)

                        # Add tracking URLs to the response
                        email_versions['tracking_urls'] = tracking_urls
                        email_versions['campaign_id'] = campaign_id

                        return email_versions
                    except (json.JSONDecodeError, ValueError) as e:
                        print(f"Attempt {attempt + 1}: Failed to parse JSON: {e}")
                        print(f"JSON string was: {json_str[:200]}...")
                        continue

                print(f"Attempt {attempt + 1}: No JSON response found in chat history")

            except Exception as e:
                print(f"Attempt {attempt + 1}: Error during chat: {e}")
                continue

        # If all attempts failed, raise an error instead of using defaults
        print("Error: All attempts to generate emails failed. Check LLM configuration and API keys.")
        raise Exception("Failed to generate email versions after multiple attempts. Please check your OpenAI API key and try again.")
    
    def render_template(self, template_str: str, user_data: dict) -> str:
        """
        Render email template with user data.
        
        Args:
            template_str: Template string with $tokens
            user_data: User dict with values
            
        Returns:
            str: Rendered string with personalized values
        """
        template = Template(template_str)
        try:
            return template.safe_substitute(user_data)
        except Exception as e:
            print(f"Warning: Template rendering failed: {e}")
            return template_str
    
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