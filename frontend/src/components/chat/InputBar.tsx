import { type FormEvent, useRef, useState } from "react";

import { AttachmentModal } from "../attachments/AttachmentModal";
import { uploadFile } from "../../lib/api";
import type { Attachment, AttachmentKind } from "../../types";

interface Props {
  onSend: (text: string, attachments: Attachment[]) => void;
  onGenerateImage: (input: {
    prompt: string;
    style?: string;
    size?: "1024x1024" | "1536x1024" | "1024x1536";
  }) => Promise<void>;
  disabled: boolean;
  threadId?: string;
  onDocIndexed?: (filename: string) => void;
  placeholder?: string;
  allowAttachments?: boolean;
}

const IMAGE_STYLES = [
  "photorealistic",
  "cinematic",
  "digital art",
  "anime",
  "watercolor",
  "3d render",
  "minimalist",
] as const;

type ImageSize = "1024x1024" | "1536x1024" | "1024x1536";

interface ImageGenDialogProps {
  onClose: () => void;
  onConfirm: (input: { prompt: string; style?: string; size?: ImageSize }) => Promise<void>;
}

function ImageGenDialog({ onClose, onConfirm }: ImageGenDialogProps) {
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState<string>("photorealistic");
  const [size, setSize] = useState<ImageSize>("1024x1024");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed || submitting) return;

    setSubmitting(true);
    try {
      await onConfirm({ prompt: trimmed, style, size });
      onClose();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-xl rounded-xl bg-white shadow-2xl"
      >
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-800">Generate Image</h2>
          <p className="mt-1 text-xs text-slate-500">Google Gemini 2.5 Image Generation</p>
        </div>

        <div className="flex flex-col gap-4 px-6 py-5">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            Prompt
            <textarea
              rows={4}
              autoFocus
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Describe what you want to generate..."
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
            />
          </label>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-sm text-slate-700">
              Style
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              >
                {IMAGE_STYLES.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex flex-col gap-1 text-sm text-slate-700">
              Size
              <select
                value={size}
                onChange={(e) => setSize(e.target.value as ImageSize)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500"
              >
                <option value="1024x1024">Square (1024x1024)</option>
                <option value="1536x1024">Landscape (1536x1024)</option>
                <option value="1024x1536">Portrait (1024x1536)</option>
              </select>
            </label>
          </div>
        </div>

        <div className="flex justify-end gap-2 border-t border-slate-200 px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-4 py-1.5 text-sm text-slate-600 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting || !prompt.trim()}
            className="rounded-lg bg-cyan-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-cyan-700 disabled:opacity-50"
          >
            {submitting ? "Generating..." : "Generate"}
          </button>
        </div>
      </form>
    </div>
  );
}

// ── SVG icons ─────────────────────────────────────────────────────────────────

function PaperclipIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
    </svg>
  );
}

function XIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
      <path d="M18 6 6 18M6 6l12 12" />
    </svg>
  );
}

// ── Attachment chip ───────────────────────────────────────────────────────────

const KIND_LABEL: Record<AttachmentKind, string> = {
  image: "🖼 Image",
  video: "🎬 Video",
  document: "📄 Document",
  table: "⊞ Table",
  formula: "∑ Formula",
  code: "</> Code",
};

function AttachmentChip({
  attachment,
  onRemove,
}: {
  attachment: Attachment;
  onRemove: (id: string) => void;
}) {
  return (
    <div className="flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-700">
      {attachment.kind === "image" && attachment.url ? (
        <img src={attachment.url} alt="" className="h-5 w-5 rounded-full object-cover" />
      ) : attachment.kind === "video" && attachment.url ? (
        <video src={attachment.url} className="h-5 w-5 rounded-full object-cover" muted />
      ) : null}
      <span className="max-w-[120px] truncate">
        {attachment.name ?? KIND_LABEL[attachment.kind]}
      </span>
      <button
        type="button"
        onClick={() => onRemove(attachment.id)}
        className="text-slate-400 hover:text-red-500"
        aria-label="Remove attachment"
      >
        <XIcon />
      </button>
    </div>
  );
}

// ── Attach-type menu ──────────────────────────────────────────────────────────

function AttachMenu({
  onImage,
  onVideo,
  onDocument,
  onGenerateImage,
  onTable,
  onFormula,
  onCode,
}: {
  onImage: () => void;
  onVideo: () => void;
  onDocument: () => void;
  onGenerateImage: () => void;
  onTable: () => void;
  onFormula: () => void;
  onCode: () => void;
}) {
  const items: { label: string; action: () => void }[] = [
    { label: "✨  Generate Image", action: onGenerateImage },
    { label: "🖼  Image", action: onImage },
    { label: "🎬  Video", action: onVideo },
    { label: "📄  Document", action: onDocument },
    { label: "⊞  Table", action: onTable },
    { label: "∑  Formula", action: onFormula },
    { label: "</>  Code", action: onCode },
  ];

  return (
    <div className="absolute bottom-full left-0 mb-2 w-40 rounded-xl border border-slate-200 bg-white py-1 shadow-lg">
      {items.map(({ label, action }) => (
        <button
          key={label}
          type="button"
          onClick={action}
          className="w-full px-4 py-2 text-left text-sm text-slate-700 hover:bg-slate-50"
        >
          {label}
        </button>
      ))}
    </div>
  );
}

// ── InputBar ──────────────────────────────────────────────────────────────────

