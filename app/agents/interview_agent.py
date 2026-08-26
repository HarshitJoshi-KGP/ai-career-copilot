import logging
from collections import Counter

from langchain_core.messages import HumanMessage

from app.config import get_llm
from app.prompts import (
    INTERVIEW_FEEDBACK_PROMPT,
    INTERVIEW_QUESTION_PROMPT,
    INTERVIEW_SUMMARY_PROMPT,
)
from app.schemas import (
    InterviewFeedback,
    InterviewSummary,
    InterviewTurn,
    SkillProfile,
)

logger = logging.getLogger(__name__)


def _format_history(history: list[InterviewTurn]) -> str:
    if not history:
        return "(no questions asked yet)"
    lines = [f"{turn.role.upper()}: {turn.content}" for turn in history]
    return "\n".join(lines)


def generate_next_question(
    skill_profile: SkillProfile, history: list[InterviewTurn]
) -> str:
    prompt = INTERVIEW_QUESTION_PROMPT.format(
        target_role=skill_profile.target_role,
        current_skills=", ".join(skill_profile.current_skills) or "not specified",
        skill_gaps=", ".join(skill_profile.skill_gaps) or "none identified",
        history=_format_history(history),
    )
    llm = get_llm(temperature=0.6)
    try:
        return llm.invoke([HumanMessage(content=prompt)]).content.strip()
    except Exception as exc:
        logger.exception("Question generation failed: %s", exc)
        return (
            f"Tell me about a recent project relevant to {skill_profile.target_role} "
            "and the hardest technical decision you made."
        )


def score_answer(
    question: str, answer: str, target_role: str
) -> InterviewFeedback:
    prompt = INTERVIEW_FEEDBACK_PROMPT.format(
        target_role=target_role, question=question, answer=answer
    )
    llm = get_llm(temperature=0.2)
    structured_llm = llm.with_structured_output(InterviewFeedback)
    try:
        result = structured_llm.invoke([HumanMessage(content=prompt)])
        if isinstance(result, InterviewFeedback):
            return result
        return InterviewFeedback.model_validate(result)
    except Exception as exc:
        logger.exception("Answer scoring failed: %s", exc)
        return InterviewFeedback(
            score=5,
            strengths=["Answer was submitted"],
            improvements=["Provide more specific technical details and examples"],
            model_answer_hint=(
                "A strong answer usually includes concrete examples, "
                "trade-offs, and measurable outcomes."
            ),
        )


def build_interview_summary(
    skill_profile: SkillProfile,
    feedbacks: list[InterviewFeedback],
) -> InterviewSummary:
    if not feedbacks:
        return InterviewSummary(
            average_score=0.0,
            turns_completed=0,
            top_strengths=[],
            top_improvements=[],
            overall_advice="Complete at least one interview turn to receive a summary.",
        )

    scores = [f.score for f in feedbacks]
    avg = sum(scores) / len(scores)

    strength_counts: Counter[str] = Counter()
    improvement_counts: Counter[str] = Counter()
    for f in feedbacks:
        for s in f.strengths:
            strength_counts[s] += 1
        for i in f.improvements:
            improvement_counts[i] += 1

    top_strengths = [s for s, _ in strength_counts.most_common(3)]
    top_improvements = [i for i, _ in improvement_counts.most_common(3)]

    prompt = INTERVIEW_SUMMARY_PROMPT.format(
        target_role=skill_profile.target_role,
        scores=", ".join(str(s) for s in scores),
        all_strengths="; ".join(top_strengths) or "none",
        all_improvements="; ".join(top_improvements) or "none",
    )
    llm = get_llm(temperature=0.3)
    structured_llm = llm.with_structured_output(InterviewSummary)
    try:
        result = structured_llm.invoke([HumanMessage(content=prompt)])
        if isinstance(result, InterviewSummary):
            summary = result
        else:
            summary = InterviewSummary.model_validate(result)
        summary.average_score = round(avg, 1)
        summary.turns_completed = len(feedbacks)
        summary.top_strengths = top_strengths
        summary.top_improvements = top_improvements
        return summary
    except Exception as exc:
        logger.exception("Summary generation failed: %s", exc)
        return InterviewSummary(
            average_score=round(avg, 1),
            turns_completed=len(feedbacks),
            top_strengths=top_strengths,
            top_improvements=top_improvements,
            overall_advice=(
                f"You completed {len(feedbacks)} turn(s) with an average score of "
                f"{avg:.1f}/10. Focus on the top improvement areas and practice "
                "explaining technical decisions with concrete examples."
            ),
        )
