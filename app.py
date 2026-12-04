"""Smart Content Summarizer: upload a PDF/DOCX/PPTX/TXT, get a summary from Gemini (free tier)."""
import io
import os
import time
from html import escape

import httpx
import streamlit as st
from docx import Document
from fpdf import FPDF
from google import genai
from google.genai import types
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

# Tried in order; each free-tier model has its own quota and busy spells. GEMINI_MODEL goes first if set.
# Order from a probe on 2026-12-04 (fast and answering first); re-check with a quick "Say OK" loop if errors grow.
MODELS = [os.getenv("GEMINI_MODEL")] + [
    "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-3.8-flash", "gemini-flash-latest",
    "gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemma-4-26b-a4b-it", "gemma-4-31b-it",
]
STYLES = {
    "Brief": "a short paragraph (4-6 sentences)",
    "Key points": "up to 12 concise bullet points (fewer for short documents; never longer than the document)",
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


@st.cache_data(max_entries=200, show_spinner=False)  # same text + length again: no API call
def summarize(text: str, style: str) -> str:
    # attempts=1: a busy model fails in ~1 s instead of the SDK's 5 tries (~20 s); we move to the next model instead
    # timeout 90 s: a hung model (504 after ~30 s) is skipped, long documents still have time to finish
    client = genai.Client(http_options=types.HttpOptions(
        retry_options=types.HttpRetryOptions(attempts=1), timeout=90_000))
    prompt = f"Summarize the following document as {STYLES[style]}. Use only facts from the document. Output only the summary: no intro line, no closing remarks.\n\n{text}"
    models, error = list(dict.fromkeys(filter(None, MODELS))), None
    for wait in (0, 4, 10):  # up to 3 passes over the list; busy spikes usually clear within seconds
        time.sleep(wait)
        for model in list(models):
            try:
                return client.models.generate_content(model=model, contents=prompt).text
            except httpx.TimeoutException as e:
                error = e
            except genai.errors.APIError as e:
                if e.code not in (400, 404, 429, 500, 503, 504):
                    raise
                error = e
                if e.code in (400, 404):  # retired, or can't take this input: don't retry it
                    models.remove(model)
    raise error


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


HINTS = {"Brief": "One short paragraph", "Key points": "Up to 12 bullet points", "Detailed": "A section-by-section summary"}

# Colors and fonts live in .streamlit/config.toml. Custom HTML below uses currentColor so it follows light/dark.
CSS = """<style>
  :root { --ease-out: cubic-bezier(0.23, 1, 0.32, 1); --line: color-mix(in srgb, currentColor 13%, transparent); }
  .block-container { max-width: 720px; padding-top: 5rem; padding-bottom: 2rem; }
  header[data-testid="stHeader"] { background: transparent; }
  h1 { font-size: clamp(2.4rem, 7vw, 3.4rem) !important; letter-spacing: -0.02em; line-height: 1.04 !important; }
  h2 { letter-spacing: -0.01em; }
  .eyebrow { font-size: 0.75rem; letter-spacing: 0.1em; text-transform: uppercase; opacity: 0.55; margin: 0 0 -0.5rem; }
  .lede { font-size: 1.05rem; opacity: 0.72; max-width: 34rem; margin: 0; line-height: 1.6; }
  .muted { opacity: 0.6; font-size: 0.85rem; margin: 0; }
  .steps, .chips, .stages, .facts, .steps li, .chips li, .stages li, .facts dt, .facts dd { margin-left: 0 !important; padding-left: 0 !important; }

  /* Buttons: press feedback */
  .stButton button, .stDownloadButton button { transition: transform 160ms var(--ease-out); }
  .stButton button:active, .stDownloadButton button:active { transform: scale(0.97); }

  /* How it works (empty state) */
  .steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0; margin: 0.5rem 0 0; padding: 0; list-style: none;
           border-top: 1px solid var(--line); }
  .steps li { padding: 1rem 1rem 0 0; }
  .steps b { display: block; font-weight: 500; margin: 0.35rem 0 0.15rem; }
  .steps span { opacity: 0.6; font-size: 0.85rem; line-height: 1.5; display: block; }
  .steps i { font-style: normal; font-variant-numeric: tabular-nums; font-size: 0.75rem; opacity: 0.45; }
  @media (max-width: 560px) { .steps { grid-template-columns: 1fr; } .steps li { padding: 0.8rem 0 0; } }

  /* Loading: stage list + skeleton lines */
  .loader { border: 1px solid var(--line); border-radius: 0.75rem; padding: 1.25rem 1.25rem 1.4rem; }
  .stages { list-style: none; margin: 0 0 1.25rem; padding: 0; display: grid; gap: 0.55rem; font-size: 0.9rem; }
  .stages li { display: flex; align-items: center; gap: 0.6rem; opacity: 0.4; }
  .stages li[data-s="active"], .stages li[data-s="done"] { opacity: 1; }
  .stages li::before { content: ""; width: 0.9rem; height: 0.9rem; border-radius: 50%; border: 1.5px solid currentColor;
                       box-sizing: border-box; flex: none; }
  .stages li[data-s="active"]::before { border-right-color: transparent; animation: spin 700ms linear infinite; }
  .stages li[data-s="done"]::before { background: currentColor; box-shadow: inset 0 0 0 2.5px var(--bg, transparent); }
  .skel { display: grid; gap: 0.6rem; }
  .skel div { height: 0.7rem; border-radius: 99px; background: var(--line); position: relative; overflow: hidden; }
  .skel div::after { content: ""; position: absolute; inset: 0; transform: translateX(-100%);
                     background: linear-gradient(90deg, transparent, color-mix(in srgb, currentColor 9%, transparent), transparent);
                     animation: shimmer 1.2s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes shimmer { to { transform: translateX(100%); } }

  /* Result */
  .chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0; padding: 0; list-style: none; }
  .chips li { font-size: 0.78rem; padding: 0.2rem 0.6rem !important; border: 1px solid var(--line); border-radius: 99px;
              font-variant-numeric: tabular-nums; opacity: 0.8; }
  .st-key-result { animation: enter 220ms var(--ease-out) both; }
  .st-key-result p, .st-key-result li { line-height: 1.7; }
  .st-key-result li { animation: enter 220ms var(--ease-out) both; }
  .st-key-result li:nth-child(2) { animation-delay: 40ms; } .st-key-result li:nth-child(3) { animation-delay: 80ms; }
  .st-key-result li:nth-child(4) { animation-delay: 120ms; } .st-key-result li:nth-child(n+5) { animation-delay: 160ms; }
  @keyframes enter { from { opacity: 0; transform: translateY(6px); } }
  @keyframes fade { from { opacity: 0; } }

  /* About */
  .facts { display: grid; grid-template-columns: 9rem 1fr; gap: 0.7rem 1.5rem; margin: 0; font-size: 0.95rem; }
  .facts dt { opacity: 0.55; } .facts dd { margin: 0; line-height: 1.6; }
  @media (max-width: 560px) { .facts { grid-template-columns: 1fr; gap: 0.15rem; } .facts dd { margin-bottom: 0.7rem; } }

  /* Footer */
  .foot { margin-top: 4rem; padding-top: 1.25rem; border-top: 1px solid var(--line); display: flex; flex-wrap: wrap;
          justify-content: space-between; gap: 0.75rem; font-size: 0.82rem; }
  .foot p { margin: 0; opacity: 0.6; font-size: inherit; }
  .foot nav { display: flex; gap: 1.25rem; }
  .foot a { color: inherit !important; opacity: 0.6; text-decoration: none; transition: opacity 150ms ease; }
  @media (hover: hover) and (pointer: fine) { .foot a:hover { opacity: 1; } }

  @media (prefers-reduced-motion: reduce) {
    .stButton button:active, .stDownloadButton button:active { transform: none; }
    .st-key-result, .st-key-result li { animation: fade 150ms ease both; animation-delay: 0ms !important; }
    .stages li[data-s="active"]::before { animation: none; border-right-color: currentColor; opacity: 0.5; }
    .skel div::after { animation: none; }
  }
</style>"""

FOOTER = """<footer class="foot">
  <p>Smart Content Summarizer &middot; a student project, 2026</p>
  <nav><a href="/" target="_self">Summarize</a><a href="/about" target="_self">About</a>
  <a href="https://aistudio.google.com/" target="_blank" rel="noopener">Powered by Google Gemini</a></nav>
</footer>"""

STAGES = ["Reading the document", "Writing the summary", "Preparing downloads"]


def loader(active: int) -> str:
    items = "".join(
        f'<li data-s="{"done" if i < active else "active" if i == active else "todo"}">{s}</li>'
        for i, s in enumerate(STAGES)
    )
    bars = "".join(f'<div style="width:{w}%"></div>' for w in (92, 100, 84, 96, 60))
    return f'<div class="loader" role="status" aria-live="polite"><ul class="stages">{items}</ul><div class="skel">{bars}</div></div>'


def summarize_page():
    st.html('<p class="eyebrow">Smart Content Summarizer</p>')
    st.title("Get the gist of any document")
    st.html('<p class="lede">Drop in a PDF, Word file or slide deck and get a clear summary in seconds, '
            'ready to download as PDF, Word or Markdown.</p>')

    file = st.file_uploader("Document", type=["pdf", "docx", "pptx", "txt", "md"], label_visibility="collapsed")
    left, right = st.columns([3, 2], vertical_alignment="bottom")
    with left:
        style = st.segmented_control("Length", list(STYLES), default="Key points") or "Key points"
    right.html(f'<p class="muted" style="text-align:right">{HINTS[style]}</p>')
    go = st.button("Summarize", type="primary", disabled=not file, width="stretch", icon=":material/auto_awesome:")

    if go:
        status = st.empty()
        status.html(loader(0))
        try:
            text = extract_text(file.name, file.getvalue()).strip()
        except Exception as e:
            status.error(f"Couldn't read this file. Is it a valid {file.name.rsplit('.', 1)[-1].upper()}? ({e})")
            st.stop()
        if not text:
            status.warning("This file has no selectable text. Scanned PDFs (photos of pages) aren't supported yet.")
            st.stop()
        if not os.getenv("GEMINI_API_KEY"):
            status.error("No Gemini API key found. Locally: add GEMINI_API_KEY to .env. On Streamlit Cloud: "
                         "app Settings → Secrets. Free key: https://aistudio.google.com/apikey")
            st.stop()
        status.html(loader(1))
        try:
            summary = summarize(text, style)
        except Exception as e:
            status.error(f"Gemini is busy or the free limit was reached. Try again in a minute. ({e})")
            st.stop()
        status.html(loader(2))
        base = f"{file.name.rsplit('.', 1)[0]}-summary"
        # Kept in session so changing the length or other reruns don't wipe the result
        st.session_state.result = dict(name=file.name, base=base, summary=summary, words=len(text.split()),
                                       style=style, pdf=to_pdf(summary), docx=to_docx(summary))
        status.empty()

    result = st.session_state.get("result")
    if result and file and result["name"] == file.name:
        summary = result["summary"]
        out_words = len(summary.split())
        saved = max(0, round((result["words"] - out_words) / 230))  # ~230 words/min average reading speed
        chips = [escape(result["name"]), result["style"], f'{result["words"]:,} → {out_words:,} words']
        if saved:
            chips.append(f"~{saved} min of reading saved")
        st.html('<ul class="chips">' + "".join(f"<li>{c}</li>" for c in chips) + "</ul>")
        with st.container(border=True, key="result"):
            st.markdown(summary)
        st.html('<p class="muted">Download as</p>')
        # on_click="ignore": downloading doesn't rerun the app
        pdf_col, word_col, md_col = st.columns(3)
        pdf_col.download_button("PDF", result["pdf"], f'{result["base"]}.pdf', "application/pdf",
                                icon=":material/picture_as_pdf:", on_click="ignore", width="stretch")
        word_col.download_button("Word", result["docx"], f'{result["base"]}.docx',
                                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                 icon=":material/description:", on_click="ignore", width="stretch")
        md_col.download_button("Markdown", summary, f'{result["base"]}.md', "text/markdown",
                               icon=":material/code:", on_click="ignore", width="stretch")
    elif not go:
        st.html("""<ol class="steps">
          <li><i>01</i><b>Upload</b><span>PDF, DOCX, PPTX, TXT or MD. Text is pulled out of the file.</span></li>
          <li><i>02</i><b>Pick a length</b><span>A quick paragraph, key points, or a detailed walk-through.</span></li>
          <li><i>03</i><b>Download</b><span>Read it here, or save it as PDF, Word or Markdown.</span></li>
        </ol>""")


def about_page():
    st.html('<p class="eyebrow">About</p>')
    st.title("Less reading, same understanding")
    st.html('<p class="lede">Smart Content Summarizer turns long notes, reports and slide decks into short, '
            'faithful summaries, so you can decide what deserves a full read.</p>')
    st.header("How it works", divider="gray")
    st.html("""<dl class="facts">
      <dt>1. Extract</dt><dd>The app reads the text from your file: pages of a PDF, paragraphs of a Word file,
        text boxes of every slide.</dd>
      <dt>2. Summarize</dt><dd>That text goes to Google Gemini with an instruction to use only facts from the document.
        If one Gemini model is busy, the next one is tried automatically.</dd>
      <dt>3. Export</dt><dd>The summary is turned into PDF, Word and Markdown files right in the app.</dd>
    </dl>""")
    st.header("Privacy", divider="gray")
    st.html("""<dl class="facts">
      <dt>Your file</dt><dd>Used only while you summarize it. The app keeps no copy and has no database.</dd>
      <dt>Google Gemini</dt><dd>The extracted text is sent to Google to write the summary. On Gemini's free tier
        Google may use it to improve its products, so don't upload confidential documents.</dd>
    </dl>""")
    st.header("Good to know", divider="gray")
    st.html("""<dl class="facts">
      <dt>Scanned PDFs</dt><dd>Pages that are only photos have no text to read, so they can't be summarized yet.</dd>
      <dt>Busy times</dt><dd>The free Gemini tier is shared; if every model is busy, wait a minute and try again.</dd>
      <dt>PDF export</dt><dd>Uses built-in fonts that cover English and Western European letters; Word and
        Markdown downloads support every language.</dd>
      <dt>Built with</dt><dd>Python, Streamlit, Google Gemini, pypdf, python-docx, python-pptx and fpdf2.
        All free, no paid services.</dd>
    </dl>""")


if __name__ == "__main__":  # `streamlit run app.py`; skipped when the test imports this file
    st.set_page_config(page_title="Smart Content Summarizer", page_icon="static/logo.svg")
    st.html(CSS)
    st.logo("static/logo.svg", size="large")
    page = st.navigation([
        st.Page(summarize_page, title="Summarize", icon=":material/auto_awesome:", default=True),
        st.Page(about_page, title="About", icon=":material/info:", url_path="about"),
    ], position="top")
    page.run()
    st.html(FOOTER)
