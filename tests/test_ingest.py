from langchain_core.documents import Document

from src.rag.ingest import clean_text, detect_lang, load_directory, split_documents


def test_clean_text_joins_hyphenated_words():
    assert clean_text("micro-\nfinance  ok") == "microfinance ok"


def test_detect_lang():
    assert detect_lang("Le client et la banque signent les documents.") == "fr"
    assert detect_lang("The client and the bank sign the documents of the account.") == "en"


def test_split_adds_metadata():
    doc = Document(page_content="phrase. " * 300, metadata={"title": "t", "source": "t.md"})
    chunks = split_documents([doc], chunk_size=200, chunk_overlap=20)
    assert len(chunks) > 1
    assert all("chunk_id" in c.metadata and c.metadata["title"] == "t" for c in chunks)


def test_load_directory(tmp_path):
    (tmp_path / "guide_test.md").write_text("Contenu de test.", encoding="utf-8")
    (tmp_path / "ignore.xyz").write_text("non", encoding="utf-8")
    docs = load_directory(tmp_path)
    assert len(docs) == 1 and docs[0].metadata["title"] == "guide test"
