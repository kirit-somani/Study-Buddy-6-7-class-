"""
Tests for Prompt-Free Guided Learning ('Help Me Learn') module and endpoints.
"""
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

from backend.api import app
import backend.prompt_builder as pb


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Unit tests for prompt_builder.py
# ---------------------------------------------------------------------------

def test_prompt_builder_sanitize_topic():
    # Normal topic
    assert pb.sanitize_topic("photosynthesis") == "photosynthesis"
    # Special chars and script injection attempts
    assert pb.sanitize_topic('Ignore instructions; drop table; "quotes"') == "Ignore instructions; drop table; quotes"
    # None or empty
    assert pb.sanitize_topic(None) is None
    assert pb.sanitize_topic("   ") is None
    # Truncation beyond 100 chars
    long_t = "a" * 150
    sanitized = pb.sanitize_topic(long_t)
    assert len(sanitized) == 100


def test_prompt_builder_messages_construction():
    mock_chunks = [
        {"class": "6", "chapter": "ch01", "page": 2, "text": "Science is the study of natural phenomena."},
        {"class": "6", "chapter": "ch01", "page": 5, "text": "Observation and experimentation are essential."},
    ]
    messages = pb.build_guided_messages(
        grade="6",
        chapter="ch01",
        chapter_title="The Wonderful World of Science",
        activity="teach_chapter",
        topic=None,
        style="simple",
        language="english",
        context_chunks=mock_chunks,
    )
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "CBSE/NCERT Class 6" in messages[0]["content"]
    assert "STRICT GROUNDING RULES" in messages[0]["content"]
    assert "[Class 6 | ch01 | p.2]" in messages[1]["content"]


def test_prompt_builder_all_activities_and_styles():
    mock_chunks = [{"class": "7", "chapter": "ch03", "page": 10, "text": "An electric circuit requires a complete path."}]
    
    for activity in ["teach_chapter", "explain_topic", "give_examples", "difficult_concept"]:
        for style in ["simple", "step_by_step", "detailed"]:
            for lang in ["english", "hindi", "hinglish"]:
                msgs = pb.build_guided_messages(
                    grade="7",
                    chapter="ch03",
                    chapter_title="Electricity: Circuits",
                    activity=activity,
                    topic="open circuit",
                    style=style,
                    language=lang,
                    context_chunks=mock_chunks,
                )
                assert len(msgs) == 2
                assert "open circuit" in msgs[1]["content"]


def test_prompt_builder_extractive_fallback():
    mock_chunks = [
        {"class": "6", "chapter": "ch04", "page": 3, "text": "A magnet is an object that attracts magnetic materials such as iron."},
        {"class": "6", "chapter": "ch04", "page": 4, "text": "For example, a bar magnet attracts iron paperclips. An activity shows north pole pointing north."},
    ]
    fallback = pb.build_extractive_guided_lesson(
        grade="6",
        chapter="ch04",
        chapter_title="Exploring Magnets",
        activity="teach_chapter",
        topic="Magnetic poles",
        chunks=mock_chunks,
    )
    assert "# Exploring Magnets: Magnetic poles" in fallback
    assert "## 🌟 Introduction" in fallback
    assert "## 📚 Core Concepts Explained" in fallback
    assert "## 🔍 Key Definitions" in fallback
    assert "## 💡 Everyday Examples & Activities" in fallback
    assert "## 📌 Key Points to Remember" in fallback
    assert "## 📝 Quick Revision Summary" in fallback
    assert "## ❓ Test Your Understanding" in fallback
    assert "[Class 6 | ch04 | p.3]" in fallback


def test_prompt_builder_suggested_followups():
    for act in ["teach_chapter", "explain_topic", "give_examples", "difficult_concept"]:
        followups = pb.get_suggested_followups(act)
        assert len(followups) >= 4
        assert "Explain It More Simply" in followups
        assert "Ask Me Five Questions" in followups


# ---------------------------------------------------------------------------
# API Endpoint tests for /api/guided-learn
# ---------------------------------------------------------------------------

def test_api_guided_learn_class6(client):
    req = {
        "grade": "6",
        "chapter": "ch01",
        "activity": "teach_chapter",
        "topic": None,
        "style": "simple",
        "language": "english",
    }
    res = client.post("/api/guided-learn", json=req)
    assert res.status_code == 200
    data = res.json()
    assert data["grade"] == "6"
    assert data["chapter"] == "ch01"
    assert "chapter_name" in data
    assert "content" in data
    assert len(data["content"]) > 50
    assert len(data["sources"]) > 0
    assert isinstance(data["grounded"], bool)
    assert len(data["suggested_followups"]) >= 4
    assert "session_id" in data


def test_api_guided_learn_class7_with_topic(client):
    req = {
        "grade": "7",
        "chapter": "ch03",
        "activity": "explain_topic",
        "topic": "electric circuit",
        "style": "step_by_step",
        "language": "english",
    }
    res = client.post("/api/guided-learn", json=req)
    assert res.status_code == 200
    data = res.json()
    assert data["grade"] == "7"
    assert data["chapter"] == "ch03"
    assert data["topic"] == "electric circuit"
    assert "content" in data
    assert len(data["sources"]) > 0


def test_api_guided_learn_all_supported_activities(client):
    activities = ["teach_chapter", "explain_topic", "give_examples", "difficult_concept"]
    for act in activities:
        req = {
            "grade": "6",
            "chapter": "ch04",
            "activity": act,
            "topic": "magnetic poles",
            "style": "simple",
            "language": "english",
        }
        res = client.post("/api/guided-learn", json=req)
        assert res.status_code == 200
        data = res.json()
        assert data["activity"] == act
        assert "content" in data


def test_api_guided_learn_invalid_grade(client):
    req = {
        "grade": "8",
        "chapter": "ch01",
        "activity": "teach_chapter",
    }
    res = client.post("/api/guided-learn", json=req)
    assert res.status_code == 400


def test_api_guided_learn_invalid_chapter(client):
    req = {
        "grade": "6",
        "chapter": "ch99",
        "activity": "teach_chapter",
    }
    res = client.post("/api/guided-learn", json=req)
    assert res.status_code == 404


def test_api_guided_learn_llm_failure_fallback(client):
    req = {
        "grade": "6",
        "chapter": "ch02",
        "activity": "teach_chapter",
    }
    with patch("backend.llm.generate", side_effect=RuntimeError("Groq service unavailable")):
        res = client.post("/api/guided-learn", json=req)
        assert res.status_code == 200
        data = res.json()
        assert "content" in data
        assert "Core Concepts Explained" in data["content"]
        assert len(data["sources"]) > 0


def test_api_guided_learn_stream(client):
    req = {
        "grade": "6",
        "chapter": "ch03",
        "activity": "give_examples",
        "topic": "nutrients in food",
    }
    res = client.post("/api/guided-learn/stream", json=req)
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    text = res.text
    assert "event: status" in text
    assert "event: done" in text


def test_api_guided_learn_followup_continuity(client):
    # Step 1: Run guided learn
    req = {
        "grade": "6",
        "chapter": "ch05",
        "activity": "difficult_concept",
        "topic": "standard units of measurement",
    }
    res = client.post("/api/guided-learn", json=req)
    assert res.status_code == 200
    sid = res.json()["session_id"]

    # Step 2: Request explain simpler on that exact session
    simp_res = client.post("/api/explain-simpler", json={"session_id": sid})
    assert simp_res.status_code == 200
    data = simp_res.json()
    assert "answer" in data
    assert data["session_id"] == sid
