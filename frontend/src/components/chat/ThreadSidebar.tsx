import type { Thread } from "../../types";

interface Props {
  threads: Thread[];
  activeThreadId: string | null;
  onSelect: (threadId: string) => void;
  onNewChat: () => void;
  onRename: (threadId: string) => void;
  onDelete: (threadId: string) => void;
  isCreating: boolean;
}

export function ThreadSidebar({
  threads,
  activeThreadId,
  onSelect,
  onNewChat,
  onRename,
  onDelete,
  isCreating,
}: Props) {
  return (
    <aside className="flex h-full w-64 flex-shrink-0 flex-col border-r border-slate-200 bg-slate-50">
      <div className="p-3">
        <button
          onClick={onNewChat}
          disabled={isCreating}
          className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white py-2 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
        >
          <span className="text-lg leading-none">+</span>
          {isCreating ? "Creating…" : "New Chat"}
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-2 pb-3">
        {threads.length === 0 ? (
          <p className="px-2 py-4 text-center text-xs text-slate-400">No chats yet</p>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {threads.map((thread) => (
              <li key={thread.id}>
                <div
                  className={`group flex items-center gap-1 rounded-lg px-2 py-1 ${
                    activeThreadId === thread.id ? "bg-indigo-100" : "hover:bg-slate-200"
                  }`}
                >
                  <button
                    onClick={() => onSelect(thread.id)}
                    className={`flex-1 truncate rounded-md px-1 py-1 text-left text-sm transition-colors ${
                      activeThreadId === thread.id
                        ? "font-medium text-indigo-800"
                        : "text-slate-700"
                    }`}
                    title={thread.title}
                  >
                    {thread.title}
                  </button>
                  <button
                    onClick={() => onRename(thread.id)}
                    className="hidden rounded px-1.5 py-1 text-xs text-slate-500 hover:bg-slate-300 hover:text-slate-700 group-hover:inline"
                    aria-label="Rename thread"
                    title="Rename"
                  >
                    Rename
                  </button>
                  <button
                    onClick={() => onDelete(thread.id)}
                    className="hidden rounded px-1.5 py-1 text-xs text-rose-500 hover:bg-rose-100 hover:text-rose-700 group-hover:inline"
                    aria-label="Delete thread"
                    title="Delete"
                  >
                    Delete
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
}
