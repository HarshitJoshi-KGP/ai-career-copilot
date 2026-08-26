import json
import logging
import os

from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

from app.config import get_embeddings, get_settings

logger = logging.getLogger(__name__)


def _load_course_documents() -> list[Document]:
    settings = get_settings()
    with open(settings.courses_json_path, encoding="utf-8") as f:
        courses = json.load(f)

    docs = []
    for course in courses:
        skills = course.get("skills") or []
        content = (
            f"{course['title']}. {course.get('description', '')} "
            f"Skills covered: {', '.join(skills)}. "
            f"Difficulty: {course.get('difficulty', 'Beginner')}. "
            f"Duration: {course.get('duration', '')}."
        )
        docs.append(
            Document(
                page_content=content,
                metadata={
                    "title": course["title"],
                    "url": course.get("url", ""),
                    "difficulty": course.get("difficulty", "Beginner"),
                    "duration": course.get("duration", ""),
                    "skills": skills,
                },
            )
        )
    return docs


def build_course_index() -> FAISS:
    """Builds the FAISS index from the course catalog and persists it to disk."""
    settings = get_settings()
    docs = _load_course_documents()
    logger.info("Building FAISS index over %d courses…", len(docs))
    index = FAISS.from_documents(docs, get_embeddings())
    os.makedirs(settings.vector_store_path, exist_ok=True)
    index.save_local(settings.vector_store_path)
    return index


def load_or_build_course_index() -> FAISS:
    settings = get_settings()
    index_path = os.path.join(settings.vector_store_path, "index.faiss")
    catalog_mtime = (
        os.path.getmtime(settings.courses_json_path)
        if os.path.exists(settings.courses_json_path)
        else 0
    )
    index_mtime = os.path.getmtime(index_path) if os.path.exists(index_path) else 0

    # Rebuild if catalog is newer than the saved index
    if os.path.exists(index_path) and index_mtime >= catalog_mtime:
        try:
            return FAISS.load_local(
                settings.vector_store_path,
                get_embeddings(),
                allow_dangerous_deserialization=True,
            )
        except Exception as exc:
            logger.warning("Failed to load existing index, rebuilding: %s", exc)

    return build_course_index()


if __name__ == "__main__":
    build_course_index()
    print("Course vector index built.")
