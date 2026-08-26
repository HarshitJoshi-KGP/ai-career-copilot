# AI Career Copilot

Built for the **SkillUp × IBM SkillsBuild** hackathon — Student AI Track: AI Career Copilot.

Analyzes a student's resume + GitHub activity, identifies skill gaps against a
target role, recommends matching IBM SkillsBuild courses via RAG, and runs a
scored mock interview with a final summary.

## What's new in this version

- **Structured LLM outputs** (Pydantic) — no fragile regex JSON parsing
- **Richer GitHub signals** — languages, topics, recent repos
- **Expanded SkillsBuild catalog** (22 courses) with difficulty + duration
- **Better RAG** — role-aware queries, up to 2 courses per gap, auto-rebuild index when catalog changes
- **Resume rewrite tips** generated alongside the skill profile
- **Mock interview summary** — average score, top strengths/improvements, overall advice
- **Graceful error handling** and clearer user-facing messages
- **Polished Streamlit UI** — readiness score, gaps, tips, courses, and a cleaner interview loop
- **Free stack by default** — Groq LLM + local HuggingFace embeddings (no paid API required)

## Architecture

```
Streamlit UI  →  FastAPI gateway  →  LangGraph orchestrator
                                      ├─ Resume analyzer (LLM + GitHub API)
                                      ├─ Course RAG (FAISS + LLM rationale)
                                      └─ Interview agent (LLM, turn-based + summary)
                                      ↕
                                Vector DB (FAISS)      LLM (Groq / swappable to watsonx)
                                course embeddings
```

| File | Role |
|------|------|
| `app/graph.py` | LangGraph: resume analysis → course recommendations |
| `app/agents/` | Independently testable agents |
| `app/prompts.py` | All prompt templates in one place |
| `app/vector_store.py` | Build/load FAISS index over the course catalog |
| `app/main.py` | FastAPI endpoints |
| `frontend/streamlit_app.py` | Demo UI |

## Setup

```bash
cd ai-career-copilot
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set GROQ_API_KEY (free, no card):
# https://console.groq.com/keys
```

Embeddings run locally via `sentence-transformers` — no key needed.
First run downloads a small (~90 MB) model and caches it.

Build the course vector index (also happens automatically on first analysis):

```bash
python -m app.vector_store
```

## Run

**Terminal 1 — backend**

```bash
uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — frontend**

```bash
streamlit run frontend/streamlit_app.py
```

Open the Streamlit URL → upload a resume (PDF or .txt) → enter a target role
(e.g. `AI/ML Engineer`) and optional GitHub username → **Analyze**.

Optional: point the UI at a different backend with `API_BASE=http://... streamlit run ...`.

## Swapping in IBM watsonx / IBM Bob

The project reads the LLM through a single factory, `get_llm()` in `app/config.py`.
Replace the `ChatGroq` instance with `langchain_ibm.WatsonxLLM` (see the docstring)
and every agent picks it up — no other code changes needed.

## API reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/analyze-resume` | POST | Resume + target role + GitHub → skill profile + course recs |
| `/session/{id}` | GET | Current session state |
| `/interview/{id}/next-question` | POST | Next mock interview question |
| `/interview/{id}/answer` | POST | Submit answer → scored feedback |
| `/interview/{id}/summary` | POST | End interview → overall summary |
| `/health` | GET | Liveness check |

## Design notes for judges

1. **Single LLM factory** — easy to swap Groq → watsonx / local models.
2. **Structured outputs** — reliable Pydantic parsing instead of brittle regex.
3. **RAG over real SkillsBuild-style catalog** with difficulty/duration metadata.
4. **End-to-end student journey** — gaps → courses → practice interview → summary.
5. **Free to run** for demos (Groq free tier + local embeddings).

## Extending further

- Persist sessions in Redis instead of the in-memory dict.
- Snapshot readiness scores over time and chart progress.
- Add a dedicated resume-rewriter node in the LangGraph.
- Support job-description upload for targeted matching.
