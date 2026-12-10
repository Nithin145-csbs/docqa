import { useRef, useState, type DragEvent } from "react";
import { api } from "../api/client";
import type { DocumentInfo } from "../api/types";

const MAX_MB = 10;
const ALLOWED = [".pdf", ".txt", ".docx"];

interface Props {
  documents: DocumentInfo[];
  onChange: () => void;
}

export default function DocumentPanel({ documents, onChange }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setError(null);
    for (const file of Array.from(files)) {
      // Quick checks in the browser for fast feedback; the server re-checks everything.
      const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      if (!ALLOWED.includes(ext)) {
        setError(`${file.name}: only PDF, TXT and DOCX are supported.`);
        continue;
      }
      if (file.size > MAX_MB * 1024 * 1024) {
        setError(`${file.name}: file is larger than ${MAX_MB} MB.`);
        continue;
      }
      setUploading(file.name);
      try {
        await api.uploadDocument(file);
        onChange();
      } catch (err) {
        setError(`${file.name}: ${err instanceof Error ? err.message : "upload failed"}`);
      }
    }
    setUploading(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  async function remove(doc: DocumentInfo) {
    if (!confirm(`Delete ${doc.filename}? Its passages will no longer be searched.`)) return;
    await api.deleteDocument(doc.id);
    onChange();
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    upload(e.dataTransfer.files);
  }

  return (
    <section>
      <h2 className="mb-2 px-1 text-xs font-semibold uppercase tracking-wide text-slate-500">Documents</h2>
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`cursor-pointer rounded-xl border-2 border-dashed px-3 py-4 text-center text-sm transition ${
          dragging ? "border-indigo-500 bg-indigo-50" : "border-slate-300 hover:border-indigo-400 hover:bg-slate-50"
        }`}
      >
        {uploading ? (
          <span className="text-indigo-600">Processing {uploading}...</span>
        ) : (
          <>
            <span className="font-medium text-indigo-600">Upload</span>
            <span className="text-slate-500"> or drop files</span>
            <div className="mt-1 text-xs text-slate-400">PDF, TXT, DOCX up to {MAX_MB} MB</div>
          </>
        )}
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ALLOWED.join(",")}
          className="hidden"
          onChange={(e) => upload(e.target.files)}
        />
      </div>
      {error && <p className="mt-2 rounded-lg bg-red-50 px-2 py-1.5 text-xs text-red-700">{error}</p>}
      <ul className="mt-3 space-y-1">
        {documents.map((d) => (
          <li key={d.id} className="group flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-slate-100">
            <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
              {d.file_type}
            </span>
            <span className="min-w-0 flex-1 truncate text-slate-700" title={d.filename}>
              {d.filename}
            </span>
            <span className="text-xs text-slate-400">{d.num_chunks} chunks</span>
            <button
              onClick={() => remove(d)}
              className="text-slate-400 opacity-0 hover:text-red-600 group-hover:opacity-100"
              title="Delete document"
            >
              ✕
            </button>
          </li>
        ))}
        {documents.length === 0 && <li className="px-2 text-xs text-slate-400">No documents yet.</li>}
      </ul>
    </section>
  );
}
