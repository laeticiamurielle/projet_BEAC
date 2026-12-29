"""API de l'assistant vocal d'éducation financière CEMAC.

Endpoints :
  GET  /health        état du service
  POST /chat          question texte -> réponse sourcée
  POST /voice         audio -> transcription -> réponse -> audio (+ minutage des mots)
  POST /tts           texte -> audio (utile pour relire une réponse)
  WS   /ws/chat       réponse texte, envoyée une fois vérifiée
  POST /admin/sync    mise à jour de l'index (en-tête X-Admin-Token requis)
"""

import asyncio
import base64
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from src.config import Lang, get_settings
from src.guardrails import DISCLAIMER, check_question, redact, refusal_message
from src.memory import SessionStore
from src.rag.chain import RagPipeline
from src.rag.embeddings import build_embeddings
from src.rag.frequent import load_topics
from src.rag.llm import build_llm
from src.rag.segments import Segment
from src.rag.sync import Manifest, SyncReport, run_full_sync
from src.rag.vectorstore import build_vectorstore
from src.schemas import ChatRequest, ChatResponse, VoiceResponse
from src.voice.asr import build_asr
from src.voice.tts import build_tts

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("assistant")

MAX_AUDIO_BYTES = 10 * 1024 * 1024


_sync_lock = asyncio.Lock()


async def run_sync() -> SyncReport:
    """Synchronise l'index (fichiers locaux + URL validées) sans bloquer l'API."""
    s = get_settings()
    async with _sync_lock:
        report = await run_in_threadpool(
            run_full_sync,
            app.state.rag.store,
            Path(s.raw_dir),
            Path(s.sources_file),
            Path(s.manifest_path),
            s.chunk_size,
            s.chunk_overlap,
            "e5" in s.embedding_model,
        )
    app.state.rag.lexical.refresh()
    log.info("Synchronisation : %s", report.summary())
    for e in report.errors:
        log.warning("Synchronisation : %s", e)
    return report


async def _periodic_sync(hours: float) -> None:
    while True:
        await asyncio.sleep(hours * 3600)
        try:
            await run_sync()
        except Exception:
            log.exception("Échec de la synchronisation planifiée")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    embeddings = build_embeddings(settings)
    store = build_vectorstore(settings, embeddings)
    app.state.rag = RagPipeline(
        store,
        build_llm(settings),
        top_k=settings.rag_top_k,
        min_score=settings.rag_min_similarity,
        topics=load_topics(Path(settings.frequent_questions_file)),
    )
    app.state.sessions = SessionStore(settings.history_max_turns)
    app.state.tts = build_tts(settings)
    app.state.asr = None  # Whisper est lourd : chargé au premier appel /voice
    log.info("Prêt (LLM=%s, store=%s)", settings.llm_provider, settings.vector_store)
    task = None
    if settings.sync_interval_hours > 0:
        task = asyncio.create_task(_periodic_sync(settings.sync_interval_hours))
    yield
    if task:
        task.cancel()


app = FastAPI(title="Assistant vocal CEMAC", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _get_asr():
    if app.state.asr is None:
        app.state.asr = build_asr(get_settings())
    return app.state.asr


async def _answer(
    question: str, lang: Lang, session_id: str | None, segment: str | None = None
) -> ChatResponse:
    sessions: SessionStore = app.state.sessions
    sid = sessions.get_or_create(session_id)
    log.info("question[%s] lang=%s: %s", sid[:8], lang, redact(question)[:200])

    refusal = check_question(question)
    if refusal:
        return ChatResponse(
            answer=refusal_message(refusal, lang), lang=lang, session_id=sid, refused=True
        )

    rag: RagPipeline = app.state.rag
    result = await rag.answer(question, lang, sessions.history(sid), segment)
    sessions.add(sid, question, result.answer)
    return ChatResponse(
        answer=result.answer,
        sources=result.sources,
        segments=result.segments,
        suggested_segment=result.suggested_segment,
        lang=lang,
        session_id=sid,
        grounded=result.grounded,
    )


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/disclaimer")
async def disclaimer(lang: Lang = "fr") -> dict:
    return {"text": DISCLAIMER[lang]}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    return await _answer(req.question, req.lang, req.session_id, req.segment)


@app.post("/voice", response_model=VoiceResponse)
async def voice(
    audio: UploadFile = File(...),
    lang: Lang = Form("fr"),
    session_id: str | None = Form(None),
    segment: Segment | None = Form(None),
) -> VoiceResponse:
    data = await audio.read()
    if not data:
        raise HTTPException(400, "Fichier audio vide")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio trop long")

    transcript, _detected = _get_asr().transcribe(data, lang)
    if not transcript:
        raise HTTPException(422, "Aucune parole détectée")

    resp = await _answer(transcript, lang, session_id, segment)
    audio_bytes, timings = await app.state.tts.synthesize(resp.answer, lang)
    return VoiceResponse(
        **resp.model_dump(),
        transcript=transcript,
        audio_base64=base64.b64encode(audio_bytes).decode() if audio_bytes else None,
        word_timings=timings,
    )


class TTSRequest(BaseModel):
    text: str
    lang: Lang = "fr"


@app.post("/tts")
async def tts(req: TTSRequest) -> Response:
    audio_bytes, _ = await app.state.tts.synthesize(req.text, req.lang)
    return Response(content=audio_bytes, media_type="audio/mpeg")


@app.get("/documents/{digest}")
async def document(digest: str) -> FileResponse:
    """Fichier officiel d'une source, pour vérifier une réponse. Seuls les fichiers indexés."""
    settings = get_settings()
    manifest = Manifest(Path(settings.manifest_path))
    for key, entry in manifest.entries.items():
        path = Path(settings.raw_dir) / key
        if entry["sha256"][:12] == digest and path.is_file():
            return FileResponse(path, filename=path.name, content_disposition_type="inline")
    raise HTTPException(404, "Document introuvable")


@app.post("/admin/sync")
async def admin_sync(x_admin_token: str | None = Header(None)) -> dict:
    token = get_settings().admin_token
    if not token:
        raise HTTPException(404, "Endpoint désactivé (ADMIN_TOKEN non défini)")
    if x_admin_token != token:
        raise HTTPException(401, "Jeton invalide")
    if _sync_lock.locked():
        raise HTTPException(409, "Synchronisation déjà en cours")
    report = await run_sync()
    return {
        "summary": report.summary(),
        "added": report.added,
        "updated": report.updated,
        "removed": report.removed,
        "errors": report.errors,
    }


@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket) -> None:
    """Protocole : le client envoie {question, lang, session_id}; le serveur répond
    {type: "sources"}, puis des {type: "token"}, puis {type: "done"}."""
    await ws.accept()
    sessions: SessionStore = app.state.sessions
    try:
        while True:
            req = ChatRequest(**(await ws.receive_json()))
            sid = sessions.get_or_create(req.session_id)
            refusal = check_question(req.question)
            if refusal:
                await ws.send_json({"type": "token", "text": refusal_message(refusal, req.lang)})
                await ws.send_json({"type": "done", "session_id": sid, "refused": True})
                continue
            full = []
            async for part in app.state.rag.stream(
                req.question, req.lang, sessions.history(sid), req.segment
            ):
                if isinstance(part, list):
                    await ws.send_json(
                        {"type": "sources", "sources": [s.model_dump() for s in part]}
                    )
                else:
                    full.append(part)
                    await ws.send_json({"type": "token", "text": part})
            sessions.add(sid, req.question, "".join(full))
            await ws.send_json({"type": "done", "session_id": sid})
    except WebSocketDisconnect:
        pass
