# DocQA: Document Q&A Assistant (RAG)

Upload your rental agreements (PDF, DOCX or TXT) and ask questions in plain English.
DocQA answers **only from your documents**, cites the **file, page and exact passage** for every
claim, and says *"I couldn't find the answer to that in your documents"* instead of guessing.

![Demo](docs/screenshots/demo.gif)

> **Stack:** FastAPI · Chroma · Claude (Anthropic API) · local ONNX embeddings · React + Vite + Tailwind ·
> JWT auth · Docker · GitHub Actions · Render + Vercel

---

## 1. Problem statement

Rental agreements are long and full of numbers that matter: deposit, lock-in, notice period,
escalation, who pays maintenance. People skim them and miss things. Asking a general chatbot
is risky because it may **make up** a plausible clause.

DocQA uses **retrieval-augmented generation (RAG)**. It first finds the relevant passages in *your*
documents, then asks Claude to answer using only those passages and to cite them. Every answer
can be checked in one click.

| | Generic chatbot | DocQA |
|---|---|---|
| Source of truth | Model's memory | Your uploaded files |
| Can you verify it? | No | Yes: file, page, exact passage |
| When it doesn't know | Often guesses | Says it couldn't find it |
| Privacy | n/a | Each user only ever searches their own files |

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Browser["React app (Vercel)"]
        UI[Chat UI + source viewer]
    end

    subgraph API["FastAPI (Render, Docker)"]
        AUTH[JWT auth + rate limiter]
        ING[Ingestion<br/>validate - extract - chunk]
        EMB[Embeddings<br/>all-MiniLM-L6-v2 ONNX]
        RET[Retriever<br/>vector top-12 + hybrid rerank to top-4]
        RAG[RAG pipeline<br/>rewrite follow-up, guard, prompt, cite]
        CACHE[(Answer + embedding<br/>TTL cache)]
    end

    SQL[(SQLite / Postgres<br/>users, documents, chats)]
    VDB[(Chroma<br/>chunk vectors + metadata)]
    CLAUDE[[Claude API]]

    UI -- "upload / ask (SSE stream)" --> AUTH
    AUTH --> ING --> EMB --> VDB
    ING --> SQL
    AUTH --> RAG
    RAG <--> CACHE
    RAG --> RET --> VDB
    RAG -- "sources + question" --> CLAUDE
    RAG --> SQL
```

**Ask flow** (`backend/app/services/rag.py`):

1. **Follow-up rewrite.** "When is *it* refunded?" becomes "When is the security deposit refunded?" (Claude Haiku).
2. **Answer cache.** Key = (user, document version, normalized question, settings). A hit returns in under 1 ms.
3. **Retrieve.** Embed the question, fetch 12 candidates from Chroma *filtered by `user_id`*, rerank with
   `0.7 × vector + 0.3 × keyword overlap`, keep the top 4.
4. **"I don't know" guard.** If the best similarity is under `MIN_SIMILARITY`, reply "not found" **without calling the LLM**.
5. **Generate.** Claude gets numbered `<source>` blocks and strict rules: use only the sources, cite like `[1]`,
   reply with the exact not-found sentence otherwise. Tokens stream to the browser over Server-Sent Events.
6. **Cite.** `[n]` markers are parsed and only the cited sources are returned and saved with the message.

---

## 3. Screenshots

| Login | Documents uploaded |
|---|---|
| ![login](docs/screenshots/01-login.png) | ![docs](docs/screenshots/02-documents-uploaded.png) |

| Answer with clickable citations + source panel | "Not in your documents" fallback |
|---|---|
| ![answer](docs/screenshots/03-answer-with-citations.png) | ![fallback](docs/screenshots/04-not-found-fallback.png) |

> The screenshots were captured automatically with Playwright in **offline demo mode**
> (`LLM_PROVIDER=extractive`), which quotes the best-matching sentence instead of calling Claude.
> With an API key, answers are written by Claude and can combine several passages.

---

## 4. Features

- **Upload**: PDF / DOCX (including tables) / TXT, drag and drop, 10 MB limit, checked by extension **and** magic bytes.
- **Chunking**: recursive paragraph → sentence → word splitting with overlap. Chunks never cross pages, so each has one page to cite.
- **Per-user isolation**: every vector carries `user_id`. Every query is filtered by it in one place (`vector_store.py`), and this is tested.
- **Hybrid retrieval**: vector search + keyword reranking + **contextual chunk headers** (the file name is embedded with each chunk).
- **Grounded answers**: citations `[n]` → file, page, passage; strict not-found fallback; prompt-injection rule for document text.
- **Streaming chat UI**: tokens appear live, a Stop button, a citation chip opens the exact passage in the source panel.
- **Conversation history**: chats are saved; follow-ups are rewritten into standalone questions.
- **Production basics**: JWT auth (bcrypt), sliding-window rate limits, one consistent JSON error format, CORS, health check.
- **Caching**: answer cache + query-embedding cache with automatic invalidation when documents change.

---

## 5. Run it locally

### Option A: Docker

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

Open http://localhost:5173 (app) and http://localhost:8000/docs (interactive API docs).

The example starts in offline demo mode (`LLM_PROVIDER=extractive`, `EMBEDDING_PROVIDER=hash`), so it needs no API key or model download. First-time installation still needs access to package registries.

To try hosted Claude, set `LLM_PROVIDER=anthropic` and supply `ANTHROPIC_API_KEY` in your local `.env`. To switch to local ONNX embeddings, set `EMBEDDING_PROVIDER=onnx`; the model is downloaded on first use unless you also set `DOCQA_PRELOAD_ONNX_MODEL=true` before the Docker build. After changing embedding providers, start with a fresh local collection or reingest the documents.

Local Compose ports are bound to loopback. For deployment, generate a unique `JWT_SECRET` of at least 32 characters. Do not commit `.env`.

### Option B: Without Docker (best for development)

**Backend** (Python 3.12+):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp ../.env.example .env            # PowerShell: Copy-Item ../.env.example .env
uvicorn app.main:app --reload      # http://localhost:8000/docs
```

