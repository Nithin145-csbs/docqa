"""Evaluate the RAG pipeline on eval/qa_pairs.json.

Usage (from backend/):
    # Offline (no API key): local ONNX embeddings + extractive answerer
    python -m eval.run_eval --llm extractive

    # The real thing: Claude answers (needs ANTHROPIC_API_KEY in env or .env)
    python -m eval.run_eval --llm anthropic

Metrics (per experiment):
  retrieval_hit_rate  answerable Qs where a retrieved chunk (top-k) contains the evidence passage
  retrieval_hit1/mrr  ...where it is ranked FIRST / mean reciprocal rank of the evidence chunk
  answer_accuracy     answerable: required facts present; unanswerable: correctly said "not found"
  citation_accuracy   answered Qs whose citations include the right file + passage (+ page for PDFs/TXT pages)
  refusal_accuracy    unanswerable Qs correctly refused (no hallucination)
  false_refusal_rate  answerable Qs wrongly refused
  latency             average / p50 / p95 seconds per question, caches OFF

Then a cache benchmark: same questions twice with caching ON (cold pass vs warm pass).

Each experiment ingests the documents under its own user id, so the per-user
isolation keeps experiments from seeing each other's chunks.
"""

import argparse
import asyncio
import csv
import json
import os
import statistics
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

HERE = Path(__file__).parent


def _configure_env(args: argparse.Namespace) -> None:
    # Must run before importing `app`, because settings are read at import time.
    os.environ.setdefault("DATABASE_URL", "sqlite://")
    os.environ["CHROMA_PATH"] = ""  # in-memory: every run starts clean
    os.environ["EMBEDDING_PROVIDER"] = args.embedding
    os.environ["LLM_PROVIDER"] = args.llm
    os.environ["MIN_SIMILARITY"] = str(args.min_similarity)


@dataclass(frozen=True)
class Experiment:
    name: str
    chunk_size: int
    overlap: int
    top_k: int
    rerank: bool
    doc_header: bool = True  # embed "[file name] chunk" (contextual chunk header)


EXPERIMENTS = [
    Experiment("chunk300_vector", 300, 50, 4, False),
    Experiment("chunk300_hybrid", 300, 50, 4, True),
    Experiment("chunk800_vector", 800, 150, 4, False),
    Experiment("chunk800_hybrid_noheader", 800, 150, 4, True, doc_header=False),
    Experiment("chunk800_hybrid", 800, 150, 4, True),
    Experiment("chunk1500_hybrid", 1500, 200, 4, True),
]


