"""
Tests for FastAPI backend in backend/api.py.
Uses TestClient to test all endpoints.
"""
import json
import pytest
from fastapi.testclient import TestClient

from backend.api import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["chunks"] > 0
    assert "groq_model" in data


def test_chapters_endpoint(client):
    res = client.get("/api/chapters")
    assert res.status_code == 200
    data = res.json()
    assert len(data) > 0
    assert "chapter" in data[0]
    assert "name" in data[0]

    # Test filtering by grade
    res_g6 = client.get("/api/chapters?grade=6")
    assert res_g6.status_code == 200
    assert all(item["class"] == "6" for item in res_g6.json())


def test_ask_endpoint(client):
    req = {
        "question": "What is photosynthesis?",
        "grade": "7",
        "chapter": "ch10",
    }
    res = client.post("/api/ask", json=req)
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert "sources" in data
    assert "session_id" in data
    assert isinstance(data["grounded"], bool)


def test_ask_stream_endpoint(client):
    req = {
        "question": "What is conduction?",
        "grade": "6",
        "chapter": "ch07",
    }
    res = client.post("/api/ask/stream", json=req)
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    text = res.text
    assert "event: status" in text
    assert "event: done" in text


def test_explain_simpler_endpoint(client):
    # First ask a question
    ask_res = client.post("/api/ask", json={"question": "What is heat?"})
    assert ask_res.status_code == 200
    sid = ask_res.json()["session_id"]

    # Now ask to explain simpler using that session
    res = client.post("/api/explain-simpler", json={"session_id": sid})
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert data["session_id"] == sid


def test_practice_endpoint(client):
    req = {
        "grade": "6",
        "chapter": "ch04",
        "question_type": "mcq",
        "n": 2,
    }
    res = client.post("/api/practice", json=req)
    assert res.status_code == 200
    data = res.json()
    assert data["count"] > 0
    assert "questions" in data
    assert len(data["questions"]) > 0


def test_quiz_flow(client):
    # Start test
    start_req = {"grade": "7", "chapter": "ch03", "n": 3}
    start_res = client.post("/api/test/start", json=start_req)
    assert start_res.status_code == 200
    data = start_res.json()
    test_id = data["test_id"]
    questions = data["questions"]
    assert len(questions) > 0

    # Submit test
    answers = {str(q["id"]): "A" for q in questions}
    submit_res = client.post("/api/test/submit", json={"test_id": test_id, "answers": answers})
    assert submit_res.status_code == 200
    sub_data = submit_res.json()
    assert "score" in sub_data
    assert "total" in sub_data
    assert "feedback" in sub_data
    assert len(sub_data["results"]) == len(questions)
