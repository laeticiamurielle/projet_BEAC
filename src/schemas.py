"""Schémas d'entrée / sortie de l'API."""

from pydantic import BaseModel, Field

from src.config import Lang
from src.rag.segments import Segment


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    lang: Lang = "fr"
    session_id: str | None = None
    segment: Segment | None = Field(
        None, description="Impose le segment ; sinon il est déduit de la question"
    )


class Source(BaseModel):
    title: str
    url: str | None = None
    page: int | None = None
    article: str | None = Field(None, description="Numéro d'article, si le document en a")
    segment: str | None = None
    excerpt: str = Field(..., description="Passage officiel complet, tel qu'il est indexé")
    complete: bool = Field(False, description="True si le passage est l'article entier")
    document: str | None = Field(None, description="Empreinte, pour GET /documents/{document}")
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source] = []
    segments: list[str] = Field([], description="Segments consultés ; vide = toute la base")
    suggested_segment: str | None = Field(
        None, description="Segment plus adapté que celui imposé, d'après les mots de la question"
    )
    lang: Lang
    session_id: str
    grounded: bool = Field(
        True, description="False si aucune source assez pertinente n'a été trouvée"
    )
    refused: bool = Field(False, description="True si la question sort du périmètre")


class WordTiming(BaseModel):
    word: str
    offset_ms: int
    duration_ms: int


class VoiceResponse(ChatResponse):
    transcript: str
    audio_base64: str | None = None
    audio_mime: str = "audio/mpeg"
    word_timings: list[WordTiming] = []
