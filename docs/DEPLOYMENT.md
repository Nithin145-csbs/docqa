# Deployment: Render (backend) + Vercel (frontend)

Time: about 15 minutes. You need GitHub, Render, Vercel and Anthropic Console accounts.

```
Browser ──► Vercel (static React build) ──HTTPS──► Render (Docker: FastAPI + Chroma + SQLite on a disk) ──► Claude API
```

## 0. Push the repo to GitHub

```bash
cd docqa
git init && git add . && git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<you>/docqa.git
git push -u origin main
```

Check that `.env` is **not** in the commit (`git ls-files | grep .env` should only show `.env.example` files).

## 1. Backend on Render

**Option A, Blueprint (uses `render.yaml`):** Render dashboard → **New → Blueprint** → pick the repo → fill in
the two prompted secrets:

- `ANTHROPIC_API_KEY`: from console.anthropic.com
- `CORS_ORIGINS`: leave as `http://localhost:5173` for now; you'll update it in step 3

**Option B, manually:** **New → Web Service** → repo → Runtime **Docker**, Root Directory `backend`, then add env vars:

| Key | Value |
|---|---|
| `LLM_PROVIDER` | `anthropic` |
| `ANTHROPIC_API_KEY` | your key |
| `JWT_SECRET` | output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | `sqlite:////app/data/docqa.db` |
| `CHROMA_PATH` | `/app/data/chroma` |
| `CORS_ORIGINS` | your Vercel URL (step 3) |
| `ENVIRONMENT` | `production` |

Health check path: `/api/health`.

### Persistent storage (important)

SQLite and Chroma write to `/app/data`. On Render, the container filesystem is wiped on every deploy and restart.

- **Starter plan + Disk (recommended):** add a 1 GB disk mounted at `/app/data` (already in `render.yaml`). Data survives.
- **Free plan:** works for a demo, but users and documents disappear on redeploy and after the service
  sleeps (free services sleep after about 15 minutes idle; the first request then takes 30–60 s). Free instances
  have 512 MB RAM; the embedding model plus Chroma fits, but very large uploads may not.
  - To keep users and chats on the free plan, point `DATABASE_URL` at a free Postgres
    (Neon or Supabase, `postgresql+psycopg://...`; add `psycopg[binary]` to `requirements.txt`).
    Vectors would still reset, so this is a good reason to migrate to pgvector later.

When the deploy finishes, open `https://<your-service>.onrender.com/api/health`. It should return `{"status":"ok", ...}`.

## 2. Frontend on Vercel

Vercel → **Add New → Project** → import the repo:

- **Root Directory:** `frontend`
- **Framework preset:** Vite (build `npm run build`, output `dist`). `vercel.json` already handles SPA routing.
- **Environment variable:** `VITE_API_URL` = `https://<your-service>.onrender.com` (no trailing slash)

Deploy. You'll get `https://docqa-<you>.vercel.app`.

> `VITE_*` variables are baked in at **build** time. If you change `VITE_API_URL`, redeploy.

## 3. Connect them (CORS)

In Render, set `CORS_ORIGINS=https://docqa-<you>.vercel.app` (comma-separate several origins if needed)
and redeploy. Without this, the browser blocks requests with a CORS error in the console.

## 4. Smoke test

1. Open the Vercel URL → create an account.
2. Upload `backend/eval/sample_docs/lease_koramangala_bengaluru.pdf`.
3. Ask *"What is the security deposit and when is it refunded?"* → the answer streams, `[1]` opens page 2.
4. Ask *"What is the WiFi password?"* → "I couldn't find the answer to that in your documents."

## Troubleshooting

| Symptom | Fix |
|---|---|
| CORS error in browser console | `CORS_ORIGINS` must exactly match the Vercel origin (https, no trailing slash) |
| 401 on every request after a redeploy | `JWT_SECRET` changed, so log in again |
| Answers stream all at once | A proxy is buffering; the backend already sends `X-Accel-Buffering: no` |
| `ANTHROPIC_API_KEY is required` in logs | Set the key, or `LLM_PROVIDER=extractive` for a key-less demo |
| First request very slow | Free plan cold start; upgrade or ping `/api/health` periodically |
| Documents gone after deploy | No persistent disk (see above) |

## Cost notes

- Claude Sonnet: each question sends about 4 chunks × 800 chars ≈ 1k input tokens plus the answer. Repeated questions
  are served from the cache for free. Rate limit defaults: 20 questions/min per user.
- To cut cost further, set `ANTHROPIC_MODEL=claude-haiku-5-5` and re-run the eval to see the quality difference.
