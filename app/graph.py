from langgraph.graph import END, StateGraph

from app.agents.course_rag import recommend_courses
from app.agents.resume_analyzer import analyze_resume
from app.schemas import CareerState


def resume_node(state: CareerState) -> dict:
    skill_profile = analyze_resume(
        resume_text=state.resume_text,
        github_username=state.github_username,
        target_role=state.target_role,
    )
    return {
        "skill_profile": skill_profile,
        "stage": "recommend_courses",
    }


def course_node(state: CareerState) -> dict:
    if state.skill_profile is None:
        raise ValueError("course_node requires a skill_profile from resume_node")
    recommended = recommend_courses(state.skill_profile)
    return {
        "recommended_courses": recommended,
        "stage": "mock_interview",
    }


def build_career_graph():
    """
    Onboarding graph: resume analysis -> course recommendations -> done.
    The mock interview runs as its own lightweight loop (see
    app/agents/interview_agent.py), called directly from the API per-turn,
    since it needs synchronous back-and-forth with the user rather than a
    single batch pass.
    """
    graph = StateGraph(CareerState)
    graph.add_node("analyze_resume", resume_node)
    graph.add_node("recommend_courses", course_node)

    graph.set_entry_point("analyze_resume")
    graph.add_edge("analyze_resume", "recommend_courses")
    graph.add_edge("recommend_courses", END)

    return graph.compile()


career_graph = build_career_graph()
