from app.rag import HashEmbedder, chunk_text


def test_chunks_keep_their_heading():
    text = "# Title\nintro\n\n## Validity\nIELTS results are valid for 2 years.\n\n## Other\nsomething"
    chunks = chunk_text(text, "x.md", size=700, overlap=50)
    assert [c["section"] for c in chunks] == ["Title", "Validity", "Other"]
    assert chunks[1]["text"].startswith("Validity")


def test_long_sections_are_split():
    body = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(10))
    chunks = chunk_text(f"## Long\n{body}", "x.md", size=400, overlap=50)
    assert len(chunks) > 3
    assert all(c["section"] == "Long" for c in chunks)


def test_hash_embeddings_are_normalized_and_similar_texts_are_close():
    emb = HashEmbedder()
    a, b, c = emb.embed(["IELTS minimum score", "minimum IELTS score", "passport expiry date"])
    dot = lambda x, y: sum(i * j for i, j in zip(x, y, strict=True))  # noqa: E731
    assert abs(dot(a, a) - 1) < 1e-6
    assert dot(a, b) > dot(a, c)


def test_ingest_and_search(kb):
    sources = {d["source"] for d in kb.list_documents()}
    assert {"language_requirements.md", "recognized_institutions.md"} <= sources
    hits = kb.search("minimum IELTS overall band score")
    assert hits[0]["source"] == "language_requirements.md"
    assert hits[0]["id"] == "S1"


def test_add_and_replace_document(kb):
    kb.add_document("extra.md", "# Extra rule\nThe portfolio must have at least 10 pages.")
    assert any(h["source"] == "extra.md" for h in kb.search("portfolio pages"))
    kb.add_document("extra.md", "# Extra rule\nChanged text.")
    assert [d["chunks"] for d in kb.list_documents() if d["source"] == "extra.md"] == [1]
    kb.delete_document("extra.md")
    assert all(d["source"] != "extra.md" for d in kb.list_documents())
