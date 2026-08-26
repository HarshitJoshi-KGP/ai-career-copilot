from typing import Literal, Optional
from pydantic import BaseModel, Field


class SkillProfile(BaseModel):
    current_skills: list[str] = Field(default_factory=list)
    experience_summary: str = ""
    github_languages: list[str] = Field(default_factory=list)
    github_topics: list[str] = Field(default_factory=list)
    target_role: str = ""
    skill_gaps: list[str] = Field(default_factory=list)
    suggested_career_paths: list[str] = Field(default_factory=list)
    readiness_score: int = Field(default=0, ge=0, le=100)
    resume_rewrite_tips: list[str] = Field(default_factory=list)


class CourseRecommendation(BaseModel):
    title: str
    url: str
    matched_skill_gap: str
    reason: str
    difficulty: str = "Beginner"
    duration: str = ""
    skills: list[str] = Field(default_factory=list)


class InterviewTurn(BaseModel):
    role: Literal["interviewer", "candidate"]
    content: str


class InterviewFeedback(BaseModel):
    score: int = Field(ge=0, le=10)
    strengths: list[str]
    improvements: list[str]
    model_answer_hint: str


class InterviewSummary(BaseModel):
    average_score: float
    turns_completed: int
    top_strengths: list[str]
    top_improvements: list[str]
    overall_advice: str


class CareerState(BaseModel):
    """Shared state object passed through the LangGraph orchestrator."""

    resume_text: str = ""
    github_username: str = ""
    target_role: str = ""

    skill_profile: Optional[SkillProfile] = None
    recommended_courses: list[CourseRecommendation] = Field(default_factory=list)

    interview_history: list[InterviewTurn] = Field(default_factory=list)
    interview_feedbacks: list[InterviewFeedback] = Field(default_factory=list)
    last_feedback: Optional[InterviewFeedback] = None
    interview_summary: Optional[InterviewSummary] = None

    stage: Literal[
        "analyze_resume", "recommend_courses", "mock_interview", "done"
    ] = "analyze_resume"
