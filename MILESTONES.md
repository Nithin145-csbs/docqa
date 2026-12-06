# Build guide: one milestone at a time

The repo is complete, but you'll learn far more (and your Git history will look like real work)
if you rebuild it milestone by milestone. For each milestone this guide gives you:

- **Goal**: what works at the end
- **Files**: what to read/write, in order
- **Key ideas**: the concepts behind the code, with examples
- **Verify**: commands that prove it works
- **Commit**: a suggested commit message

> Tip: start a fresh repo and copy files in as you reach each milestone. Read every file before
> you copy it; each one starts with a docstring that explains *why* it exists.

---

## Milestone 0: Skeleton, config, and a health check

**Goal:** `GET /api/health` returns `{"status": "ok"}`.

**Files:** `backend/requirements*.txt`, `backend/pyproject.toml`, `backend/app/core/config.py`,
`backend/app/core/errors.py`, `backend/app/main.py`, `.env.example`, `.gitignore`

**Key ideas**

- **Settings from the environment.** `Settings` (pydantic-settings) reads `CHUNK_SIZE=800` from `.env` or the
  environment and converts it to an `int`. Secrets like `ANTHROPIC_API_KEY` never appear in code.
- **One error format.** Every error becomes `{"error": {"code": ..., "message": ...}}`, so the frontend
  has one code path for showing errors.

**Verify**

```bash
cd backend && uvicorn app.main:app --reload
curl localhost:8000/api/health
```

**Commit:** `chore: FastAPI skeleton with env-based settings and error handling`

---

## Milestone 1: Upload, extraction, chunking

**Goal:** turn a PDF/DOCX/TXT into page-tagged, overlapping chunks.

**Files:** `services/extraction.py` → `services/chunking.py` → `tests/test_extraction.py`, `tests/test_chunking.py`

**Key ideas**

- **Validation in layers:** extension → size → *magic bytes* (a real PDF starts with `%PDF-`, a DOCX with
  `PK`), so renaming `virus.exe` to `lease.pdf` fails.
- **Pages matter for citations.** Extraction returns `[PageText(page=1, ...), PageText(page=2, ...)]`.
  DOCX/TXT have no fixed pages, so their page is `None` and the UI shows "Section N" instead.
- **Why overlap?** With `chunk_size=200, overlap=50`, the last ~50 characters of chunk 1 are repeated at
  the start of chunk 2, so a sentence cut at the boundary still appears whole in one chunk.
- **Recursive splitting:** paragraphs first, then sentences, then words, only as small as needed.

**Verify:** `pytest tests/test_extraction.py tests/test_chunking.py -v`

**Commit:** `feat: document validation, text extraction and overlapping chunking`

---

## Milestone 2: Embeddings, vector storage, user isolation, auth

**Goal:** register/login, upload a file, and its chunks are stored as vectors that only you can search.

**Files:** `core/security.py`, `db/session.py`, `db/models.py`, `schemas/models.py`, `services/embeddings.py`,
`services/vector_store.py`, `services/ingestion.py`, `api/deps.py`, `api/routes/auth.py`, `api/routes/documents.py`

**Key ideas**

- **Embeddings:** text → 384 numbers. Similar meaning → nearby vectors.
  `"How much is the deposit?"` lands near `"Security deposit: Rs. 1,60,000"`.
- **Two databases, two jobs:** SQL (users, documents, chats) and Chroma (vectors + metadata). The
  `Document.id` links them: Chroma ids look like `"7-3"` = document 7, chunk 3.
- **Isolation:** every chunk is stored with `user_id`, and `VectorStore.query()` *always* filters by it.
  Routes never touch Chroma directly, so there is one place to get right.
- **JWT auth:** login returns a signed token `{"sub": "42", "exp": ...}`. The browser sends
  `Authorization: Bearer <token>`, and `get_current_user` verifies the signature, so no session table is needed.
- **Passwords:** stored only as bcrypt hashes. Login gives the same message for an unknown email and a wrong password.

**Verify:** open http://localhost:8000/docs, register, click **Authorize**, upload `eval/sample_docs/*.pdf`.

**Commit:** `feat: JWT auth, ingestion pipeline, Chroma storage with per-user isolation`

---

## Milestone 3: Retrieval (top-k + reranking)

**Goal:** given a question, return the 4 most relevant chunks of *your* documents.

**Files:** `services/retrieval.py`, `tests/test_retrieval.py` (note `test_user_isolation`)

**Key ideas**

- **Two-stage retrieval:** fetch 12 candidates by vector similarity, then re-score them with
  `0.7 × vector + 0.3 × keyword_overlap` and keep 4.
- **Example:** for *"What is the lock-in period?"* the "notice period" chunk can win on vectors alone (0.55 vs 0.52),
  but keyword overlap (0.0 vs 1.0) puts the lock-in chunk first. That case is a unit test.
- **Contextual header** (`chunking.with_header`): we embed `"[lease koramangala bengaluru] 6. Security Deposit..."`
  so a page-2 chunk "knows" which property it belongs to.

**Verify:** `pytest tests/test_retrieval.py -v`

**Commit:** `feat: top-k retrieval with hybrid keyword reranking`

---

## Milestone 4: Answers with citations + "I don't know"

**Goal:** `POST /api/chat` returns a cited answer, or the not-found sentence.

**Files:** `services/prompts.py` → `services/llm.py` → `services/rag.py` → `api/routes/chat.py` (the `/chat` endpoint),
`tests/test_rag.py`, `tests/test_anthropic_llm.py`

