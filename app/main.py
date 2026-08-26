import io
import logging
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader

from app.agents.interview_agent import (
    build_interview_summary,
    generate_next_question,
    score_answer,
)
from app.graph import career_graph
from app.schemas import CareerState, InterviewTurn

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Career Copilot",
    description=(
        "Resume + GitHub skill-gap analysis, SkillsBuild course RAG, "
        "and scored mock interviews for students."
    ),
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory session store (fine for demo / single-process). Swap for Redis in production.
SESSIONS: dict[str, CareerState] = {}


def _get_session(session_id: str) -> CareerState:
    state = SESSIONS.get(session_id)
    if state is None:
        raise HTTPException(
            404, "Unknown session_id. Call /analyze-resume first."
        )
    return state


def _extract_pdf_text(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                parts.append(text)
        return "\n".join(parts)
    except Exception as exc:
        logger.warning("PDF extraction failed: %s", exc)
        return ""


@app.post("/analyze-resume")
async def analyze_resume_endpoint(
    target_role: str = Form(...),
    github_username: str = Form(""),
    resume_file: UploadFile = File(...),
):
    raw = await resume_file.read()
    filename = (resume_file.filename or "").lower()

    if filename.endswith(".pdf"):
        resume_text = _extract_pdf_text(raw)
    else:
        resume_text = raw.decode("utf-8", errors="ignore")

    if not resume_text.strip():
        raise HTTPException(
            400,
            "Could not extract any text from the uploaded resume. "
            "Try a .txt export or a text-based PDF.",
        )

    state = CareerState(
        resume_text=resume_text,
        github_username=github_username.strip(),
        target_role=target_role.strip(),
    )

    try:
        result_state = career_graph.invoke(state)
        if not isinstance(result_state, CareerState):
            result_state = CareerState(**result_state)
    except Exception as exc:
        logger.exception("Career graph failed: %s", exc)
        raise HTTPException(
            500, f"Analysis failed: {exc}. Check your GROQ_API_KEY and try again."
        ) from exc

    session_id = str(uuid.uuid4())
    SESSIONS[session_id] = result_state

    return {
        "session_id": session_id,
        "skill_profile": result_state.skill_profile.model_dump()
        if result_state.skill_profile
        else None,
        "recommended_courses": [
            c.model_dump() for c in result_state.recommended_courses
        ],
    }


@app.get("/session/{session_id}")
def get_session(session_id: str):
    state = _get_session(session_id)
    return {
        "skill_profile": state.skill_profile.model_dump()
        if state.skill_profile
        else None,
        "recommended_courses": [c.model_dump() for c in state.recommended_courses],
        "interview_history": [t.model_dump() for t in state.interview_history],
        "interview_feedbacks": [f.model_dump() for f in state.interview_feedbacks],
        "interview_summary": state.interview_summary.model_dump()
        if state.interview_summary
        else None,
    }


@app.post("/interview/{session_id}/next-question")
def next_question(session_id: str):
    state = _get_session(session_id)
    if state.skill_profile is None:
        raise HTTPException(400, "Run /analyze-resume before starting the interview.")

    question = generate_next_question(state.skill_profile, state.interview_history)
    state.interview_history.append(
        InterviewTurn(role="interviewer", content=question)
    )
    return {"question": question}


@app.post("/interview/{session_id}/answer")
def submit_answer(session_id: str, answer: str = Form(...)):
    state = _get_session(session_id)
    if not state.interview_history or state.interview_history[-1].role != "interviewer":
        raise HTTPException(400, "No pending question to answer.")

    if not answer.strip():
        raise HTTPException(400, "Answer cannot be empty.")

    question = state.interview_history[-1].content
    state.interview_history.append(
        InterviewTurn(role="candidate", content=answer.strip())
    )

    feedback = score_answer(
        question, answer.strip(), state.skill_profile.target_role  # type: ignore
    )
    state.last_feedback = feedback
    state.interview_feedbacks.append(feedback)
    return {"feedback": feedback.model_dump()}


@app.post("/interview/{session_id}/summary")
def interview_summary(session_id: str):
    state = _get_session(session_id)
    if state.skill_profile is None:
        raise HTTPException(400, "No skill profile available.")
    if not state.interview_feedbacks:
        raise HTTPException(400, "Complete at least one interview turn first.")

    summary = build_interview_summary(
        state.skill_profile, state.interview_feedbacks
    )
    state.interview_summary = summary
    state.stage = "done"
    return {"summary": summary.model_dump()}


@app.get("/health")
def health():
    return {"status": "ok", "version": "1.1.0"}
