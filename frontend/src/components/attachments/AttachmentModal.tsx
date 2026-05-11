import { useEffect, useRef, useState } from "react";
import type { Attachment, AttachmentKind } from "../../types";

type ConfirmPayload = Omit<Attachment, "id">;

interface Props {
  type: Exclude<AttachmentKind, "image" | "video" | "document">;
  onConfirm: (att: ConfirmPayload) => void;
  onClose: () => void;
}

// ── Table builder ─────────────────────────────────────────────────────────────

const MAX_ROWS = 10;
const MAX_COLS = 8;

function TableBuilder({
  onConfirm,
  onClose,
}: {
  onConfirm: (att: ConfirmPayload) => void;
  onClose: () => void;
}) {
  const [rows, setRows] = useState(3);
  const [cols, setCols] = useState(3);
  const [data, setData] = useState<string[][]>(() =>
    Array.from({ length: 3 }, () => Array(3).fill("")),
  );

  function resize(newRows: number, newCols: number) {
    const r = Math.min(Math.max(newRows, 1), MAX_ROWS);
    const c = Math.min(Math.max(newCols, 1), MAX_COLS);
    setRows(r);
    setCols(c);
    setData((prev) =>
      Array.from({ length: r }, (_, ri) =>
        Array.from({ length: c }, (_, ci) => prev[ri]?.[ci] ?? ""),
      ),
    );
  }

  function setCell(r: number, c: number, val: string) {
    setData((prev) =>
      prev.map((row, ri) =>
        ri === r ? row.map((cell, ci) => (ci === c ? val : cell)) : row,
      ),
    );
  }

  function toMarkdown(): string {
    const lines: string[] = [];
    // Row 0 = header
    lines.push("| " + data[0].map((c) => c || " ").join(" | ") + " |");
    lines.push("| " + Array(cols).fill("---").join(" | ") + " |");
    for (let r = 1; r < rows; r++) {
      lines.push("| " + data[r].map((c) => c || " ").join(" | ") + " |");
    }
    return lines.join("\n");
  }

  function handleConfirm() {
    const content = toMarkdown();
    onConfirm({ kind: "table", content });
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-4 text-sm text-slate-600">
        <label className="flex items-center gap-2">
          Rows
          <input
            type="number"
            min={1}
            max={MAX_ROWS}
            value={rows}
            onChange={(e) => resize(Number(e.target.value), cols)}
            className="w-14 rounded border border-slate-300 px-2 py-1 text-center text-sm"
          />
        </label>
        <label className="flex items-center gap-2">
          Columns
          <input
            type="number"
            min={1}
            max={MAX_COLS}
            value={cols}
            onChange={(e) => resize(rows, Number(e.target.value))}
            className="w-14 rounded border border-slate-300 px-2 py-1 text-center text-sm"
          />
        </label>
        <span className="text-xs text-slate-400">Row 1 is the header row</span>
      </div>

      <div className="overflow-auto rounded border border-slate-200">
        <table className="min-w-full border-collapse">
          <tbody>
            {data.map((row, ri) => (
              <tr key={ri} className={ri === 0 ? "bg-slate-100" : ""}>
                {row.map((cell, ci) => (
                  <td key={ci} className="border border-slate-200 p-0.5">
                    <input
                      value={cell}
                      onChange={(e) => setCell(ri, ci, e.target.value)}
                      placeholder={ri === 0 ? `Header ${ci + 1}` : `Row ${ri} Col ${ci + 1}`}
                      className="w-28 bg-transparent px-2 py-1 text-xs outline-none focus:bg-cyan-50"
                    />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ModalActions onConfirm={handleConfirm} onClose={onClose} confirmLabel="Insert Table" />
    </div>
  );
}

// ── Formula editor ────────────────────────────────────────────────────────────

function FormulaEditor({
  onConfirm,
  onClose,
}: {
  onConfirm: (att: ConfirmPayload) => void;
  onClose: () => void;
}) {
  const [latex, setLatex] = useState("");

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-slate-500">
        Enter a LaTeX formula. Use{" "}
        <code className="rounded bg-slate-100 px-1 font-mono">E = mc^2</code>{" "}
        style inline math or full equations.
      </p>
      <textarea
        rows={4}
        autoFocus
        placeholder="e.g. \int_0^\infty e^{-x^2} dx = \frac{\sqrt{\pi}}{2}"
        value={latex}
        onChange={(e) => setLatex(e.target.value)}
        className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
      />
      {latex.trim() && (
        <div className="rounded bg-slate-50 px-3 py-2 text-xs text-slate-500">
          <span className="font-medium">Preview (raw LaTeX):</span>{" "}
          <span className="font-mono">{latex}</span>
        </div>
      )}
      <ModalActions
        onConfirm={() => onConfirm({ kind: "formula", content: latex.trim() })}
        onClose={onClose}
        confirmLabel="Insert Formula"
        disabled={!latex.trim()}
      />
    </div>
  );
}

// ── Code editor ───────────────────────────────────────────────────────────────

const CODE_LANGUAGES = [
  "plaintext",
  "python",
  "javascript",
  "typescript",
  "java",
  "c",
  "cpp",
  "csharp",
  "go",
  "rust",
  "bash",
  "sql",
  "html",
  "css",
  "json",
  "yaml",
  "markdown",
];

function CodeEditor({
  onConfirm,
  onClose,
}: {
  onConfirm: (att: ConfirmPayload) => void;
  onClose: () => void;
}) {
  const [language, setLanguage] = useState("plaintext");
  const [code, setCode] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Handle Tab key inside the code editor
  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Tab") {
      e.preventDefault();
      const ta = textareaRef.current!;
      const start = ta.selectionStart;
      const end = ta.selectionEnd;
      const newCode = code.substring(0, start) + "  " + code.substring(end);
      setCode(newCode);
      requestAnimationFrame(() => {
        ta.selectionStart = ta.selectionEnd = start + 2;
      });
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <label className="text-sm font-medium text-slate-600">Language</label>
        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="rounded border border-slate-300 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
        >
          {CODE_LANGUAGES.map((l) => (
            <option key={l} value={l}>
              {l}
            </option>
          ))}
        </select>
      </div>
      <textarea
        ref={textareaRef}
        rows={10}
        autoFocus
        placeholder="Paste or type your code here…"
        value={code}
        onChange={(e) => setCode(e.target.value)}
        onKeyDown={handleKeyDown}
        spellCheck={false}
        className="w-full rounded-lg border border-slate-300 bg-slate-900 px-3 py-2 font-mono text-sm text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-500"
      />
      <ModalActions
        onConfirm={() => onConfirm({ kind: "code", content: code, language })}
        onClose={onClose}
        confirmLabel="Insert Code"
        disabled={!code.trim()}
      />
    </div>
  );
}

// ── Shared action row ─────────────────────────────────────────────────────────

function ModalActions({
  onConfirm,
  onClose,
  confirmLabel,
  disabled = false,
}: {
  onConfirm: () => void;
  onClose: () => void;
  confirmLabel: string;
  disabled?: boolean;
}) {
  return (
    <div className="flex justify-end gap-2">
      <button
        type="button"
        onClick={onClose}
        className="rounded-lg border border-slate-300 px-4 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
      >
        Cancel
      </button>
      <button
        type="button"
        disabled={disabled}
        onClick={onConfirm}
        className="rounded-lg bg-cyan-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-cyan-700 disabled:opacity-50"
      >
        {confirmLabel}
      </button>
    </div>
  );
}

// ── Modal shell ───────────────────────────────────────────────────────────────

const TITLES: Record<Props["type"], string> = {
  table: "Insert Table",
  formula: "Insert Formula",
  code: "Insert Code Block",
};

export function AttachmentModal({ type, onConfirm, onClose }: Props) {
  // Close on Escape
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-2xl rounded-xl bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-800">{TITLES[type]}</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Body */}
        <div className="px-6 py-5">
          {type === "table" && <TableBuilder onConfirm={onConfirm} onClose={onClose} />}
          {type === "formula" && <FormulaEditor onConfirm={onConfirm} onClose={onClose} />}
          {type === "code" && <CodeEditor onConfirm={onConfirm} onClose={onClose} />}
        </div>
      </div>
    </div>
  );
}
