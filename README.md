# AI Career Copilot

[![tests](https://github.com/HarshitJoshi-KGP/ai-career-copilot/actions/workflows/tests.yml/badge.svg)](https://github.com/HarshitJoshi-KGP/ai-career-copilot/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/demo-Streamlit-ff4b4b.svg)](https://appapppy-ytwkh8vvgcxvnm3wfy48ma.streamlit.app/)

Upload a resume and name a target role. The app finds the skill gaps, recommends IBM SkillsBuild courses
to close them, and runs a scored mock interview. Built for the SkillUp × IBM SkillsBuild hackathon.

## How it works

```
resume + GitHub profile → skill profile and gaps → matching courses → mock interview → summary
        (LLM)                  (LangGraph)          (FAISS search)        (LLM)
```

* **Resume analysis** (`app/agents/resume_analyzer.py`): combines the resume with the languages and topics
  of your public GitHub repositories. Replies follow a fixed schema (Pydantic).
* **Course matching** (`app/agents/course_rag.py`): searches 22 courses by meaning, up to two for each gap.
* **Mock interview** (`app/agents/interview_agent.py`): asks questions based on the gaps, scores each
  answer out of 10, then sums up strengths and what to improve.

## Run

Use Python 3.11. Get a free key at [console.groq.com](https://console.groq.com/keys).

```bash
pip install -r requirements.txt
cp .env.example .env                          # set GROQ_API_KEY
streamlit run frontend/streamlit_app.py
```

That is all: the app runs the API inside its own process. The first analysis downloads a 90 MB embedding
model. To run the API separately:

```bash
uvicorn app.main:app --port 8000              # docs at http://127.0.0.1:8000/docs
API_BASE=http://localhost:8000 streamlit run frontend/streamlit_app.py
```

To host it on Streamlit Community Cloud, set the main file to `frontend/streamlit_app.py`, choose Python
3.11 under Advanced settings, and add `GROQ_API_KEY` under Secrets.

| Endpoint | What it does |
|---|---|
| `POST /analyze-resume` | Skill profile and course recommendations |
| `POST /interview/{id}/next-question` | Next question |
| `POST /interview/{id}/answer` | Score an answer |
| `POST /interview/{id}/summary` | End the interview |
| `GET /session/{id}` | Current state |

The model is chosen in one place, `get_llm()` in `app/config.py`. Its docstring shows how to use IBM
watsonx instead of Groq.

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest                              # offline, no key needed
```

## Limitations

* The readiness score and interview scores are an LLM's opinion. They have not been compared with a
  recruiter's.
* The course list is a fixed file, so courses may have changed since.
* Sessions are kept in memory and lost on restart.
* Resumes are sent to Groq for analysis.

[How IBM Bob was used](IBM_BOB_USAGE.md) during development.
