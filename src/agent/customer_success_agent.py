"""
Production Agent — Customer Success FTE

Uses OpenAI Agents SDK with Gemini via OpenAI-compatible endpoint.
Wires the system prompt, all 9 tools, and the LLM model together.
"""

import os

from openai import AsyncOpenAI
from agents import Agent
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from dotenv import load_dotenv

from src.agent.prompts import CUSTOMER_SUCCESS_SYSTEM_PROMPT, CHANNEL_INSTRUCTIONS
from src.agent.tools import ALL_TOOLS

load_dotenv()


def _get_model() -> OpenAIChatCompletionsModel:
    """Create the Gemini model via OpenAI-compatible endpoint."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in environment")

    client = AsyncOpenAI(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        api_key=api_key,
    )
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    return OpenAIChatCompletionsModel(model=model_name, openai_client=client)


def create_agent(channel: str | None = None) -> Agent:
    """
    Create a Customer Success agent with all tools and Gemini LLM.

    Args:
        channel: Optional channel context (email, whatsapp, web_form).
                 If provided, channel-specific instructions are appended.

    Returns:
        Configured Agent ready for Runner.run()
    """
    instructions = CUSTOMER_SUCCESS_SYSTEM_PROMPT
    if channel and channel in CHANNEL_INSTRUCTIONS:
        instructions += f"\n\n## Current Channel\n{CHANNEL_INSTRUCTIONS[channel]}"

    return Agent(
        name="Customer Success FTE",
        instructions=instructions,
        model=_get_model(),
        tools=ALL_TOOLS,
    )


# Default agent (no channel context — channel is determined per-request)
default_agent = create_agent()
