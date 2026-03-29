"""
html_file_cleaner.py

Input  : HTML file (.html)
Output : Cleaned human-readable text blocks
"""

from bs4 import BeautifulSoup
import re
from typing import List, Dict


# -----------------------------
# Load HTML from file
# -----------------------------
def load_html_file(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


# -----------------------------
# Remove tags & extract text
# -----------------------------
def extract_text_from_html(html: str) -> str:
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
# Clean & normalize text
# -----------------------------
def clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"http\S+", "", text)
    text = re.sub(r"[^a-z0-9.,!? ]", "", text)
    return text.strip()


# -----------------------------
# Split into blocks
# -----------------------------
def split_into_blocks(
    text: str,
    min_words: int = 40,
    max_words: int = 350
) -> List[str]:
    words = text.split()
    blocks, current = [], []

    for word in words:
        current.append(word)
        if len(current) >= max_words:
            blocks.append(" ".join(current))
            current = []

    if len(current) >= min_words:
        blocks.append(" ".join(current))

    return blocks


# -----------------------------
# Full pipeline
# -----------------------------
def process_html_file(file_path: str) -> Dict:
    html = load_html_file(file_path)
    raw_text = extract_text_from_html(html)
    cleaned = clean_text(raw_text)
    blocks = split_into_blocks(cleaned)

    return {
        "source_file": file_path,
        "total_blocks": len(blocks),
        "blocks": blocks
    }


# -----------------------------
# CLI test
# -----------------------------
if __name__ == "__main__":
    path = input("Enter HTML file path: ").strip()
    result = process_html_file(path)

    print("\nHTML CLEANING COMPLETE")
    print("Blocks:", result["total_blocks"])

    for i, block in enumerate(result["blocks"][:3], 1):
        print(f"\n--- Block {i} ---")
        print(block[:500])
