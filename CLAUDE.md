# CLAUDE.md: Smart Content Summarizer

Shared context for Claude and the team. Committed to Git so it works on every teammate's device.
**Claude: when a teammate states a preference or makes a decision, update the matching section and add a Change Log entry.**

## Project

Upload a document (PDF, DOCX, PPTX, TXT) and get a summarized version of its content. Academic group project.

## Hard rules

1. **Zero cost.** Free tiers only, no service that needs a credit card.
2. **Never commit secrets.** `GEMINI_API_KEY` lives in the environment or `.env` (gitignored).

## Tech stack (decided)

| Layer | Choice |
| --- | --- |
| App | Python + Streamlit, single file `app.py` |
| Text extraction | pypdf, python-docx, python-pptx |
| Summarizing | Google Gemini free tier via `google-genai` (`MODELS` fallback list in `app.py`: one try per model, next model on 4xx/5xx busy/limit/timeout errors, 3 passes; results cached per text + length; 2.5 is closed to new keys) |

## UI

- Theme (colors, fonts Geist + Instrument Serif, light/dark) lives in `.streamlit/config.toml`; only layout and motion CSS sits in `app.py`.
- Motion follows the installed `emil-design-eng` skill: `--ease-out: cubic-bezier(0.23, 1, 0.32, 1)`, transform/opacity only, under 300 ms, `scale(0.97)` on press, a `prefers-reduced-motion` variant.
- No emoji or filler copy; UI text must match what the app really does.

## Decisions

| Date | Decision | Decided by |
| --- | --- | --- |
| 2026-11-04 | Campus Marketplace cancelled; files deleted, Git history kept in this repo | Owner |
| 2026-11-04 | New project: Smart Content Summarizer, Python + Gemini free tier | Owner |

## Open questions

- [ ] Hosting (Streamlit Community Cloud is free) and new GitHub repo or reuse the old one
- [ ] OCR for scanned PDFs
- [ ] Team members, roles, deadline

## Change log

| Date | Change |
| --- | --- |
| 2026-11-04 | Wiped Campus Marketplace; started Smart Content Summarizer (app.py, test_extract.py) |
| 2026-11-04 | Model fallback list; PDF/Word/Markdown downloads; UI redesign (theme config, serif title, segmented length, result card) |
| 2026-11-04 | Deployed on Streamlit Community Cloud from branch `summarizer` (key in app Secrets) |
| 2026-11-04 | Header nav (Summarize/About), logo `static/logo.svg`, staged loader with skeleton, result chips + stagger, About page, footer |
| 2026-12-04 | Fewer "Gemini busy" errors: fail-fast per model (SDK retries off), 10-model list reordered by a live probe (3.8-flash was hanging with 504), 3 passes with short waits, summary cache |
