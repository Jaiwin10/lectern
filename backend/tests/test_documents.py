import zipfile
from io import BytesIO

import pytest
from PIL import Image
from reportlab.pdfgen.canvas import Canvas

from app import documents, jobs, llm

PAGES = [
    "Chapter one is about the water cycle. Rain falls on mountains and runs into rivers, then to the sea, and evaporates again.",
    "Chapter two is about photosynthesis. Chloroplasts capture light energy, and the plant makes glucose from carbon dioxide and water.",
    "Chapter three is about volcanoes. Magma rises through cracks in the crust and erupts as lava, ash and gas.",
]


def pdf(pages=PAGES):
    out = BytesIO()
    c = Canvas(out)
    for text in pages:
        for i in range(0, len(text), 70):
            c.drawString(40, 780 - i // 70 * 16, text[i:i + 70])
        c.showPage()
    c.save()
    return out.getvalue()


def zipped(files):
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


@pytest.fixture
def meaning(monkeypatch):
    """Stand-in embeddings: 'sugar' means the same as glucose, 'mountain fire' the same as volcano."""
    topics = [("rain", "river", "wet"), ("glucose", "sugar", "chloroplast"), ("volcano", "lava", "mountain fire")]

    def embed(texts, query=False):
        return [[float(any(w in t.lower() for w in words)) for words in topics] + [0.01] * 765 for t in texts]
    monkeypatch.setattr(llm, "embed", embed)


def test_pdf_pages_keep_their_numbers(meaning):
    doc = documents.add("my_text book.pdf", pdf())
    assert (doc["title"], doc["pages"]) == ("my text book", 3)
    documents.index(None, doc["id"])
    hit = documents.search([doc["id"]], "How do chloroplasts make glucose?", 1)[0]
    assert hit["page"] == 2 and "carbon dioxide" in hit["text"]
    assert "photosynthesis" in documents.page_text(doc["id"], 2)


def test_meaning_finds_what_words_miss(meaning):
    doc = documents.add("b.pdf", pdf())
    assert documents.search([doc["id"]], "sugar", 1) == []  # not indexed yet, and the word isn't there
    documents.index(None, doc["id"])
    assert documents.search([doc["id"]], "sugar", 1)[0]["page"] == 2


def test_word_search_survives_an_embedding_outage(monkeypatch):
    def down(*a, **k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "embed", down)
    doc = documents.add("c.pdf", pdf())
    with pytest.raises(llm.LLMError):
        documents.index(None, doc["id"])
    assert documents.search([doc["id"]], "magma lava", 1)[0]["page"] == 3


def test_only_the_chosen_documents_are_searched(meaning):
    a, b = documents.add("a.pdf", pdf()), documents.add("b.pdf", pdf())
    assert {h["document_id"] for h in documents.search([a["id"]], "volcanoes", 5)} == {a["id"]}
    assert documents.search([], "volcanoes") == []
    documents.remove(b["id"])
    assert documents.search([b["id"]], "volcanoes") == []


def test_word_and_powerpoint():
    w = 'xmlns:w="http://w"'
    body = "".join(f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>" for t in PAGES)
    assert documents.read_pages("x.docx", zipped({"word/document.xml": f"<w:document {w}>{body}</w:document>"}))[0][1].count("Chapter") == 3
    slides = {f"ppt/slides/slide{n}.xml": f'<a:s xmlns:a="http://a"><a:p><a:r><a:t>{t}</a:t></a:r></a:p></a:s>' for n, t in ((10, PAGES[2]), (2, PAGES[1]))}
    assert [n for n, _ in documents.read_pages("x.pptx", zipped(slides))] == [2, 10]


def test_unusable_files_are_explained():
    scan = BytesIO()
    Image.new("RGB", (600, 800), "white").save(scan, "PDF")
    for name, data, words in [
        ("scan.pdf", scan.getvalue(), "pages are pictures"), ("x.exe", b"MZ", "Upload a PDF"),
        ("x.pdf", b"%PDF-1.4 nope", "couldn't be opened"), ("x.docx", b"PK nope", "couldn't be opened"), ("x.txt", b"hi", "No readable text"),
    ]:
        with pytest.raises(documents.DocumentError, match=words):
            documents.read_pages(name, data)


def test_split_keeps_all_words_and_size():
    text = "\n\n".join(PAGES * 20)
    pieces = documents.split(text)
    assert max(map(len, pieces)) <= documents.CHUNK + 1
    assert " ".join(pieces).split() == text.split()


def test_indexing_job_needs_no_lesson(meaning):
    import time
    doc = documents.add("d.pdf", pdf())
    job = jobs.submit("index_document", None, {"document_id": doc["id"]})
    for _ in range(100):
        if jobs.get(job["id"])["status"] == "done":
            break
        time.sleep(0.02)
    assert next(d for d in documents.listing() if d["id"] == doc["id"])["embedded_with"]


def test_every_use_of_pdfium_takes_the_lock():
    """PDFium crashes the whole process when two threads use it at once."""
    import ast
    from pathlib import Path

    import app

    for path in Path(app.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text())
        opens = lambda node: any(isinstance(n, ast.Attribute) and n.attr == "PdfDocument" for n in ast.walk(node))  # noqa: E731
        functions = [f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)]
        locked = [w for w in ast.walk(tree) if isinstance(w, ast.With) and "PDFIUM" in ast.dump(w.items[0])]
        called = {n.func.id for w in locked for n in ast.walk(w) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        for f in functions:
            if opens(f) and not any(opens(w) and w in list(ast.walk(f)) for w in locked):
                assert f.name in called, f"{path.name}: {f.name} opens a PDF without PDFIUM"


def test_reading_pdfs_in_several_threads(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    from app import documents, sheets
    from tests.quizdata import quiz

    pdf = sheets.build_pdf("Threads", quiz(id="abc123def456"), 2)
    want = documents._pdf(pdf)
    with ThreadPoolExecutor(4) as pool:
        assert all(got == want for got in pool.map(lambda _: documents._pdf(pdf), range(60)))


def test_a_half_indexed_file_is_searched_by_words_only(meaning, monkeypatch):
    doc = documents.add("d.pdf", pdf())
    monkeypatch.setattr(documents, "EMBED_AT_ONCE", 1)
    good, calls = llm.embed, []

    def one_page_then_down(texts, query=False):
        calls.append(texts)
        if len(calls) == 2:
            raise llm.LLMError("allowance")
        return good(texts, query)
    monkeypatch.setattr(llm, "embed", one_page_then_down)
    with pytest.raises(llm.LLMError):
        documents.index(None, doc["id"])
    assert documents.search([doc["id"]], "mountain fire") == [] or documents.search([doc["id"]], "mountain fire")[0]["page"] != 3
    assert len(calls) == 2  # no meaning search was attempted on half an index
    documents.index(None, doc["id"])  # goes on with the pages that are left
    assert len(calls) == 4 and documents.search([doc["id"]], "sugar", 1)[0]["page"] == 2


def test_stopped_indexing_is_continued_one_file_at_a_time(monkeypatch):
    from app.schema import documents as table
    with documents.db.write() as conn:
        conn.execute(table.delete())
        conn.execute(documents.jobs_table.delete())  # uploads in other tests may still be indexing
    first, second = documents.add("first.pdf", pdf()), documents.add("second.pdf", pdf())
    sent = []
    monkeypatch.setattr(jobs, "submit", lambda kind, lesson, args: sent.append(args["document_id"]))
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    assert documents.resume_indexing() == 1 and sent == [first["id"]]
    with documents.db.write() as conn:
        conn.execute(table.update().where(table.c.id == first["id"]).values(embedded_with="m"))
    documents.resume_indexing()
    assert sent[1:] == [second["id"]]
    assert documents.resume_indexing(documents.time.time() + 8 * 86_400) == 0  # gives up after a week
    monkeypatch.undo()
    with documents.db.write() as conn:  # one is already at work, so the next waits its turn
        conn.execute(documents.jobs_table.insert().values(id="busy", kind="index_document", args={"document_id": "x"}, status="running", created_at=documents.time.time()))
    monkeypatch.setattr(llm, "is_configured", lambda: True)
    assert documents.resume_indexing() == 0
    with documents.db.write() as conn:
        conn.execute(documents.jobs_table.delete().where(documents.jobs_table.c.id == "busy"))
