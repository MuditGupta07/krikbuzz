import { useEffect, useState, type FormEvent } from "react";
import { ApiError } from "../api/client";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onLogin: (email: string, password: string) => Promise<unknown>;
  onSignup: (email: string, password: string, name: string) => Promise<unknown>;
}

const DEMO_FAN = {
  email: "fan@krikbuzz.live",
  password: "Fan@1234",
};

const DEMO_ADMIN = {
  email: "admin@krikbuzz.live",
  password: "Admin@1234",
};

export function AuthModal({
  open,
  onClose,
  onLogin,
  onSignup,
}: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await onLogin(email.trim(), password);
      } else {
        await onSignup(email.trim(), password, name.trim());
      }
      setPassword("");
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Authentication failed. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  const fillCredentials = (creds: { email: string; password: string }) => {
    setMode("login");
    setEmail(creds.email);
    setPassword(creds.password);
    setError(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="auth-modal-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="stadium-card w-full max-w-md p-6">
        <div className="flex items-center justify-between">
          <h2
            id="auth-modal-title"
            className="font-display text-xl font-bold text-kb-text"
          >
            {mode === "login" ? "Enter the Stadium" : "Create Fan Account"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close authentication modal"
            className="rounded-lg p-1.5 text-kb-muted transition-colors hover:bg-kb-bg-alt hover:text-kb-text"
          >
            <svg
              className="h-5 w-5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path d="M18 6 6 18M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div
          className="mt-4 grid grid-cols-2 rounded-xl border border-kb-border bg-kb-bg p-1"
          role="tablist"
          aria-label="Authentication mode"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
              mode === "login"
                ? "bg-kb-card text-kb-accent"
                : "text-kb-muted hover:text-kb-text"
            }`}
          >
            Login
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "signup"}
            onClick={() => {
              setMode("signup");
              setError(null);
            }}
            className={`rounded-lg py-2 text-xs font-semibold transition-colors ${
              mode === "signup"
                ? "bg-kb-card text-kb-accent"
                : "text-kb-muted hover:text-kb-text"
            }`}
          >
            Sign Up
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-3.5">
          {mode === "signup" && (
            <div>
              <label
                htmlFor="auth-name"
                className="block text-xs font-medium text-kb-muted"
              >
                Display Name
              </label>
              <input
                id="auth-name"
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Virat Fan"
                className="mt-1 w-full rounded-xl border border-kb-border bg-kb-bg px-3.5 py-2.5 text-sm text-kb-text placeholder:text-kb-muted/60 focus:border-kb-accent focus:outline-none focus:ring-1 focus:ring-kb-accent"
              />
            </div>
          )}

          <div>
            <label
              htmlFor="auth-email"
              className="block text-xs font-medium text-kb-muted"
            >
              Email
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={DEMO_FAN.email}
              className="mt-1 w-full rounded-xl border border-kb-border bg-kb-bg px-3.5 py-2.5 text-sm text-kb-text placeholder:text-kb-muted/60 focus:border-kb-accent focus:outline-none focus:ring-1 focus:ring-kb-accent"
            />
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-xs font-medium text-kb-muted"
            >
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === "signup" ? 6 : 1}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "signup" ? "At least 6 characters" : "••••••••"}
              className="mt-1 w-full rounded-xl border border-kb-border bg-kb-bg px-3.5 py-2.5 text-sm text-kb-text placeholder:text-kb-muted/60 focus:border-kb-accent focus:outline-none focus:ring-1 focus:ring-kb-accent"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-kb-danger/40 bg-kb-danger/10 px-3.5 py-2.5 text-xs font-medium text-kb-danger"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-kb-accent py-2.5 text-sm font-semibold text-kb-accent-fg transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting
              ? mode === "login"
                ? "Signing in..."
                : "Creating account..."
              : mode === "login"
              ? "Login"
              : "Create Account"}
          </button>
        </form>

        {/* Quick-fill demo credentials */}
        <div className="mt-5 rounded-xl border border-kb-border bg-kb-bg p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-kb-muted">
            Demo Accounts (Click to Fill)
          </p>
          <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => fillCredentials(DEMO_FAN)}
              className="rounded-lg border border-kb-border bg-kb-card px-2.5 py-2 text-left transition-colors hover:border-kb-accent/60"
            >
              <span className="block text-[11px] font-bold text-kb-accent">
                Fan Account
              </span>
              <span className="block truncate text-[10px] text-kb-text">
                {DEMO_FAN.email}
              </span>
              <span className="block font-mono text-[10px] text-kb-muted">
                {DEMO_FAN.password}
              </span>
            </button>

            <button
              type="button"
              onClick={() => fillCredentials(DEMO_ADMIN)}
              className="rounded-lg border border-kb-border bg-kb-card px-2.5 py-2 text-left transition-colors hover:border-amber-500/60"
            >
              <span className="block text-[11px] font-bold text-amber-500">
                Admin Account
              </span>
              <span className="block truncate text-[10px] text-kb-text">
                {DEMO_ADMIN.email}
              </span>
              <span className="block font-mono text-[10px] text-kb-muted">
                {DEMO_ADMIN.password}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
