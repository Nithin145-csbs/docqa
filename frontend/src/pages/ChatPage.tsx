import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, streamChat } from "../api/client";
import type { ChatMessage, Conversation, DocumentInfo, Source, StreamEvent } from "../api/types";
import ConversationList from "../components/ConversationList";
import DocumentPanel from "../components/DocumentPanel";
import MessageBubble from "../components/MessageBubble";
import SourcePanel from "../components/SourcePanel";
import { useAuth } from "../context/AuthContext";

const EXAMPLES = [
  "What is the monthly rent and when is it due?",
  "How much is the security deposit and when is it refunded?",
  "What is the notice period after the lock-in?",
];

export default function ChatPage() {
  const { email, logout } = useAuth();
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [panelSources, setPanelSources] = useState<Source[]>([]);
  const [selected, setSelected] = useState<Source | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadDocuments = useCallback(() => api.listDocuments().then(setDocuments).catch(() => {}), []);
  const loadConversations = useCallback(() => api.listConversations().then(setConversations).catch(() => {}), []);

  useEffect(() => {
    loadDocuments();
    loadConversations();
  }, [loadDocuments, loadConversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function openConversation(id: number) {
    abortRef.current?.abort();
    const detail = await api.getConversation(id);
    setActiveId(id);
    setMessages(detail.messages);
    setPanelSources([]);
    setSelected(null);
  }

  function newChat() {
    abortRef.current?.abort();
    setActiveId(null);
    setMessages([]);
    setPanelSources([]);
    setSelected(null);
  }

  async function deleteConversation(id: number) {
    await api.deleteConversation(id);
    if (id === activeId) newChat();
    loadConversations();
  }

  function showSource(source: Source, all: Source[]) {
    setPanelSources(all);
    setSelected(source);
    setPanelOpen(true);
  }

  // Update the last (assistant) message while it streams in.
  function patchLast(patch: (m: ChatMessage) => ChatMessage) {
    setMessages((prev) => [...prev.slice(0, -1), patch(prev[prev.length - 1])]);
  }

  async function ask(question: string) {
    if (!question.trim() || streaming) return;
    setError(null);
    setInput("");
    setStreaming(true);
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", content: question },
      { id: `a-${Date.now()}`, role: "assistant", content: "", pending: true, status: "Thinking..." },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;
    const onEvent = (e: StreamEvent) => {
      switch (e.type) {
        case "meta":
          setActiveId(e.conversation_id);
          break;
        case "status":
          patchLast((m) => ({ ...m, status: e.message }));
          break;
        case "sources":
          patchLast((m) => ({ ...m, sources: e.sources }));
          break;
        case "token":
          patchLast((m) => ({ ...m, content: m.content + e.text }));
          break;
        case "done":
          patchLast((m) => ({
            ...m,
            id: e.message_id,
            content: e.answer,
            sources: e.sources,
            found: e.found,
            cached: e.cached,
            latency_ms: e.latency_ms,
            pending: false,
          }));
          if (e.sources.length) {
            setPanelSources(e.sources);
            setSelected(e.sources[0]);
          }
          break;
        case "error":
          setError(e.message);
          patchLast((m) => ({ ...m, pending: false, content: m.content || "Sorry, something went wrong." }));
          break;
      }
    };

    try {
      await streamChat({ question, conversation_id: activeId }, onEvent, controller.signal);
    } catch (err) {
      if (!controller.signal.aborted) {
        setError(err instanceof Error ? err.message : "Request failed");
        setMessages((prev) => prev.slice(0, -1)); // drop the empty assistant bubble
      }
    } finally {
      setStreaming(false);
      loadConversations();
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    ask(input);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      ask(input);
    }
  }

  return (
    <div className="flex h-full">
      {/* Left sidebar */}
      <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white">Q</div>
          <div>
            <div className="text-sm font-semibold text-slate-900">DocQA</div>
            <div className="text-[11px] text-slate-500">Answers only from your documents</div>
          </div>
        </div>
        <div className="flex-1 space-y-6 overflow-y-auto p-3">
          <DocumentPanel documents={documents} onChange={loadDocuments} />
          <ConversationList
            conversations={conversations}
            activeId={activeId}
            onSelect={openConversation}
            onNew={newChat}
            onDelete={deleteConversation}
          />
        </div>
        <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-500">
          <span className="truncate">{email}</span>
          <button onClick={logout} className="font-medium text-slate-600 hover:text-slate-900">
            Log out
          </button>
        </div>
      </aside>

      {/* Chat */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3">
          <h1 className="truncate text-sm font-medium text-slate-700">
            {conversations.find((c) => c.id === activeId)?.title ?? "New chat"}
          </h1>
          <button
            onClick={() => setPanelOpen((o) => !o)}
            className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600 hover:bg-slate-50"
          >
            {panelOpen ? "Hide sources" : "Show sources"}
          </button>
        </header>

        <div className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-3xl space-y-4 px-4 py-6">
            {messages.length === 0 && (
              <div className="py-16 text-center">
                <h2 className="text-lg font-semibold text-slate-800">Ask anything about your agreements</h2>
                <p className="mt-1 text-sm text-slate-500">
                  {documents.length
                    ? "Answers cite the exact file, page and passage. If it isn't in your documents, DocQA says so."
                    : "Upload a PDF, TXT or DOCX on the left to get started."}
                </p>
                {documents.length > 0 && (
                  <div className="mt-6 flex flex-wrap justify-center gap-2">
                    {EXAMPLES.map((q) => (
                      <button
                        key={q}
                        onClick={() => ask(q)}
                        className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 hover:border-indigo-300 hover:text-indigo-700"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
            {messages.map((m) => (
              <MessageBubble key={m.id} message={m} onCite={showSource} />
            ))}
            <div ref={bottomRef} />
          </div>
        </div>

        <form onSubmit={onSubmit} className="border-t border-slate-200 bg-white p-3">
          {error && <p className="mx-auto mb-2 max-w-3xl rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              rows={1}
              maxLength={2000}
              placeholder={documents.length ? "Ask a question... (Enter to send)" : "Upload a document first"}
              className="max-h-40 min-h-[42px] flex-1 resize-none rounded-xl border border-slate-300 px-3 py-2.5 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {streaming ? (
              <button
                type="button"
                onClick={() => abortRef.current?.abort()}
                className="h-[42px] rounded-xl border border-slate-300 px-4 text-sm text-slate-700 hover:bg-slate-50"
              >
                Stop
              </button>
            ) : (
              <button
                disabled={!input.trim()}
                className="h-[42px] rounded-xl bg-indigo-600 px-4 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                Send
              </button>
            )}
          </div>
        </form>
      </main>

      {/* Right source viewer */}
      {panelOpen && (
        <div className="hidden w-96 shrink-0 lg:block">
          <SourcePanel
            sources={panelSources}
            selected={selected}
            onSelect={setSelected}
            onClose={() => setPanelOpen(false)}
          />
        </div>
      )}
    </div>
  );
}
