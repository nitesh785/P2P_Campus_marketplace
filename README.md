# Smart Content Summarizer

Upload a document (PDF, DOCX, PPTX, TXT, MD) and get a summary: short paragraph, bullet points, or detailed.
Text is extracted locally; the summary comes from Google Gemini's free tier (no credit card).

## Run it

```
pip install -r requirements.txt
set GEMINI_API_KEY=your-key        # PowerShell: $env:GEMINI_API_KEY="your-key"
streamlit run app.py
```

Get a free key at https://aistudio.google.com/apikey. Never commit it.

## Test

```
python test_extract.py
```

## Limits

- Scanned PDFs (images only) have no text, so they can't be summarized yet.
- Free tier is rate limited; if a request fails, wait a minute and retry.
