import { useEffect, useMemo, useState } from "react";

import {
  createResearchSession,
  deleteResearchSession,
  getResearchSession,
  getResearchSessions,
  getResearchUpdates,
  runResearchSession,
} from "../../lib/api";
import type {
  ResearchDigestReport,
  ResearchSession,
  ResearchStreamEvent,
  ResearchUpdate,
} from "../../types";

type Props = {
  selectedModel?: string;
};

type RunMode = "fast" | "thorough" | "custom";

const RESEARCH_PREFS_KEY = "research-digest-prefs-v1";

const MODE_DEFAULTS: Record<Exclude<RunMode, "custom">, { iterations: number; papers: number }> = {
  fast: { iterations: 2, papers: 5 },
  thorough: { iterations: 4, papers: 10 },
};

function eventToLogLine(event: ResearchStreamEvent): string {
  if (event.type === "status") return event.message;
  if (event.type === "paper") {
    return `Paper ${event.paper.arxiv_id}: ${event.paper.title} (quality ${event.paper.quality_score})`;
  }
  if (event.type === "iteration_complete") {
    return `Iteration ${event.iteration}: +${event.new_papers} papers, total ${event.total_papers}, coverage ${event.coverage_score}`;
  }
  if (event.type === "query_refined") {
    return `Refined query: ${event.next_query}`;
  }
  if (event.type === "decision") {
    return event.message;
  }
  if (event.type === "report") {
    return `Digest complete from ${event.paper_count} papers.`;
  }
  return event.message;
}

function renderList(items: string[]) {
  if (!items || items.length === 0) {
    return <p className="text-sm text-slate-500">No items generated in this run.</p>;
  }
  return (
    <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
      {items.map((item, idx) => (
        <li key={`${item}-${idx}`}>{item}</li>
      ))}
    </ul>
  );
}