def norm(text: str) -> str:
    return " ".join(text.lower().replace(",", "").split())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", choices=["extractive", "anthropic"], default="extractive")
    parser.add_argument("--embedding", choices=["onnx", "hash", "voyage"], default="onnx")
    parser.add_argument("--min-similarity", type=float, default=0.2)
    parser.add_argument("--only", nargs="*", help="run only these experiment names")
    parser.add_argument("--cache-experiment", default="chunk800_hybrid")
    parser.add_argument("--limit", type=int, default=0, help="use only the first N questions (quick runs)")
    parser.add_argument("--out", default=str(HERE / "results"))
    args = parser.parse_args()
    _configure_env(args)

    sys.path.insert(0, str(HERE.parent))
    from app.services import rag, retrieval
    from app.services.chunking import chunk_pages, with_header
    from app.services.embeddings import get_embedder
    from app.services.extraction import extract_text
    from app.services.llm import get_llm
    from app.services.retrieval import RetrievalConfig
    from app.services.vector_store import get_vector_store

    qa = json.loads((HERE / "qa_pairs.json").read_text())
    if args.limit:
        qa = qa[: args.limit]
    docs = {p.name: extract_text(p.name, p.read_bytes()) for p in sorted((HERE / "sample_docs").iterdir())}

    # Where is each evidence passage? (file, page) - derived from the documents, not typed by hand.
    for q in qa:
        q["expected_page"] = None
        if q["answerable"]:
            pages = docs[q["source_file"]]
            match = [p.page for p in pages if norm(q["evidence"]) in norm(p.text)]
            if not match:
                raise SystemExit(f"{q['id']}: evidence not found in {q['source_file']}: {q['evidence']!r}")
            q["expected_page"] = match[0]

    embedder, store, llm = get_embedder(), get_vector_store(), get_llm()

    def ingest(user_id: int, exp: Experiment) -> int:
        n = 0
        for doc_id, (name, pages) in enumerate(docs.items(), start=user_id * 100):
            chunks = chunk_pages(pages, exp.chunk_size, exp.overlap)
            vecs = embedder.embed([with_header(name, c.text) if exp.doc_header else c.text for c in chunks])
            store.add_chunks(user_id=user_id, document_id=doc_id, filename=name, chunks=chunks, embeddings=vecs)
            n += len(chunks)
        return n

    def has_evidence(source: dict, q: dict, check_page: bool) -> bool:
        if source["filename"] != q["source_file"] or norm(q["evidence"]) not in norm(source["text"]):
            return False
        return not (check_page and q["expected_page"] is not None and source["page"] != q["expected_page"])

    async def ask(pipe, user_id: int, question: str) -> tuple[dict, list[dict], float]:
        retrieved: list[dict] = []
        final: dict = {}
        t0 = time.perf_counter()
        async for event in pipe.stream(user_id, question):
            if event["type"] == "sources":
                retrieved = event["sources"]
            elif event["type"] == "done":
                final = event
        return final, retrieved, time.perf_counter() - t0

    async def run_experiment(user_id: int, exp: Experiment) -> tuple[dict, list[dict]]:
        n_chunks = ingest(user_id, exp)
        cfg = RetrievalConfig(top_k=exp.top_k, fetch_k=12, rerank=exp.rerank, alpha=0.7, doc_header=exp.doc_header)
        pipe = rag.RagPipeline(llm=llm, config=cfg)
        pipe.cache_enabled = False
        retrieval.clear_embedding_cache()
        rows = []
        for q in qa:
            final, retrieved, secs = await ask(pipe, user_id, q["question"])
            answer = final["answer"]
            row = {
                "id": q["id"],
                "question": q["question"],
                "answerable": q["answerable"],
                "answer": answer,
                "found": final["found"],
                "latency_s": round(secs, 3),
            }
            if q["answerable"]:
                ranks = [i for i, s in enumerate(retrieved, start=1) if has_evidence(s, q, False)]
                row["retrieval_hit"] = bool(ranks)
                row["retrieval_rank"] = ranks[0] if ranks else None
                facts_ok = all(any(norm(opt) in norm(answer) for opt in group) for group in q["must_include"])
                row["correct"] = final["found"] and facts_ok
                row["citation_correct"] = final["found"] and any(has_evidence(s, q, True) for s in final["sources"])
            else:
                row["correct"] = not final["found"]
            rows.append(row)
            print(f"  [{exp.name}] {q['id']} {'OK ' if row['correct'] else 'BAD'} {secs:5.2f}s  {answer[:70]!r}")

        ans = [r for r in rows if r["answerable"]]
        una = [r for r in rows if not r["answerable"]]
        answered = [r for r in ans if r["found"]]
        lat = sorted(r["latency_s"] for r in rows)
        summary = {
            **asdict(exp),
            "num_chunks": n_chunks,
            "questions": len(rows),
            "retrieval_hit_rate": sum(r["retrieval_hit"] for r in ans) / max(len(ans), 1),
            "retrieval_hit1_rate": sum(r["retrieval_rank"] == 1 for r in ans) / max(len(ans), 1),
            # MRR: 1.0 if the right chunk is ranked 1st, 0.5 if 2nd, ... 0 if not retrieved
            "retrieval_mrr": sum(1 / r["retrieval_rank"] for r in ans if r["retrieval_rank"]) / max(len(ans), 1),
            "answer_accuracy": sum(r["correct"] for r in rows) / len(rows),
            "answerable_accuracy": sum(r["correct"] for r in ans) / max(len(ans), 1),
            "citation_accuracy": sum(r["citation_correct"] for r in answered) / max(len(answered), 1),
            "refusal_accuracy": sum(r["correct"] for r in una) / max(len(una), 1),
            "false_refusal_rate": sum(not r["found"] for r in ans) / max(len(ans), 1),
            "latency_avg_s": statistics.mean(lat),
            "latency_p50_s": lat[len(lat) // 2],
            "latency_p95_s": lat[min(len(lat) - 1, int(len(lat) * 0.95))],
        }
        return summary, rows

    async def cache_benchmark(user_id: int, exp: Experiment) -> dict:
        ingest(user_id, exp)
        cfg = RetrievalConfig(top_k=exp.top_k, fetch_k=12, rerank=exp.rerank, alpha=0.7, doc_header=exp.doc_header)
        pipe = rag.RagPipeline(llm=llm, config=cfg)
        pipe.cache_enabled = True
        rag.answer_cache.clear()
        retrieval.clear_embedding_cache()
        passes = []
        for _ in range(2):
            times = []
            for q in qa:
                final, _, secs = await ask(pipe, user_id, q["question"])
                times.append(secs)
            passes.append(times)
        cold, warm = statistics.mean(passes[0]), statistics.mean(passes[1])
        return {
            "experiment": exp.name,
            "cold_avg_ms": cold * 1000,
            "warm_avg_ms": warm * 1000,
            "speedup_x": cold / warm if warm else float("inf"),
            "latency_reduction_pct": (1 - warm / cold) * 100 if cold else 0.0,
            "cache_hit_rate_warm_pass": rag.answer_cache.hits / len(qa),
        }

    exps = [e for e in EXPERIMENTS if not args.only or e.name in args.only]
    summaries, all_rows = [], {}
    for i, exp in enumerate(exps, start=1):
        print(f"\n=== {exp.name} ===")
        summary, rows = asyncio.run(run_experiment(i, exp))
        summaries.append(summary)
        all_rows[exp.name] = rows

    cache_exp = next((e for e in EXPERIMENTS if e.name == args.cache_experiment), exps[0])
    print(f"\n=== cache benchmark ({cache_exp.name}) ===")
    cache = asyncio.run(cache_benchmark(99, cache_exp))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{args.llm}_{args.embedding}"
    meta = {
        "llm": llm.name,
        "embedding": embedder.name,
        "questions": len(qa),
        "answerable": sum(q["answerable"] for q in qa),
        "unanswerable": sum(not q["answerable"] for q in qa),
        "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    report = {"meta": meta, "experiments": summaries, "cache": cache}
    (out / f"results_{tag}.json").write_text(json.dumps(report, indent=2))
    for name, rows in all_rows.items():
        with open(out / f"answers_{tag}_{name}.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
            writer.writeheader()
            writer.writerows(rows)

    pct = lambda x: f"{x * 100:.1f}%"  # noqa: E731
    lines = [
        f"# Evaluation results ({tag})",
        "",
        f"- LLM: `{meta['llm']}`  |  Embeddings: `{meta['embedding']}`  |  Run at: {meta['run_at']}",
        f"- {meta['questions']} questions ({meta['answerable']} answerable, {meta['unanswerable']} unanswerable)"
        " over 3 rental agreements (PDF, DOCX, TXT)",
        "",
        "| Experiment | Chunks | Hit@1 | Hit@4 | MRR | Answer acc. | Citation acc. | Refusal acc. | False refusals"
        " | Avg latency | p95 latency |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s['name']} | {s['num_chunks']} | {pct(s['retrieval_hit1_rate'])} | {pct(s['retrieval_hit_rate'])} | "
            f"{s['retrieval_mrr']:.3f} | {pct(s['answer_accuracy'])} | "
            f"{pct(s['citation_accuracy'])} | {pct(s['refusal_accuracy'])} | {pct(s['false_refusal_rate'])} | "
            f"{s['latency_avg_s'] * 1000:.0f} ms | {s['latency_p95_s'] * 1000:.0f} ms |"
        )
    lines += [
        "",
        f"## Cache benchmark ({cache['experiment']})",
        "",
        f"- Cold pass (empty cache): **{cache['cold_avg_ms']:.1f} ms** average per question",
        f"- Warm pass (repeated questions): **{cache['warm_avg_ms']:.2f} ms** average per question",
        f"- Speed-up: **{cache['speedup_x']:.0f}x** ({cache['latency_reduction_pct']:.1f}% lower latency), "
        f"cache hit rate on warm pass: {pct(cache['cache_hit_rate_warm_pass'])}",
    ]
    (out / f"RESULTS_{tag}.md").write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
