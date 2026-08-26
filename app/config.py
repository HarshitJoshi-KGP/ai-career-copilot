from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    groq_api_key: str = ""
    llm_model: str = "llama-3.3-70b-versatile"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    watsonx_api_key: str = ""
    watsonx_project_id: str = ""
    watsonx_url: str = "https://us-south.ml.cloud.ibm.com"

    github_token: str = ""

    vector_store_path: str = "./data/course_index"
    courses_json_path: str = "./data/skillsbuild_courses.json"

    api_host: str = "0.0.0.0"
    api_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_llm(temperature: float = 0.3):
    """
    Single point of control for the LLM backend. Defaults to Groq — free API
    key at https://console.groq.com/keys, no card required, fast inference.

    To run on IBM watsonx / IBM Bob instead, swap this for WatsonxLLM
    (langchain_ibm) without touching any agent code:

        from langchain_ibm import WatsonxLLM
        return WatsonxLLM(
            model_id="ibm/granite-13b-instruct-v2",
            url=settings.watsonx_url,
            apikey=settings.watsonx_api_key,
            project_id=settings.watsonx_project_id,
            params={"temperature": temperature},
        )
    """
    from langchain_groq import ChatGroq

    settings = get_settings()
    if not settings.groq_api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. Get a free key at "
            "https://console.groq.com/keys and put it in your .env file."
        )
    return ChatGroq(
        model=settings.llm_model,
        api_key=settings.groq_api_key,
        temperature=temperature,
    )


def get_embeddings():
    """
    Runs locally via sentence-transformers — free, no API key, no rate limit.
    Downloads the model once (~90MB) and caches it under ~/.cache on first run.
    """
    from langchain_huggingface import HuggingFaceEmbeddings

    settings = get_settings()
    return HuggingFaceEmbeddings(model_name=settings.embedding_model)
