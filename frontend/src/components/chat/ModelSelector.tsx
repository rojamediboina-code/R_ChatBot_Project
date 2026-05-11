interface Props {
  models: string[];
  selected: string;
  defaultModel: string;
  loading: boolean;
  onChange: (model: string) => void;
}

/** Formats a raw model id into a readable label. */
function formatLabel(id: string): string {
  // e.g. "gemini/gemini-2.5-flash" → "Gemini 2.5 Flash"
  //      "gpt-4o-mini"             → "GPT-4o Mini"
  const name = id.includes("/") ? id.split("/").pop()! : id;
  return name
    .replace(/[-_]/g, " ")
    .replace(/\b(gpt|llm)\b/gi, (m) => m.toUpperCase())
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .trim();
}

export function ModelSelector({ models, selected, defaultModel, loading, onChange }: Props) {
  if (loading) {
    return (
      <span className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-400 animate-pulse">
        Loading models…
      </span>
    );
  }

  if (models.length === 0) return null;

  return (
    <div className="flex items-center gap-2">
      <label htmlFor="model-select" className="text-xs text-slate-500 whitespace-nowrap">
        Model:
      </label>
      <select
        id="model-select"
        value={selected}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 shadow-sm focus:outline-none focus:ring-2 focus:ring-cyan-500 max-w-[200px]"
        title={selected}
      >
        {models.map((m) => (
          <option key={m} value={m}>
            {formatLabel(m)}{m === defaultModel ? " (default)" : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
