import { memo, useState } from "react";
import { ApiError, submitPrediction } from "../api/client";
import type {
  BallEvent,
  MatchSummary,
  PredictionBucket,
  User,
} from "../types";

interface PredictionsPanelProps {
  matchId: string;
  match: MatchSummary | null;
  latestBall: BallEvent | undefined;
  overInProgress: boolean;
  token: string | null;
  user: User | null;
  onRequireAuth: () => void;
}

const BUCKETS: { value: PredictionBucket; label: string; desc: string }[] = [
  { value: "0-5", label: "0–5", desc: "Tight over" },
  { value: "6-10", label: "6–10", desc: "Steady" },
  { value: "11+", label: "11+", desc: "Big over" },
];

export const PredictionsPanel = memo(function PredictionsPanel({
  matchId,
  match,
  latestBall,
  overInProgress,
  token,
  user,
  onRequireAuth,
}: PredictionsPanelProps) {
  const [submitting, setSubmitting] = useState<PredictionBucket | null>(null);
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);
  const [predictedKey, setPredictedKey] = useState<string | null>(null);

  const cycle = latestBall?.match_cycle ?? match?.current_cycle ?? 1;
  const innings = latestBall?.innings ?? match?.current_innings ?? 1;
  const legalBalls = latestBall?.legal_balls ?? match?.scorecard.legal_balls ?? 0;
  const nextOver = latestBall?.nextOver ?? match?.nextOver ?? 0;

  const ballsInCurrentOver = legalBalls % 6;
  const windowOpen = nextOver < 20 && !overInProgress;
  const currentKey = `${cycle}-${innings}-${nextOver}`;
  const alreadyPredictedCurrent = predictedKey === currentKey;

  const handlePredict = async (bucket: PredictionBucket) => {
    if (!token || !user) {
      onRequireAuth();
      return;
    }
    setSubmitting(bucket);
    setFeedback(null);
    try {
      await submitPrediction(matchId, token, innings, nextOver, bucket);
      setPredictedKey(currentKey);
      setFeedback({
        kind: "success",
        text: `Locked "${bucket}" for Over ${nextOver + 1}! (10 pts exact · 3 pts adjacent)`,
      });
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.status === 409) {
          setFeedback({
            kind: "error",
            text: err.message.toLowerCase().includes("already submitted")
              ? `You already predicted Over ${nextOver + 1}.`
              : err.message,
          });
        } else if (err.status === 400) {
          setFeedback({
            kind: "error",
            text: `Over locked: ${err.message}`,
          });
        } else if (err.status === 401) {
          setFeedback({
            kind: "error",
            text: "Please log in to submit a prediction.",
          });
          onRequireAuth();
        } else {
          setFeedback({ kind: "error", text: err.message });
        }
      } else {
        setFeedback({
          kind: "error",
          text: "Could not submit prediction. Try again.",
        });
      }
    } finally {
      setSubmitting(null);
    }
  };

  return (
    <section aria-label="Prediction Arena" className="stadium-card p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="font-display text-xs font-bold uppercase tracking-wider text-kb-text">
            {windowOpen
              ? `Predict Over ${nextOver + 1}`
              : nextOver >= 20
              ? "Innings Complete"
              : `Over ${nextOver + 1} Locked`}
          </h2>
          <p className="mt-0.5 text-[11px] text-kb-muted">
            10 pts exact · 3 pts adjacent
          </p>
        </div>
        <span
          className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
            windowOpen
              ? "border-kb-accent/40 bg-kb-accent/15 text-kb-accent"
              : "border-kb-border bg-kb-bg-alt text-kb-muted"
          }`}
        >
          {alreadyPredictedCurrent ? "Submitted" : windowOpen ? "Open" : "Locked"}
        </span>
      </div>

      {/* Over progress bar (~18s window) */}
      <div className="mt-3">
        <div className="flex items-center justify-between text-[11px] text-kb-muted">
          <span className="tabular-nums">
            Over progress: {ballsInCurrentOver}/6 legal balls
          </span>
          <span className="tabular-nums text-kb-secondary">
            {ballsInCurrentOver === 0
              ? "Locks next ball"
              : `~${(6 - ballsInCurrentOver) * 3}s`}
          </span>
        </div>
        <div className="mt-1.5 grid grid-cols-6 gap-1.5" aria-hidden="true">
          {[0, 1, 2, 3, 4, 5].map((idx) => (
            <div
              key={idx}
              className={`h-1.5 rounded-full transition-opacity duration-200 ${
                idx < ballsInCurrentOver
                  ? "bg-kb-accent opacity-100"
                  : "bg-kb-border opacity-70"
              }`}
            />
          ))}
        </div>
      </div>

      {/* Tactile bucket cards */}
      <div className="mt-3.5 grid grid-cols-3 gap-2">
        {BUCKETS.map((b) => (
          <button
            key={b.value}
            type="button"
            disabled={!windowOpen || submitting !== null || alreadyPredictedCurrent}
            onClick={() => void handlePredict(b.value)}
            className="flex flex-col items-center rounded-xl border border-kb-border bg-kb-bg-alt px-2 py-3 text-center transition-colors hover:border-kb-accent/70 hover:bg-kb-accent/10 focus:outline-none focus:ring-2 focus:ring-kb-accent disabled:cursor-not-allowed disabled:opacity-45"
          >
            <span className="font-display text-base font-bold tabular-nums text-kb-text">
              {submitting === b.value ? "..." : b.label}
            </span>
            <span className="mt-0.5 text-[10px] font-medium text-kb-muted">
              {b.desc}
            </span>
          </button>
        ))}
      </div>

      {!user && (
        <button
          type="button"
          onClick={onRequireAuth}
          className="mt-3 w-full rounded-xl border border-kb-accent/35 bg-kb-accent/10 py-2 text-xs font-semibold text-kb-accent transition-opacity hover:opacity-90"
        >
          Log in to lock predictions
        </button>
      )}

      {feedback && (
        <div
          role="status"
          className={`mt-3 rounded-xl border px-3 py-2 text-xs font-medium ${
            feedback.kind === "success"
              ? "border-kb-secondary/40 bg-kb-secondary/10 text-kb-secondary"
              : "border-kb-danger/40 bg-kb-danger/10 text-kb-danger"
          }`}
        >
          {feedback.text}
        </div>
      )}
    </section>
  );
});
