"""
Sentiment Analysis Module

LLM-powered sentiment analysis with keyword-based fallback.
Returns score (0.0-1.0) and confidence level.
Tracks sentiment trend over a conversation.
"""

import os
import json
import re

from google import genai
from google.genai.types import GenerateContentConfig
from dotenv import load_dotenv

load_dotenv()


SENTIMENT_PROMPT = """Analyze the sentiment of the following customer support message.

Return ONLY a valid JSON object (no markdown, no code fences) with exactly these three fields:
  score - a float from 0.0 (very negative/angry) to 1.0 (very positive/happy), 0.5 is neutral
  confidence - a float from 0.0 to 1.0
  topics - a list of 1-3 short topic keywords

Example output:
{{"score": 0.5, "confidence": 0.9, "topics": ["password reset"]}}

Message: {message}"""


def _extract_json(text: str) -> dict | None:
    """Extract JSON object from LLM response text, handling code fences."""
    text = text.strip()
    # Remove markdown code fences
    if "```" in text:
        parts = text.split("```")
        inner = parts[1] if len(parts) >= 3 else parts[-1]
        if inner.lstrip().startswith("json"):
            inner = inner.lstrip()[4:]
        text = inner.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Regex fallback: extract values directly
    score_m = re.search(r'"?score"?\s*:\s*([0-9.]+)', text)
    conf_m = re.search(r'"?confidence"?\s*:\s*([0-9.]+)', text)
    topics_m = re.search(r'"?topics"?\s*:\s*\[([^\]]*)\]', text)

    if score_m:
        topics = []
        if topics_m:
            topics = [t.strip().strip('"\'') for t in topics_m.group(1).split(",") if t.strip()]
        return {
            "score": float(score_m.group(1)),
            "confidence": float(conf_m.group(1)) if conf_m else 0.5,
            "topics": topics,
        }
    return None


class SentimentAnalyzer:
    def __init__(self):
        self.model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    def analyze(self, message: str) -> dict:
        """
        Analyze sentiment of a message using Gemini LLM.

        Returns:
            dict with keys: score (float), confidence (float), topics (list[str])
        """
        if not message or not message.strip():
            return {"score": 0.5, "confidence": 1.0, "topics": []}

        try:
            response = self.client.models.generate_content(
                model=self.model_name,
                contents=SENTIMENT_PROMPT.format(message=message),
                config=GenerateContentConfig(
                    response_mime_type="application/json",
                ),
            )
            raw = response.text.strip()
            result = _extract_json(raw)

            if result is None:
                raise ValueError(f"Could not parse JSON from: {raw[:200]}")

            score = max(0.0, min(1.0, float(result.get("score", 0.5))))
            confidence = max(0.0, min(1.0, float(result.get("confidence", 0.5))))
            topics = result.get("topics", [])
            if not isinstance(topics, list):
                topics = []
            topics = [str(t) for t in topics[:5]]

            return {"score": score, "confidence": confidence, "topics": topics}

        except Exception as e:
            print(f"[SENTIMENT LLM ERROR] {type(e).__name__}: {e}")
            return self._fallback_analyze(message)

    def _fallback_analyze(self, message: str) -> dict:
        """Keyword-based fallback when LLM is unavailable."""
        from src.agent.escalation import estimate_sentiment
        score = estimate_sentiment(message)
        return {"score": score, "confidence": 0.5, "topics": []}
