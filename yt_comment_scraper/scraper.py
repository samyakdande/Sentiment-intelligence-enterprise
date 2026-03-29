import os
import time
import json
from typing import List, Optional
from pydantic import BaseModel, Field
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options


# ==================================================
# OUTPUT DIRECTORY CONFIG
# ==================================================

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

OUTPUT_HTML = os.path.join(OUTPUT_DIR, "youtube_full_page.html")
OUTPUT_METADATA = os.path.join(OUTPUT_DIR, "video_metadata.json")
OUTPUT_COMMENTS = os.path.join(OUTPUT_DIR, "comments.json")


# ==================================================
# PYDANTIC MODEL
# ==================================================

class VideoMetadata(BaseModel):
    title: str = Field(default="Unknown Title")
    channel: str = Field(default="Unknown Channel")
    views: Optional[str] = "N/A"
    upload_date: Optional[str] = "N/A"
    description: Optional[str] = "No description available"


# ==================================================
# SELENIUM SETUP
# ==================================================

def create_driver():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)
    return driver


# ==================================================
# SCROLL LOGIC (STABLE STOP CONDITION)
# ==================================================

def scroll_to_load_all_comments(driver, max_idle_rounds=3):
    time.sleep(3)

    last_count = 0
    idle_rounds = 0

    while True:
        driver.execute_script(
            "window.scrollTo(0, document.documentElement.scrollHeight);"
        )
        time.sleep(2)

        comments = driver.find_elements(By.CSS_SELECTOR, "#content-text")
        current_count = len(comments)

        if current_count == last_count:
            idle_rounds += 1
        else:
            idle_rounds = 0

        if idle_rounds >= max_idle_rounds:
            break

        last_count = current_count


# ==================================================
# METADATA EXTRACTION
# ==================================================

def extract_metadata(driver) -> VideoMetadata:
    try:
        title = driver.find_element(By.CSS_SELECTOR, "h1.ytd-watch-metadata").text
    except:
        title = driver.title

    try:
        channel = driver.find_element(By.CSS_SELECTOR, "ytd-channel-name").text
    except:
        channel = "Unknown Channel"

    try:
        views = driver.find_element(By.CSS_SELECTOR, "span.view-count").text
    except:
        views = "N/A"

    try:
        description = driver.find_element(By.ID, "description").text
    except:
        description = "No description available"

    raw_metadata = {
        "title": title,
        "channel": channel,
        "views": views,
        "upload_date": "N/A",
        "description": description
    }

    return VideoMetadata(**raw_metadata)


# ==================================================
# COMMENT EXTRACTION
# ==================================================

def extract_comments(driver) -> List[str]:
    comment_elements = driver.find_elements(By.CSS_SELECTOR, "#content-text")
    comments = [comment.text.strip() for comment in comment_elements if comment.text.strip()]
    return comments


# ==================================================
# MAIN SCRAPER FUNCTION
# ==================================================

def main(video_url: str):

    if not video_url:
        raise ValueError("Video URL not provided.")

    driver = create_driver()
    driver.get(video_url)

    time.sleep(5)

    # Scroll to comments section
    driver.execute_script("window.scrollTo(0, 600);")
    time.sleep(3)

    # Scroll to load all comments
    scroll_to_load_all_comments(driver)

    # Save full HTML
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(driver.page_source)

    # Extract metadata
    metadata = extract_metadata(driver)

    # Extract comments
    comments = extract_comments(driver)

    # Save metadata
    with open(OUTPUT_METADATA, "w", encoding="utf-8") as f:
        f.write(metadata.model_dump_json(indent=4))

    # Save comments
    with open(OUTPUT_COMMENTS, "w", encoding="utf-8") as f:
        json.dump(comments, f, indent=4, ensure_ascii=False)

    driver.quit()

    print(f"Scraped {len(comments)} comments successfully.")


# ==================================================
# CALLABLE FUNCTION FOR STREAMLIT
# ==================================================

def run_scraper(video_url: str):
    main(video_url)


# ==================================================
# CLI SUPPORT (OPTIONAL)
# ==================================================

if __name__ == "__main__":
    video_url = os.getenv("VIDEO_URL")
    if not video_url:
        raise ValueError("VIDEO_URL environment variable not set.")
    main(video_url)
