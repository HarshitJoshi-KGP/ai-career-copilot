"""Streamlit UI.

By default the API runs inside this process, so one command is enough and the app can be
hosted on Streamlit Community Cloud. Set API_BASE to use a separate API server.
"""
import os
import sys
from pathlib import Path

import requests
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # the course catalogue is read from ./data
API_BASE = os.getenv("API_BASE")

st.set_page_config(
    page_title="AI Career Copilot",
    page_icon="🎯",
    layout="wide",
)



@st.cache_resource(show_spinner="Starting...")
def embedded_api():
    """The FastAPI app in this process."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app, raise_server_exceptions=False)


def post(path: str, timeout: int = 60, **kwargs):
    """POST to the API. Failures always raise requests.RequestException."""
    if API_BASE:
        response = requests.post(API_BASE.rstrip("/") + path, timeout=timeout, **kwargs)
    else:
        response = embedded_api().post(path, **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise requests.RequestException(detail)
    return response


if not API_BASE:
    if st.secrets.load_if_toml_exists():  # otherwise .env or the environment is used
        for name in ("GROQ_API_KEY", "GITHUB_TOKEN", "LLM_MODEL"):
            if name in st.secrets:
                os.environ.setdefault(name, str(st.secrets[name]))
    from app.config import get_settings

    if not get_settings().groq_api_key:
        st.warning("GROQ_API_KEY is not set, so the analysis cannot run. Add it to .env or to the app's secrets.")

st.title("🎯 AI Career Copilot")
st.caption(
    "Upload your resume → skill-gap roadmap + matched IBM SkillsBuild courses "
    "+ scored mock interview."
)

# ---------- session state ----------
for key, default in [
    ("session_id", None),
    ("skill_profile", None),
    ("recommended_courses", []),
    ("interview_started", False),
    ("current_question", None),
    ("last_feedback", None),
    ("interview_summary", None),
    ("feedback_history", []),
]:
    if key not in st.session_state:
        st.session_state[key] = default

# ---------- input form ----------
with st.form("analyze_form"):
    col_a, col_b = st.columns(2)
    with col_a:
        target_role = st.text_input(
            "Target role *", placeholder="e.g. AI/ML Engineer, Backend Developer"
        )
    with col_b:
        github_username = st.text_input(
            "GitHub username (optional)", placeholder="octocat"
        )
    resume_file = st.file_uploader("Resume (PDF or .txt) *", type=["pdf", "txt"])
    submitted = st.form_submit_button("🔍 Analyze", type="primary", use_container_width=True)

if submitted:
    if not resume_file or not target_role.strip():
        st.error("Please provide a target role and a resume file.")
    else:
        with st.spinner("Analyzing resume + GitHub profile and matching courses…"):
            try:
                resp = post(
                    "/analyze-resume",
                    data={
                        "target_role": target_role.strip(),
                        "github_username": github_username.strip(),
                    },
                    files={
                        "resume_file": (
                            resume_file.name,
                            resume_file.getvalue(),
                            resume_file.type or "application/octet-stream",
                        )
                    },
                    timeout=120,
                )
            except requests.RequestException as exc:
                st.error(f"Analysis failed: {exc}")
                st.stop()

        if resp:
            data = resp.json()
            st.session_state.session_id = data["session_id"]
            st.session_state.skill_profile = data["skill_profile"]
            st.session_state.recommended_courses = data["recommended_courses"]
            st.session_state.interview_started = False
            st.session_state.current_question = None
            st.session_state.last_feedback = None
            st.session_state.interview_summary = None
            st.session_state.feedback_history = []
            st.success("Analysis complete!")
            st.rerun()

# ---------- results ----------
if st.session_state.session_id and st.session_state.skill_profile:
    profile = st.session_state.skill_profile

    st.divider()
    st.subheader("📊 Job readiness")
    score = int(profile.get("readiness_score") or 0)
    st.progress(score / 100)
    st.markdown(f"**{score} / 100** ready for **{profile.get('target_role', '—')}**")

    if profile.get("experience_summary"):
        st.info(profile["experience_summary"])

    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("#### ✅ Current skills")
        skills = profile.get("current_skills") or []
        if skills:
            st.write(", ".join(skills))
        else:
            st.caption("None detected")
        langs = profile.get("github_languages") or []
        if langs:
            st.markdown("**GitHub languages**")
            st.write(", ".join(langs))
        topics = profile.get("github_topics") or []
        if topics:
            st.markdown("**GitHub topics**")
            st.write(", ".join(topics[:12]))

    with col2:
        st.markdown("#### 📉 Skill gaps")
        gaps = profile.get("skill_gaps") or []
        if gaps:
            for gap in gaps:
                st.markdown(f"- {gap}")
        else:
            st.caption("No major gaps identified")

    with col3:
        st.markdown("#### 🧭 Suggested paths")
        paths = profile.get("suggested_career_paths") or []
        for path in paths:
            st.markdown(f"- {path}")
        tips = profile.get("resume_rewrite_tips") or []
        if tips:
            st.markdown("#### ✏️ Resume tips")
            for tip in tips:
                st.markdown(f"- {tip}")

    # ---------- courses ----------
    st.subheader("📚 Recommended SkillsBuild courses")
    courses = st.session_state.recommended_courses or []
    if not courses:
        st.caption("No courses matched. Try a different target role.")
    else:
        for course in courses:
            with st.container(border=True):
                title = course.get("title", "Course")
                url = course.get("url", "")
                if url:
                    st.markdown(f"**[{title}]({url})**")
                else:
                    st.markdown(f"**{title}**")
                meta_parts = []
                if course.get("difficulty"):
                    meta_parts.append(course["difficulty"])
                if course.get("duration"):
                    meta_parts.append(course["duration"])
                if course.get("matched_skill_gap"):
                    meta_parts.append(f"closes: {course['matched_skill_gap']}")
                if meta_parts:
                    st.caption(" · ".join(meta_parts))
                st.write(course.get("reason", ""))

    # ---------- mock interview ----------
    st.divider()
    st.subheader("🎤 Mock interview")

    if st.session_state.interview_summary:
        summary = st.session_state.interview_summary
        st.success("Interview complete")
        m1, m2 = st.columns(2)
        m1.metric("Average score", f"{summary.get('average_score', 0)}/10")
        m2.metric("Turns completed", summary.get("turns_completed", 0))
        if summary.get("top_strengths"):
            st.markdown("**Top strengths**")
            for s in summary["top_strengths"]:
                st.markdown(f"- {s}")
        if summary.get("top_improvements"):
            st.markdown("**Focus areas**")
            for i in summary["top_improvements"]:
                st.markdown(f"- {i}")
        st.info(summary.get("overall_advice", ""))
        if st.button("Start a new interview"):
            st.session_state.interview_started = False
            st.session_state.current_question = None
            st.session_state.last_feedback = None
            st.session_state.interview_summary = None
            st.session_state.feedback_history = []
            # Reset server-side interview state by re-fetching isn't needed;
            # user can still get new questions on the same session.
            st.rerun()
    elif not st.session_state.interview_started:
        if st.button("Start mock interview", type="primary"):
            try:
                r = post(
                    f"/interview/{st.session_state.session_id}/next-question",
                    timeout=60,
                )
                st.session_state.current_question = r.json()["question"]
                st.session_state.interview_started = True
                st.rerun()
            except requests.RequestException as exc:
                st.error(f"Failed to start interview: {exc}")
    else:
        st.markdown("**Interviewer**")
        st.info(st.session_state.current_question or "—")

        answer = st.text_area("Your answer", height=140, key="answer_box")
        c1, c2, c3 = st.columns([1, 1, 1])
        with c1:
            submit = st.button("Submit answer", type="primary", use_container_width=True)
        with c2:
            next_q = st.button("Next question", use_container_width=True)
        with c3:
            end_it = st.button("End & summarize", use_container_width=True)

        if submit:
            if not answer.strip():
                st.warning("Please write an answer first.")
            else:
                try:
                    r = post(
                        f"/interview/{st.session_state.session_id}/answer",
                        data={"answer": answer.strip()},
                        timeout=60,
                    )
                    feedback = r.json()["feedback"]
                    st.session_state.last_feedback = feedback
                    st.session_state.feedback_history.append(feedback)
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(f"Scoring failed: {exc}")

        if st.session_state.last_feedback:
            fb = st.session_state.last_feedback
            st.metric("Score", f"{fb.get('score', 0)}/10")
            sc1, sc2 = st.columns(2)
            with sc1:
                st.markdown("**Strengths**")
                for s in fb.get("strengths") or []:
                    st.markdown(f"- {s}")
            with sc2:
                st.markdown("**Improvements**")
                for i in fb.get("improvements") or []:
                    st.markdown(f"- {i}")
            st.caption(fb.get("model_answer_hint", ""))

        if next_q:
            try:
                r2 = post(
                    f"/interview/{st.session_state.session_id}/next-question",
                    timeout=60,
                )
                st.session_state.current_question = r2.json()["question"]
                st.session_state.last_feedback = None
                st.rerun()
            except requests.RequestException as exc:
                st.error(f"Failed to get next question: {exc}")

        if end_it:
            if not st.session_state.feedback_history:
                st.warning("Answer at least one question before summarizing.")
            else:
                try:
                    r3 = post(
                        f"/interview/{st.session_state.session_id}/summary",
                        timeout=60,
                    )
                    st.session_state.interview_summary = r3.json()["summary"]
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(f"Summary failed: {exc}")

    st.divider()
    st.caption(f"Session: `{st.session_state.session_id}`")
