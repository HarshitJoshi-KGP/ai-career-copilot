import logging

from langchain_core.messages import HumanMessage

from app.config import get_llm
from app.prompts import COURSE_RATIONALE_PROMPT
from app.schemas import CourseRecommendation, SkillProfile
from app.vector_store import load_or_build_course_index

logger = logging.getLogger(__name__)

_INDEX = None


def _get_index():
    global _INDEX
    if _INDEX is None:
        _INDEX = load_or_build_course_index()
    return _INDEX


def recommend_courses(
    skill_profile: SkillProfile, top_k_per_gap: int = 2
) -> list[CourseRecommendation]:
    """For each identified skill gap, retrieve the most relevant SkillsBuild courses."""
    index = _get_index()
    llm = get_llm(temperature=0.3)

    recommendations: list[CourseRecommendation] = []
    seen_titles: set[str] = set()

    gaps = skill_profile.skill_gaps or ["foundational programming"]
    role = skill_profile.target_role or "software engineer"

    for gap in gaps:
        query = f"{gap} for {role}"
        try:
            results = index.similarity_search(query, k=top_k_per_gap + 3)
        except Exception as exc:
            logger.warning("Similarity search failed for gap '%s': %s", gap, exc)
            continue

        added_for_gap = 0
        for doc in results:
            if added_for_gap >= top_k_per_gap:
                break
            title = doc.metadata.get("title") or "Untitled"
            if title in seen_titles:
                continue
            seen_titles.add(title)

            difficulty = doc.metadata.get("difficulty", "Beginner")
            duration = doc.metadata.get("duration", "")
            skills = doc.metadata.get("skills") or []

            rationale_prompt = COURSE_RATIONALE_PROMPT.format(
                skill_gap=gap,
                target_role=role,
                course_title=title,
                course_description=doc.page_content,
                difficulty=difficulty,
                duration=duration,
            )
            try:
                reason = (
                    llm.invoke([HumanMessage(content=rationale_prompt)])
                    .content.strip()
                    .strip('"')
                )
            except Exception as exc:
                logger.warning("Rationale generation failed: %s", exc)
                reason = f"Helps build {gap} skills relevant to {role}."

            recommendations.append(
                CourseRecommendation(
                    title=title,
                    url=doc.metadata.get("url", ""),
                    matched_skill_gap=gap,
                    reason=reason,
                    difficulty=difficulty,
                    duration=duration,
                    skills=skills if isinstance(skills, list) else [],
                )
            )
            added_for_gap += 1

    return recommendations
