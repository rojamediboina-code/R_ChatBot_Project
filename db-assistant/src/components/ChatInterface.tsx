'use client';

// =============================================================================
// ChatInterface — the main orchestration component.
//
// Responsibilities:
//   • Manages message list, input state, loading flag, and query history.
//   • Sends questions to POST /api/query and handles responses.
//   • Renders the header, sidebar, message feed, example prompts, and input bar.
// =============================================================================

import { useState, useRef, useEffect, useCallback } from 'react';
import MessageBubble from './MessageBubble';
import QueryHistorySidebar from './QueryHistorySidebar';
import ExamplePrompts from './ExamplePrompts';
import LoadingSpinner from './LoadingSpinner';
import type {
  Message,
  QueryHistoryItem,
  ApiQueryResponse,
  ApiConnectionResponse,
} from '@/types';

type ConnectionState = 'checking' | 'connected' | 'disconnected';

export default function ChatInterface() {
  // ── State ──────────────────────────────────────────────────────────────────
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [showSidebar, setShowSidebar] = useState(true);
  const [queryHistory, setQueryHistory] = useState<QueryHistoryItem[]>([]);
  const [connectionState, setConnectionState] = useState<ConnectionState>('checking');
  const [connectionInfo, setConnectionInfo] = useState<string>('Checking database connection...');

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const checkConnection = useCallback(async (showCheckingState = true) => {
    if (showCheckingState) {
      setConnectionState('checking');
      setConnectionInfo('Checking database connection...');
    }

    try {
      const res = await fetch('/api/connection', {
        method: 'GET',
        cache: 'no-store',
      });
      const data: ApiConnectionResponse = await res.json();

      if (res.ok && data.connected) {
        const tableText = data.tableCount === 1 ? '1 table detected' : `${data.tableCount ?? 0} tables detected`;
        setConnectionState('connected');
        setConnectionInfo(tableText);
        return;
      }

      setConnectionState('disconnected');
      setConnectionInfo(data.error || 'Unable to connect to Supabase.');
    } catch {
      setConnectionState('disconnected');
      setConnectionInfo('Unable to reach the API server.');
    }
  }, []);

  // Auto-scroll to the latest message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Check DB connectivity once when the chat loads
  useEffect(() => {
    let cancelled = false;

    async function initConnectionCheck() {
      try {
        const res = await fetch('/api/connection', {
          method: 'GET',
          cache: 'no-store',
        });
        const data: ApiConnectionResponse = await res.json();

        if (cancelled) return;

        if (res.ok && data.connected) {
          const tableText =
            data.tableCount === 1 ? '1 table detected' : `${data.tableCount ?? 0} tables detected`;
          setConnectionState('connected');
          setConnectionInfo(tableText);
          return;
        }

        setConnectionState('disconnected');
        setConnectionInfo(data.error || 'Unable to connect to Supabase.');
      } catch {
        if (cancelled) return;
        setConnectionState('disconnected');
        setConnectionInfo('Unable to reach the API server.');
      }
    }

    void initConnectionCheck();

    return () => {
      cancelled = true;
    };
  }, []);

  // ── Core: send a question to the API ─────────────────────────────────────
  const sendMessage = useCallback(
    async (question: string) => {
      const trimmed = question.trim();
      if (!trimmed || isLoading) return;

      // Append the user message immediately for instant feedback
      const userMessage: Message = {
        id: crypto.randomUUID(),
        role: 'user',
        content: trimmed,
        timestamp: new Date(),
      };
      setMessages((prev) => [...prev, userMessage]);
      setInput('');
      setIsLoading(true);

      try {
        // Build conversation history for OpenAI context (last 10 turns)
        const conversationHistory = messages.slice(-10).map((m) => ({
          role: m.role,
          content: m.content,
        }));

        const res = await fetch('/api/query', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question: trimmed, conversationHistory }),
        });

        const data: ApiQueryResponse = await res.json();

        // Build the assistant reply message
        const assistantMessage: Message = {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: data.explanation || data.error || 'Query processed.',
          sql: data.sql,
          results: data.results,
          error: data.error,
          timestamp: new Date(),
        };

        setMessages((prev) => [...prev, assistantMessage]);

        // Add to history only on success
        if (data.sql && !data.error && data.results) {
          const historyItem: QueryHistoryItem = {
            id: crypto.randomUUID(),
            question: trimmed,
            sql: data.sql,
            timestamp: new Date(),
            rowCount: data.results.rowCount,
          };
          // Keep at most 50 entries
          setQueryHistory((prev) => [historyItem, ...prev].slice(0, 50));
        }
      } catch (err) {
        const errorMessage: Message = {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: 'Something went wrong. Please try again.',
          error: err instanceof Error ? err.message : 'Unexpected error',
          timestamp: new Date(),
        };
        setMessages((prev) => [...prev, errorMessage]);
      } finally {
        setIsLoading(false);
        // Re-focus the textarea after the response arrives
        textareaRef.current?.focus();
      }
    },
    [messages, isLoading]
  );

  // ── Input handlers ────────────────────────────────────────────────────────
  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    sendMessage(input);
  };

  // Send on Enter; allow Shift+Enter for newlines
  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="flex w-full h-full overflow-hidden">
      {/* ── Left sidebar (query history) ──────────────────────────────────── */}
      {showSidebar && (
        <QueryHistorySidebar
          history={queryHistory}
          onSelectQuery={sendMessage}
          onClose={() => setShowSidebar(false)}
        />
      )}

      {/* ── Main chat area ────────────────────────────────────────────────── */}
      <div className="flex flex-col flex-1 min-w-0 bg-gray-950">
        {/* ── Header ──────────────────────────────────────────────────────── */}
        <header className="flex items-center gap-3 px-5 py-3.5 border-b border-gray-800 bg-gray-900 shrink-0">
          {/* Sidebar toggle (shown when sidebar is hidden) */}
          {!showSidebar && (
            <button
              onClick={() => setShowSidebar(true)}
              className="p-2 rounded-lg hover:bg-gray-800 text-gray-400 hover:text-gray-200"
              title="Show query history"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h7" />
              </svg>
            </button>
          )}

          {/* Logo + title */}
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-blue-500 to-blue-700 flex items-center justify-center shrink-0">
              <svg className="w-4.5 h-4.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21 3.582 4 8 4s8 1.79 8 4"
                />
              </svg>
            </div>
            <div>
              <h1 className="text-base font-semibold leading-none">AI Database Assistant</h1>
              <p className="text-xs text-gray-500 leading-none mt-0.5">
                Powered by GPT-4o + Supabase
              </p>
            </div>
          </div>

          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={checkConnection}
              className={`flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full border transition-colors ${
                connectionState === 'connected'
                  ? 'text-emerald-500/90 bg-emerald-500/10 border-emerald-500/20 hover:bg-emerald-500/15'
                  : connectionState === 'disconnected'
                    ? 'text-rose-400/90 bg-rose-500/10 border-rose-500/20 hover:bg-rose-500/15'
                    : 'text-amber-400/90 bg-amber-500/10 border-amber-500/20 hover:bg-amber-500/15'
              }`}
              title={connectionInfo}
            >
              {connectionState === 'checking' ? (
                <LoadingSpinner size="sm" />
              ) : connectionState === 'connected' ? (
                <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                  <path
                    fillRule="evenodd"
                    d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z"
                    clipRule="evenodd"
                  />
                </svg>
              ) : (
                <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                  <path
                    fillRule="evenodd"
                    d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l6.518 11.591c.75 1.334-.213 2.99-1.742 2.99H3.48c-1.53 0-2.492-1.656-1.743-2.99L8.257 3.1zM11 13a1 1 0 10-2 0 1 1 0 002 0zm-1-7a1 1 0 00-1 1v4a1 1 0 102 0V7a1 1 0 00-1-1z"
                    clipRule="evenodd"
                  />
                </svg>
              )}
              {connectionState === 'connected'
                ? 'DB connected'
                : connectionState === 'disconnected'
                  ? 'DB disconnected'
                  : 'Checking DB'}
            </button>

            {/* Security badge */}
            <div className="flex items-center gap-1.5 text-xs text-emerald-500/80 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-1 rounded-full">
              <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 20 20">
                <path
                  fillRule="evenodd"
                  d="M5 9V7a5 5 0 0110 0v2a2 2 0 012 2v5a2 2 0 01-2 2H5a2 2 0 01-2-2v-5a2 2 0 012-2zm8-2v2H7V7a3 3 0 016 0z"
                  clipRule="evenodd"
                />
              </svg>
              SELECT only
            </div>
          </div>
        </header>

        {/* ── Message feed ──────────────────────────────────────────────────── */}
        <div className="flex-1 overflow-y-auto px-4 py-6 space-y-5">
          {/* Empty state */}
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full gap-10">
              <div className="text-center">
                <div className="w-16 h-16 rounded-2xl bg-blue-600/10 border border-blue-500/20 flex items-center justify-center mx-auto mb-4">
                  <svg className="w-8 h-8 text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                  </svg>
                </div>
                <h2 className="text-2xl font-bold text-gray-100 mb-2">
                  Ask your database anything
                </h2>
                <p className="text-gray-500 max-w-sm">
                  Type a question in natural language and I&apos;ll convert it into SQL and return the results instantly.
                </p>
              </div>
              <ExamplePrompts onSelect={sendMessage} />
            </div>
          )}

          {/* Render messages */}
          {messages.map((message) => (
            <MessageBubble key={message.id} message={message} />
          ))}

          {/* Loading indicator */}
          {isLoading && (
            <div className="flex justify-start">
              <div className="bg-gray-800 rounded-2xl rounded-tl-sm px-4 py-3 flex items-center gap-2.5">
                <LoadingSpinner size="sm" />
                <span className="text-gray-400 text-sm">Generating SQL query…</span>
              </div>
            </div>
          )}

          {/* Invisible anchor for auto-scroll */}
          <div ref={messagesEndRef} />
        </div>

        {/* ── Input bar ─────────────────────────────────────────────────────── */}
        <div className="px-4 py-4 border-t border-gray-800 bg-gray-900 shrink-0">
          <form onSubmit={handleSubmit} className="flex items-end gap-3 max-w-4xl mx-auto">
            <div className="flex-1 relative">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask a question about your database… (Enter to send)"
                rows={1}
                disabled={isLoading}
                className="w-full bg-gray-800 border border-gray-700 rounded-xl px-4 py-3 text-gray-100 placeholder-gray-500 resize-none overflow-hidden focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:opacity-60 transition-all"
                style={{ minHeight: '48px', maxHeight: '180px' }}
              />
            </div>

            <button
              type="submit"
              disabled={isLoading || !input.trim()}
              className="h-12 px-5 bg-blue-600 hover:bg-blue-500 disabled:bg-gray-700 disabled:cursor-not-allowed rounded-xl font-medium flex items-center gap-2 transition-colors shrink-0"
            >
              {isLoading ? (
                <LoadingSpinner size="sm" />
              ) : (
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
                </svg>
              )}
              Send
            </button>
          </form>

          <p className="text-center text-xs text-gray-700 mt-2">
            Only SELECT queries are executed — your data is safe.
          </p>
        </div>
      </div>
    </div>
  );
}
