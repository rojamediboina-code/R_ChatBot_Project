import { type FormEvent, useEffect, useRef, useState } from "react";

import { useAuth } from "../../context/AuthContext";

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "";
const GOOGLE_ALLOWED_ORIGINS = (
  import.meta.env.VITE_GOOGLE_ALLOWED_ORIGINS ??
  "http://localhost:5173,http://127.0.0.1:5173"
)
  .split(",")
  .map((origin: string) => origin.trim())
  .filter(Boolean);
const GOOGLE_SCRIPT_ID = "google-identity-services";

export default function LoginPage() {
  const { login, loginWithGoogle, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [originCopied, setOriginCopied] = useState(false);
  const [allowedOriginsCopied, setAllowedOriginsCopied] = useState(false);
  const googleButtonRef = useRef<HTMLDivElement | null>(null);
  const currentOrigin = typeof window !== "undefined" ? window.location.origin : "";
  const isGoogleOriginAllowed = !currentOrigin || GOOGLE_ALLOWED_ORIGINS.includes(currentOrigin);

  async function copyCurrentOrigin(): Promise<void> {
    if (!currentOrigin || !navigator?.clipboard) {
      return;
    }

    try {
      await navigator.clipboard.writeText(currentOrigin);
      setOriginCopied(true);
      window.setTimeout(() => setOriginCopied(false), 1500);
    } catch {
      setOriginCopied(false);
    }
  }

  async function copyAllowedOrigins(): Promise<void> {
    if (!navigator?.clipboard) {
      return;
    }

    try {
      await navigator.clipboard.writeText(GOOGLE_ALLOWED_ORIGINS.join(","));
      setAllowedOriginsCopied(true);
      window.setTimeout(() => setAllowedOriginsCopied(false), 1500);
    } catch {
      setAllowedOriginsCopied(false);
    }
  }

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || mode !== "login" || !isGoogleOriginAllowed) {
      return;
    }

    const renderGoogleButton = () => {
      if (!window.google || !googleButtonRef.current) {
        return;
      }

      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: async (response: GoogleCredentialResponse) => {
          if (!response?.credential) {
            setError("Google login failed. Please try again.");
            return;
          }

          setError(null);
          setIsLoading(true);
          try {
            await loginWithGoogle(response.credential);
          } catch (err) {
            setError(
              err instanceof Error
                ? err.message
                : "Google login failed. Please use your Amzur Google account.",
            );
          } finally {
            setIsLoading(false);
          }
        },
      });

      googleButtonRef.current.innerHTML = "";
      window.google.accounts.id.renderButton(googleButtonRef.current, {
        theme: "outline",
        size: "large",
        shape: "pill",
        width: "320",
        text: "continue_with",
      });
    };

    const existing = document.getElementById(GOOGLE_SCRIPT_ID) as HTMLScriptElement | null;
    if (existing) {
      renderGoogleButton();
      return;
    }

    const script = document.createElement("script");
    script.id = GOOGLE_SCRIPT_ID;
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = renderGoogleButton;
    document.head.appendChild(script);
  }, [isGoogleOriginAllowed, loginWithGoogle, mode]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsLoading(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, password);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : mode === "login"
            ? "Invalid email or password."
            : "Registration failed. Email may already be taken.",
      );
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        {/* Logo */}
        <div className="mb-6 flex flex-col items-center gap-2">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-600">
            <span className="text-lg font-bold text-white">AI</span>
          </div>
          <h1 className="text-xl font-semibold text-slate-900">Amzur AI Chat</h1>
          <p className="text-sm text-slate-500">Internal employee platform</p>
        </div>

        {/* Tabs */}
        <div className="mb-6 flex rounded-lg bg-slate-100 p-1">
          {(["login", "register"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => { setMode(m); setError(null); }}
              className={`flex-1 rounded-md py-1.5 text-sm font-medium transition-colors ${
                mode === m
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-500 hover:text-slate-700"
              }`}
            >
              {m === "login" ? "Sign in" : "Register"}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-600">Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@amzur.com"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div className="flex flex-col gap-1">
            <label className="text-xs font-medium text-slate-600">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {error && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{error}</p>
          )}

          <button
            type="submit"
            disabled={isLoading}
            className="rounded-lg bg-indigo-600 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {isLoading ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
          </button>

          {mode === "login" && (
            <>
              <div className="flex items-center gap-2 pt-1">
                <div className="h-px flex-1 bg-slate-200" />
                <span className="text-xs text-slate-400">or</span>
                <div className="h-px flex-1 bg-slate-200" />
              </div>
              {GOOGLE_CLIENT_ID ? (
                isGoogleOriginAllowed ? (
                  <div className="flex justify-center" ref={googleButtonRef} />
                ) : (
                  <div className="space-y-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">
                    <p>
                      Google sign-in is disabled on this origin ({currentOrigin}). Use one of:{" "}
                      {GOOGLE_ALLOWED_ORIGINS.join(", ")}.
                    </p>
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[11px] text-amber-800">Current origin: {currentOrigin}</span>
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={copyCurrentOrigin}
                          className="shrink-0 rounded-md border border-amber-200 bg-white px-2 py-1 text-[11px] font-medium text-amber-700 hover:bg-amber-100"
                        >
                          {originCopied ? "Copied" : "Copy origin"}
                        </button>
                        <button
                          type="button"
                          onClick={copyAllowedOrigins}
                          className="shrink-0 rounded-md border border-amber-200 bg-white px-2 py-1 text-[11px] font-medium text-amber-700 hover:bg-amber-100"
                        >
                          {allowedOriginsCopied ? "Copied" : "Copy allowed"}
                        </button>
                      </div>
                    </div>
                  </div>
                )
              ) : (
                <p className="text-center text-xs text-slate-400">
                  Google login is not configured.
                </p>
              )}
            </>
          )}
        </form>
      </div>
    </div>
  );
}
