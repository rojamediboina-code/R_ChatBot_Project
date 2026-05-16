import { useEffect, useRef, useState } from "react";

import { useAuth } from "../context/AuthContext";
import { DataframeQueryPanel } from "../components/chat/DataframeQueryPanel";
import { InputBar } from "../components/chat/InputBar";
import { MessageList } from "../components/chat/MessageList";
import { ModelSelector } from "../components/chat/ModelSelector";
import { ThreadSidebar } from "../components/chat/ThreadSidebar";
import { ResearchDigestPanel } from "../components/chat/ResearchDigestPanel";
import { TicTacToePanel } from "../components/chat/TicTacToePanel";
import {
  createThread,
  deleteThread,
  generateImageInThread,
  getModels,
  queryDatabase,
  getRagFiles,
  getThreadImages,
  getThreadMessages,
  reindexThreadRag,
  getThreads,
  streamChatInThread,
  updateThread,
} from "../lib/api";
import type { Attachment, ChatMessage, Thread, ThreadImageAsset } from "../types";

type QueryMode = "chat" | "database" | "dataframe" | "research" | "tictactoe";

function formatTextAttachmentsForLLM(attachments: Attachment[]): string {
  return attachments
    .map((att) => {
      switch (att.kind) {
        case "table":
          return `\n\n${att.content ?? ""}`;
        case "formula":
          return `\n\n$$\n${att.content ?? ""}\n$$`;
        case "code":
          return `\n\n\`\`\`${att.language ?? ""}\n${att.content ?? ""}\n\`\`\``;
        default:
          return "";
      }
    })
    .join("");
}

function toChatAttachmentPayload(attachments: Attachment[]): Array<{
  kind: string;
  url?: string;
  name?: string;
  mime_type?: string;
}> {
  return attachments
    .filter((att) => att.kind === "image" || att.kind === "video" || att.kind === "document")
    .map((att) => ({
      kind: att.kind,
      url: att.url,
      name: att.name,
      mime_type: att.mimeType,
    }));
}

