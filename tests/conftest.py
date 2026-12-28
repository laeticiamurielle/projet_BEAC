import os

import pytest
from fastapi.testclient import TestClient
from langchain_core.documents import Document

# Configuration hors-ligne : aucun modèle à télécharger, aucune clé API.
os.environ.update(
    LLM_PROVIDER="fake",
    VECTOR_STORE="memory",
    EMBEDDING_PROVIDER="fake",
    ASR_PROVIDER="fake",
    TTS_PROVIDER="fake",
    RAG_MIN_SIMILARITY="0.2",
)

# Textes de TEST uniquement : ils ne reproduisent aucun texte officiel.
TEST_DOCS = [
    Document(
        page_content="Pour ouvrir un compte bancaire, le client présente une pièce d'identité "
        "en cours de validité et un justificatif de domicile.",
        metadata={"title": "document test ouverture compte", "source": "test1.md"},
    ),
    Document(
        page_content="En cas de litige avec sa banque, le client adresse d'abord une "
        "réclamation écrite au service clientèle de l'établissement.",
        metadata={"title": "document test reclamation", "source": "test2.md"},
    ),
]


@pytest.fixture
def client():
    from app import app

    with TestClient(app) as c:
        app.state.rag.store.add_documents(TEST_DOCS)
        yield c
