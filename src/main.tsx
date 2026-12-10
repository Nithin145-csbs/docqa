import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'

const api = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const sessionKey = 'docqa-local-session'
let sessionStart: Promise<string> | undefined

type Doc = { id: string; name: string }
type Answer = { answer: string; citation: { file: string; page: number | null; passage: string } | null }

async function startSession(): Promise<string> {
  if (!sessionStart) {
    sessionStart = fetch(api + '/api/session', { method: 'POST' }).then(async response => {
      if (!response.ok) throw new Error('Could not start a local session.')
      const body = await response.json() as { token: string }
      sessionStorage.setItem(sessionKey, body.token)
      return body.token
    }).finally(() => { sessionStart = undefined })
  }
  return sessionStart
}

async function request<T>(path: string, options: RequestInit = {}, retry = true): Promise<T> {
  const token = sessionStorage.getItem(sessionKey) || await startSession()
  const headers = new Headers(options.headers)
  headers.set('Authorization', 'Bearer ' + token)
  const response = await fetch(api + path, { ...options, headers })
  if (response.status === 401 && retry) {
    if (sessionStorage.getItem(sessionKey) === token) sessionStorage.removeItem(sessionKey)
    return request(path, options, false)
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: unknown }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed.')
  }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>
}

function App() {
  const [docs, setDocs] = useState<Doc[]>([])
  const [selected, setSelected] = useState<File>()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function showError(reason: unknown) {
    setError(reason instanceof TypeError ? 'Could not reach the local backend. Is it running on port 8000?' :
      reason instanceof Error ? reason.message : 'Something went wrong.')
  }

  useEffect(() => {
    request<Doc[]>('/api/documents').then(setDocs).catch(showError)
  }, [])

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selected) return
    const form = event.currentTarget
    const body = new FormData()
    body.set('file', selected)
    setBusy(true)
    setError('')
    try {
      const doc = await request<Doc>('/api/documents', { method: 'POST', body })
      setDocs(previous => [...previous, doc])
      setSelected(undefined)
      form.reset()
    } catch (reason) {
      showError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setAnswer(undefined)
    try {
      setAnswer(await request<Answer>('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: question.trim() }),
      }))
    } catch (reason) {
      showError(reason)
    } finally {
      setBusy(false)
    }
  }

  async function remove(id: string) {
    setBusy(true)
    setError('')
    try {
      await request<void>('/api/documents/' + id, { method: 'DELETE' })
      setDocs(previous => previous.filter(doc => doc.id !== id))
      setAnswer(undefined)
    } catch (reason) {
      showError(reason)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main>
      <header><span>LOCAL DEMO</span><h1>DocQA</h1><p>Ask questions about your documents and check the exact source.</p></header>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="workspace">
        <section aria-labelledby="docs">
          <h2 id="docs">Documents</h2>
          <p>Text PDF, DOCX or UTF-8 TXT. Max 10 MB.</p>
          <form onSubmit={upload}>
            <label htmlFor="file">Choose a document</label>
            <input id="file" type="file" accept=".pdf,.docx,.txt" onChange={event => setSelected(event.target.files?.[0])} />
            <button disabled={busy || !selected}>Upload</button>
          </form>
          {docs.length > 0 ? <ul>{docs.map(doc => <li key={doc.id}>
            <span>{doc.name}</span><button disabled={busy} className="secondary" onClick={() => void remove(doc.id)} aria-label={'Remove ' + doc.name}>Remove</button>
          </li>)}</ul> : <p>No documents uploaded yet.</p>}
        </section>
        <section aria-labelledby="question">
          <h2 id="question">Ask a question</h2>
          <form onSubmit={ask}>
            <label htmlFor="ask">Question</label>
            <textarea id="ask" maxLength={1000} value={question} onChange={event => setQuestion(event.target.value)} placeholder="Example: How much is the security deposit?" />
            <button disabled={busy || !question.trim() || docs.length === 0}>Ask</button>
          </form>
          {answer && <div className="result" aria-live="polite">
            <h3>Answer</h3><p>{answer.answer}</p>
            {answer.citation && <details open><summary>Source: {answer.citation.file}{answer.citation.page !== null ? ', page ' + answer.citation.page : ''}</summary><blockquote>{answer.citation.passage}</blockquote></details>}
          </div>}
        </section>
      </div>
      <footer>Files stay in this local server session. No external AI service is used.</footer>
    </main>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
