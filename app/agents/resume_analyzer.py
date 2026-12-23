import logging
from typing import Any

import requests
from groq import APIError
from langchain_core.messages import HumanMessage

from app.config import get_llm, get_settings
from app.prompts import RESUME_ANALYSIS_PROMPT
from app.schemas import SkillProfile

logger = logging.getLogger(__name__)


def fetch_github_profile(username: str) -> dict[str, Any]:
    """Pull languages, topics, and basic activity signals from a user's public repos."""
    empty: dict[str, Any] = {
        "languages": [],
        "topics": [],
        "repo_count": 0,
        "recent_repos": [],
    }
    if not username or not username.strip():
        return empty

    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    try:
        resp = requests.get(
            f"https://api.github.com/users/{username.strip()}/repos",
            params={"per_page": 100, "sort": "updated", "type": "owner"},
            headers=headers,
            timeout=12,
        )
        if resp.status_code == 404:
            logger.warning("GitHub user not found: %s", username)
            return empty
        resp.raise_for_status()
        repos = resp.json()
        if not isinstance(repos, list):
            return empty
    except requests.RequestException as exc:
        logger.warning("GitHub API error for %s: %s", username, exc)
        return empty

    languages: set[str] = set()
    topics: set[str] = set()
    recent_repos: list[str] = []

    for repo in repos:
        if not isinstance(repo, dict):
            continue
        lang = repo.get("language")
        if lang:
            languages.add(lang)
        for t in repo.get("topics") or []:
            if isinstance(t, str) and t:
                topics.add(t)
        name = repo.get("name")
        if name and len(recent_repos) < 8:
            desc = (repo.get("description") or "").strip()
            recent_repos.append(
                f"{name}" + (f" — {desc[:80]}" if desc else "")
            )

    return {
        "languages": sorted(languages),
        "topics": sorted(topics)[:20],
        "repo_count": len(repos),
        "recent_repos": recent_repos,
    }


def analyze_resume(
    resume_text: str, github_username: str, target_role: str
) -> SkillProfile:
    gh = fetch_github_profile(github_username)
    github_languages = gh["languages"]
    github_topics = gh["topics"]

    topics_str = ", ".join(github_topics) or "none detected"
    if gh["recent_repos"]:
        topics_str += " | Recent repos: " + "; ".join(gh["recent_repos"][:5])

    prompt = RESUME_ANALYSIS_PROMPT.format(
        resume_text=resume_text.strip()[:10000],
        github_languages=", ".join(github_languages) or "none detected",
        github_topics=topics_str,
        target_role=target_role or "Software / AI Engineer",
    )

    llm = get_llm(temperature=0.2)
    structured_llm = llm.with_structured_output(SkillProfile)

    try:
        result = structured_llm.invoke([HumanMessage(content=prompt)])
        if isinstance(result, SkillProfile):
            profile = result
        else:
            profile = SkillProfile.model_validate(result)
    except APIError:
        # Bad key, rate limit or retired model: report that, instead of blaming the resume.
        raise
    except Exception as exc:
        logger.exception("LLM resume analysis failed: %s", exc)
        profile = SkillProfile(
            current_skills=[],
            experience_summary=(
                "Could not fully parse the resume. "
                "Please try a clearer PDF or .txt export."
            ),
            github_languages=github_languages,
            github_topics=github_topics,
            target_role=target_role,
            skill_gaps=["Unable to analyze — re-upload a text-extractable resume"],
            suggested_career_paths=[],
            readiness_score=0,
            resume_rewrite_tips=[
                "Export resume as plain text or a cleanly formatted PDF"
            ],
        )

    profile.github_languages = github_languages
    profile.github_topics = github_topics
    profile.target_role = target_role
    return profile
