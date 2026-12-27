import { memo, useEffect } from "react";
import type { MatchSummary, Scorecard } from "../types";

interface ScorecardModalProps {
  open: boolean;
  match: MatchSummary | null;
  scorecard: Scorecard | null;
  onClose: () => void;
}

export const ScorecardModal = memo(function ScorecardModal({
  open,
  match,
  scorecard,
  onClose,
}: ScorecardModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const batters = scorecard?.batters ?? [];
  const bowlers = scorecard?.bowlers ?? [];
  const yetToBat = scorecard?.yet_to_bat ?? [];
  const innings = scorecard?.innings ?? match?.current_innings ?? 1;
  const battingTeam =
    innings === 1 ? match?.team_a ?? scorecard?.team_a ?? "IND" : match?.team_b ?? scorecard?.team_b ?? "AUS";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-3 backdrop-blur-sm sm:p-5"
      role="dialog"
      aria-modal="true"
      aria-labelledby="scorecard-modal-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="stadium-card flex max-h-[90vh] w-full max-w-2xl flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-kb-border px-4 py-3.5 sm:px-5">
          <div>
            <h2
              id="scorecard-modal-title"
              className="font-display text-lg font-bold text-kb-text"
            >
              {battingTeam} Innings Scorecard
            </h2>
            <p className="mt-0.5 text-xs tabular-nums text-kb-muted">
              {match?.title ?? scorecard?.title ?? "IND vs AUS — Live T20"} ·{" "}
              <span className="font-semibold text-kb-accent">
                {scorecard?.runs ?? 0}/{scorecard?.wickets ?? 0} ({scorecard?.overs ?? "0.0"} ov)
              </span>{" "}
              · CRR {(scorecard?.run_rate ?? 0).toFixed(2)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close full scorecard modal"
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

        {/* Scrollable Body */}
        <div className="stadium-scroll flex-1 space-y-5 overflow-y-auto px-4 py-4 sm:px-5">
          {/* Batting Table */}
          <div>
            <h3 className="font-display mb-2 text-xs font-bold uppercase tracking-wider text-kb-muted">
              Batting
            </h3>
            {batters.length === 0 ? (
              <p className="rounded-xl border border-dashed border-kb-border py-4 text-center text-xs text-kb-muted">
                No batting data yet.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-kb-border">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-kb-border bg-kb-bg-alt text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
                    <tr>
                      <th className="px-3 py-2">Batter</th>
                      <th className="px-2 py-2 text-right">R</th>
                      <th className="px-2 py-2 text-right">B</th>
                      <th className="px-2 py-2 text-right">4s</th>
                      <th className="px-2 py-2 text-right">6s</th>
                      <th className="px-2 py-2 text-right">SR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-kb-border/60">
                    {batters.map((b) => (
                      <tr
                        key={b.name}
                        className={b.is_striker ? "bg-kb-accent/5" : ""}
                      >
                        <td className="px-3 py-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-semibold text-kb-text">
                              {b.name}
                              {b.is_striker ? " *" : ""}
                            </span>
                            {b.is_striker ? (
                              <span className="rounded bg-kb-accent/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-kb-accent">
                                Batting *
                              </span>
                            ) : b.is_out ? (
                              <span className="rounded bg-kb-danger/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-kb-danger">
                                Out
                              </span>
                            ) : (
                              <span className="rounded bg-kb-secondary/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-kb-secondary">
                                Not Out
                              </span>
                            )}
                          </div>
                          {b.is_out && (
                            <p className="mt-0.5 text-[10px] text-kb-muted">
                              {b.dismissal_text}
                            </p>
                          )}
                        </td>
                        <td className="px-2 py-2 text-right font-display font-bold tabular-nums text-kb-text">
                          {b.runs}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {b.balls}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {b.fours}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {b.sixes}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {b.sr.toFixed(1)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Up Next (Yet to Bat) */}
          {yetToBat.length > 0 && (
            <div>
              <h3 className="font-display mb-2 text-xs font-bold uppercase tracking-wider text-kb-muted">
                Up Next · Yet to Bat
              </h3>
              <div className="no-scrollbar flex gap-1.5 overflow-x-auto pb-1">
                {yetToBat.map((name) => (
                  <span
                    key={name}
                    className="shrink-0 rounded-full border border-kb-border bg-kb-bg-alt px-2.5 py-1 text-[11px] font-medium text-kb-text"
                  >
                    {name}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Bowling Table */}
          <div>
            <h3 className="font-display mb-2 text-xs font-bold uppercase tracking-wider text-kb-muted">
              Bowling
            </h3>
            {bowlers.length === 0 ? (
              <p className="rounded-xl border border-dashed border-kb-border py-4 text-center text-xs text-kb-muted">
                No bowling data yet.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-xl border border-kb-border">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-kb-border bg-kb-bg-alt text-[10px] font-semibold uppercase tracking-wider text-kb-muted">
                    <tr>
                      <th className="px-3 py-2">Bowler</th>
                      <th className="px-2 py-2 text-right">O</th>
                      <th className="px-2 py-2 text-right">R</th>
                      <th className="px-2 py-2 text-right">W</th>
                      <th className="px-2 py-2 text-right">Econ</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-kb-border/60">
                    {bowlers.map((bw) => (
                      <tr
                        key={bw.name}
                        className={bw.is_current ? "bg-kb-secondary/5" : ""}
                      >
                        <td className="px-3 py-2 font-semibold text-kb-text">
                          {bw.name}
                          {bw.is_current && (
                            <span className="ml-1.5 rounded bg-kb-secondary/15 px-1.5 py-0.5 text-[9px] font-bold uppercase text-kb-secondary">
                              Bowling
                            </span>
                          )}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {bw.overs}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {bw.runs}
                        </td>
                        <td className="px-2 py-2 text-right font-display font-bold tabular-nums text-kb-text">
                          {bw.wickets}
                        </td>
                        <td className="px-2 py-2 text-right tabular-nums text-kb-muted">
                          {bw.economy.toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Summary Footer */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-kb-border bg-kb-bg-alt px-4 py-3 text-xs text-kb-muted sm:px-5">
          <div className="flex flex-wrap items-center gap-3 tabular-nums">
            <span>
              Extras:{" "}
              <strong className="text-kb-text">{scorecard?.extras ?? 0}</strong>
            </span>
            <span>
              Overs Left:{" "}
              <strong className="text-kb-text">
                {scorecard?.overs_remaining ?? "20.0"}
              </strong>
            </span>
          </div>

          <div className="tabular-nums">
            {scorecard?.match_result ? (
              <span className="font-semibold text-kb-accent">
                {scorecard.match_result}
              </span>
            ) : scorecard?.target ? (
              <span>
                Target <strong className="text-kb-text">{scorecard.target}</strong>{" "}
                · Need{" "}
                <strong className="text-kb-accent">
                  {scorecard.runs_needed ?? 0}
                </strong>{" "}
                off {scorecard.balls_remaining ?? 0}b
              </span>
            ) : (
              <span>1st Innings</span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
});
