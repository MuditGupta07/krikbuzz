import type {
  AskResponse,
  AuthResponse,
  BallEvent,
  ChatMessage,
  LanguageCode,
  LeaderboardEntry,
  MatchSummary,
  PredictionBucket,
  PredictionOut,
  Scorecard,
} from "../types";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(path, {
    ...options,
    headers,
  });

  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (typeof data?.detail === "string") {
        detail = data.detail;
      } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
        detail = data.detail[0].msg;
      }
    } catch {
      // keep default detail
    }
    throw new ApiError(resp.status, detail);
  }

  return resp.json() as Promise<T>;
}

export function login(email: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function signup(
  email: string,
  password: string,
  name: string
): Promise<AuthResponse> {
  return request<AuthResponse>("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify({ email, password, name }),
  });
}

export function fetchMatches(): Promise<MatchSummary[]> {
  return request<MatchSummary[]>("/api/matches");
}

export function fetchMatch(matchId: string): Promise<MatchSummary> {
  return request<MatchSummary>(`/api/matches/${encodeURIComponent(matchId)}`);
}

export function fetchScorecard(matchId: string): Promise<Scorecard> {
  return request<Scorecard>(
    `/api/matches/${encodeURIComponent(matchId)}/scorecard`
  );
}

export async function fetchBalls(
  matchId: string,
  since = 0,
  limit = 150
): Promise<BallEvent[]> {
  const data = await request<{ balls: BallEvent[] }>(
    `/api/matches/${encodeURIComponent(matchId)}/balls?since=${since}&limit=${limit}`
  );
  return data.balls;
}

export function simulateBall(
  matchId: string,
  token: string
): Promise<BallEvent> {
  return request<BallEvent>(`/api/matches/${encodeURIComponent(matchId)}/simulate`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function submitPrediction(
  matchId: string,
  token: string,
  innings: number,
  over: number,
  bucket: PredictionBucket
): Promise<PredictionOut> {
  return request<PredictionOut>(
    `/api/matches/${encodeURIComponent(matchId)}/predictions`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: JSON.stringify({ innings, over, bucket }),
    }
  );
}

export function fetchLeaderboard(matchId: string): Promise<LeaderboardEntry[]> {
  return request<LeaderboardEntry[]>(
    `/api/matches/${encodeURIComponent(matchId)}/leaderboard`
  );
}

export function fetchChat(matchId: string): Promise<ChatMessage[]> {
  return request<ChatMessage[]>(
    `/api/matches/${encodeURIComponent(matchId)}/chat`
  );
}

export function postChat(
  matchId: string,
  token: string,
  text: string
): Promise<ChatMessage> {
  return request<ChatMessage>(
    `/api/matches/${encodeURIComponent(matchId)}/chat`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: JSON.stringify({ text }),
    }
  );
}

export function askMatch(
  matchId: string,
  question: string,
  language: LanguageCode = "en"
): Promise<AskResponse> {
  return request<AskResponse>(
    `/api/matches/${encodeURIComponent(matchId)}/ask`,
    {
      method: "POST",
      body: JSON.stringify({ question, language }),
    }
  );
}