export default function ChatPage() {
  const { user, logout } = useAuth();

  const [threads, setThreads] = useState<Thread[]>([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isGeneratingImage, setIsGeneratingImage] = useState(false);
  const [isCreatingThread, setIsCreatingThread] = useState(false);
  const [isLoadingMsgs, setIsLoadingMsgs] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reindexToast, setReindexToast] = useState<string | null>(null);
  const [models, setModels] = useState<string[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [modelsLoading, setModelsLoading] = useState(true);
  const [ragFiles, setRagFiles] = useState<Array<{ file_id: string; filename: string }>>([]);
  const [isReindexingRag, setIsReindexingRag] = useState(false);
  const [threadImages, setThreadImages] = useState<ThreadImageAsset[]>([]);
  const [queryMode, setQueryMode] = useState<QueryMode>("chat");
  const defaultModel = models[0] ?? "";
  const bottomRef = useRef<HTMLDivElement>(null);

  function resolveAssetUrl(url: string): string {
    if (url.startsWith("http://") || url.startsWith("https://")) return url;
    const base = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";
    return `${base}${url.startsWith("/") ? "" : "/"}${url}`;
  }

  async function refreshThreadImages(threadId: string) {
    const images = await getThreadImages(threadId).catch(() => []);
    setThreadImages(images);
  }

  // Load threads on mount
  useEffect(() => {
    getThreads()
      .then((ts) => {
        setThreads(ts);
        if (ts.length > 0) selectThread(ts[0].id);
      })
      .catch(() => {});
  }, []);

  // Fetch available models on mount
  useEffect(() => {
    getModels()
      .then((list) => {
        setModels(list);
        if (list.length > 0) {
          const preferred = list.find((m) => m.toLowerCase() === "gpt-4o");
          setSelectedModel(preferred ?? list[0]);
        }
      })
      .catch(() => {})
      .finally(() => setModelsLoading(false));
  }, []);

  // Auto-scroll on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!reindexToast) return;
    const timer = window.setTimeout(() => setReindexToast(null), 3500);
    return () => window.clearTimeout(timer);
  }, [reindexToast]);

  async function selectThread(threadId: string) {
    setActiveThreadId(threadId);
    setMessages([]);
    setRagFiles([]);
    setThreadImages([]);
    setError(null);
    setReindexToast(null);
    setIsLoadingMsgs(true);
    try {
      const [msgs, files, images] = await Promise.all([
        getThreadMessages(threadId),
        getRagFiles(threadId).catch(() => []),
        getThreadImages(threadId).catch(() => []),
      ]);
      setMessages(
        msgs.map((m) => ({ id: m.id, role: m.role as "user" | "assistant", content: m.content })),
      );
      setRagFiles(files);
      setThreadImages(images);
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

  async function handleSend(text: string, attachments: Attachment[] = []) {
    if (!activeThreadId || isStreaming || isGeneratingImage) return;
    setError(null);

    if (queryMode === "database") {
      const question = text.trim();
      if (!question) return;

      const assistantId = crypto.randomUUID();
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "user", content: question },
        { id: assistantId, role: "assistant", content: "Running database query..." },
      ]);
      setIsStreaming(true);

      try {
        const result = await queryDatabase(question, selectedModel || undefined);
        setMessages((prev) =>
          prev.map((message) =>
            message.id === assistantId
              ? {
                  ...message,
                  content: result.explanation || result.error || "Database query completed.",
                  databaseQuery: result.sql
                    ? {
                        sql: result.sql,
                        results: result.results,
                      }
                    : undefined,
                }
              : message,
          ),
        );
      } catch (err) {
        setError(err instanceof Error ? err.message : "Database query failed.");
        setMessages((prev) => prev.filter((message) => message.id !== assistantId));
      } finally {
        setIsStreaming(false);
      }
      return;
    }

    const contentForLLM = (text + formatTextAttachmentsForLLM(attachments)).trim();
    if (!contentForLLM) return;
    const structuredAttachments = toChatAttachmentPayload(attachments);

    const assistantId = crypto.randomUUID();
    const isFirstMessage = messages.length === 0;

    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: text, attachments },
      { id: assistantId, role: "assistant", content: "" },
    ]);
    setIsStreaming(true);

    try {
      await streamChatInThread(activeThreadId, contentForLLM, (token) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + token } : m)),
        );
      }, structuredAttachments, selectedModel || undefined);

      await refreshThreadImages(activeThreadId);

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

  async function handleGenerateImage(input: {
    prompt: string;
    style?: string;
    size?: "1024x1024" | "1536x1024" | "1024x1536";
  }) {
    if (!activeThreadId || isStreaming || isGeneratingImage) return;
    setError(null);

    const prompt = input.prompt.trim();
    if (!prompt) return;

    const userId = crypto.randomUUID();
    const assistantId = crypto.randomUUID();

    setMessages((prev) => [
      ...prev,
      { id: userId, role: "user", content: `Generate an image: ${prompt}` },
      { id: assistantId, role: "assistant", content: "Generating image..." },
    ]);

    setIsGeneratingImage(true);
    try {
      const result = await generateImageInThread(activeThreadId, input);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, content: result.assistant_content }
            : m,
        ),
      );

      await refreshThreadImages(activeThreadId);

      setThreads((prev) => {
        const active = prev.find((t) => t.id === activeThreadId);
        if (!active) return prev;
        return [active, ...prev.filter((t) => t.id !== activeThreadId)];
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate image.");
      setMessages((prev) => prev.filter((m) => m.id !== assistantId));
    } finally {
      setIsGeneratingImage(false);
    }
  }

  function handleDocIndexed(filename: string) {
    // Optimistically add the file to the RAG context indicator without re-fetching.
    setRagFiles((prev) => {
      const alreadyListed = prev.some((f) => f.filename === filename);
      if (alreadyListed) return prev;
      return [...prev, { file_id: crypto.randomUUID(), filename }];
    });
  }

  async function handleReindexRag() {
    if (!activeThreadId || isReindexingRag) return;
    setError(null);
    setIsReindexingRag(true);
    try {
      const result = await reindexThreadRag(activeThreadId);
      setRagFiles(result.files);
      const skippedSuffix = result.skipped_files
        ? `, skipped ${result.skipped_files}`
        : "";
      setReindexToast(
        `Re-index complete: ${result.indexed_files} files, ${result.indexed_chunks} chunks${skippedSuffix}.`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to re-index documents.");
    } finally {
      setIsReindexingRag(false);
    }
  }

  return (
    <div className="flex h-screen flex-col bg-slate-100">
      {/* Header */}
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-6 py-3 shadow-sm">
        <div className="flex h-8 w-8 items-center justify-center rounded-full bg-cyan-600">
          <span className="text-xs font-bold text-white">AI</span>
        </div>
        <div className="flex-1">
          <h1 className="text-sm font-semibold text-slate-900">Amzur AI Chat</h1>
          <p className="text-xs text-slate-500">
            {queryMode === "database"
              ? "Natural language SQL over Supabase"
              : queryMode === "dataframe"
                ? "Query CSV, XLSX or Google Sheets with AI"
                : queryMode === "research"
                  ? "Autonomous arXiv research digest agent"
                  : queryMode === "tictactoe"
                    ? "Play Tic Tac Toe against an AI agent"
                  : "Powered by LiteLLM"}
          </p>
        </div>
        <div className="flex items-center rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs">
          <button
            type="button"
            onClick={() => setQueryMode("chat")}
            className={`rounded-md px-3 py-1 font-medium ${queryMode === "chat" ? "bg-white text-cyan-700 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
          >
            Chat
          </button>
          <button
            type="button"
            onClick={() => setQueryMode("database")}
            className={`rounded-md px-3 py-1 font-medium ${queryMode === "database" ? "bg-white text-cyan-700 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
          >
            Database
          </button>
          <button
            type="button"
            onClick={() => setQueryMode("dataframe")}
            className={`rounded-md px-3 py-1 font-medium ${queryMode === "dataframe" ? "bg-white text-cyan-700 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
          >
            📊 Spreadsheet
          </button>
          <button
            type="button"
            onClick={() => setQueryMode("research")}
            className={`rounded-md px-3 py-1 font-medium ${queryMode === "research" ? "bg-white text-cyan-700 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
          >
            Research
          </button>
          <button
            type="button"
            onClick={() => setQueryMode("tictactoe")}
            className={`rounded-md px-3 py-1 font-medium ${queryMode === "tictactoe" ? "bg-white text-cyan-700 shadow-sm" : "text-slate-500 hover:text-slate-700"}`}
          >
            TIC TAC TOE
          </button>
        </div>
        <ModelSelector
          models={models}
          selected={selectedModel}
          defaultModel={defaultModel}
          loading={modelsLoading}
          onChange={setSelectedModel}
        />
        {(isStreaming || isGeneratingImage) && (
          <span className="animate-pulse text-xs text-cyan-600">Thinking…</span>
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
          {/* Dataframe Query Panel - full area takeover when active */}
          {queryMode === "dataframe" && (
            <DataframeQueryPanel selectedModel={selectedModel || undefined} />
          )}

          {queryMode === "research" && (
            <ResearchDigestPanel selectedModel={selectedModel || undefined} />
          )}

          {queryMode === "tictactoe" && <TicTacToePanel />}

          {queryMode !== "dataframe" && queryMode !== "research" && queryMode !== "tictactoe" && (
          <>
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
                <p className="text-lg">{queryMode === "database" ? "Ask your database" : "New conversation"}</p>
                <p className="text-sm">
                  {queryMode === "database"
                    ? "Ask a natural-language question and get SQL plus Supabase results."
                    : "Type a message below to get started."}
                </p>
              </div>
            ) : (
              <MessageList messages={messages} />
            )}
            {error && (
              <p className="mx-4 mb-2 rounded-lg bg-red-50 px-4 py-2 text-sm text-red-600">
                {error}
              </p>
            )}
            {reindexToast && (
              <p className="mx-4 mb-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700">
                {reindexToast}
              </p>
            )}
            <div ref={bottomRef} />
          </div>

          {activeThreadId && queryMode === "chat" && (
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-200 bg-cyan-50 px-4 py-2">
              <span className="text-xs font-medium text-cyan-700">📄 In context:</span>
              {ragFiles.length > 0 ? (
                ragFiles.map((f) => (
                  <span
                    key={f.file_id}
                    className="rounded-full border border-cyan-200 bg-white px-2 py-0.5 text-xs text-cyan-800"
                  >
                    {f.filename}
                  </span>
                ))
              ) : (
                <span className="text-xs text-cyan-700/80">No indexed documents yet.</span>
              )}
              <button
                type="button"
                onClick={handleReindexRag}
                disabled={isReindexingRag}
                className="ml-auto rounded-md border border-cyan-300 bg-white px-2 py-1 text-xs font-medium text-cyan-700 hover:bg-cyan-100 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isReindexingRag ? "Re-indexing..." : "Re-index files"}
              </button>
            </div>
          )}

          {threadImages.length > 0 && queryMode === "chat" && (
            <div className="border-t border-slate-200 bg-amber-50 px-4 py-2">
              <div className="mb-2 text-xs font-medium text-amber-700">🖼 Image history:</div>
              <div className="flex gap-2 overflow-x-auto pb-1">
                {threadImages.map((img) => (
                  <a
                    key={img.id}
                    href={resolveAssetUrl(img.storage_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="group block min-w-[84px]"
                    title={img.original_filename ?? img.prompt ?? img.source}
                  >
                    <img
                      src={resolveAssetUrl(img.storage_url)}
                      alt={img.original_filename ?? img.prompt ?? "Thread image"}
                      className="h-16 w-20 rounded-md border border-amber-200 object-cover shadow-sm transition group-hover:opacity-90"
                    />
                    <div className="mt-1 truncate text-[10px] text-amber-700">
                      {img.source === "generated" ? "Generated" : "Uploaded"}
                    </div>
                  </a>
                ))}
              </div>
            </div>
          )}

          <InputBar
            onSend={handleSend}
            onGenerateImage={handleGenerateImage}
            disabled={isStreaming || isGeneratingImage || !activeThreadId}
            threadId={activeThreadId ?? undefined}
            onDocIndexed={handleDocIndexed}
            placeholder={
              queryMode === "database"
                ? "Ask a database question… for example: Which employees have the highest salary?"
                : "Type a message… (Enter to send, Shift+Enter for new line)"
            }
            allowAttachments={queryMode === "chat"}
          />
          </>
          )}
        </div>
      </div>
    </div>
  );
}
