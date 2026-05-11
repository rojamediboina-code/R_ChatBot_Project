'use client';

// =============================================================================
// QueryHistorySidebar — collapsible left sidebar showing past successful queries.
// Clicking a history item re-sends that question to the chat.
// =============================================================================

import type { QueryHistoryItem } from '@/types';

interface Props {
  history: QueryHistoryItem[];
  /** Re-sends the selected question as a new user message. */
  onSelectQuery: (question: string) => void;
  onClose: () => void;
}

export default function QueryHistorySidebar({ history, onSelectQuery, onClose }: Props) {
  return (
    <aside className="w-72 shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col h-full">
      {/* ── Header ──────────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-4 py-4 border-b border-gray-800 shrink-0">
        <div className="flex items-center gap-2">
          <svg
            className="w-4 h-4 text-gray-400"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2}
              d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
            />
          </svg>
          <span className="text-sm font-semibold text-gray-200">Query History</span>
        </div>

        {/* Close button */}
        <button
          onClick={onClose}
          className="p-1.5 rounded-lg hover:bg-gray-800 text-gray-500 hover:text-gray-200"
          title="Close sidebar"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* ── History list ─────────────────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto">
        {history.length === 0 ? (
          /* Empty state */
          <div className="flex flex-col items-center justify-center h-full gap-3 px-6 text-center">
            <svg
              className="w-10 h-10 text-gray-700"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={1.5}
                d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"
              />
            </svg>
            <p className="text-xs text-gray-600 leading-snug">
              Successful queries will appear here for quick re-use.
            </p>
          </div>
        ) : (
          /* History items */
          <ul className="divide-y divide-gray-800/60">
            {history.map((item) => (
              <li key={item.id}>
                <button
                  onClick={() => onSelectQuery(item.question)}
                  className="w-full px-4 py-3 text-left hover:bg-gray-800/60 transition-colors group"
                >
                  {/* Question text */}
                  <p className="text-sm text-gray-300 group-hover:text-white line-clamp-2 leading-snug">
                    {item.question}
                  </p>

                  {/* Metadata row */}
                  <div className="flex items-center gap-2 mt-1.5">
                    <span className="text-xs text-gray-600">
                      {item.timestamp instanceof Date
                        ? item.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                        : new Date(item.timestamp).toLocaleTimeString([], {
                            hour: '2-digit',
                            minute: '2-digit',
                          })}
                    </span>
                    <span className="text-gray-700 text-xs">·</span>
                    <span className="text-xs text-blue-500">
                      {item.rowCount} row{item.rowCount !== 1 ? 's' : ''}
                    </span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* ── Footer count ─────────────────────────────────────────────────────── */}
      {history.length > 0 && (
        <div className="px-4 py-3 border-t border-gray-800 shrink-0">
          <p className="text-xs text-gray-600">{history.length} saved query{history.length !== 1 ? 's' : ''}</p>
        </div>
      )}
    </aside>
  );
}
