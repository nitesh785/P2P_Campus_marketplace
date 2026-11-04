"""Run: python test_extract.py  (checks text extraction, no API key needed)"""
import io

from docx import Document
from pptx import Presentation

from app import extract_text, to_docx, to_pdf

doc = Document()
doc.add_paragraph("hello docx")
buf = io.BytesIO()
doc.save(buf)
assert "hello docx" in extract_text("a.docx", buf.getvalue())

prs = Presentation()
slide = prs.slides.add_slide(prs.slide_layouts[1])
slide.shapes.title.text = "hello pptx"
buf = io.BytesIO()
prs.save(buf)
assert "hello pptx" in extract_text("a.PPTX", buf.getvalue())

assert extract_text("a.txt", b"hello txt") == "hello txt"
try:
    extract_text("a.exe", b"")
    raise AssertionError("should reject .exe")
except ValueError:
    pass

# Downloads: export a summary, then read it back with our own extractor
summary = "## Key points\n- **Bold** fact — “quoted”\nPlain paragraph."
for name, data in (("s.docx", to_docx(summary)), ("s.pdf", to_pdf(summary))):
    text = extract_text(name, data)
    assert "Key points" in text and "Bold" in text and "Plain paragraph" in text, (name, text)
    assert "**" not in text, (name, text)
print("ok")
