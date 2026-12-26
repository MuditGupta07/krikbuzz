import { useState } from "react";
import { ApiError, submitPrediction } from "../api/client";
import type {
  BallEvent,
  LeaderboardEntry,
  MatchSummary,
  PredictionBucket,
  User,
} from "../types";

interface PredictionsPanelProps {
  matchId: string;
  match: MatchSummary | null;
  balls: BallEvent[];
  leaderboard: LeaderboardEntry[];
  lastScoredInfo: {
    over: number;
    overRuns: number;
    actualBucket: string;
  } | null;
  loading: boolean;
  token: string | null;
  user: User | null;
  onRequireAuth: () => void;
}

const BUCKETS: { value: PredictionBucket; label: string; desc: string }[] = [
  { value: "0-5", label: "0–5", desc: "Tight over" },
  { value: "6-10", label: "6–10", desc: "Steady" },
  { value: "11+", label: "11+", desc: "Big over" },
];

export function PredictionsPanel({
  matchId,
  match,
  balls,
  leaderboard,
  lastScoredInfo,
  loading,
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

  const latestBall = balls[0];
  const cycle = latestBall?.match_cycle ?? match?.current_cycle ?? 1;
  const innings = latestBall?.innings ?? match?.current_innings ?? 1;
  const legalBalls = latestBall?.legal_balls ?? match?.scorecard.legal_balls ?? 0;
  const nextOver = latestBall?.nextOver ?? match?.nextOver ?? 0;

  const ballsInCurrentOver = legalBalls % 6;
  const overInProgress = balls.some(
    (b) =>
      b.match_cycle === cycle &&
      b.innings === innings &&
      b.over_number === nextOver
  );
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
        text: `Locked in "${bucket}" for Over ${nextOver + 1}! (10 pts exact · 3 pts adjacent)`,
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
    <div className="space-y-4">
      <section
        aria-label="Over Prediction"
        className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4"
      >
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              {windowOpen
                ? `Predict Over ${nextOver + 1} — Open`
                : nextOver >= 20
                ? "Innings Complete"
                : `Over ${nextOver + 1} In Progress`}
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              10 pts exact · 3 pts adjacent bucket
            </p>
          </div>
          <span
            className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
              windowOpen
                ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                : "bg-slate-800 text-slate-400"
            }`}
          >
            {windowOpen ? "Open" : "Locked"}
          </span>
        </div>

        {/* Live ball progress indicator for the current over (~18s window) */}
        <div className="mt-3">
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span>
              Current over progress: {ballsInCurrentOver}/6 legal balls
            </span>
            <span>
              {ballsInCurrentOver === 0
                ? "Locks on next ball"
                : `~${(6 - ballsInCurrentOver) * 3}s left`}
            </span>
          </div>
          <div
            className="mt-1.5 grid grid-cols-6 gap-1.5"
            aria-hidden="true"
          >
            {[0, 1, 2, 3, 4, 5].map((idx) => (
              <div
                key={idx}
                className={`h-1.5 rounded-full transition-colors ${
                  idx < ballsInCurrentOver
                    ? "bg-emerald-400"
                    : "bg-slate-800"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-3 gap-2">
          {BUCKETS.map((b) => (
            <button
              key={b.value}
              type="button"
              disabled={!windowOpen || submitting !== null || alreadyPredictedCurrent}
              onClick={() => void handlePredict(b.value)}
              className="flex flex-col items-center rounded-xl border border-slate-700 bg-slate-950/70 px-2 py-3 text-center transition hover:border-emerald-500/60 hover:bg-emerald-500/10 focus:outline-none focus:ring-2 focus:ring-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <span className="text-base font-extrabold text-white">
                {submitting === b.value ? "..." : b.label}
              </span>
              <span className="mt-0.5 text-[10px] font-medium text-slate-400">
                {b.desc}
              </span>
            </button>
          ))}
        </div>

        {!user && (
          <button
            type="button"
            onClick={onRequireAuth}
            className="mt-3 w-full rounded-xl border border-emerald-500/30 bg-emerald-500/10 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/20"
          >
            Log in or sign up to place predictions
          </button>
        )}

        {feedback && (
          <div
            role="status"
            className={`mt-3 rounded-xl border px-3 py-2 text-xs font-medium ${
              feedback.kind === "success"
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-rose-500/40 bg-rose-500/10 text-rose-300"
            }`}
          >
            {feedback.text}
          </div>
        )}

        {lastScoredInfo && (
          <p className="mt-2.5 text-[11px] text-slate-400">
            Last scored: Over {lastScoredInfo.over + 1} finished with{" "}
            <span className="font-semibold text-slate-200">
              {lastScoredInfo.overRuns} runs
            </span>{" "}
            ({lastScoredInfo.actualBucket}).
          </p>
        )}
      </section>

      <section
        aria-label="Live Leaderboard"
        className="rounded-2xl border border-slate-800 bg-slate-900/50 p-4"
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
            Leaderboard
          </h2>
          <span className="text-[11px] text-slate-500">Live updates</span>
        </div>

        {loading && leaderboard.length === 0 ? (
          <div className="space-y-2" aria-label="Loading leaderboard">
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                className="h-9 animate-pulse rounded-lg bg-slate-800/80"
              />
            ))}
          </div>
        ) : leaderboard.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-800 py-6 text-center text-xs text-slate-400">
            No predictions yet — be the first to predict an over!
          </p>
        ) : (
          <ol className="divide-y divide-slate-800/70">
            {leaderboard.map((entry) => (
              <li
                key={entry.user_id}
                className="flex items-center justify-between gap-2 py-2.5 text-sm"
              >
                <div className="flex min-w-0 items-center gap-2.5">
                  <span
                    className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                      entry.rank === 1
                        ? "bg-amber-400 text-slate-950"
                        : entry.rank === 2
                        ? "bg-slate-300 text-slate-950"
                        : entry.rank === 3
                        ? "bg-amber-700 text-amber-100"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {entry.rank}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-100">
                      {entry.name}
                    </p>
                    <p className="text-[10px] text-slate-400">
                      {entry.correct_predictions} exact / {entry.total_predictions}{" "}
                      picks
                    </p>
                  </div>
                </div>
                <span className="shrink-0 font-mono text-sm font-extrabold tabular-nums text-emerald-400">
                  {entry.points} pts
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
