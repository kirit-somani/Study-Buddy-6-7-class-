"""
Streamlit UI for the NCERT Science RAG Tutor.

Run:
    streamlit run app.py

No LLM, no external API. Connects to the FastAPI backend at http://localhost:8000
(or configured API_URL env var). Falls back to direct Python calls if the API
is not running (useful for demos).
"""
import json
import os
import time

import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
API_URL = os.environ.get("API_URL", "http://localhost:8000")
GRADE_OPTIONS = {"Class 6": "6", "Class 7": "7", "Both": None}
CHAPTER_NAMES = {
    "ch01": "Chapter 1", "ch02": "Chapter 2", "ch03": "Chapter 3",
    "ch04": "Chapter 4", "ch05": "Chapter 5", "ch06": "Chapter 6",
    "ch07": "Chapter 7", "ch08": "Chapter 8", "ch09": "Chapter 9",
    "ch10": "Chapter 10", "ch11": "Chapter 11", "ch12": "Chapter 12",
}

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="NCERT Science Tutor",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Dark gradient background */
.stApp {
    background: linear-gradient(135deg, #0f0c29, #302b63, #24243e);
    min-height: 100vh;
}

/* Chat bubbles */
.user-bubble {
    background: linear-gradient(135deg, #667eea, #764ba2);
    color: white;
    border-radius: 18px 18px 4px 18px;
    padding: 12px 18px;
    margin: 8px 0 8px auto;
    max-width: 75%;
    font-size: 0.95rem;
    box-shadow: 0 4px 15px rgba(102,126,234,0.35);
}
.bot-bubble {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    color: #e8eaf6;
    border-radius: 18px 18px 18px 4px;
    padding: 12px 18px;
    margin: 8px auto 8px 0;
    max-width: 85%;
    font-size: 0.93rem;
    backdrop-filter: blur(10px);
    box-shadow: 0 4px 15px rgba(0,0,0,0.3);
}
.source-badge {
    display: inline-block;
    background: rgba(102,126,234,0.3);
    color: #a5b4fc;
    border: 1px solid rgba(102,126,234,0.4);
    border-radius: 12px;
    padding: 2px 10px;
    font-size: 0.78rem;
    margin: 2px 3px;
    font-family: 'Inter', monospace;
}
.metric-card {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 12px;
    padding: 14px 18px;
    text-align: center;
    backdrop-filter: blur(8px);
}
.metric-value {
    font-size: 1.6rem;
    font-weight: 700;
    color: #a5b4fc;
}
.metric-label {
    font-size: 0.78rem;
    color: #94a3b8;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.section-header {
    font-size: 1.1rem;
    font-weight: 600;
    color: #e2e8f0;
    padding: 8px 0 4px 0;
    border-bottom: 1px solid rgba(255,255,255,0.1);
    margin-bottom: 12px;
}
.stButton > button {
    background: linear-gradient(135deg, #667eea, #764ba2) !important;
    color: white !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 8px 20px !important;
    font-weight: 500 !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-1px) !important;
    box-shadow: 0 6px 20px rgba(102,126,234,0.45) !important;
}
.mcq-option {
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 8px;
    padding: 8px 14px;
    margin: 4px 0;
    cursor: pointer;
    transition: all 0.15s ease;
}
.mcq-correct {
    background: rgba(52,211,153,0.15) !important;
    border-color: rgba(52,211,153,0.4) !important;
    color: #6ee7b7 !important;
}
.mcq-wrong {
    background: rgba(239,68,68,0.15) !important;
    border-color: rgba(239,68,68,0.4) !important;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

def api_get(path, params=None):
    try:
        r = requests.get(f"{API_URL}{path}", params=params, timeout=30)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)


def api_post(path, body):
    try:
        r = requests.post(f"{API_URL}{path}", json=body, timeout=60)
        r.raise_for_status()
        return r.json(), None
    except Exception as e:
        return None, str(e)


def check_api():
    data, err = api_get("/health")
    return data is not None, data


# ---------------------------------------------------------------------------
# Session state init
# ---------------------------------------------------------------------------
for k, v in {
    "messages": [], "session_id": None, "mode": "tutor",
    "mcqs": [], "mcq_answered": {}, "grade": "6",
}.items():
    if k not in st.session_state:
        st.session_state[k] = v

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("## 🔬 NCERT Science Tutor")
    st.markdown("*Class 6 & 7 · CBSE/NCERT*")
    st.divider()

    st.divider()
    st.markdown("### Settings")

    grade_label = st.selectbox("Grade", list(GRADE_OPTIONS.keys()), index=0)
    grade = GRADE_OPTIONS[grade_label]
    st.session_state["grade"] = grade

    chapters_data, _ = api_get("/chapters")
    chapter_options = ["All chapters"]
    if chapters_data and grade:
        chapter_options += [f"{d['chapter']} – {CHAPTER_NAMES.get(d['chapter'], d['chapter'])}"
                            for d in chapters_data if d["class"] == grade]
    elif chapters_data:
        chapter_options += [f"Class {d['class']} {d['chapter']}" for d in chapters_data]
    chapter_sel = st.selectbox("Chapter", chapter_options)
    chapter = None
    if chapter_sel != "All chapters":
        chapter = chapter_sel.split("–")[0].strip().split()[-1]

    st.divider()
    st.markdown("### Mode")
    mode = st.radio("", ["💬 Tutor Chat", "📝 Practice Quiz"], label_visibility="collapsed")
    if "Tutor" in mode:
        st.session_state["mode"] = "tutor"
    elif "Quiz" in mode:
        st.session_state["mode"] = "quiz"

    if st.button("🗑 Clear conversation"):
        st.session_state["messages"] = []
        if st.session_state["session_id"]:
            api_post("/session/reset", {"session_id": st.session_state["session_id"]})
        st.session_state["session_id"] = None
        st.rerun()




# ---------------------------------------------------------------------------
# TUTOR CHAT MODE
# ---------------------------------------------------------------------------
if st.session_state["mode"] == "tutor":
    st.markdown("## 💬 Science Tutor")

    # Chat history
    for msg in st.session_state["messages"]:
        if msg["role"] == "user":
            st.markdown(f'<div class="user-bubble">🧑‍🎓 {msg["content"]}</div>', unsafe_allow_html=True)
        else:
            # Answer
            st.markdown(f'<div class="bot-bubble">🔬 {msg["answer"]}</div>', unsafe_allow_html=True)
            # Sources
            if msg.get("sources"):
                badges = "".join(
                    f'<span class="source-badge">Class {s["class"]} · {s["chapter"]} · p.{s["page"]}</span>'
                    for s in msg["sources"]
                )
                st.markdown(f'<div style="margin-top:4px">{badges}</div>', unsafe_allow_html=True)


    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    # Input
    with st.form("chat_form", clear_on_submit=True):
        col1, col2 = st.columns([5, 1])
        with col1:
            question = st.text_input(
                "Ask a question about Class 6-7 Science...",
                placeholder="E.g. Why do plants need sunlight? What is photosynthesis?",
                label_visibility="collapsed",
            )
        with col2:
            submitted = st.form_submit_button("Ask →", use_container_width=True)

    if submitted and question.strip():
        with st.spinner("Thinking..."):
            body = {
                "question": question,
                "grade": grade,
                "chapter": chapter,
                "mode": "hybrid",
                "session_id": st.session_state["session_id"],
                "adapt_grade": True,
            }
            result, err = api_post("/ask", body)

        if err:
            st.error(f"API error: {err}")
        else:
            st.session_state["session_id"] = result["session_id"]
            st.session_state["messages"].append({"role": "user", "content": question})
            st.session_state["messages"].append({
                "role": "bot",
                "answer": result["answer"],
                "sources": result.get("sources", []),
                "coverage": result.get("coverage", 0),
                "grounding": result.get("grounding_score", 1.0),
                "grounding_notice": result.get("grounding_notice", ""),
                "q_type": result.get("question_type", "?"),
            })
            st.rerun()


# ---------------------------------------------------------------------------
# QUIZ MODE
# ---------------------------------------------------------------------------
elif st.session_state["mode"] == "quiz":
    st.markdown("## 📝 Practice Quiz")

    col_mcq, col_sa = st.columns(2)
    with col_mcq:
        if st.button("🎲 Generate MCQs (5 questions)"):
            with st.spinner("Generating..."):
                body = {"grade": grade or "6", "chapter": chapter, "n": 5}
                result, err = api_post("/mcq", body)
            if err:
                st.error(err)
            else:
                st.session_state["mcqs"] = result.get("mcqs", [])
                st.session_state["mcq_answered"] = {}
    with col_sa:
        if st.button("✏️ Generate Short Answer (5 questions)"):
            with st.spinner("Generating..."):
                body = {"grade": grade or "6", "chapter": chapter, "n": 5}
                result, err = api_post("/short_answer", body)
            if err:
                st.error(err)
            else:
                st.session_state["mcqs"] = result.get("questions", [])
                st.session_state["mcq_answered"] = {}

    if st.session_state["mcqs"]:
        st.divider()
        correct_total = 0
        for i, item in enumerate(st.session_state["mcqs"]):
            st.markdown(f"**Q{i+1}.** {item['question']}")
            if item["type"] == "mcq":
                chosen = st.radio(
                    f"q{i}", item["choices"], key=f"mcq_{i}",
                    label_visibility="collapsed"
                )
                if st.button(f"Check", key=f"chk_{i}"):
                    st.session_state["mcq_answered"][i] = chosen
                if i in st.session_state["mcq_answered"]:
                    if st.session_state["mcq_answered"][i] == item["answer"]:
                        st.success(f"✅ Correct! Answer: **{item['answer']}**")
                        correct_total += 1
                    else:
                        st.error(f"❌ Correct answer: **{item['answer']}**")
            else:
                user_ans = st.text_input("Your answer:", key=f"sa_{i}")
                if st.button("Check", key=f"sachk_{i}"):
                    st.session_state["mcq_answered"][f"sa_{i}"] = user_ans

                if f"sa_{i}" in st.session_state["mcq_answered"]:
                    user_ans_saved = st.session_state["mcq_answered"][f"sa_{i}"]
                    if (user_ans_saved or "").strip().lower() == item["answer"].strip().lower():
                        st.success(f"✅ Correct! Answer: **{item['answer']}**")
                    else:
                        st.info(f"Answer: **{item['answer']}** · Context: *{item.get('context', '')}*")
            st.markdown(f'<span class="source-badge">{item.get("chapter","?")} · p.{item.get("page","?")}</span>', unsafe_allow_html=True)
            st.divider()