**Frontend** (Node 20+), in a second terminal:

```bash
cd frontend
npm ci
cp .env.example .env               # VITE_API_URL=http://localhost:8000
npm run dev                        # http://localhost:5173
```

Try it with the sample leases in `backend/eval/sample_docs/`.

### Tests, lint and evaluation

```bash
cd backend
pytest                                   # 43 tests, offline, about 5 s
ruff check . && ruff format --check .
python -m eval.run_eval --llm extractive # offline evaluation (no key)
python -m eval.run_eval --llm anthropic  # real evaluation with Claude (uses your key)

cd ../frontend
npm run lint && npm run build
```

### Deploy

See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** (backend on Render, frontend on Vercel, about 15 minutes).

---

## 6. Project structure

```
docqa/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, routers, error handlers
│   │   ├── core/                   # config (.env), security (JWT, bcrypt), errors, rate limiter
│   │   ├── db/                     # SQLAlchemy engine + models (users, documents, conversations, messages)
│   │   ├── schemas/models.py       # Pydantic request/response models (the API contract)
│   │   ├── api/routes/             # auth.py, documents.py, chat.py (SSE streaming)
│   │   └── services/               # the RAG core:
│   │       ├── extraction.py       #   validate + extract PDF/DOCX/TXT into pages
│   │       ├── chunking.py         #   overlapping chunks + contextual headers
│   │       ├── embeddings.py       #   ONNX / Voyage / hash embedders
│   │       ├── vector_store.py     #   Chroma wrapper (user isolation lives here)
│   │       ├── retrieval.py        #   top-k + hybrid rerank + embedding cache
│   │       ├── prompts.py          #   system prompt, source formatting
│   │       ├── llm.py              #   Claude (streaming) + offline extractive answerer
│   │       ├── rag.py              #   the pipeline: rewrite, cache, retrieve, guard, generate, cite
│   │       ├── ingestion.py        #   upload pipeline
│   │       └── cache.py            #   TTL/LRU cache + per-user document versions
│   ├── tests/                      # chunking, extraction, retrieval, RAG, Claude (mocked), end-to-end API
│   ├── eval/                       # sample docs, 49 Q/A pairs, run_eval.py, results/
│   ├── Dockerfile
│   └── pyproject.toml              # ruff + pytest config
├── frontend/
│   ├── src/
│   │   ├── api/                    # typed API client + SSE stream reader
│   │   ├── context/AuthContext.tsx # login state
│   │   ├── pages/                  # AuthPage, ChatPage
│   │   └── components/             # DocumentPanel, ConversationList, MessageBubble, SourcePanel
│   ├── Dockerfile + nginx.conf
│   └── vercel.json
├── docs/                           # MILESTONES.md, DEPLOYMENT.md, EVALUATION.md, RESUME.md, screenshots
├── .github/workflows/ci.yml        # lint + tests + build + docker build
├── docker-compose.yml
├── render.yaml                     # Render blueprint
└── .env.example                    # every setting documented; real .env is git-ignored
```

---

## 7. Design decisions (and trade-offs)

