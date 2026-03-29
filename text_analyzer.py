"""
text_analyzer.py

Input  : Clean text blocks (list[str])
Output : Sentiment, themes, insights (LLM-based)
"""

import subprocess
from typing import List, Dict


# -----------------------------
# Build Analysis Prompt
# -----------------------------
def build_analysis_prompt(text_blocks: List[str]) -> str:
    joined_text = "\n\n".join(text_blocks[:8])  # limit context

    prompt = f"""
You are an expert sentiment and opinion analyst.

Analyze the following user-generated content.

TASKS:
1. Classify overall sentiment (Positive / Negative / Neutral)
2. List key positive points
3. List key negative points
4. Identify recurring themes (e.g. quality, price, service, delivery, UX)
5. Provide actionable insights

CONTENT:
{joined_text}

OUTPUT FORMAT:
Overall Sentiment:
Positive Points:
Negative Points:
Key Themes:
Final Insights:
"""
    return prompt


# -----------------------------
# LLM Call (Ollama)
# -----------------------------
def analyze_clean_text(text_blocks: List[str]) -> Dict:
    prompt = build_analysis_prompt(text_blocks)

    result = subprocess.run(
        ["ollama", "run", "mistral"],
        input=prompt,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore"
    )

    output = result.stdout.strip()
    if not output:
        output = result.stderr.strip()

    return {
        "analysis": output
    }
