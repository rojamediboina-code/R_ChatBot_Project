'use client';

// =============================================================================
// MessageBubble — renders a single chat message (user or assistant).
// For assistant messages it also shows the SQL toggle and results table.
// =============================================================================

import { useState } from 'react';
import QueryResults from './QueryResults';
import type { Message } from '@/types';

interface Props {
  message: Message;
}

export default function MessageBubble({ message }: Props) {
  const [showSQL, setShowSQL] = useState(false);
  const isUser = message.role === 'user';

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div className={`w-full ${isUser ? 'flex flex-col items-end' : ''}`}>
        {/* ── AI avatar label ────────────────────────────────────────────────── */}
        {!isUser && (
          <div className="flex items-center gap-2 mb-1.5">
            <div className="w-6 h-6 rounded-full bg-blue-600 flex items-center justify-center shrink-0">
              <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17H3a2 2 0 01-2-2V5a2 2 0 012-2h14a2 2 0 012 2v10a2 2 0 01-2 2h-2"
                />
              </svg>
            </div>
            <span className="text-xs text-gray-400">AI Assistant</span>
          </div>
        )}

        {/* ── Main message bubble ────────────────────────────────────────────── */}
        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed max-w-2xl ${
            isUser
              ? 'bg-blue-600 text-white rounded-tr-sm'
              : message.error
              ? 'bg-gray-800 text-gray-100 rounded-tl-sm border border-red-500/30'
              : 'bg-gray-800 text-gray-100 rounded-tl-sm'
          }`}
        >
          {message.error ? (
            /* ── Error state ───────────────────────────────────────────────── */
            <div className="flex items-start gap-2">
              <svg
                className="w-4 h-4 text-red-400 mt-0.5 shrink-0"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                />
              </svg>
              <div>
                <p className="text-red-400 font-medium text-xs mb-1">Error</p>
                <p className="text-gray-300">{message.error}</p>
              </div>
            </div>
          ) : (
            /* ── Normal text content ───────────────────────────────────────── */
            <p className="whitespace-pre-wrap">{message.content}</p>
          )}
        </div>

        {/* ── SQL toggle (assistant only) ────────────────────────────────────── */}
        {!isUser && message.sql && (
          <div className="mt-2 max-w-2xl w-full">
            <button
              onClick={() => setShowSQL((s) => !s)}
              className="flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-300 py-1 transition-colors"
            >
              <svg
                className={`w-3 h-3 transition-transform duration-150 ${showSQL ? 'rotate-90' : ''}`}
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
              </svg>
              {showSQL ? 'Hide SQL' : 'View generated SQL'}
            </button>

            {showSQL && (
              <div className="mt-1 bg-gray-950 border border-gray-700 rounded-xl overflow-hidden">
                {/* Code block header */}
                <div className="flex items-center justify-between px-4 py-2 border-b border-gray-700 bg-gray-900">
                  <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">
                    PostgreSQL
                  </span>
                  <button
                    onClick={() => navigator.clipboard.writeText(message.sql!)}
                    className="text-xs text-gray-500 hover:text-gray-200 transition-colors flex items-center gap-1"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"
                      />
                    </svg>
                    Copy
                  </button>
                </div>
                {/* SQL code */}
                <pre className="px-4 py-3 text-xs text-emerald-400 overflow-x-auto font-mono leading-relaxed">
                  {message.sql}
                </pre>
              </div>
            )}
          </div>
        )}

        {/* ── Results table (assistant only) ────────────────────────────────── */}
        {!isUser && message.results && (
          <div className="mt-3 max-w-full w-full">
            <QueryResults results={message.results} />
          </div>
        )}

        {/* ── Timestamp ─────────────────────────────────────────────────────── */}
        <div className={`mt-1 ${isUser ? 'text-right' : 'text-left'}`}>
          <span className="text-xs text-gray-700">
            {message.timestamp instanceof Date
              ? message.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
              : new Date(message.timestamp).toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                })}
          </span>
        </div>
      </div>
    </div>
  );
}
