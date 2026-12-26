import { useEffect, useRef, useState } from "react";

interface BallEvent {
  type: "ball";
  id: number;
  match_id: string;
  seq: number;
  match_cycle: number;
  innings: number;
  over_number: number;
  ball_in_over: number;
  batter: string;
  bowler: string;
  runs_off_bat: number;
  extras: number;
  extra_type: string | null;
  is_legal: boolean;
  is_wicket: boolean;
  wicket_type: string | null;
  total_runs: number;
  total_wickets: number;
  legal_balls: number;
  overs: string;
  run_rate: number;
  nextOver: number;
  commentary: string | null;
  created_at: string;
}

interface MatchSummary {
  id: string;
  title: string;
  team_a: string;
  team_b: string;
  status: string;
  current_cycle: number;
  current_innings: number;
  last_seq: number;
  nextOver: number;
  scorecard: {
    runs: number;
    wickets: number;
    legal_balls: number;
    overs: string;
    run_rate: number;
    nextOver: number;
  };
}

function getOutcomeBadge(ball: BallEvent): { label: string; cls: string } {
  if (ball.is_wicket) {
    return { label: "W", cls: "bg-rose-600 text-white" };
  }
  if (ball.extra_type === "wide") {
    return { label: "WD", cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40" };
  }
  if (ball.extra_type === "noball") {
    return { label: "NB", cls: "bg-amber-500/20 text-amber-300 border border-amber-500/40" };
  }
  if (ball.runs_off_bat === 6) {
    return { label: "6", cls: "bg-emerald-500 text-slate-950 font-bold" };
  }
  if (ball.runs_off_bat === 4) {
    return { label: "4", cls: "bg-sky-500 text-slate-950 font-bold" };
  }
  if (ball.runs_off_bat === 0 && ball.extras === 0) {
    return { label: "•", cls: "bg-slate-800 text-slate-400" };
  }
  return {
    label: String(ball.runs_off_bat + ball.extras),
    cls: "bg-slate-800 text-slate-100",
  };
}

export default function App() {
  const [match, setMatch] = useState<MatchSummary | null>(null);
  const [balls, setBalls] = useState<BallEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const lastSeqRef = useRef<number>(0);

  useEffect(() => {
    fetch("/api/matches")
      .then((res) => (res.ok ? res.json() : []))
      .then((list: MatchSummary[]) => {
        const demo = list.find((m) => m.id === "demo") ?? list[0] ?? null;
        if (demo) setMatch(demo);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let closedByUnmount = false;

    const connect = () => {
      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws?matchId=demo&since=${lastSeqRef.current}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        setConnected(true);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "ball" && typeof msg.seq === "number") {
            if (msg.seq <= lastSeqRef.current) return;
            lastSeqRef.current = msg.seq;

            setBalls((prev) => [msg as BallEvent, ...prev].slice(0, 60));
            setMatch((prev) =>
              prev
                ? {
                    ...prev,
                    current_cycle: msg.match_cycle,
                    current_innings: msg.innings,
                    last_seq: msg.seq,
                    nextOver: msg.nextOver,
                    scorecard: {
                      runs: msg.total_runs,
                      wickets: msg.total_wickets,
                      legal_balls: msg.legal_balls,
                      overs: msg.overs,
                      run_rate: msg.run_rate,
                      nextOver: msg.nextOver,
                    },
                  }
                : prev
            );
          }
        } catch {
          // Ignore malformed WS payloads
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (!closedByUnmount) {
          reconnectTimer = window.setTimeout(connect, 1500);
        }
      };
    };

    connect();

    return () => {
      closedByUnmount = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, []);

  const latestBall = balls[0];
  const runs = latestBall?.total_runs ?? match?.scorecard.runs ?? 0;
  const wickets = latestBall?.total_wickets ?? match?.scorecard.wickets ?? 0;
  const overs = latestBall?.overs ?? match?.scorecard.overs ?? "0.0";
  const runRate = latestBall?.run_rate ?? match?.scorecard.run_rate ?? 0;
  const nextOver = latestBall?.nextOver ?? match?.nextOver ?? 0;
  const innings = latestBall?.innings ?? match?.current_innings ?? 1;
  const cycle = latestBall?.match_cycle ?? match?.current_cycle ?? 1;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800/80 bg-slate-900/60 backdrop-blur">
        <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="text-lg font-bold tracking-tight text-emerald-400">
              Krikbuzz
            </span>
            <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-medium text-slate-300">
              {match?.title ?? "IND vs AUS — Live T20"}
            </span>
          </div>
          <div className="flex items-center gap-2 text-xs font-medium">
            <span
              className={`h-2 w-2 rounded-full ${
                connected ? "bg-emerald-400 animate-pulse" : "bg-amber-400"
              }`}
            />
            <span className={connected ? "text-emerald-300" : "text-amber-300"}>
              {connected ? "LIVE" : "RECONNECTING"}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-3xl space-y-5 px-4 py-5">
        <section
          aria-label="Live Scoreboard"
          className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 to-slate-900/60 p-5 shadow-lg"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <div>
              <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Cycle {cycle} · Innings {innings}
              </p>
              <div className="mt-1 flex items-baseline gap-3">
                <span className="text-4xl font-extrabold tabular-nums tracking-tight text-white">
                  {runs}/{wickets}
                </span>
                <span className="text-lg font-semibold tabular-nums text-slate-300">
                  ({overs} ov)
                </span>
              </div>
            </div>

            <div className="flex gap-5 text-right">
              <div>
                <p className="text-xs text-slate-400">Run Rate</p>
                <p className="text-lg font-bold tabular-nums text-emerald-400">
                  {runRate.toFixed(2)}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-400">Next Over</p>
                <p className="text-lg font-bold tabular-nums text-sky-400">
                  #{nextOver + 1}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-400">Seq</p>
                <p className="text-lg font-bold tabular-nums text-slate-300">
                  {latestBall?.seq ?? match?.last_seq ?? 0}
                </p>
              </div>
            </div>
          </div>
        </section>

        <section
          aria-label="Ball by Ball Feed"
          className="rounded-2xl border border-slate-800 bg-slate-900/40 p-4"
        >
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
              Live Ball Feed
            </h2>
            <span className="text-xs text-slate-500">
              {balls.length} recent deliveries
            </span>
          </div>

          {balls.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-500">
              Waiting for next delivery...
            </p>
          ) : (
            <ul className="divide-y divide-slate-800/70">
              {balls.map((b) => {
                const badge = getOutcomeBadge(b);
                return (
                  <li
                    key={b.seq}
                    className="flex items-center justify-between gap-3 py-2.5 text-sm"
                  >
                    <div className="flex items-center gap-3">
                      <span className="w-10 font-mono text-xs text-slate-400 tabular-nums">
                        {b.over_number}.{b.ball_in_over}
                      </span>
                      <span
                        className={`inline-flex h-7 w-7 items-center justify-center rounded-full text-xs ${badge.cls}`}
                      >
                        {badge.label}
                      </span>
                      <div>
                        <p className="font-medium text-slate-200">
                          {b.bowler} to {b.batter}
                        </p>
                        <p className="text-xs text-slate-400">
                          {b.is_wicket
                            ? `OUT (${b.wicket_type ?? "wicket"})`
                            : b.extra_type
                            ? `${b.extra_type} (+${b.extras})`
                            : `${b.runs_off_bat} run${b.runs_off_bat === 1 ? "" : "s"}`}
                        </p>
                      </div>
                    </div>
                    <span className="font-mono text-xs text-slate-400 tabular-nums">
                      {b.total_runs}/{b.total_wickets}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}
