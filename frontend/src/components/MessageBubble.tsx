import type { ReactNode } from "react";
import type { ChatMessage, Source } from "../api/types";

interface Props {
  message: ChatMessage;
  onCite: (source: Source, all: Source[]) => void;
}

/**
 * Turns "Rent is Rs. 32,000 [1]." into text + a clickable [1] chip that opens
 * source 1 in the side panel.
 */
function renderWithCitations(text: string, sources: Source[], onCite: Props["onCite"]): ReactNode[] {
  return text.split(/(\[\d+\])/g).map((part, i) => {
    const match = part.match(/^\[(\d+)\]$/);
    const source = match ? sources.find((s) => s.index === Number(match[1])) : undefined;
    if (!source) return <span key={i}>{part}</span>;
    return (
      <button
        key={i}
        onClick={() => onCite(source, sources)}
        className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded bg-indigo-100 px-1 align-text-top text-[11px] font-semibold text-indigo-700 hover:bg-indigo-200"
        title={`${source.filename}${source.page ? `, page ${source.page}` : ""}`}
      >
        {source.index}
      </button>
    );
  });
}

export default function MessageBubble({ message, onCite }: Props) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2.5 text-sm text-white">
          {message.content}
        </div>
      </div>
    );
  }

  const sources = message.sources ?? [];
  const notFound = message.found === false;
  return (
    <div className="flex justify-start">
      <div
        className={`max-w-[85%] rounded-2xl rounded-bl-sm border px-4 py-3 text-sm leading-relaxed ${
          notFound ? "border-amber-200 bg-amber-50 text-amber-900" : "border-slate-200 bg-white text-slate-800"
        }`}
      >
        {message.pending && !message.content ? (
          <span className="animate-pulse text-slate-400">{message.status ?? "Thinking..."}</span>
        ) : (
          <div className="whitespace-pre-wrap">
            {renderWithCitations(message.content, sources, onCite)}
            {message.pending && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-slate-400 align-middle" />}
          </div>
        )}
        {!message.pending && sources.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2">
            {sources.map((s) => (
              <button
                key={`${s.document_id}-${s.chunk_index}`}
                onClick={() => onCite(s, sources)}
                className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-600 hover:border-indigo-300 hover:text-indigo-700"
              >
                [{s.index}] {s.filename}
                {s.page ? ` · p.${s.page}` : ""}
              </button>
            ))}
          </div>
        )}
        {!message.pending && message.latency_ms !== undefined && (
          <div className="mt-1.5 text-[11px] text-slate-400">
            {(message.latency_ms / 1000).toFixed(2)}s{message.cached ? " · cached" : ""}
          </div>
        )}
      </div>
    </div>
  );
}
