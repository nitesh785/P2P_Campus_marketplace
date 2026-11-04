"""Smart Content Summarizer: upload a PDF/DOCX/PPTX/TXT, get a summary from Gemini (free tier)."""
import io
import os
from html import escape

import streamlit as st
from docx import Document
from fpdf import FPDF
from google import genai
from pptx import Presentation
from pypdf import PdfReader

if os.path.exists(".env"):  # load KEY=value lines; real environment variables win
    for line in open(".env", encoding="utf-8"):
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
try:  # Streamlit Cloud: key set under app Settings -> Secrets
    os.environ.setdefault("GEMINI_API_KEY", st.secrets["GEMINI_API_KEY"])
except Exception:  # no secrets file locally, or key not in it
    pass

# Tried in order; free-tier models are often busy (503) or rate limited (429). GEMINI_MODEL goes first if set.
MODELS = [os.getenv("GEMINI_MODEL")] + ["gemini-3.8-flash", "gemini-flash-latest", "gemini-flash-lite-latest", "gemma-4-31b-it"]
STYLES = {
    "Brief": "a short paragraph (4-6 sentences)",
    "Key points": "8-12 concise bullet points",
    "Detailed": "a detailed summary with a heading per main section",
}


def extract_text(name: str, data: bytes) -> str:
    ext = name.rsplit(".", 1)[-1].lower()
    f = io.BytesIO(data)
    if ext == "pdf":
        return "\n".join(page.extract_text() or "" for page in PdfReader(f).pages)
    if ext == "docx":
        return "\n".join(p.text for p in Document(f).paragraphs)
    if ext == "pptx":
        return "\n".join(
            shape.text_frame.text
            for slide in Presentation(f).slides
            for shape in slide.shapes
            if shape.has_text_frame
        )
    if ext in ("txt", "md"):
        return data.decode("utf-8", errors="ignore")
    raise ValueError(f"Unsupported file type: .{ext}")


def summarize(text: str, style: str) -> str:
    client = genai.Client()  # reads GEMINI_API_KEY from the environment
    prompt = f"Summarize the following document as {STYLES[style]}. Use only facts from the document. Output only the summary: no intro line, no closing remarks.\n\n{text}"
    for model in filter(None, MODELS):
        try:
            return client.models.generate_content(model=model, contents=prompt).text
        except genai.errors.APIError as e:
            if e.code not in (404, 429, 503) or model == MODELS[-1]:
                raise


def md_lines(md: str):
    """Split the summary's simple Markdown into (kind, text): 'h' heading, 'li' bullet, 'p' paragraph."""
    for line in md.splitlines():
        line = line.strip()
        if line.startswith("#"):
            yield "h", line.lstrip("#").strip().replace("**", "")
        elif line[:2] in ("- ", "* "):
            yield "li", line[2:]
        elif line:
            yield "p", line


def to_docx(md: str) -> bytes:
    doc = Document()
    for kind, text in md_lines(md):
        if kind == "h":
            doc.add_heading(text, level=2)
            continue
        para = doc.add_paragraph(style="List Bullet" if kind == "li" else None)
        for i, part in enumerate(text.split("**")):  # odd parts were between ** markers
            para.add_run(part).bold = i % 2 == 1
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ponytail: built-in PDF fonts are Latin-1 only, so other scripts (e.g. Hindi) become "?"; embed a TTF font if needed
PDF_SAFE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "•": "-", "…": "..."})


