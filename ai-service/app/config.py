from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings of the AI service. Everything can be changed with environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM ---
    # auto = Claude if ANTHROPIC_API_KEY is set, otherwise the offline mock
    llm_provider: str = "auto"  # auto | anthropic | ollama | mock
    anthropic_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"
    ollama_url: str = "http://ollama:11434"
    ollama_model: str = "llama3.1:8b"
    ollama_num_ctx: int = 8192  # the default context (2048 tokens) is too small for the verify prompt
    llm_timeout_seconds: int = 90

    # --- embeddings + vector database ---
    embedding_provider: str = "fastembed"  # fastembed | hash
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache_dir: str = "./models"  # the model is downloaded once (~70 MB) and kept here
    qdrant_url: str = "http://localhost:6333"  # ":memory:" runs Qdrant inside the process (tests)
    collection_name: str = "knowledge_base"
    top_k: int = 4
    chunk_size: int = 700
    chunking: str = "heading"  # heading = split by headings first | fixed = fixed-size windows (for comparison)
    chunk_overlap: int = 100

    # --- files ---
    knowledge_base_dir: str = "./knowledge_base"
    reindex_on_start: bool = True  # rebuild the knowledge base from the files at every start
    prompts_dir: str = "./prompts"
    # override active prompt versions, e.g. "verify=v1,extract=v1" (used for experiments)
    prompt_versions: str = ""

    # --- guardrails ---
    max_text_chars: int = 6000
    min_confidence_verified: float = 0.75


@lru_cache
def get_settings() -> Settings:
    return Settings()