**Key ideas**

- **Grounding prompt:** sources are numbered `<source id="1" file="..." page="2">`. Claude must cite `[1]`, and
  if the answer isn't there it must reply with *exactly* `NOT_FOUND_MESSAGE`, which we can detect in code.
- **Two refusal layers:** (1) if the best similarity is below `MIN_SIMILARITY` we don't call Claude at all;
  (2) otherwise the prompt rule handles subtler cases.
- **Citation parsing:** `"Rent is Rs. 32,000 [1][3]"` → `[1, 3]` → only those sources are returned.
- **Testing without a key:** `ExtractiveLLM` stands in for Claude in tests, and `test_anthropic_llm.py` runs the
  real Claude code against a fake HTTP server.

**Verify:** `pytest tests/test_rag.py tests/test_anthropic_llm.py -v`, then ask a real question in `/docs` with your key.

**Commit:** `feat: grounded answer generation with citations and not-found fallback`

---

## Milestone 5: Streaming chat UI + source viewer

**Goal:** React app where answers stream in word by word and `[1]` opens the passage.

**Files (frontend):** `package.json`, `vite.config.ts`, `tailwind.config.js`, `src/api/types.ts`, `src/api/client.ts`,
`src/context/AuthContext.tsx`, `src/pages/AuthPage.tsx`, `src/components/*`, `src/pages/ChatPage.tsx`
**Backend:** the `/chat/stream` endpoint in `api/routes/chat.py`

**Key ideas**

- **Server-Sent Events:** the response is a stream of `data: {...}\n\n` lines:
  `meta` → `status` → `sources` → many `token`s → `done`.
- **Why not `EventSource`?** It only does GET and can't send `Authorization`, so `streamChat()` reads
  `fetch().body` manually and splits on blank lines.
- **State update while streaming:** `patchLast()` replaces the last message with a copy plus the new token.
  React state must be replaced, not mutated.

**Verify:** `npm run dev`, upload the sample docs, click an example question, then click a citation chip.

**Commit:** `feat: React chat UI with SSE streaming and source viewer`

---

## Milestone 6: Conversation history + follow-ups

**Goal:** chats are saved, and *"When is it refunded?"* works after a deposit question.

**Files:** `db/models.py` (`Conversation`, `Message`), `_start_turn` / `_save_answer` in `api/routes/chat.py`,
`rewrite_query` in `services/llm.py`, `components/ConversationList.tsx`

**Key ideas**

- **Query rewriting:** retrieval needs a standalone question. Claude Haiku rewrites
  `"When is it refunded?"` + history → `"When is the security deposit refunded?"`.
- **History in the prompt:** the last 4 messages are sent so Claude can resolve references in its answer too.
- **Streaming + DB sessions:** the answer is saved with a *new* session because the request's session may be
  closed once streaming starts.

**Verify:** `pytest tests/test_rag.py::test_follow_up_question_uses_history`, then try a follow-up in the UI.

**Commit:** `feat: persistent conversations and follow-up question rewriting`

---

## Milestone 7: Rate limiting, validation, error handling

**Goal:** abuse and bad input are handled gracefully.

**Files:** `core/rate_limit.py`, validation in `services/extraction.py`, `tests/test_api_e2e.py`

**Key ideas**

- **Sliding window:** keep the timestamps of each user's recent requests; if 20 are within the last 60 s, return
  **429** with a `Retry-After` header.
- **Read uploads with a cap:** `file.read(max_bytes + 1)`, so a 2 GB upload can't fill memory.
- **Status codes:** 401 not logged in, 404 not yours (we never reveal that another user's document exists),
  409 email taken, 413 too large, 422 invalid input, 429 slow down.

**Verify:** `pytest -v` (all 43 tests), `ruff check .`

**Commit:** `feat: rate limiting, upload validation and consistent error responses`

---

## Milestone 8: Tests, CI, Docker

**Files:** `tests/conftest.py`, `.github/workflows/ci.yml`, `backend/Dockerfile`, `frontend/Dockerfile`,
`frontend/nginx.conf`, `docker-compose.yml`

**Key ideas**

- `conftest.py` sets env vars **before** importing the app: in-memory SQLite + Chroma, hash embedder, extractive
  LLM. Tests are fast, offline and deterministic.
- CI runs lint + tests + frontend build on every push, then checks the Docker images build.
- The backend image downloads the embedding model at **build** time and runs as a non-root user.

**Verify:** `docker compose up --build`, then push to GitHub and watch the Actions tab go green.

**Commit:** `ci: GitHub Actions, Dockerfiles and docker-compose`

---

## Milestone 9: Evaluation + caching

**Files:** `eval/generate_sample_docs.py`, `eval/qa_pairs.json`, `eval/run_eval.py`, `services/cache.py`

**Key ideas**

- **Build the test set before tuning.** 49 questions, each with expected evidence. Without it, "better" is a guess.
- **Measure retrieval and generation separately.** Hit@k/MRR tell you whether the right chunk was found;
  answer/citation accuracy tell you whether the LLM used it correctly.
- **Cache invalidation via versions:** the cache key includes a per-user document version that increments on
  upload/delete, so stale answers are never served.

**Verify:** `python -m eval.run_eval --llm anthropic`, then copy the table into README and `docs/RESUME.md`.

**Commit:** `feat: evaluation harness, chunking experiments and answer cache`

---

## Milestone 10: Deploy

Follow [DEPLOYMENT.md](DEPLOYMENT.md). Then add the live URL to the top of the README and to your resume.
