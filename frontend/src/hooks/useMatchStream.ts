import { useCallback, useEffect, useRef, useState } from "react";
import { fetchChat, fetchLeaderboard, fetchMatches } from "../api/client";
import type {
  BallEvent,
  ChatMessage,
  ConnectionStatus,
  InningsSummaryEvent,
  LeaderboardEntry,
  MatchSummary,
} from "../types";

const MAX_BALLS = 120;
const MAX_CACHED_BALLS = 30;
const MAX_CHAT = 100;
const MAX_BACKOFF_MS = 10_000;

interface CachedScorecard {
  match: MatchSummary | null;
  balls: BallEvent[];
  savedAt: string;
}

function cacheKey(matchId: string): string {
  return `krikbuzz_scorecard_cache_${matchId}`;
}

function readCachedScorecard(matchId: string): CachedScorecard | null {
  try {
    const raw = localStorage.getItem(cacheKey(matchId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as CachedScorecard;
    if (!parsed || typeof parsed !== "object") return null;
    return {
      match: parsed.match ?? null,
      balls: Array.isArray(parsed.balls) ? parsed.balls.slice(0, MAX_CACHED_BALLS) : [],
      savedAt: typeof parsed.savedAt === "string" ? parsed.savedAt : "",
    };
  } catch {
    return null;
  }
}

function writeCachedScorecard(
  matchId: string,
  match: MatchSummary | null,
  balls: BallEvent[]
): void {
  if (!match && balls.length === 0) return;
  try {
    const payload: CachedScorecard = {
      match,
      balls: balls.slice(0, MAX_CACHED_BALLS),
      savedAt: new Date().toISOString(),
    };
    localStorage.setItem(cacheKey(matchId), JSON.stringify(payload));
  } catch {
    // Ignore storage quota / privacy-mode errors
  }
}

export interface MatchStreamState {
  match: MatchSummary | null;
  balls: BallEvent[];
  leaderboard: LeaderboardEntry[];
  lastScoredInfo: { over: number; overRuns: number; actualBucket: string } | null;
  chatMessages: ChatMessage[];
  inningsSummary: InningsSummaryEvent | null;
  dismissInningsSummary: () => void;
  connectionStatus: ConnectionStatus;
  isOffline: boolean;
  hasCachedData: boolean;
  initialLoading: boolean;
  initialError: string | null;
  reloadInitialData: () => Promise<void>;
}

export function useMatchStream(matchId = "demo"): MatchStreamState {
  const initialCacheRef = useRef<CachedScorecard | null>(null);
  if (initialCacheRef.current === null) {
    initialCacheRef.current = readCachedScorecard(matchId) ?? {
      match: null,
      balls: [],
      savedAt: "",
    };
  }

  const [match, setMatch] = useState<MatchSummary | null>(
    () => initialCacheRef.current?.match ?? null
  );
  const [balls, setBalls] = useState<BallEvent[]>(
    () => initialCacheRef.current?.balls ?? []
  );
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [lastScoredInfo, setLastScoredInfo] = useState<{
    over: number;
    overRuns: number;
    actualBucket: string;
  } | null>(null);
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [inningsSummary, setInningsSummary] =
    useState<InningsSummaryEvent | null>(null);
  const [connectionStatus, setConnectionStatus] =
    useState<ConnectionStatus>(() =>
      typeof navigator !== "undefined" && !navigator.onLine
        ? "error"
        : "reconnecting"
    );
  const [isOnline, setIsOnline] = useState<boolean>(() =>
    typeof navigator === "undefined" ? true : navigator.onLine
  );
  const [initialLoading, setInitialLoading] = useState(true);
  const [initialError, setInitialError] = useState<string | null>(null);

  const lastSeqRef = useRef<number>(
    initialCacheRef.current?.balls[0]?.seq ?? 0
  );
  const forceReconnectRef = useRef<(() => void) | null>(null);

  // Persist latest match scorecard + last 30 balls for offline viewing (B2)
  useEffect(() => {
    writeCachedScorecard(matchId, match, balls);
  }, [matchId, match, balls]);

  const reloadInitialData = useCallback(async () => {
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setInitialLoading(false);
      return;
    }
    setInitialLoading(true);
    setInitialError(null);
    try {
      const [matches, lb, chat] = await Promise.all([
        fetchMatches(),
        fetchLeaderboard(matchId),
        fetchChat(matchId),
      ]);
      const target = matches.find((m) => m.id === matchId) ?? matches[0] ?? null;
      if (target) {
        setMatch((prev) => {
          if (prev && prev.last_seq > target.last_seq) return prev;
          return target;
        });
      }
      setLeaderboard(lb);
      setChatMessages((prev) => {
        if (prev.length === 0) return chat.slice(-MAX_CHAT);
        const existingIds = new Set(prev.map((m) => m.id));
        const merged = [...chat.filter((m) => !existingIds.has(m.id)), ...prev];
        merged.sort((a, b) => a.id - b.id);
        return merged.slice(-MAX_CHAT);
      });
    } catch (err) {
      // Suppress noisy error banner if offline with cached scorecard available
      if (typeof navigator !== "undefined" && navigator.onLine) {
        setInitialError(
          err instanceof Error ? err.message : "Failed to load match data"
        );
      }
    } finally {
      setInitialLoading(false);
    }
  }, [matchId]);

  useEffect(() => {
    void reloadInitialData();
  }, [reloadInitialData]);

  // Listen to browser online/offline events & catch up automatically
  useEffect(() => {
    const handleOnline = () => {
      setIsOnline(true);
      void reloadInitialData();
      forceReconnectRef.current?.();
    };
    const handleOffline = () => {
      setIsOnline(false);
      setConnectionStatus("error");
    };
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, [reloadInitialData]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let closedByUnmount = false;
    let attempt = 0;

    const connect = () => {
      if (closedByUnmount) return;
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setConnectionStatus("error");
        return;
      }

      const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
      const url = `${proto}//${window.location.host}/ws?matchId=${encodeURIComponent(
        matchId
      )}&since=${lastSeqRef.current}`;

      setConnectionStatus("reconnecting");

      try {
        ws = new WebSocket(url);
      } catch {
        setConnectionStatus("error");
        const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt);
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
        return;
      }

      ws.onopen = () => {
        attempt = 0;
        setConnectionStatus("connected");
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          const type = msg?.type;

          if (type === "ball" && typeof msg.seq === "number") {
            if (msg.seq <= lastSeqRef.current) return;
            lastSeqRef.current = msg.seq;
            const ball = msg as BallEvent;

            setBalls((prev) => [ball, ...prev].slice(0, MAX_BALLS));
            setMatch((prev) => {
              const base: MatchSummary = prev ?? {
                id: matchId,
                title: "IND vs AUS — Live T20",
                team_a: "IND",
                team_b: "AUS",
                status: "live",
                current_cycle: ball.match_cycle,
                current_innings: ball.innings,
                last_seq: ball.seq,
                nextOver: ball.nextOver,
                scorecard: {
                  runs: ball.total_runs,
                  wickets: ball.total_wickets,
                  legal_balls: ball.legal_balls,
                  overs: ball.overs,
                  run_rate: ball.run_rate,
                  nextOver: ball.nextOver,
                },
              };
              return {
                ...base,
                current_cycle: ball.match_cycle,
                current_innings: ball.innings,
                last_seq: ball.seq,
                nextOver: ball.nextOver,
                scorecard: {
                  runs: ball.total_runs,
                  wickets: ball.total_wickets,
                  legal_balls: ball.legal_balls,
                  overs: ball.overs,
                  run_rate: ball.run_rate,
                  nextOver: ball.nextOver,
                },
              };
            });
            return;
          }

          if (
            type === "commentary" &&
            typeof msg.seq === "number" &&
            typeof msg.commentary === "string"
          ) {
            setBalls((prev) =>
              prev.map((b) =>
                b.seq === msg.seq ? { ...b, commentary: msg.commentary } : b
              )
            );
            return;
          }

          if (type === "chat" && typeof msg.id === "number") {
            const incoming = msg as ChatMessage;
            setChatMessages((prev) => {
              if (prev.some((m) => m.id === incoming.id)) return prev;
              return [...prev, incoming].slice(-MAX_CHAT);
            });
            return;
          }

          if (type === "leaderboard" && Array.isArray(msg.leaderboard)) {
            setLeaderboard(msg.leaderboard as LeaderboardEntry[]);
            if (typeof msg.over === "number") {
              setLastScoredInfo({
                over: msg.over,
                overRuns: Number(msg.over_runs ?? 0),
                actualBucket: String(msg.actual_bucket ?? ""),
              });
            }
            return;
          }

          if (type === "innings_summary" && Array.isArray(msg.highlights)) {
            setInningsSummary(msg as InningsSummaryEvent);
          }
        } catch {
          // Ignore malformed WS payload
        }
      };

      ws.onerror = () => {
        setConnectionStatus("error");
      };

      ws.onclose = () => {
        if (closedByUnmount) return;
        if (typeof navigator !== "undefined" && !navigator.onLine) {
          setConnectionStatus("error");
          return;
        }
        setConnectionStatus("reconnecting");
        const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt);
        attempt += 1;
        reconnectTimer = window.setTimeout(connect, delay);
      };
    };

    forceReconnectRef.current = () => {
      if (closedByUnmount) return;
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      attempt = 0;
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close();
      } else {
        connect();
      }
    };

    connect();

    return () => {
      closedByUnmount = true;
      forceReconnectRef.current = null;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [matchId]);

  const dismissInningsSummary = useCallback(() => {
    setInningsSummary(null);
  }, []);

  return {
    match,
    balls,
    leaderboard,
    lastScoredInfo,
    chatMessages,
    inningsSummary,
    dismissInningsSummary,
    connectionStatus,
    isOffline: !isOnline,
    hasCachedData: match !== null || balls.length > 0,
    initialLoading,
    initialError,
    reloadInitialData,
  };
}
