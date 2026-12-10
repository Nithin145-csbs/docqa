# DocQA: local document Q&A

This recovery build replaces the missing application source with a working offline demo. It does not restore the original Claude, embedding, account, chat history, streaming, or evaluation implementation. The old screenshots and deployment references are historical; nothing was deployed with this repair.

Upload a text PDF, DOCX, or UTF-8 TXT file and ask a specific question. The app searches for matching words, quotes one passage verbatim, and cites its filename and page when available. DOCX does not have a stable page number until rendered, so it cites the filename and passage only. If no passage meets the match threshold, it says so. This is simple keyword-based retrieval, not a general-purpose chatbot; reworded questions can miss correct passages or retrieve an imprecise one.

No API key is needed. Documents are held in memory, isolated by a random browser-session token, and lost on server restart. There are no permanent accounts; use this on localhost only. Uploads are limited to 10 MB and 10 documents per session. Scanned PDFs need OCR before upload.

## Run with Docker

Run `docker compose up --build` from the repository root, then open <http://localhost:5173>.

## Run without Docker

Start the backend with Python 3.11+:

```sh
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, from the repository root with Node 20+:

```sh
npm ci
npm run dev
```

Open the Vite URL (port 5173). If you need a different backend URL, set `VITE_API_URL` when starting Vite and set the backend’s `CORS_ORIGINS` to include your frontend origin. Local API status: <http://localhost:8000/api/health>.

## Try it

Create a TXT file with this line: `The security deposit is ₹15,000.` Upload it, then ask “How much is the security deposit?” Check the quoted answer and source. Ask “What is the WiFi password?” to check the no-answer behavior.

## Tests

From the repository root: `npm run lint` and `npm run build`.

From `backend`: install `requirements-dev.txt` and run `python -m unittest discover -s tests -v`. Tests use synthetic input and do not contact external services.
