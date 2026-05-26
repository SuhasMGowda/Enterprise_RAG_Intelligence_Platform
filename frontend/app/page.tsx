"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const PASSWORD = "demo-password";

const USERS = [
  { username: "alice", label: "Employee", note: "policy only" },
  { username: "frank", label: "Finance", note: "salary access" },
  { username: "sam", label: "Security", note: "incident access" },
  { username: "adam", label: "Auditor", note: "broad review" }
];

type Citation = {
  citation_id: string;
  source_id: string;
  title: string;
  source_type: string;
  snippet: string;
};

type TraceItem = {
  rank: number;
  chunk_id: string;
  citation_id: string;
  source_id: string;
  title: string;
  source_type: string;
  department: string;
  sensitivity: string;
  semantic_score: number;
  bm25_score: number;
  rerank_score: number;
  authorization_status: string;
  authorization_reason: string;
  final_evidence_score: number;
};

type DeniedSource = {
  source_id: string;
  source_type: string;
  authorization_status: string;
  authorization_reason: string;
};

type AuditEvent = {
  id: number;
  event_type: string;
  actor: string;
  role: string;
  outcome: string;
  detail: string;
  request_id: string;
  created_at: string;
};

type Source = {
  source_id: string;
  title: string;
  department: string;
  sensitivity: string;
  source_type: string;
  chunk_count: number;
};

type Session = {
  token: string;
  username: string;
  role: string;
};

