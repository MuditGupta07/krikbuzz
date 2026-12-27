export type UserRole = "fan" | "admin";

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface Scorecard {
  runs: number;
  wickets: number;
  legal_balls: number;
  overs: string;
  run_rate: number;
  nextOver: number;
}

export interface MatchSummary {
  id: string;
  title: string;
  team_a: string;
  team_b: string;
  status: string;
  current_cycle: number;
  current_innings: number;
  last_seq: number;
  nextOver: number;
  scorecard: Scorecard;
}

export interface BallEvent {
  type?: "ball";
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
  extra_type: "wide" | "noball" | "bye" | "legbye" | null;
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

export type PredictionBucket = "0-5" | "6-10" | "11+";

export interface PredictionOut {
  id: number;
  match_id: string;
  user_id: string;
  match_cycle: number;
  innings: number;
  over: number;
  bucket: PredictionBucket;
  points: number | null;
  created_at: string;
}

export interface LeaderboardEntry {
  rank: number;
  user_id: string;
  name: string;
  points: number;
  correct_predictions: number;
  total_predictions: number;
}

export interface ChatMessage {
  type?: "chat";
  id: number;
  match_id: string;
  user_id: string;
  user_name: string;
  text: string;
  created_at: string;
}

export interface InningsSummaryEvent {
  type: "innings_summary";
  match_id: string;
  match_cycle: number;
  innings: number;
  highlights: string[];
  summary: string;
}

export interface AskResponse {
  answer: string;
}

export type ConnectionStatus = "connected" | "reconnecting" | "error";

export type AppTab = "match" | "predict" | "ranks" | "chat" | "ask";

export type LanguageCode = "en" | "hinglish" | "hi";

export type ThemeId = "afterdark" | "light" | "midnight";
