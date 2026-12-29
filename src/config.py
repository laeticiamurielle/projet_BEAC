"""Configuration centralisée, lue depuis les variables d'environnement (.env)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

Lang = Literal["fr", "en"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    default_lang: Lang = "fr"
    cors_origins: str = "http://localhost:5173"

    # LLM
    llm_provider: Literal["fake", "openai", "anthropic", "ollama"] = "fake"
    llm_model: str = ""
    llm_temperature: float = 0.1
    ollama_base_url: str = "http://localhost:11434"
    ollama_num_ctx: int = 4096  # trop petit, Ollama coupe le début du prompt, donc les règles

    # RAG
    vector_store: Literal["chroma", "memory"] = "chroma"
    chroma_dir: str = "data/chroma"
    embedding_provider: Literal["huggingface", "fake"] = "huggingface"
    embedding_model: str = "intfloat/multilingual-e5-small"
    rag_top_k: int = 4
    # Similarité minimale. Avec multilingual-e5-small, tout texte dépasse 0,75 : sur 36 questions
    # d'essai, les pertinentes étaient à 0,82 et plus, la plupart des hors sujet sous 0,81.
    # Ne s'applique pas aux questions dont les mots désignent un segment.
    # Nom différent de l'ancien RAG_MIN_SCORE=0.30, sans effet et resté dans les .env existants.
    rag_min_similarity: float = 0.81
    chunk_size: int = 900
    chunk_overlap: int = 150

    # Sources et mises à jour
    raw_dir: str = "data/raw"
    sources_file: str = "data/sources.yaml"
    frequent_questions_file: str = "data/questions_frequentes.yaml"
    sync_interval_hours: float = 0  # 0 = pas de synchro automatique dans l'API
    admin_token: str = ""  # requis pour POST /admin/sync ; vide = endpoint désactivé

    @property
    def manifest_path(self) -> str:
        return f"{self.chroma_dir}/manifest.json"

    # Voix
    asr_provider: Literal["whisper", "fake"] = "whisper"
    whisper_model: str = "small"
    tts_provider: Literal["edge", "fake"] = "edge"
    tts_voice_fr: str = "fr-FR-DeniseNeural"
    tts_voice_en: str = "en-NG-EzinneNeural"

    # Sessions
    history_max_turns: int = 6

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
