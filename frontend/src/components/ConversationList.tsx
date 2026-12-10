import type { Conversation } from "../api/types";

interface Props {
  conversations: Conversation[];
  activeId: number | null;
  onSelect: (id: number) => void;
  onNew: () => void;
  onDelete: (id: number) => void;
}

export default function ConversationList({ conversations, activeId, onSelect, onNew, onDelete }: Props) {
  return (
    <section>
      <div className="mb-2 flex items-center justify-between px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Chats</h2>
        <button onClick={onNew} className="text-xs font-medium text-indigo-600 hover:underline">
          + New chat
        </button>
      </div>
      <ul className="space-y-0.5">
        {conversations.map((c) => (
          <li key={c.id} className="group flex items-center">
            <button
              onClick={() => onSelect(c.id)}
              className={`min-w-0 flex-1 truncate rounded-lg px-2 py-1.5 text-left text-sm ${
                c.id === activeId ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-600 hover:bg-slate-100"
              }`}
              title={c.title}
            >
              {c.title}
            </button>
            <button
              onClick={() => onDelete(c.id)}
              className="px-1 text-slate-400 opacity-0 hover:text-red-600 group-hover:opacity-100"
              title="Delete chat"
            >
              ✕
            </button>
          </li>
        ))}
        {conversations.length === 0 && <li className="px-2 text-xs text-slate-400">No chats yet.</li>}
      </ul>
    </section>
  );
}