export default function Page() {
  const [session, setSession] = useState<Session | null>(null);
  const [question, setQuestion] = useState("Why did authentication fail after deployment?");
  const [answer, setAnswer] = useState("");
  const [route, setRoute] = useState("not routed");
  const [provider, setProvider] = useState("local");
  const [confidence, setConfidence] = useState(0);
  const [citations, setCitations] = useState<Citation[]>([]);
  const [trace, setTrace] = useState<TraceItem[]>([]);
  const [denied, setDenied] = useState<DeniedSource[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [status, setStatus] = useState("Select a role to start.");
  const [loading, setLoading] = useState(false);

  const activeUser = useMemo(
    () => USERS.find((user) => user.username === session?.username),
    [session]
  );

  async function login(username: string) {
    setStatus("Authenticating demo role...");
    const response = await fetch(`${API_BASE}/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password: PASSWORD })
    });
    if (!response.ok) {
      setStatus("Login failed. Check that the backend is running.");
      return;
    }
    const payload = await response.json();
    const nextSession = { token: payload.access_token, username: payload.username, role: payload.role };
    setSession(nextSession);
    setAnswer("");
    setTrace([]);
    setCitations([]);
    setDenied([]);
    setConfidence(0);
    setRoute("not routed");
    setProvider("local");
    setStatus(`Signed in as ${payload.username} (${payload.role}).`);
    await Promise.all([loadSources(nextSession.token), loadAudit(nextSession.token)]);
  }

  async function loadSources(token: string) {
    const response = await fetch(`${API_BASE}/sources`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (response.ok) {
      setSources(await response.json());
    }
  }

  async function loadAudit(token: string) {
    const response = await fetch(`${API_BASE}/audit`, {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (response.ok) {
      setAudit(await response.json());
    } else {
      setAudit([]);
    }
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || loading) {
      return;
    }
    setLoading(true);
    setAnswer("");
    setTrace([]);
    setCitations([]);
    setDenied([]);
    setConfidence(0);
    setProvider("selecting");
    setStatus("Retrieving authorized evidence...");

    const response = await fetch(`${API_BASE}/query/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${session.token}`
      },
      body: JSON.stringify({ question, top_k: 4 })
    });

    if (!response.ok || !response.body) {
      setStatus("Query failed. Check backend logs.");
      setLoading(false);
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop() ?? "";
      for (const raw of events) {
        handleSse(raw);
      }
    }
    if (buffer.trim()) {
      handleSse(buffer);
    }
    setStatus("Answer complete.");
    setLoading(false);
    await loadAudit(session.token);
  }

  function handleSse(raw: string) {
    const eventLine = raw.split("\n").find((line) => line.startsWith("event: "));
    const dataLine = raw.split("\n").find((line) => line.startsWith("data: "));
    if (!eventLine || !dataLine) return;
    const event = eventLine.replace("event: ", "");
    const data = JSON.parse(dataLine.replace("data: ", ""));
    if (event === "route") setRoute(data.route);
    if (event === "provider") setProvider(data.provider);
    if (event === "trace") setTrace(data);
    if (event === "denied_sources") setDenied(data);
    if (event === "token") setAnswer((current) => current + data.text);
    if (event === "citations") setCitations(data);
    if (event === "confidence") setConfidence(data.confidence);
  }

  useEffect(() => {
    login("sam").catch(() => setStatus("Backend unavailable. Start FastAPI and refresh."));
  }, []);

  return (
    <main className="min-h-screen bg-[#0b1016] p-4 text-slate-100 md:p-6">
      <section className="mx-auto grid max-w-7xl gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <div className="space-y-4">
          <header className="rounded-lg border border-line bg-panel p-5">
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div>
                <p className="text-xs uppercase tracking-widest text-accent">Secure Enterprise RAG</p>
                <h1 className="mt-1 text-2xl font-semibold text-white">Intelligence Console</h1>
                <p className="mt-2 text-sm text-slate-400">{status}</p>
              </div>
              <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
                {USERS.map((user) => (
                  <button
                    key={user.username}
                    onClick={() => login(user.username)}
                    className={`rounded-md border px-3 py-2 text-left text-sm transition ${
                      session?.username === user.username
                        ? "border-accent bg-sky-950/60 text-white"
                        : "border-line bg-panel2 text-slate-300 hover:border-slate-500"
                    }`}
                  >
                    <div className="font-medium">{user.label}</div>
                    <div className="text-xs text-slate-500">{user.note}</div>
                  </button>
                ))}
              </div>
            </div>
          </header>

          <section className="rounded-lg border border-line bg-panel p-4">
            <form onSubmit={ask} className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-semibold text-white">Streaming Chat</h2>
                  <p className="text-sm text-slate-400">
                    {activeUser ? `${activeUser.label} role: ${session?.role}` : "No active role"}
                  </p>
                </div>
                <div className="rounded-md border border-line bg-panel2 px-3 py-2 text-sm">
                  Route <span className="text-accent">{route}</span>
                </div>
                <div className="rounded-md border border-line bg-panel2 px-3 py-2 text-sm">
                  Provider <span className="text-accent">{provider}</span>
                </div>
              </div>
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                className="h-24 w-full resize-none rounded-md border border-line bg-[#0d131b] p-3 text-sm outline-none focus:border-accent"
              />
              <div className="flex flex-wrap gap-2">
                {[
                  "What is the leave policy?",
                  "Show salary growth trends",
                  "Why did authentication fail after deployment?",
                  "Did compliance incidents increase after deployment?"
                ].map((sample) => (
                  <button
                    type="button"
                    key={sample}
                    onClick={() => setQuestion(sample)}
                    className="rounded-md border border-line bg-panel2 px-3 py-2 text-xs text-slate-300 hover:border-slate-500"
                  >
                    {sample}
                  </button>
                ))}
              </div>
              <button
                disabled={!session || loading}
                className="rounded-md bg-accent px-4 py-2 text-sm font-semibold text-slate-950 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loading ? "Streaming..." : "Ask Secure RAG"}
              </button>
            </form>
            <div className="mt-4 min-h-36 rounded-md border border-line bg-[#0d131b] p-4 text-sm leading-6 text-slate-100">
              {answer || "The grounded answer will stream here."}
            </div>
          </section>

          <section className="rounded-lg border border-line bg-panel p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-base font-semibold text-white">Retrieval Trace</h2>
              <div className="rounded-md border border-line bg-panel2 px-3 py-1 text-sm">
                Confidence <span className="font-semibold text-good">{Math.round(confidence * 100)}%</span>
              </div>
            </div>
            <div className="space-y-2">
              {trace.map((item) => (
                <div key={item.chunk_id} className="rounded-md border border-line bg-panel2 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-medium text-white">
                      #{item.rank} {item.title}
                    </div>
                    <div className="text-sm text-accent">{item.final_evidence_score.toFixed(3)}</div>
                  </div>
                  <div className="mt-2 grid gap-2 text-xs text-slate-400 md:grid-cols-5">
                    <span>semantic {item.semantic_score.toFixed(3)}</span>
                    <span>BM25 {item.bm25_score.toFixed(3)}</span>
                    <span>rerank {item.rerank_score.toFixed(3)}</span>
                    <span>{item.authorization_status}</span>
                    <span>{item.source_type} / {item.sensitivity}</span>
                  </div>
                </div>
              ))}
              {trace.length === 0 && <p className="text-sm text-slate-500">No evidence selected yet.</p>}
            </div>
          </section>
        </div>

        <aside className="space-y-4">
          <section className="rounded-lg border border-line bg-panel p-4">
            <h2 className="text-base font-semibold text-white">Citations & Sources</h2>
            <div className="mt-3 space-y-3">
              {citations.map((citation) => (
                <div key={citation.citation_id} className="rounded-md border border-line bg-panel2 p-3">
                  <div className="text-sm font-medium text-white">{citation.title}</div>
                  <div className="text-xs text-accent">{citation.citation_id}</div>
                  <p className="mt-2 text-xs leading-5 text-slate-400">{citation.snippet}</p>
                </div>
              ))}
              {citations.length === 0 && <p className="text-sm text-slate-500">No citations yet.</p>}
            </div>
            <div className="mt-4 border-t border-line pt-3">
              <h3 className="text-sm font-semibold text-slate-200">Visible Sources</h3>
              <div className="mt-2 space-y-2">
                {sources.map((source) => (
                  <div key={source.source_id} className="flex items-center justify-between rounded-md bg-[#0d131b] px-3 py-2 text-xs">
                    <span>{source.title}</span>
                    <span className="text-slate-500">{source.sensitivity}</span>
                  </div>
                ))}
              </div>
            </div>
          </section>

          <section className="rounded-lg border border-line bg-panel p-4">
            <h2 className="text-base font-semibold text-white">Denied Source Summary</h2>
            <div className="mt-3 space-y-2">
              {denied.map((item) => (
                <div key={item.source_id} className="rounded-md border border-line bg-[#0d131b] p-3 text-xs">
                  <div className="font-medium text-warn">{item.source_id}</div>
                  <div className="mt-1 text-slate-500">{item.authorization_reason}</div>
                </div>
              ))}
              {denied.length === 0 && <p className="text-sm text-slate-500">No denied sources reported.</p>}
            </div>
          </section>

          <section className="rounded-lg border border-line bg-panel p-4">
            <h2 className="text-base font-semibold text-white">Audit View</h2>
            <div className="scrollbar-thin mt-3 max-h-80 space-y-2 overflow-auto">
              {audit.map((event) => (
                <div key={event.id} className="rounded-md border border-line bg-panel2 p-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-white">{event.event_type}</span>
                    <span className="text-slate-500">{event.outcome}</span>
                  </div>
                  <div className="mt-1 text-slate-400">{event.actor} / {event.role}</div>
                </div>
              ))}
              {audit.length === 0 && <p className="text-sm text-slate-500">Audit access is limited to privileged roles.</p>}
            </div>
          </section>
        </aside>
      </section>
    </main>
  );
}
