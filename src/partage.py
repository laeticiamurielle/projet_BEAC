"""Passerelle de partage : la seule partie de l'assistante visible par le lien temporaire.

Elle sert l'interface compilée et ne relaie que les appels dont celle-ci a besoin.
L'administration, la documentation de l'API et le serveur de développement restent sur ce PC.
Le contrôle de l'identité des visiteurs est fait avant, par le tunnel (voir scripts/partager.py).
"""

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

API_URL = "http://127.0.0.1:8000"
DIST = Path(__file__).resolve().parents[1] / "frontend/dist"
MAX_BODY_BYTES = 11 * 1024 * 1024  # l'API accepte 10 Mo d'audio
# Cloudflare coupe une requête restée 125 s sans réponse. Or une réponse vocale peut être plus
# longue sur un PC sans carte graphique : on envoie alors des espaces, sans effet avant du JSON.
HEARTBEAT_S = 20.0

ALLOWED = {
    "GET": re.compile(r"health|disclaimer|documents/[0-9a-f]{12}"),
    "POST": re.compile(r"chat|voice|tts"),
}
SLOW = {"chat", "voice"}  # réponses en JSON


def create_app(
    dist: Path = DIST,
    transport: httpx.AsyncBaseTransport | None = None,
    heartbeat_s: float = HEARTBEAT_S,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # trust_env : le proxy de Windows ne doit pas intercepter les appels locaux.
        async with httpx.AsyncClient(
            base_url=API_URL, transport=transport, timeout=None, trust_env=False
        ) as client:
            app.state.client = client
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.api_route("/api/{path:path}", methods=["GET", "POST"])
    async def relay(path: str, request: Request) -> Response:
        if not ALLOWED[request.method].fullmatch(path):
            raise HTTPException(404)
        body = bytearray()
        async for part in request.stream():
            body += part
            if len(body) > MAX_BODY_BYTES:
                raise HTTPException(413, "Fichier trop volumineux")

        content_type = request.headers.get("content-type")
        call = asyncio.create_task(
            app.state.client.request(
                request.method,
                f"/{path}",
                params=request.query_params,
                content=bytes(body),
                headers={"content-type": content_type} if content_type else {},
            )
        )
        await asyncio.wait({call}, timeout=heartbeat_s if path in SLOW else None)
        if call.done():
            try:
                return _copy(call.result())
            except httpx.HTTPError as e:
                raise HTTPException(502, "L'assistante ne répond pas") from e
        return StreamingResponse(_keep_alive(call, heartbeat_s), media_type="application/json")

    app.mount("/", StaticFiles(directory=dist, html=True))
    return app


def _copy(r: httpx.Response) -> Response:
    kept = ("content-type", "content-disposition")
    return Response(r.content, r.status_code, {k: r.headers[k] for k in kept if k in r.headers})


async def _keep_alive(call: asyncio.Task, heartbeat_s: float) -> AsyncIterator[bytes]:
    try:
        while not call.done():
            yield b" "
            await asyncio.wait({call}, timeout=heartbeat_s)
        # Le code 200 est déjà parti : une erreur coupe la connexion, l'interface l'affiche.
        yield call.result().raise_for_status().content
    finally:
        call.cancel()