| Decision | Why | Trade-off / what I'd do at scale |
|---|---|---|
| **Chroma (embedded)** for vectors, **SQLAlchemy** for everything else | Zero-setup, runs in the same container; SQL handles users and chats well | Single-node only. At scale: pgvector (one Postgres for both) or a managed vector DB |
| **One collection + mandatory `user_id` filter** | Simple, and every query goes through one function that is covered by a test | Collection-per-tenant gives harder isolation, but is more to manage |
| **Local ONNX embeddings** (all-MiniLM-L6-v2, 384-d) | Free, no extra API key, fast on CPU, works offline | Weaker than API embeddings; `EMBEDDING_PROVIDER=voyage` swaps them in one line |
| **Hybrid rerank** (vector + keyword overlap) | Small embedders miss exact tokens ("P-17", "lock-in"); eval: Hit@4 92.7% → 97.6% at 300-char chunks | A cross-encoder reranker would be stronger but adds about 100 MB and latency |
| **Contextual chunk headers** (embed `[file name] chunk`) | Page 2 of a lease never names the property; eval: **Hit@1 75.6% → 92.7%** | Slightly more tokens per embedding |
| **Character-based chunks, 800 / 150 overlap** | Predictable size; recursive splitting keeps sentences whole | 1500-char chunks scored higher on these *short* leases but send about 2× more context to Claude per question; 800 is the cost/quality middle ground |
| **Similarity guard before the LLM** | Clearly off-topic questions ("capital of France") never cost an API call | The threshold alone can't catch everything; the prompt's not-found rule handles the rest |
| **Claude must cite `[n]`; unknown → exact sentence** | Makes citations parseable and refusals detectable | Relies on instruction-following; checked by the eval set |
| **SSE over POST + fetch reader** | Streaming with an Authorization header (EventSource can't send one) | Slightly more client code than EventSource |
| **In-memory cache and rate limiter** | No Redis needed on a single instance | With several instances, move both to Redis (same interfaces) |
| **Offline `extractive` LLM + `hash` embedder** | Tests and CI run in seconds with no API keys; demo works without a key | Not a substitute for Claude's answer quality (see the eval) |

---

## 8. Evaluation results

**Dataset:** 3 fictional rental agreements (PDF with 3 pages, DOCX with a table, TXT with 2 pages), and
**49 hand-written questions**: 41 answerable and 8 unanswerable (e.g. *"What is the WiFi password?"*,
*"Can the cafe serve alcohol?"*). Each answerable question records the source file, an exact evidence
passage and the facts the answer must contain. The expected page is derived automatically from the documents.

**Metrics:**

- **Hit@1 / Hit@4 / MRR**: is the chunk containing the evidence ranked first / in the top 4 / how high?
- **Answer accuracy**: answerable questions contain the required facts; unanswerable ones are refused.
- **Citation accuracy**: a cited source has the right file, the evidence passage, and the right page.
- **Refusal accuracy / false refusals**: hallucination resistance vs. over-caution.

Results below were produced by `python -m eval.run_eval --llm extractive` (local ONNX embeddings,
offline extractive answerer, so **retrieval numbers are final; answer-quality numbers are an offline
baseline**). Run with `--llm anthropic` to get Claude's numbers and paste them in (see
[docs/EVALUATION.md](docs/EVALUATION.md)).

| Experiment | Chunks | Hit@1 | Hit@4 | MRR | Answer acc. | Citation acc. | Refusal acc. | Avg latency |
|---|---|---|---|---|---|---|---|---|
| chunk300, vector only | 40 | 73.2% | 92.7% | 0.817 | 71.4% | 85.7% | 62.5% | 48 ms |
| chunk300, hybrid | 40 | 80.5% | 97.6% | 0.890 | 77.6% | 84.2% | 62.5% | 57 ms |
| chunk800, vector only | 15 | 82.9% | 97.6% | 0.898 | 79.6% | 91.9% | 62.5% | 51 ms |
| chunk800, hybrid, **no** header | 15 | 75.6% | 97.6% | 0.858 | 81.6% | 89.5% | 62.5% | 51 ms |
| **chunk800, hybrid + header (default)** | 15 | **92.7%** | 97.6% | **0.947** | 79.6% | 91.9% | 62.5% | 53 ms |
| chunk1500, hybrid + header | 7 | 95.1% | 100% | 0.976 | 81.6% | 97.4% | 62.5% | 52 ms |

**Caching:** average latency per question went from **57 ms (cold) to 0.01 ms (cache hit)**, a 100% cache hit rate on
repeated questions. With Claude in the loop the cold path is seconds, so the absolute saving per repeat is much larger.

**What I learned:**

1. **Contextual chunk headers were the biggest win:** Hit@1 went from 75.6% to 92.7% (+17.1 points) with no extra infrastructure.
2. **Hybrid reranking matters most for small chunks:** Hit@4 went from 92.7% to 97.6% at 300 characters.
3. **Bigger chunks win on short documents but cost tokens.** I kept 800 as the default and documented why.
4. **The similarity threshold alone cannot detect unanswerable questions** (62.5% offline). "Landlord's phone number"
   is semantically close to the parties clause. Refusal has to come from the LLM's grounding prompt, and the Claude
   run measures exactly that.

Raw per-question answers: `backend/eval/results/answers_*.csv`.

---

## 9. Possible next steps

- OCR for scanned PDFs (Tesseract), and page-image highlighting in the source viewer
- Cross-encoder reranker; LLM-as-judge scoring in the eval
- pgvector + Redis for horizontal scaling; Alembic migrations; Google sign-in
- Per-user token budgets and usage dashboard

---

*All names, addresses and amounts in the sample documents are fictional.*
