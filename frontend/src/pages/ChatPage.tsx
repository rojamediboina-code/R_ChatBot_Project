import { useEffect, useRef, useState } from "react";

import { useAuth } from "../context/AuthContext";
import { InputBar } from "../components/chat/InputBar";
import { MessageList } from "../components/chat/MessageList";
import { ThreadSidebar } from "../components/chat/ThreadSidebar";
import {
  createThread,
  deleteThread,
  getThreadMessages,
  getThreads,
  streamChatInThread,
  updateThread,
} from "../lib/api";
import type { ChatMessage, Thread } from "../types";

export default function ChatPage() {
  const { user, logout } = useAuth();

  const [threads, setThreads] = useState<Thread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isCreatingThread, setIsCreatingThread] = useState(false);
  const [isLoadingMsgs, setIsLoadingMsgs] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Load threads on mount
  useEffect(() => {
    getThreads()
      .then((ts) => {
        setThreads(ts);
        if (ts.length > 0) selectThread(ts[0].id);
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Auto-scroll on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function selectThread(threadId: string) {
    setActiveThreadId(threadId);
    setMessages([]);
    setError(null);
    setIsLoadingMsgs(true);
    try {
      const msgs = await getThreadMessages(threadId);
      setMessages(
        msgs.map((m) => ({ id: m.id, role: m.role as "user" | "assistant", content: m.content })),
      );
    } catch {
      setError("Failed to load messages.");
    } finally {
      setIsLoadingMsgs(false);
    }
  }

  async function handleNewChat() {
    setIsCreatingThread(true);
    try {
      const thread = await createThread();
      setThreads((prev) => [thread, ...prev]);
      setActiveThreadId(thread.id);
      setMessages([]);
      setError(null);
    } catch {
      setError("Could not create a new chat.");
    } finally {
      setIsCreatingThread(false);
    }
  }

  async function handleRenameThread(threadId: string) {
    const current = threads.find((t) => t.id === threadId);
    if (!current) return;
    const nextTitle = window.prompt("Rename chat", current.title);
    if (nextTitle === null) return;

    const trimmed = nextTitle.trim();
    if (!trimmed) {
      setError("Thread title cannot be empty.");
      return;
    }

    try {
      const updated = await updateThread(threadId, trimmed);
      setThreads((prev) => prev.map((t) => (t.id === threadId ? updated : t)));
      setError(null);
    } catch {
      setError("Could not rename chat.");
    }
  }

  async function handleDeleteThread(threadId: string) {
    const confirmed = window.confirm("Delete this chat thread? This cannot be undone.");
    if (!confirmed) return;

    try {
      await deleteThread(threadId);

      const remaining = threads.filter((t) => t.id !== threadId);
      setThreads(remaining);

      if (activeThreadId === threadId) {
        if (remaining.length > 0) {
          await selectThread(remaining[0].id);
        } else {
          setActiveThreadId(null);
          setMessages([]);
        }
      }

      setError(null);
    } catch {
      setError("Could not delete chat.");
    }
  }

  async function handleSend(text: string) {
    if (!activeThreadId || isStreaming) return;
    setError(null);

    const assistantId = crypto.randomUUID();
    const isFirstMessage = messages.length === 0;

    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: text },
      { id: assistantId, role: "assistant", content: "" },
    ]);
    setIsStreaming(true);

    try {
      await streamChatInThread(activeThreadId, text, (token) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + token } : m)),
        );
      });

      // Pull backend-updated title so AI-generated thread naming appears immediately.
      if (isFirstMessage) {
        try {
          const refreshed = await getThreads();
          setThreads(refreshed);
        } catch {
          // Keep existing local thread list if refresh fails.
        }
      }

      // Move active thread to top
      setThreads((prev) => {
        const active = prev.find((t) => t.id === activeThreadId);
        if (!active) return prev;
        return [active, ...prev.filter((t) => t.id !== activeThreadId)];
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setMessages((prev) => prev.filter((m) => m.id !== assistantId));
    } finally {
      setIsStreaming(false);
    }
  }

  return (
    <div className="flex h-screen flex-col bg-white">
      {/* Header */}
      <header className="flex items-center gap-3 border-b border-slate-200 px-6 py-3 shadow-sm">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-600">
          <span className="text-xs font-bold text-white">AI</span>
        </div>
        <div className="flex-1">
          <h1 className="text-sm font-semibold text-slate-900">Amzur AI Chat</h1>
          <p className="text-xs text-slate-500">Powered by Gemini via LiteLLM</p>
        </div>
        {isStreaming && (
          <span className="animate-pulse text-xs text-indigo-500">Thinking…</span>
        )}
        <span className="text-xs text-slate-500">{user?.email}</span>
        <button
          onClick={logout}
          className="rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 hover:text-slate-700"
        >
          Sign out
        </button>
      </header>

      {/* Body */}
      <div className="flex flex-1 overflow-hidden">
        <ThreadSidebar
          threads={threads}
          activeThreadId={activeThreadId}
          onSelect={selectThread}
          onNewChat={handleNewChat}
          onRename={handleRenameThread}
          onDelete={handleDeleteThread}
          isCreating={isCreatingThread}
        />

        {/* Chat area */}
        <div className="flex flex-1 flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto">
            {!activeThreadId ? (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-slate-400">
                <p className="text-lg">👋 Welcome, {user?.email?.split("@")[0]}!</p>
                <p className="text-sm">Select a chat or start a new one.</p>
              </div>
            ) : isLoadingMsgs ? (
              <div className="flex h-full items-center justify-center text-sm text-slate-400">
                Loading messages…
              </div>
            ) : messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-slate-400">
                <p className="text-lg">New conversation</p>
                <p className="text-sm">Type a message below to get started.</p>
              </div>
            ) : (
              <MessageList messages={messages} />
            )}
            {error && (
              <p className="mx-4 mb-2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-600">
                {error}
              </p>
            )}
            <div ref={bottomRef} />
          </div>

          <InputBar onSend={handleSend} disabled={isStreaming || !activeThreadId} />
        </div>
      </div>
    </div>
  );
}
