// Mirrors the Pydantic models in backend/app/schemas/models.py

export interface Source {
  index: number; // the [n] number used in the answer
  document_id: number;
  filename: string;
  page: number | null;
  chunk_index: number;
  text: string;
  score: number;
}

export interface DocumentInfo {
  id: number;
  filename: string;
  file_type: string;
  size_bytes: number;
  num_pages: number;
  num_chunks: number;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: number | string;
  role: "user" | "assistant";
  content: string;
  sources?: Source[] | null;
  pending?: boolean; // still streaming
  status?: string; // "Searching your documents..."
  found?: boolean;
  cached?: boolean;
  latency_ms?: number;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessage[];
}

// Server-Sent Events emitted by POST /api/chat/stream
export type StreamEvent =
  | { type: "meta"; conversation_id: number }
  | { type: "status"; message: string }
  | { type: "sources"; sources: Source[] }
  | { type: "token"; text: string }
  | {
      type: "done";
      answer: string;
      sources: Source[];
      found: boolean;
      cached: boolean;
      latency_ms: number;
      message_id: number;
      conversation_id: number;
    }
  | { type: "error"; message: string };
