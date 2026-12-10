# Resume bullets

## Ready to use now (every number below comes from `eval/results/results_extractive_onnx.json`)

**DocQA: Document Q&A Assistant (RAG)** · Python, FastAPI, Claude API, Chroma, React, TypeScript, Docker · [live demo] · [GitHub]

- Built a full-stack retrieval-augmented Q&A app (FastAPI, Chroma, Claude API, React/TypeScript) that answers
  questions about uploaded PDF/DOCX/TXT files **only from their content**, with streamed answers, file/page/passage
  citations, a "not found" fallback, JWT auth, per-user data isolation and rate limiting.
- Built a **49-question evaluation harness** (retrieval Hit@k, MRR, answer, citation and refusal accuracy, latency)
  and used it to compare 6 chunking/retrieval configurations. **Contextual chunk headers raised top-1 retrieval
  accuracy from 75.6% to 92.7%** (MRR 0.858 → 0.947), and hybrid keyword reranking lifted Hit@4 from 92.7% to 97.6%.
- Added a version-invalidated answer/embedding cache that serves repeated questions in **under 1 ms vs. 57 ms
  cold** (100% hit rate on repeats). Shipped with 43 automated tests, GitHub Actions CI and Docker, deployed on Render + Vercel.

## After running `python -m eval.run_eval --llm anthropic`

Replace the second bullet with real Claude numbers from `results_anthropic_onnx.json`
(`answer_accuracy`, `citation_accuracy`, `refusal_accuracy`, `latency_avg_s` for `chunk800_hybrid`):

- Evaluated on a 49-question benchmark: **__% answer accuracy, __% citation accuracy, and __% correct refusals on
  unanswerable questions** at __ s average latency. Contextual chunk headers improved top-1 retrieval from 75.6% to 92.7%.

And make the cache bullet concrete: *"cut repeat-question latency from __ s to under 1 ms"* (`cold_avg_ms` / `warm_avg_ms`).

## Interview talking points

1. **Why RAG instead of fine-tuning?** The documents change per user and at upload time; RAG needs no training,
   and citations make answers verifiable.
2. **How do you stop hallucinations?** Two layers: a similarity guard that skips the LLM for clearly off-topic
   questions, plus a grounding prompt with an exact not-found sentence that code can detect. Measured with 8 unanswerable questions.
3. **A bug the eval caught:** asking about the Koramangala deposit returned the *Mumbai* deposit, because the page-2 chunk
   never mentions the property. Fix: embed the file name with each chunk (contextual header), giving +17 points Hit@1.
4. **How is user data isolated?** One choke point (`VectorStore.query`) always adds a `user_id` filter, covered by a test.
5. **What would you change at scale?** pgvector or a managed vector DB, Redis for cache and rate limits, a cross-encoder
   reranker, background ingestion queue, OCR.
