import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatMessage, Attachment, DatabaseQueryResult } from "../../types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

// ── Resolve relative server URLs ──────────────────────────────────────────────

function resolveUrl(url: string): string {
  if (url.startsWith("http")) return url;
  return `${API_BASE}${url}`;
}

// ── Attachment renderers ──────────────────────────────────────────────────────

function ImageAttachment({ att }: { att: Attachment }) {
  const src = att.url ? resolveUrl(att.url) : "";
  return (
    <a href={src} target="_blank" rel="noopener noreferrer" className="block">
      <img
        src={src}
        alt={att.name ?? "image"}
        className="mt-2 max-h-64 max-w-full rounded-lg border border-slate-200 object-contain shadow-sm"
      />
    </a>
  );
}

function VideoAttachment({ att }: { att: Attachment }) {
  const src = att.url ? resolveUrl(att.url) : "";
  return (
    <video
      controls
      className="mt-2 max-h-64 max-w-full rounded-lg border border-slate-200 shadow-sm"
    >
      <source src={src} />
      Your browser does not support the video element.
    </video>
  );
}

function DocumentAttachment({ att }: { att: Attachment }) {
  const src = att.url ? resolveUrl(att.url) : "";
  return (
    <a
      href={src}
      target="_blank"
      rel="noopener noreferrer"
      className="mt-2 inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
    >
      <span>📄</span>
      <span className="max-w-[220px] truncate">{att.name ?? "Document"}</span>
    </a>
  );
}

function TableAttachment({ att }: { att: Attachment }) {
  return (
    <div className="mt-2 overflow-x-auto">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{att.content ?? ""}</ReactMarkdown>
    </div>
  );
}

function FormulaAttachment({ att }: { att: Attachment }) {
  return (
    <div className="mt-2 rounded-lg border border-indigo-100 bg-indigo-50 px-4 py-3">
      <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-indigo-400">
        Formula
      </p>
      <pre className="whitespace-pre-wrap font-mono text-sm text-indigo-900">{att.content}</pre>
    </div>
  );
}

function CodeAttachment({ att }: { att: Attachment }) {
  const lang = att.language && att.language !== "plaintext" ? att.language : "";
  return (
    <div className="mt-2 overflow-x-auto rounded-lg bg-slate-900">
      {lang && (
        <div className="border-b border-slate-700 px-4 py-1 text-[10px] font-medium uppercase tracking-wide text-slate-400">
          {lang}
        </div>
      )}
      <pre className="px-4 py-3 text-xs text-slate-100">
        <code>{att.content}</code>
      </pre>
    </div>
  );
}

function AttachmentRenderer({ att }: { att: Attachment }) {
  switch (att.kind) {
    case "image": return <ImageAttachment att={att} />;
    case "video": return <VideoAttachment att={att} />;
    case "document": return <DocumentAttachment att={att} />;
    case "table": return <TableAttachment att={att} />;
    case "formula": return <FormulaAttachment att={att} />;
    case "code": return <CodeAttachment att={att} />;
  }
}

