"""
EduMinds AI – Learning Module: Document Processor
Accepts PDF bytes or plain text, chunks content (~800 chars, 100-char overlap),
stores in study_materials + document_chunks tables (created if missing).
"""
import os
import re
import sqlite3

# Reuse the existing DB path from database_manager
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))
import config

DB_PATH = config.DB_PATH
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100


# ── DB helpers ────────────────────────────────────────────────────────────────

def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_tables():
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS study_materials (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            username    TEXT DEFAULT '',
            filename    TEXT NOT NULL,
            raw_text    TEXT NOT NULL,
            char_count  INTEGER DEFAULT 0,
            chunk_count INTEGER DEFAULT 0,
            uploaded_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS document_chunks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            material_id INTEGER NOT NULL REFERENCES study_materials(id) ON DELETE CASCADE,
            session_id  TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            content     TEXT NOT NULL,
            char_start  INTEGER DEFAULT 0,
            char_end    INTEGER DEFAULT 0
        )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_dchunks_session ON document_chunks(session_id)")
    conn.commit()
    conn.close()


_ensure_tables()


def clear_session_chunks(session_id: str):
    """Delete all previous chunks and materials for a session before re-indexing."""
    conn = _get_conn()
    c = conn.cursor()
    # Get material IDs for this session
    c.execute("SELECT id FROM study_materials WHERE session_id=?", (session_id,))
    mat_ids = [r[0] for r in c.fetchall()]
    if mat_ids:
        placeholders = ",".join("?" * len(mat_ids))
        c.execute(f"DELETE FROM document_chunks WHERE material_id IN ({placeholders})", mat_ids)
        c.execute("DELETE FROM study_materials WHERE session_id=?", (session_id,))
    conn.commit()
    conn.close()



# ── Text extraction ───────────────────────────────────────────────────────────

def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    try:
        from pypdf import PdfReader
        import io
        reader = PdfReader(io.BytesIO(pdf_bytes))
        return "\n\n".join(p.extract_text() or "" for p in reader.pages)
    except Exception as e:
        print(f"[DocumentProcessor] PDF extraction error: {e}")
        return ""


def extract_text_from_docx(docx_bytes: bytes) -> str:
    """
    Extracts clean text from DOCX bytes using standard library (zipfile + xml.etree.ElementTree).
    Parses word/document.xml, extracting paragraph (w:p) text nodes (w:t) and table cells (w:tc).
    Returns clean plain text with paragraph breaks. Returns empty string on invalid/corrupted bytes.
    """
    try:
        import io
        import zipfile
        import xml.etree.ElementTree as ET

        # 1. Optional python-docx fast path if installed
        try:
            import docx
            doc = docx.Document(io.BytesIO(docx_bytes))
            lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        lines.append(" | ".join(cells))
            return "\n\n".join(lines)
        except ImportError:
            pass

        # 2. Built-in zero-dependency extraction via zipfile + XML
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            if "word/document.xml" not in zf.namelist():
                return ""
            xml_bytes = zf.read("word/document.xml")
            tree = ET.fromstring(xml_bytes)

            paragraphs = []
            for p in tree.iter():
                if p.tag.endswith("}p"):
                    texts = [node.text for node in p.iter() if node.tag.endswith("}t") and node.text]
                    joined = "".join(texts).strip()
                    if joined:
                        paragraphs.append(joined)
                elif p.tag.endswith("}tc") and not any(child.tag.endswith("}p") for child in p):
                    texts = [node.text for node in p.iter() if node.tag.endswith("}t") and node.text]
                    joined = "".join(texts).strip()
                    if joined:
                        paragraphs.append(joined)

            return "\n\n".join(paragraphs)
    except Exception as e:
        print(f"[DocumentProcessor] DOCX extraction error: {e}")
        return ""


# ── Chunking ──────────────────────────────────────────────────────────────────

def chunk_text(text: str, chunk_size: int = CHUNK_SIZE,
               overlap: int = CHUNK_OVERLAP) -> list[dict]:
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    chunks, start, idx = [], 0, 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            for sep in (". ", ".\n", "? ", "! ", "\n\n", "\n"):
                b = text.rfind(sep, start + chunk_size // 2, end)
                if b != -1:
                    end = b + len(sep)
                    break
        chunk = text[start:end].strip()
        if chunk:
            chunks.append({"index": idx, "content": chunk, "start": start, "end": end})
            idx += 1
        start = end - overlap if end < len(text) else len(text)
    return chunks


# ── Public API ────────────────────────────────────────────────────────────────

def chunk_document(session_id: str, filename: str, username: str = "",
                   text: str = None, pdf_bytes: bytes = None,
                   docx_bytes: bytes = None) -> dict:
    """
    Main entry point. Pass `text`, `pdf_bytes`, or `docx_bytes`.
    Returns { success, material_id, filename, char_count, chunk_count }
    """
    if pdf_bytes:
        text = extract_text_from_pdf(pdf_bytes)
    elif docx_bytes:
        text = extract_text_from_docx(docx_bytes)

    if not text or not text.strip():
        return {"success": False, "error": "No extractable text found."}

    chunks = chunk_text(text)
    if not chunks:
        return {"success": False, "error": "No extractable text found."}

    # Remove any previously indexed material for this session to avoid mixing contexts
    clear_session_chunks(session_id)

    conn = _get_conn()
    c = conn.cursor()
    c.execute("""INSERT INTO study_materials
                 (session_id, username, filename, raw_text, char_count, chunk_count)
                 VALUES (?,?,?,?,?,?)""",
              (session_id, username, filename, text, len(text), len(chunks)))
    mat_id = c.lastrowid
    c.executemany("""INSERT INTO document_chunks
                     (material_id, session_id, chunk_index, content, char_start, char_end)
                     VALUES (?,?,?,?,?,?)""",
                  [(mat_id, session_id, ch["index"], ch["content"],
                    ch["start"], ch["end"]) for ch in chunks])
    conn.commit()
    conn.close()

    return {
        "success": True,
        "material_id": mat_id,
        "filename": filename,
        "char_count": len(text),
        "chunk_count": len(chunks),
        "message": f"Indexed {len(chunks)} chunks from '{filename}'.",
    }


def get_chunks(session_id: str) -> list[dict]:
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""SELECT chunk_index, content FROM document_chunks
                 WHERE session_id=? ORDER BY chunk_index""", (session_id,))
    rows = [dict(r) for r in c.fetchall()]
    conn.close()
    return rows


def get_latest_material(session_id: str) -> dict | None:
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""SELECT * FROM study_materials WHERE session_id=?
                 ORDER BY uploaded_at DESC LIMIT 1""", (session_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def get_recent_materials_for_user(username: str, limit: int = 3) -> list[str]:
    conn = _get_conn()
    c = conn.cursor()
    c.execute("""SELECT DISTINCT filename FROM study_materials 
                 WHERE username=? AND filename != 'inline_text.txt'
                 ORDER BY uploaded_at DESC LIMIT ?""", (username, limit))
    rows = c.fetchall()
    conn.close()
    return [r['filename'] for r in rows]
