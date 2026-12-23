"""Offline tests: the LLM and the course index are fakes, so no key or download is needed."""
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app.agents.course_rag as course_rag  # noqa: E402
import app.agents.interview_agent as interview  # noqa: E402
import app.agents.resume_analyzer as analyzer  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import InterviewFeedback, InterviewSummary, SkillProfile  # noqa: E402
from app.vector_store import _load_course_documents  # noqa: E402

REPLIES = {
    SkillProfile: SkillProfile(current_skills=["Python"], skill_gaps=["Docker", "SQL"], readiness_score=60),
    InterviewFeedback: InterviewFeedback(score=7, strengths=["clear"], improvements=["add numbers"], model_answer_hint="hint"),
    InterviewSummary: InterviewSummary(average_score=7, turns_completed=1, top_strengths=["clear"],
                                       top_improvements=["add numbers"], overall_advice="Practise."),
}


class FakeLLM:
    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, _messages):
        if hasattr(self, "schema"):
            return REPLIES[self.schema]
        return type("Reply", (), {"content": "A sentence."})()


class FakeIndex:
    def similarity_search(self, _query, k):
        return _load_course_documents()[:k]


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.chdir(ROOT)
    for module in (course_rag, interview, analyzer):
        monkeypatch.setattr(module, "get_llm", lambda temperature=0.3: FakeLLM())
    monkeypatch.setattr(course_rag, "_get_index", FakeIndex)
    return TestClient(app, raise_server_exceptions=False)


def analyze(client, text=b"Python developer"):
    return client.post("/analyze-resume", data={"target_role": "Data Engineer"},
                       files={"resume_file": ("resume.txt", text, "text/plain")})


def test_full_journey(client):
    body = analyze(client).json()
    assert body["skill_profile"]["target_role"] == "Data Engineer"
    titles = [c["title"] for c in body["recommended_courses"]]
    assert titles and len(titles) == len(set(titles))

    sid = body["session_id"]
    assert client.post(f"/interview/{sid}/next-question").json()["question"]
    assert client.post(f"/interview/{sid}/answer", data={"answer": "I built it."}).json()["feedback"]["score"] == 7
    assert client.post(f"/interview/{sid}/summary").json()["summary"]["average_score"] == 7


def test_empty_resume_is_rejected(client):
    assert analyze(client, b"   ").status_code == 400


def test_unknown_session_is_404(client):
    assert client.post("/interview/nope/next-question").status_code == 404


def test_provider_errors_are_not_blamed_on_the_resume(client, monkeypatch):
    import httpx
    from groq import NotFoundError

    class Retired(FakeLLM):
        def invoke(self, _messages):
            response = httpx.Response(404, request=httpx.Request("POST", "https://api.groq.com"))
            raise NotFoundError("model not found", response=response, body=None)

    monkeypatch.setattr(analyzer, "get_llm", lambda temperature=0.3: Retired())
    response = analyze(client)
    assert response.status_code == 500
    assert "model not found" in response.json()["detail"]


def test_streamlit_app_starts_without_a_server_or_key(monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app.config import get_settings
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.delenv("API_BASE", raising=False)
    get_settings.cache_clear()
    at = AppTest.from_file(str(ROOT / "frontend/streamlit_app.py"), default_timeout=60).run()
    assert not at.exception
    assert any("GROQ_API_KEY" in w.value for w in at.warning)
