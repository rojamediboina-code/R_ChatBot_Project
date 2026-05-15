import { type FormEvent, useRef, useState } from "react";
import { queryDataframe, type DataframeQueryResponse } from "../../lib/api";

interface Props {
  selectedModel?: string;
}

type SourceMode = "file" | "google_sheet";

export function DataframeQueryPanel({ selectedModel }: Props) {
  const [sourceMode, setSourceMode] = useState<SourceMode>("file");
  const [file, setFile] = useState<File | null>(null);
  const [sheetUrl, setSheetUrl] = useState("");
  const [sheetId, setSheetId] = useState("");
  const [worksheet, setWorksheet] = useState("");
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<DataframeQueryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0] ?? null;
    setFile(f);
    setResult(null);
    setError(null);
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;

    const hasFile = sourceMode === "file" && !!file;
    const hasSheet =
      sourceMode === "google_sheet" && (sheetUrl.trim().length > 0 || sheetId.trim().length > 0);

    if (!hasFile && !hasSheet) {
      setError(
        sourceMode === "file"
          ? "Please select a CSV or XLSX file."
          : "Please enter a Google Sheet URL or Sheet ID.",
      );
      return;
    }

    setLoading(true);
    setResult(null);
    setError(null);

    try {
      const response = await queryDataframe({
        question: question.trim(),
        model: selectedModel || undefined,
        file: hasFile ? file! : undefined,
        google_sheet_url: sourceMode === "google_sheet" && sheetUrl.trim() ? sheetUrl.trim() : undefined,
        google_sheet_id: sourceMode === "google_sheet" && sheetId.trim() ? sheetId.trim() : undefined,
        worksheet: worksheet.trim() || undefined,
      });
      setResult(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query failed. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  function handleReset() {
    setFile(null);
    setSheetUrl("");
    setSheetId("");
    setWorksheet("");
    setQuestion("");
    setResult(null);
    setError(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  return (
    <div className="flex h-full flex-col overflow-y-auto p-6">
      <div className="mx-auto w-full max-w-2xl">

        {/* Source selector */}
        <div className="mb-5 flex items-center rounded-lg border border-slate-200 bg-slate-50 p-1 text-sm w-fit">
          <button
            type="button"
            onClick={() => { setSourceMode("file"); setResult(null); setError(null); }}
            className={`rounded-md px-4 py-1.5 font-medium transition-colors ${
              sourceMode === "file"
                ? "bg-white text-cyan-700 shadow-sm"
                : "text-slate-500 hover:text-slate-700"
            }`}
          >
            📄 Upload CSV / XLSX
          </button>
          <button
            type="button"
            onClick={() => { setSourceMode("google_sheet"); setResult(null); setError(null); }}
            className={`rounded-md px-4 py-1.5 font-medium transition-colors ${
              sourceMode === "google_sheet"
                ? "bg-white text-cyan-700 shadow-sm"
                : "text-slate-500 hover:text-slate-700"
            }`}
          >
            🔗 Google Sheet
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">

          {/* File upload */}
          {sourceMode === "file" && (
            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-slate-700">
                File <span className="text-slate-400 font-normal">(CSV or XLSX)</span>
              </label>
              <div
                className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-300 bg-white px-6 py-8 text-sm text-slate-500 hover:border-cyan-400 hover:bg-cyan-50 transition-colors"
                onClick={() => fileInputRef.current?.click()}
              >
                {file ? (
                  <>
                    <span className="text-2xl">📊</span>
                    <span className="font-medium text-slate-700">{file.name}</span>
                    <span className="text-xs text-slate-400">{(file.size / 1024).toFixed(1)} KB · click to change</span>
                  </>
                ) : (
                  <>
                    <span className="text-2xl">⬆️</span>
                    <span>Click to select a CSV or XLSX file</span>
                    <span className="text-xs text-slate-400">Max 20 MB</span>
                  </>
                )}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx,.xls"
                className="hidden"
                onChange={handleFileChange}
              />
            </div>
          )}

          {/* Google Sheet inputs */}
          {sourceMode === "google_sheet" && (
            <div className="flex flex-col gap-3">
              <div className="flex flex-col gap-1">
                <label className="text-sm font-medium text-slate-700">Google Sheet URL</label>
                <input
                  type="url"
                  value={sheetUrl}
                  onChange={(e) => setSheetUrl(e.target.value)}
                  placeholder="https://docs.google.com/spreadsheets/d/…"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
                />
              </div>
              <div className="flex items-center gap-3">
                <hr className="flex-1 border-slate-200" />
                <span className="text-xs text-slate-400">or</span>
                <hr className="flex-1 border-slate-200" />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-sm font-medium text-slate-700">Sheet ID</label>
                <input
                  type="text"
                  value={sheetId}
                  onChange={(e) => setSheetId(e.target.value)}
                  placeholder="1oCcFMUzrsJeBhVwPI9szckiTnJI1bD4EHpTaqO_5Vag"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
                />
              </div>
              <div className="flex flex-col gap-1">
                <label className="text-sm font-medium text-slate-700">
                  Worksheet <span className="text-slate-400 font-normal">(optional — defaults to first sheet)</span>
                </label>
                <input
                  type="text"
                  value={worksheet}
                  onChange={(e) => setWorksheet(e.target.value)}
                  placeholder="Sheet1"
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
                />
              </div>
            </div>
          )}

          {/* Question */}
          <div className="flex flex-col gap-1">
            <label className="text-sm font-medium text-slate-700">Your question</label>
            <textarea
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. What is the average price by category?"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500 resize-none"
            />
          </div>

          {/* Actions */}
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={loading || !question.trim()}
              className="flex-1 rounded-lg bg-cyan-600 px-4 py-2 text-sm font-medium text-white hover:bg-cyan-700 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
            >
              {loading ? "Analysing…" : "Ask"}
            </button>
            <button
              type="button"
              onClick={handleReset}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-600 hover:bg-slate-100 transition-colors"
            >
              Reset
            </button>
          </div>
        </form>

        {/* Error */}
        {error && (
          <div className="mt-5 rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* Result */}
        {result && (
          <div className="mt-6 flex flex-col gap-4">
            {/* Answer */}
            <div className="rounded-xl border border-cyan-200 bg-cyan-50 px-5 py-4">
              <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-cyan-600">Answer</p>
              <p className="text-sm text-slate-800 whitespace-pre-wrap">{result.answer}</p>
            </div>

            {/* Metadata */}
            <div className="rounded-xl border border-slate-200 bg-white px-5 py-4 text-sm">
              <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-500">Source info</p>
              <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-slate-700">
                <div>
                  <span className="font-medium">Source:</span>{" "}
                  <span className="text-slate-500">{result.source_name}</span>
                </div>
                <div>
                  <span className="font-medium">Type:</span>{" "}
                  <span className="text-slate-500">{result.source_type === "google_sheet" ? "Google Sheet" : "Uploaded file"}</span>
                </div>
                <div>
                  <span className="font-medium">Rows:</span>{" "}
                  <span className="text-slate-500">{result.row_count.toLocaleString()}</span>
                </div>
                <div>
                  <span className="font-medium">Columns:</span>{" "}
                  <span className="text-slate-500">{result.column_count}</span>
                </div>
              </div>
              <div className="mt-3">
                <p className="mb-1 font-medium text-slate-700">Column names</p>
                <div className="flex flex-wrap gap-1.5">
                  {result.columns.map((col) => (
                    <span
                      key={col}
                      className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
                    >
                      {col}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
