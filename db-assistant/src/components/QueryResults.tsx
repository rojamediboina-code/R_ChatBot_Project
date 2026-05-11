// =============================================================================
// QueryResults — renders a SQL result set as a scrollable, styled table.
// =============================================================================

import type { QueryResult } from '@/types';

interface Props {
  results: QueryResult;
}

export default function QueryResults({ results }: Props) {
  // ── Empty state ─────────────────────────────────────────────────────────────
  if (results.rowCount === 0) {
    return (
      <div className="bg-gray-900 border border-gray-700 rounded-xl px-4 py-6 text-center">
        <svg
          className="w-8 h-8 text-gray-600 mx-auto mb-2"
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={1.5}
            d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
          />
        </svg>
        <p className="text-sm text-gray-500">No results found for this query.</p>
      </div>
    );
  }

  return (
    <div className="bg-gray-900 border border-gray-700 rounded-xl overflow-hidden">
      {/* ── Stats bar ────────────────────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-gray-700 bg-gray-800/60">
        <span className="text-xs font-medium text-gray-400">
          {results.rowCount} row{results.rowCount !== 1 ? 's' : ''}
        </span>
        <span className="text-xs text-gray-600">{results.executionTime} ms</span>
      </div>

      {/* ── Scrollable table ─────────────────────────────────────────────────── */}
      <div className="overflow-x-auto max-h-80">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-700 bg-gray-800/30 sticky top-0">
              {results.columns.map((col) => (
                <th
                  key={col}
                  className="px-4 py-2.5 text-left text-xs font-semibold text-gray-300 uppercase tracking-wider whitespace-nowrap"
                >
                  {col}
                </th>
              ))}
            </tr>
          </thead>

          <tbody className="divide-y divide-gray-800">
            {results.rows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                className="hover:bg-gray-800/40 transition-colors"
              >
                {results.columns.map((col) => (
                  <td
                    key={col}
                    className="px-4 py-2.5 text-gray-300 whitespace-nowrap max-w-xs truncate"
                    title={row[col] !== null ? String(row[col]) : 'null'}
                  >
                    {row[col] === null ? (
                      <span className="text-gray-600 italic text-xs">null</span>
                    ) : (
                      String(row[col])
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* ── Truncation warning ───────────────────────────────────────────────── */}
      {results.rowCount >= 100 && (
        <div className="px-4 py-2 border-t border-gray-700 bg-gray-800/30">
          <p className="text-xs text-amber-500/80">
            Results are capped at 100 rows. Add a LIMIT clause to your question for more control.
          </p>
        </div>
      )}
    </div>
  );
}