def to_pdf(md: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    for kind, text in md_lines(md):
        text = text.translate(PDF_SAFE).encode("latin-1", "replace").decode("latin-1")
        pdf.set_font("Helvetica", "B" if kind == "h" else "", 14 if kind == "h" else 11)
        pdf.multi_cell(0, 7, ("- " if kind == "li" else "") + text, markdown=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
    return bytes(pdf.output())


if __name__ == "__main__":  # `streamlit run app.py`; skipped when the test imports this file
    st.set_page_config(page_title="Smart Content Summarizer", page_icon=":material/article:")
    # Colors and fonts live in .streamlit/config.toml; this only adds layout and press/enter motion.
    st.html("""<style>
      :root { --ease-out: cubic-bezier(0.23, 1, 0.32, 1); }
      .block-container { max-width: 680px; padding-top: 4.5rem; }
      header[data-testid="stHeader"] { background: transparent; }
      h1 { font-size: 3rem !important; letter-spacing: -0.02em; line-height: 1.05 !important; }
      .eyebrow { font-size: 0.8rem; letter-spacing: 0.08em; text-transform: uppercase; opacity: 0.6; margin: 0; }
      .meta { font-size: 0.85rem; opacity: 0.65; font-variant-numeric: tabular-nums; }
      .stButton button, .stDownloadButton button { transition: transform 160ms var(--ease-out); }
      .stButton button:active, .stDownloadButton button:active { transform: scale(0.97); }
      .st-key-result { animation: enter 220ms var(--ease-out); }
      .st-key-result p, .st-key-result li { line-height: 1.7; }
      @keyframes enter { from { opacity: 0; transform: translateY(6px); } }
      @keyframes fade { from { opacity: 0; } }
      @media (prefers-reduced-motion: reduce) {
        .stButton button:active, .stDownloadButton button:active { transform: none; }
        .st-key-result { animation: fade 150ms ease; }
      }
    </style>""")

    st.html('<p class="eyebrow">Smart Content Summarizer</p>')
    st.title("Get the gist of any document")
    st.caption("PDF, Word, PowerPoint or plain text. The text is sent to Google Gemini, which writes the summary.")

    file = st.file_uploader("Document", type=["pdf", "docx", "pptx", "txt", "md"], label_visibility="collapsed")
    style = st.segmented_control("Length", list(STYLES), default="Key points") or "Key points"

    if st.button("Summarize", type="primary", disabled=not file, width="stretch"):
        try:
            text = extract_text(file.name, file.getvalue()).strip()
        except Exception as e:
            st.error(f"Couldn't read this file. Is it a valid {file.name.rsplit('.', 1)[-1].upper()}? ({e})")
            st.stop()
        if not text:
            st.warning("This file has no selectable text. Scanned PDFs (photos of pages) aren't supported yet.")
            st.stop()
        if not os.getenv("GEMINI_API_KEY"):
            st.error("No Gemini API key found. Locally: add GEMINI_API_KEY to .env. On Streamlit Cloud: "
                     "app Settings → Secrets. Free key: https://aistudio.google.com/apikey")
            st.stop()
        with st.spinner("Reading and summarizing…"):
            try:
                summary = summarize(text, style)
            except Exception as e:
                st.error(f"Gemini is busy or the free limit was reached. Try again in a minute. ({e})")
                st.stop()
        # Kept in session so changing the length or other reruns don't wipe the result
        st.session_state.result = dict(name=file.name, summary=summary, words=len(text.split()))

    result = st.session_state.get("result")
    if result and file and result["name"] == file.name:
        summary = result["summary"]
        st.html(f'<p class="meta">{escape(result["name"])} &middot; {result["words"]:,} words &rarr; '
                f'{len(summary.split()):,} words</p>')
        with st.container(border=True, key="result"):
            st.markdown(summary)
        base = f"{file.name.rsplit('.', 1)[0]}-summary"
        # on_click="ignore": downloading doesn't rerun the app
        pdf_col, word_col, md_col = st.columns(3)
        pdf_col.download_button("PDF", to_pdf(summary), f"{base}.pdf", "application/pdf",
                                icon=":material/download:", on_click="ignore", width="stretch")
        word_col.download_button("Word", to_docx(summary), f"{base}.docx",
                                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                 icon=":material/download:", on_click="ignore", width="stretch")
        md_col.download_button("Markdown", summary, f"{base}.md", "text/markdown",
                               icon=":material/download:", on_click="ignore", width="stretch")
