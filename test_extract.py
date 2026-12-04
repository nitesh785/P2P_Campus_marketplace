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

# Model fallback: busy (503), hung (504) and retired (404) models are skipped; no real API calls
import app
from google.genai import errors

calls = []


class FakeModels:
    def generate_content(self, model, contents):
        calls.append(model)
        code = {"busy": 503, "hung": 504, "gone": 404}.get(model)
        if code:
            raise errors.APIError(code, {"error": {"message": model}})
        return type("R", (), {"text": f"summary by {model}"})()


app.genai.Client = lambda **kw: type("C", (), {"models": FakeModels()})()
app.time.sleep = lambda s: None
app.MODELS = ["busy", "hung", "gone", "good"]
assert app.summarize("fallback text 1", "Brief") == "summary by good", calls

app.MODELS, calls[:] = ["gone", "busy"], []
try:
    app.summarize("fallback text 2", "Brief")
    raise AssertionError("should fail when every model is busy")
except errors.APIError as e:
    assert e.code == 503
assert calls == ["gone", "busy", "busy", "busy"], calls  # retired model tried once, busy one on each of 3 passes
print("ok")
