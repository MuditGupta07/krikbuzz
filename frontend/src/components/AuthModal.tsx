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
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#090D0B]/80 p-4 backdrop-blur-sm"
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
            className="font-display text-xl font-bold text-[#F4F7F4]"
          >
            {mode === "login" ? "Enter the Stadium" : "Create Fan Account"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close authentication modal"
            className="rounded-lg p-1.5 text-[#929F96] transition-colors hover:bg-[#101713] hover:text-[#F4F7F4]"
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
          className="mt-4 grid grid-cols-2 rounded-xl border border-[#26332B] bg-[#090D0B] p-1"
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
                ? "bg-[#141D18] text-[#B6FF5C]"
                : "text-[#929F96] hover:text-[#F4F7F4]"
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
                ? "bg-[#141D18] text-[#B6FF5C]"
                : "text-[#929F96] hover:text-[#F4F7F4]"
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
                className="block text-xs font-medium text-[#929F96]"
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
                className="mt-1 w-full rounded-xl border border-[#26332B] bg-[#090D0B] px-3.5 py-2.5 text-sm text-[#F4F7F4] placeholder:text-[#929F96]/60 focus:border-[#B6FF5C] focus:outline-none focus:ring-1 focus:ring-[#B6FF5C]"
              />
            </div>
          )}

          <div>
            <label
              htmlFor="auth-email"
              className="block text-xs font-medium text-[#929F96]"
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
              className="mt-1 w-full rounded-xl border border-[#26332B] bg-[#090D0B] px-3.5 py-2.5 text-sm text-[#F4F7F4] placeholder:text-[#929F96]/60 focus:border-[#B6FF5C] focus:outline-none focus:ring-1 focus:ring-[#B6FF5C]"
            />
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-xs font-medium text-[#929F96]"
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
              className="mt-1 w-full rounded-xl border border-[#26332B] bg-[#090D0B] px-3.5 py-2.5 text-sm text-[#F4F7F4] placeholder:text-[#929F96]/60 focus:border-[#B6FF5C] focus:outline-none focus:ring-1 focus:ring-[#B6FF5C]"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-xl border border-[#FF5C68]/40 bg-[#FF5C68]/10 px-3.5 py-2.5 text-xs font-medium text-[#FF5C68]"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-[#B6FF5C] py-2.5 text-sm font-semibold text-[#090D0B] transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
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
        <div className="mt-5 rounded-xl border border-[#26332B] bg-[#090D0B] p-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-[#929F96]">
            Demo Accounts (Click to Fill)
          </p>
          <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              type="button"
              onClick={() => fillCredentials(DEMO_FAN)}
              className="rounded-lg border border-[#26332B] bg-[#141D18] px-2.5 py-2 text-left transition-colors hover:border-[#B6FF5C]/50"
            >
              <span className="block text-[11px] font-bold text-[#B6FF5C]">
                Fan Account
              </span>
              <span className="block truncate text-[10px] text-[#F4F7F4]">
                {DEMO_FAN.email}
              </span>
              <span className="block font-mono text-[10px] text-[#929F96]">
                {DEMO_FAN.password}
              </span>
            </button>

            <button
              type="button"
              onClick={() => fillCredentials(DEMO_ADMIN)}
              className="rounded-lg border border-[#26332B] bg-[#141D18] px-2.5 py-2 text-left transition-colors hover:border-amber-400/50"
            >
              <span className="block text-[11px] font-bold text-amber-300">
                Admin Account
              </span>
              <span className="block truncate text-[10px] text-[#F4F7F4]">
                {DEMO_ADMIN.email}
              </span>
              <span className="block font-mono text-[10px] text-[#929F96]">
                {DEMO_ADMIN.password}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