export function ResearchDigestPanel({ selectedModel }: Props) {
  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [activeSession, setActiveSession] = useState<ResearchSession | null>(null);
  const [updates, setUpdates] = useState<ResearchUpdate[]>([]);
  const [topic, setTopic] = useState("");
  const [includePdfReading, setIncludePdfReading] = useState(false);
  const [maxIterations, setMaxIterations] = useState(2);
  const [maxPapersPerIteration, setMaxPapersPerIteration] = useState(5);
  const [runMode, setRunMode] = useState<RunMode>("fast");
  const [isCreating, setIsCreating] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    try {
      const raw = window.localStorage.getItem(RESEARCH_PREFS_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw) as {
        runMode?: RunMode;
        maxIterations?: number;
        maxPapersPerIteration?: number;
      };

      const mode = parsed.runMode;
      if (mode === "fast" || mode === "thorough" || mode === "custom") {
        setRunMode(mode);
      }

      if (typeof parsed.maxIterations === "number") {
        const safeIterations = Math.min(6, Math.max(1, Math.floor(parsed.maxIterations)));
        setMaxIterations(safeIterations);
      }
      if (typeof parsed.maxPapersPerIteration === "number") {
        const safePapers = Math.min(15, Math.max(3, Math.floor(parsed.maxPapersPerIteration)));
        setMaxPapersPerIteration(safePapers);
      }
    } catch {
      // Ignore malformed persisted data and continue with defaults.
    }
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        RESEARCH_PREFS_KEY,
        JSON.stringify({
          runMode,
          maxIterations,
          maxPapersPerIteration,
        }),
      );
    } catch {
      // Ignore storage failures (e.g., private mode restrictions).
    }
  }, [runMode, maxIterations, maxPapersPerIteration]);

  useEffect(() => {
    getResearchSessions()
      .then((list) => {
        setSessions(list);
      })
      .catch(() => {
        setError("Failed to load research sessions.");
      });
  }, []);

  useEffect(() => {
    if (!activeSessionId) {
      setActiveSession(null);
      setUpdates([]);
      return;
    }

    Promise.all([getResearchSession(activeSessionId), getResearchUpdates(activeSessionId)])
      .then(([session, sessionUpdates]) => {
        setActiveSession(session);
        setUpdates(sessionUpdates);
      })
      .catch(() => setError("Failed to load the selected session."));
  }, [activeSessionId]);

  const report: ResearchDigestReport | null = activeSession?.report ?? null;

  function applyMode(mode: Exclude<RunMode, "custom">) {
    const next = MODE_DEFAULTS[mode];
    setRunMode(mode);
    setMaxIterations(next.iterations);
    setMaxPapersPerIteration(next.papers);
  }

  const progressText = useMemo(() => {
    if (!activeSession) return "No session selected";
    if (activeSession.status === "completed") return "Completed";
    if (activeSession.status === "failed") return "Failed";
    if (activeSession.status === "running") {
      return `Running (iteration ${activeSession.iterations_completed}/${activeSession.max_iterations})`;
    }
    return "Ready";
  }, [activeSession]);

  async function runSessionById(sessionId: string) {
    if (isRunning) return;

    setError(null);
    setIsRunning(true);
    try {
      await runResearchSession(sessionId, (event) => {
        const now = new Date().toISOString();

        setUpdates((prev) => [
          ...prev,
          {
            id: crypto.randomUUID(),
            session_id: sessionId,
            step_index: prev.length + 1,
            event_type: event.type,
            payload: event as unknown as Record<string, unknown>,
            created_at: now,
          },
        ]);

        if (event.type === "iteration_complete") {
          setActiveSession((prev) =>
            prev
              ? {
                  ...prev,
                  status: "running",
                  iterations_completed: event.iteration,
                }
              : prev,
          );
        }

        if (event.type === "warning") {
          // Warnings are shown in the live event stream; keep the main error banner for failures.
        }

        if (event.type === "report") {
          setActiveSession((prev) =>
            prev
              ? {
                  ...prev,
                  status: "completed",
                  report: event.report,
                }
              : prev,
          );
        }

        if (event.type === "error") {
          setActiveSession((prev) =>
            prev
              ? {
                  ...prev,
                  status: "failed",
                  error_message: event.message,
                }
              : prev,
          );
          setError(event.message);
        }
      });

      const [session, sessionUpdates, allSessions] = await Promise.all([
        getResearchSession(sessionId),
        getResearchUpdates(sessionId),
        getResearchSessions(),
      ]);
      setSessions(allSessions);
      setActiveSession(session);
      setUpdates(sessionUpdates);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run research session.");
    } finally {
      setIsRunning(false);
    }
  }

  async function handleCreateSession() {
    const cleanTopic = topic.trim();
    if (!cleanTopic) {
      setError("Please enter a research topic.");
      return;
    }

    setIsCreating(true);
    setError(null);
    try {
      const session = await createResearchSession({
        topic: cleanTopic,
        include_pdf_reading: includePdfReading,
        max_iterations: maxIterations,
        max_papers_per_iteration: maxPapersPerIteration,
        model: selectedModel,
      });

      setSessions((prev) => [session, ...prev]);
      setActiveSessionId(session.id);
      setActiveSession(session);
      setUpdates([]);
      setTopic("");

      await runSessionById(session.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create research session.");
    } finally {
      setIsCreating(false);
    }
  }

  async function handleRunSession() {
    if (!activeSessionId || isRunning) return;
    await runSessionById(activeSessionId);
  }

  async function handleDeleteSession(sessionId: string) {
    if (isRunning && activeSessionId === sessionId) {
      setError("Cannot delete a session while it is running.");
      return;
    }

    const confirmed = window.confirm("Delete this research session? This cannot be undone.");
    if (!confirmed) return;

    try {
      await deleteResearchSession(sessionId);
      setSessions((prev) => prev.filter((s) => s.id !== sessionId));

      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setActiveSession(null);
        setUpdates([]);
      }

      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete research session.");
    }
  }

  return (
    <div className="flex h-full overflow-hidden bg-slate-100">
      <aside className="w-80 border-r border-slate-200 bg-white p-4">
        <h3 className="text-sm font-semibold text-slate-900">Research Sessions</h3>
        <p className="mt-1 text-xs text-slate-500">Persistent runs with replayable evidence logs.</p>

        <div className="mt-4 space-y-2">
          <textarea
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            rows={3}
            placeholder="Enter a topic, e.g. multimodal retrieval for clinical QA"
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm outline-none ring-cyan-500 focus:ring"
          />

          <div className="grid grid-cols-2 gap-2">
            <label className="text-xs text-slate-600">
              Iterations
              <input
                type="number"
                min={1}
                max={6}
                value={maxIterations}
                onChange={(e) => {
                  setRunMode("custom");
                  setMaxIterations(Number(e.target.value || 2));
                }}
                className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1 text-sm"
              />
            </label>
            <label className="text-xs text-slate-600">
              Papers / Iteration
              <input
                type="number"
                min={3}
                max={15}
                value={maxPapersPerIteration}
                onChange={(e) => {
                  setRunMode("custom");
                  setMaxPapersPerIteration(Number(e.target.value || 5));
                }}
                className="mt-1 w-full rounded-md border border-slate-300 px-2 py-1 text-sm"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => applyMode("fast")}
              className={`rounded-md border px-2 py-1 text-xs font-medium ${
                runMode === "fast"
                  ? "border-cyan-300 bg-cyan-50 text-cyan-800"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              Fast Mode
            </button>
            <button
              type="button"
              onClick={() => applyMode("thorough")}
              className={`rounded-md border px-2 py-1 text-xs font-medium ${
                runMode === "thorough"
                  ? "border-cyan-300 bg-cyan-50 text-cyan-800"
                  : "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              }`}
            >
              Thorough Mode
            </button>
          </div>
          <p className="text-[11px] text-slate-500">
            {runMode === "fast"
              ? "Fast mode prioritizes speed with lighter search depth."
              : runMode === "thorough"
                ? "Thorough mode explores more papers and iterations for depth."
                : "Custom mode uses your manual iteration and paper settings."}
          </p>

          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input
              type="checkbox"
              checked={includePdfReading}
              onChange={(e) => setIncludePdfReading(e.target.checked)}
            />
            Read PDF excerpts
          </label>

          <button
            type="button"
            onClick={handleCreateSession}
            disabled={isCreating || isRunning}
            className="w-full rounded-md bg-cyan-600 px-3 py-2 text-sm font-medium text-white hover:bg-cyan-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isCreating || isRunning ? "Starting..." : "Start Research"}
          </button>
        </div>

        <div className="mt-4 space-y-1 overflow-y-auto">
          {sessions.map((s) => (
            <div
              key={s.id}
              className={`rounded-md border px-3 py-2 text-xs ${
                activeSessionId === s.id
                  ? "border-cyan-300 bg-cyan-50 text-cyan-900"
                  : "border-slate-200 bg-white text-slate-700"
              }`}
            >
              <div className="flex items-start gap-2">
                <button
                  type="button"
                  onClick={() => setActiveSessionId(s.id)}
                  className="flex-1 text-left"
                >
                  <div className="line-clamp-2 font-medium">{s.topic}</div>
                  <div className="mt-1 text-[11px] opacity-70">{s.status}</div>
                </button>
                <button
                  type="button"
                  aria-label="Delete research session"
                  onClick={() => void handleDeleteSession(s.id)}
                  disabled={isRunning && activeSessionId === s.id}
                  className="rounded border border-red-200 px-2 py-1 text-[11px] font-semibold text-red-600 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      </aside>

      <main className="flex flex-1 flex-col overflow-hidden">
        <div className="border-b border-slate-200 bg-white px-5 py-3">
          <div className="flex items-center gap-3">
            <h2 className="text-sm font-semibold text-slate-900">Research Digest Agent</h2>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
              {progressText}
            </span>
            <button
              type="button"
              onClick={handleRunSession}
              disabled={!activeSession || isRunning || activeSession.status === "completed"}
              className="ml-auto rounded-md border border-cyan-300 bg-cyan-50 px-3 py-1.5 text-xs font-semibold text-cyan-800 hover:bg-cyan-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isRunning ? "Running..." : "Run Agent"}
            </button>
          </div>
          {activeSession?.error_message && (
            <p className="mt-2 text-xs text-red-600">{activeSession.error_message}</p>
          )}
        </div>

        {error && (
          <p className="mx-4 mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        )}

        <div className="grid flex-1 grid-cols-2 gap-0 overflow-hidden">
          <section className="border-r border-slate-200 bg-slate-50 px-4 py-3">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">Live Agent Updates</h4>
            <div className="mt-2 h-[calc(100%-24px)] overflow-y-auto rounded-md border border-slate-200 bg-white p-3">
              {updates.length === 0 ? (
                <p className="text-sm text-slate-500">No updates yet. Run a session to stream progress.</p>
              ) : (
                <div className="space-y-2">
                  {updates.map((u) => {
                    const payload = u.payload as unknown as ResearchStreamEvent;
                    return (
                      <div key={u.id} className="rounded border border-slate-100 bg-slate-50 px-2 py-1.5 text-xs text-slate-700">
                        <div className="font-medium text-slate-900">#{u.step_index} {u.event_type}</div>
                        <div className="mt-0.5">{eventToLogLine(payload)}</div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </section>

          <section className="overflow-y-auto bg-white px-5 py-3">
            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">Structured Digest</h4>
            {!report ? (
              <p className="mt-3 text-sm text-slate-500">Run the session to generate a structured digest.</p>
            ) : (
              <div className="mt-3 space-y-4">
                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Executive Summary</h5>
                  <p className="mt-1 text-sm text-slate-700">{report.executive_summary}</p>
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Key Findings</h5>
                  {renderList(report.key_findings)}
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Important Papers</h5>
                  <div className="mt-2 space-y-2">
                    {report.important_papers.map((p) => (
                      <a
                        key={`${p.arxiv_id}-${p.title}`}
                        href={p.url}
                        target="_blank"
                        rel="noreferrer"
                        className="block rounded-md border border-slate-200 px-3 py-2 hover:border-cyan-300 hover:bg-cyan-50"
                      >
                        <div className="text-sm font-medium text-slate-900">{p.title}</div>
                        <div className="mt-0.5 text-xs text-slate-600">
                          {p.arxiv_id} · quality {p.quality_score}
                        </div>
                      </a>
                    ))}
                  </div>
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Emerging Trends</h5>
                  {renderList(report.emerging_trends)}
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Contradictions</h5>
                  {renderList(report.contradictions)}
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Open Problems</h5>
                  {renderList(report.open_problems)}
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">Future Directions</h5>
                  {renderList(report.future_directions)}
                </article>

                <article>
                  <h5 className="text-sm font-semibold text-slate-900">References</h5>
                  {renderList(report.references)}
                </article>
              </div>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