export function InputBar({
  onSend,
  onGenerateImage,
  disabled,
  threadId,
  onDocIndexed,
  placeholder = "Type a message… (Enter to send, Shift+Enter for new line)",
  allowAttachments = true,
}: Props) {
  const [value, setValue] = useState("");
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [menuOpen, setMenuOpen] = useState(false);
  const [showImageDialog, setShowImageDialog] = useState(false);
  const [modalType, setModalType] = useState<Exclude<AttachmentKind, "image" | "video" | "document"> | null>(null);
  const [uploading, setUploading] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const fileKindRef = useRef<"image" | "video" | "document">("image");

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const trimmed = value.trim();
    if ((!trimmed && attachments.length === 0) || disabled || uploading) return;

    // Upload any pending file attachments before sending
    setUploading(true);
    let resolved: Attachment[];
    try {
      resolved = await Promise.all(
        attachments.map(async (att) => {
          if (att.file) {
            const result = await uploadFile(att.file, threadId);
            if (result.indexed && att.name && onDocIndexed) {
              onDocIndexed(att.name);
            }
            return { ...att, url: result.url, file: undefined, mimeType: att.mimeType };
          }
          return att;
        }),
      );
    } catch (err) {
      setUploading(false);
      // Surface error to parent (which shows it via the error banner)
      throw err;
    }
    setUploading(false);

    onSend(trimmed, resolved);
    setValue("");
    setAttachments([]);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e as unknown as FormEvent);
    }
  }

  function openFileInput(kind: "image" | "video" | "document") {
    fileKindRef.current = kind;
    const input = fileInputRef.current!;
    if (kind === "image") {
      input.accept = "image/jpeg,image/png,image/gif,image/webp";
    } else if (kind === "video") {
      input.accept = "video/mp4,video/webm,video/ogg";
    } else {
      input.accept = [
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
        "text/plain",
        "text/csv",
        "application/csv",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".doc",
        ".docx",
        ".txt",
        ".csv",
        ".xls",
        ".xlsx",
      ].join(",");
    }
    input.click();
    setMenuOpen(false);
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    if (!files.length) return;
    const newAtts: Attachment[] = files.map((f) => ({
      id: crypto.randomUUID(),
      kind: fileKindRef.current,
      file: f,
      url: URL.createObjectURL(f),
      name: f.name,
      mimeType: f.type || undefined,
    }));
    setAttachments((prev) => [...prev, ...newAtts]);
    e.target.value = "";
  }

  function handleModalConfirm(att: Omit<Attachment, "id">) {
    setAttachments((prev) => [...prev, { ...att, id: crypto.randomUUID() }]);
    setModalType(null);
  }

  function removeAttachment(id: string) {
    setAttachments((prev) => {
      const removed = prev.find((a) => a.id === id);
      if (removed?.url && removed.file) URL.revokeObjectURL(removed.url);
      return prev.filter((a) => a.id !== id);
    });
  }

  async function handleGenerateImageClick() {
    setMenuOpen(false);
    if (disabled) return;
    setShowImageDialog(true);
  }

  const canSend = (value.trim().length > 0 || attachments.length > 0) && !disabled && !uploading;

  return (
    <>
      {showImageDialog && (
        <ImageGenDialog
          onClose={() => setShowImageDialog(false)}
          onConfirm={onGenerateImage}
        />
      )}

      {modalType && (
        <AttachmentModal
          type={modalType}
          onConfirm={handleModalConfirm}
          onClose={() => setModalType(null)}
        />
      )}

      <div className="border-t border-slate-200 bg-white">
        {/* Attachment chips */}
        {allowAttachments && attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 px-4 pt-3">
            {attachments.map((att) => (
              <AttachmentChip key={att.id} attachment={att} onRemove={removeAttachment} />
            ))}
          </div>
        )}

        <form onSubmit={handleSubmit} className="flex items-end gap-2 p-4">
          {/* Hidden file input */}
          {allowAttachments && (
            <input
              ref={fileInputRef}
              type="file"
              multiple
              className="hidden"
              onChange={handleFileChange}
            />
          )}

          {/* Attach button + dropdown menu */}
          {allowAttachments && (
            <div className="relative self-end mb-0.5">
              <button
                type="button"
                onClick={() => setMenuOpen((o) => !o)}
                disabled={disabled}
                title="Attach file or content"
                className="flex h-9 items-center gap-1 rounded-lg border border-slate-200 px-2 text-slate-500 hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40"
              >
                <PaperclipIcon />
                <span className="text-xs font-medium">Attach</span>
              </button>
              {menuOpen && (
                <AttachMenu
                  onGenerateImage={handleGenerateImageClick}
                  onImage={() => openFileInput("image")}
                  onVideo={() => openFileInput("video")}
                  onDocument={() => openFileInput("document")}
                  onTable={() => { setModalType("table"); setMenuOpen(false); }}
                  onFormula={() => { setModalType("formula"); setMenuOpen(false); }}
                  onCode={() => { setModalType("code"); setMenuOpen(false); }}
                />
              )}
            </div>
          )}

          <textarea
            rows={1}
            className="flex-1 resize-none rounded-lg border border-slate-300 px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500 disabled:opacity-50"
            placeholder={placeholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={disabled}
          />

          <button
            type="submit"
            disabled={!canSend}
            className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-medium text-white hover:bg-cyan-700 disabled:opacity-50"
          >
            {uploading ? "Uploading…" : "Send"}
          </button>
        </form>
      </div>
    </>
  );
}

