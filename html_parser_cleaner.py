"""
html_parser_cleaner.py

Phase-1 Script:
- Fetch HTML from a given URL
- Remove scripts/styles/navigation
- Clean and normalize text
- Split into logical text blocks
"""

import requests
import re
from bs4 import BeautifulSoup
from typing import List, Dict


# -----------------------------
# 1. Fetch HTML
# -----------------------------
def fetch_html(url: str, timeout: int = 15) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (AI-Agent/1.0)"
    }
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.text


# -----------------------------
# 2. Extract Visible Text
# -----------------------------
def extract_visible_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")

    # Remove non-content tags
    for tag in soup([
        "script", "style", "noscript",
        "header", "footer", "nav", "aside"
    ]):
        tag.decompose()

    text = soup.get_text(separator=" ")
    return text


# -----------------------------
# 3. Clean Text
# -----------------------------
def clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"http\S+", "", text)        # remove URLs
    text = re.sub(r"\s+", " ", text)           # normalize spaces
    text = re.sub(r"[^a-z0-9.,!? ]", "", text) # remove junk chars
    return text.strip()


# -----------------------------
# 4. Split Into Blocks
# -----------------------------
def split_into_blocks(
    text: str,
    min_words: int = 40,
    max_words: int = 350
) -> List[str]:
    words = text.split()
    blocks = []
    current = []

    for word in words:
        current.append(word)
        if len(current) >= max_words:
            blocks.append(" ".join(current))
            current = []

    if len(current) >= min_words:
        blocks.append(" ".join(current))

    return blocks


# -----------------------------
# 5. Full Phase-1 Pipeline
# -----------------------------
def parse_and_clean_url(url: str) -> Dict:
    html = fetch_html(url)
    raw_text = extract_visible_text(html)
    cleaned_text = clean_text(raw_text)
    blocks = split_into_blocks(cleaned_text)

    return {
        "url": url,
        "total_blocks": len(blocks),
        "blocks": blocks
    }


# -----------------------------
# 6. CLI Entry Point
# -----------------------------
if __name__ == "__main__":
    test_url = input("Enter URL to parse: ").strip()

    result = parse_and_clean_url(test_url)

    print("\n==============================")
    print("PHASE-1 PARSING COMPLETE")
    print("==============================")
    print("URL:", result["url"])
    print("Total Text Blocks:", result["total_blocks"])

    print("\n--- Sample Output ---")
    for i, block in enumerate(result["blocks"][:3], 1):
        print(f"\nBlock {i}:")
        print(block[:500])

    # Optional: save output
    save = input("\nSave output to file? (y/n): ").lower()
    if save == "y":
        with open("cleaned_output.txt", "w", encoding="utf-8") as f:
            for block in result["blocks"]:
                f.write(block + "\n\n")
        print("✅ Saved as cleaned_output.txt")
