from pathlib import Path
import fitz
from docx import Document

SUPPORTED = {".pdf", ".docx", ".txt"}

def extract_text(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        doc = fitz.open(path)
        pages = [{"page": i, "text": p.get_text("text").strip()} for i, p in enumerate(doc, 1)]
        return "\n\n".join(p["text"] for p in pages), pages
    if suffix == ".docx":
        doc = Document(path)
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return text, [{"page": None, "text": text}]
    if suffix == ".txt":
        text = path.read_text(encoding="utf-8", errors="replace")
        return text, [{"page": None, "text": text}]
    raise ValueError(f"Unsupported file type: {suffix}")
