import type { Source } from "../api/types";

interface Props {
  sources: Source[];
  selected: Source | null;
  onSelect: (s: Source) => void;
  onClose: () => void;
}

export default function SourcePanel({ sources, selected, onSelect, onClose }: Props) {
  return (
    <aside className="flex h-full w-full flex-col border-l border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-800">Sources</h2>
        <button onClick={onClose} className="text-slate-400 hover:text-slate-700" title="Close">
          ✕
        </button>
      </div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {sources.length === 0 && (
          <p className="text-sm text-slate-400">Click a citation like [1] in an answer to see the exact passage.</p>
        )}
        {sources.map((s) => {
          const active = selected?.index === s.index && selected.document_id === s.document_id;
          return (
            <button
              key={`${s.document_id}-${s.chunk_index}`}
              onClick={() => onSelect(s)}
              className={`block w-full rounded-xl border p-3 text-left transition ${
                active ? "border-indigo-400 bg-indigo-50/60 ring-2 ring-indigo-100" : "border-slate-200 hover:border-slate-300"
              }`}
            >
              <div className="mb-1.5 flex items-center gap-2 text-xs">
                <span className="rounded bg-indigo-100 px-1.5 py-0.5 font-semibold text-indigo-700">[{s.index}]</span>
                <span className="min-w-0 flex-1 truncate font-medium text-slate-700">{s.filename}</span>
              </div>
              <div className="mb-2 text-[11px] text-slate-500">
                {s.page ? `Page ${s.page}` : `Section ${s.chunk_index + 1}`} · relevance {(s.score * 100).toFixed(0)}%
              </div>
              <p className={`whitespace-pre-wrap text-xs leading-relaxed text-slate-700 ${active ? "" : "line-clamp-4"}`}>
                {s.text}
              </p>
            </button>
          );
        })}
      </div>
    </aside>
  );
}