function DatabaseResultsTable({ results }: { results: DatabaseQueryResult }) {
  if (results.rowCount === 0) {
    return (
      <div className="mt-3 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500">
        No rows returned.
      </div>
    );
  }

  return (
    <div className="mt-3 overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
        <span>{results.rowCount} row{results.rowCount !== 1 ? "s" : ""}</span>
        <span>{results.executionTimeMs} ms</span>
      </div>
      <div className="max-h-80 overflow-auto">
        <table className="min-w-full border-collapse text-sm">
          <thead>
            <tr className="sticky top-0 bg-slate-100">
              {results.columns.map((column) => (
                <th key={column} className="border-b border-slate-200 px-3 py-2 text-left font-semibold text-slate-700">
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.rows.map((row, index) => (
              <tr key={index} className="border-b border-slate-100 last:border-b-0">
                {results.columns.map((column) => (
                  <td
                    key={column}
                    className="max-w-xs truncate px-3 py-2 align-top text-slate-700"
                    title={row[column] == null ? "null" : String(row[column])}
                  >
                    {row[column] == null ? <span className="italic text-slate-400">null</span> : String(row[column])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DatabaseQueryPanel({ sql, results }: { sql: string; results?: DatabaseQueryResult }) {
  const [showSql, setShowSql] = useState(false);

  return (
    <div className="mt-3 rounded-lg border border-cyan-200 bg-cyan-50 p-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs font-medium uppercase tracking-wide text-cyan-700">Database query</p>
        <button
          type="button"
          onClick={() => setShowSql((current) => !current)}
          className="text-xs font-medium text-cyan-700 hover:text-cyan-900"
        >
          {showSql ? "Hide SQL" : "View SQL"}
        </button>
      </div>
      {showSql && (
        <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-900 px-3 py-2 text-xs text-slate-100">
          <code>{sql}</code>
        </pre>
      )}
      {results && <DatabaseResultsTable results={results} />}
    </div>
  );
}

// ── Markdown renderer for AI / history messages ───────────────────────────────

function MarkdownContent({ content, isUser }: { content: string; isUser: boolean }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        code({ className, children, ...rest }) {
          const isBlock = className?.startsWith("language-");
          const lang = className?.replace("language-", "") ?? "";
          if (isBlock) {
            return (
              <div className="my-2 overflow-x-auto rounded-lg bg-slate-900">
                {lang && (
                  <div className="border-b border-slate-700 px-4 py-1 text-[10px] font-medium uppercase tracking-wide text-slate-400">
                    {lang}
                  </div>
                )}
                <pre className="px-4 py-3 text-xs text-slate-100">
                  <code>{children}</code>
                </pre>
              </div>
            );
          }
          return (
            <code
              className={`rounded px-1 py-0.5 font-mono text-xs ${isUser ? "bg-cyan-700 text-white" : "bg-slate-200 text-slate-800"}`}
              {...rest}
            >
              {children}
            </code>
          );
        },
        table({ children }) {
          return (
            <div className="my-2 overflow-x-auto">
              <table className="min-w-full border-collapse text-sm">{children}</table>
            </div>
          );
        },
        th({ children }) {
          return (
            <th className="border border-slate-300 bg-slate-100 px-3 py-1 text-left font-semibold">
              {children}
            </th>
          );
        },
        td({ children }) {
          return <td className="border border-slate-300 px-3 py-1">{children}</td>;
        },
        img({ src, alt }) {
          const resolved = src ? resolveUrl(src) : "";
          return (
            <img
              src={resolved}
              alt={alt ?? "image"}
              className="my-2 max-h-80 max-w-full rounded-lg border border-slate-200 object-contain shadow-sm"
            />
          );
        },
        a({ href, children }) {
          const resolved = href ? resolveUrl(href) : "";
          return (
            <a
              href={resolved}
              target="_blank"
              rel="noopener noreferrer"
              className="underline underline-offset-2"
            >
              {children}
            </a>
          );
        },
        p({ children }) {
          return <p className="mb-2 last:mb-0">{children}</p>;
        },
        pre({ children }) {
          return <>{children}</>;
        },
      }}
    >
      {content}
    </ReactMarkdown>
  );
}

// ── MessageList ───────────────────────────────────────────────────────────────

interface Props {
  messages: ChatMessage[];
}

export function MessageList({ messages }: Props) {
  return (
    <div className="flex flex-col gap-4 p-4">
      {messages.map((msg) => {
        const isUser = msg.role === "user";
        return (
          <div key={msg.id} className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[75%] rounded-2xl px-4 py-2 text-sm ${
                isUser ? "bg-cyan-600 text-white" : "bg-slate-100 text-slate-900"
              }`}
            >
              {/* Text content */}
              {msg.content && (
                <MarkdownContent content={msg.content} isUser={isUser} />
              )}

              {/* Structured attachments (only on freshly sent messages) */}
              {msg.attachments?.map((att) => (
                <AttachmentRenderer key={att.id} att={att} />
              ))}

              {msg.databaseQuery && (
                <DatabaseQueryPanel sql={msg.databaseQuery.sql} results={msg.databaseQuery.results} />
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

