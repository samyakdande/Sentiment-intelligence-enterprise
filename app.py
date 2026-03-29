import streamlit as st
import json
import os
import time
import matplotlib.pyplot as plt
from dotenv import load_dotenv
from openai import OpenAI
##from fpdf import FPDF
from yt_comment_scraper.scraper import run_scraper
import re



# =====================================
# CONFIG
# =====================================

load_dotenv()

st.set_page_config(
    page_title="Sentiment Intelligence Enterprise",
    page_icon="📊",
    layout="wide"
)

OUTPUT_DIR = "outputs"

# =====================================
# MODEL CLIENT
# =====================================

def get_client():
    return OpenAI(
        api_key=os.getenv("CEREBRAS_API_KEY"),
        base_url="https://api.cerebras.ai/v1"
    )

def run_model(prompt, model_name):
    client = get_client()

    start_time = time.time()

    response = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "system", "content": "You are a strict and precise sentiment classification engine."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.0,
        max_tokens=2000
    )

    latency = round(time.time() - start_time, 2)

    usage = response.usage
    tokens_used = usage.total_tokens if usage else 0

    return response.choices[0].message.content, latency, tokens_used

# =====================================
# PDF EXPORT
# =====================================

def generate_pdf(result_text, metadata):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=10)

    pdf.multi_cell(0, 6, f"Video Title: {metadata.get('title')}")
    pdf.multi_cell(0, 6, f"Channel: {metadata.get('channel')}")
    pdf.multi_cell(0, 6, f"Views: {metadata.get('views')}")
    pdf.multi_cell(0, 6, f"Upload Date: {metadata.get('upload_date')}")
    pdf.ln(5)
    pdf.multi_cell(0, 6, result_text)

    pdf.output("sentiment_report.pdf")

# =====================================
# SIDEBAR
# =====================================

st.sidebar.title("⚙️ Model Settings")

model_name = st.sidebar.selectbox(
    "Select Model",
    [
        "llama3.1-8b",
        "llama3.1-8b-instruct",
        "llama3.1-34b",
        "llama-3.3-70b",
        "qwen-3-32b"
    ]
)

st.sidebar.markdown("Temperature: **0.0 (Deterministic Mode)**")


# =====================================
# HEADER
# =====================================

st.title("📊 Sentiment Intelligence Enterprise Dashboard")

# =====================================
# INPUT
# =====================================

yt_url = st.text_input("🎬 Paste YouTube Video URL")

col1, col2 = st.columns(2)

# =====================================
# FETCH
# =====================================

with col1:
    if st.button("🔄 Fetch Comments"):
        if not yt_url:
            st.warning("Enter YouTube URL.")
        else:
            with st.spinner("Scraping comments..."):
                run_scraper(yt_url)

            with open(os.path.join(OUTPUT_DIR, "comments.json"), "r", encoding="utf-8") as f:
                comments = json.load(f)

            with open(os.path.join(OUTPUT_DIR, "video_metadata.json"), "r", encoding="utf-8") as f:
                metadata = json.load(f)

            st.session_state["comments"] = comments
            st.session_state["metadata"] = metadata

            st.success(f"Loaded {len(comments)} comments.")

# =====================================
# ANALYSIS
# =====================================

with col2:
    if st.button("🚀 Run Analysis"):

        if "comments" not in st.session_state:
            st.warning("Fetch comments first.")
        else:
            comments = st.session_state["comments"]
            metadata = st.session_state["metadata"]

            text_data = "\n".join(comments)

            prompt = f"""
VIDEO METADATA:
Title: {metadata.get("title")}
Channel: {metadata.get("channel")}
Views: {metadata.get("views")}
Upload Date: {metadata.get("upload_date")}
Description: {metadata.get("description")}

Analyze comments and provide:

Overall Sentiment:
- GREEN / RED / NEUTRAL

Positive Points:
- bullet points

Negative Points:
- bullet points

Sentiment Confidence:
Positive: XX%
Negative: XX%

Summary:
Short factual summary.

Insights:
Actionable improvements.

COMMENTS:
{text_data[:12000]}
"""

            with st.spinner("Running LLM..."):
                result, latency, tokens = run_model(prompt, model_name)

            st.session_state["analysis_result"] = result
            st.session_state["latency"] = latency
            st.session_state["tokens"] = tokens

            # Track history
            st.session_state.setdefault("latency_history", []).append(latency)
            st.session_state.setdefault("token_history", []).append(tokens)

            pos = int(result.split("Positive:")[1].split("%")[0].strip())
            neg = int(result.split("Negative:")[1].split("%")[0].strip())

            video_title = metadata.get("title")
            st.session_state.setdefault("video_history", {})[video_title] = {
                "positive": pos,
                "negative": neg,
                "latency": latency
            }

# =====================================
# DASHBOARD
# =====================================

if "analysis_result" in st.session_state:

    result = st.session_state["analysis_result"]
    metadata = st.session_state["metadata"]
    latency = st.session_state["latency"]
    tokens = st.session_state["tokens"]

    def extract_percentage(text, label):
      """
      Safely extracts percentage number from model output.
      Works even if markdown (**), spaces, or formatting exist.
    """
      pattern = rf"{label}\s*:\s*[^0-9]*(\d+)"
      match = re.search(pattern, text, re.IGNORECASE)
      return int(match.group(1)) if match else 0
    
    pos = extract_percentage(result, "Positive")
    neg = extract_percentage(result, "Negative")


    # KPI CARDS
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Comments", len(st.session_state["comments"]))
    col2.metric("Latency (s)", latency)
    col3.metric("Tokens Used", tokens)
    col4.metric("Model", model_name)

    # TABS
    tab1, tab2, tab3, tab4 = st.tabs(
        ["📊 Overview", "📈 Analytics", "🧠 Raw Output", "📂 Metadata"]
    )

    # Overview
    with tab1:
        if "GREEN" in result:
            st.success("🟢 Overall Sentiment: POSITIVE")
        elif "RED" in result:
            st.error("🔴 Overall Sentiment: NEGATIVE")
        else:
            st.warning("🟡 Overall Sentiment: NEUTRAL")

        fig, ax = plt.subplots()
        ax.pie([pos, neg], labels=["Positive", "Negative"], autopct='%1.1f%%')
        st.pyplot(fig)

    # Analytics
    with tab2:
        st.subheader("⏱ Latency History")
        st.line_chart(st.session_state["latency_history"])

        st.subheader("🔢 Token Usage")
        st.bar_chart(st.session_state["token_history"])

        st.subheader("📊 Multi‑Video Comparison")
        comparison_data = {
            title: info["positive"]
            for title, info in st.session_state["video_history"].items()
        }
        st.bar_chart(comparison_data)

    # Raw Output
    with tab3:
        st.text(result)

    # Metadata
    with tab4:
        st.json(metadata)

    # PDF Export
    if st.button("📄 Export Report to PDF"):
        generate_pdf(result, metadata)
        with open("sentiment_report.pdf", "rb") as f:
            st.download_button(
                "Download PDF",
                f,
                file_name="sentiment_report.pdf"
            )
