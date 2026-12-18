import type { Player } from './player'

export type MatchType = 'single' | 'double'
export type MatchWinner = 'team1' | 'team2' | 'draw'
export type MatchStatus = 'queued' | 'in_progress' | 'completed'

/** One game's score as [team1_points, team2_points]. */
export type SetScore = [number, number]

export interface Match {
  id: string
  session_id: string
  type: MatchType
  team1_player_ids: string[]
  team2_player_ids: string[]
  sets: SetScore[] | null
  winner: MatchWinner | null
  status: MatchStatus
  court: string | null
  /** The club-wide running number, counted oldest-first. Null on a match
   * returned straight from a write, which has no rank to report. */
  match_no: number | null
  elo_delta_team1: number | null
  elo_delta_team2: number | null
  /** each team's average ELO going into the match; null where unknown */
  elo_team1?: number | null
  elo_team2?: number | null
  created_at: string
  updated_at: string
  /** The member who recorded the result in LINE, and when; null when the admin did. */
  reported_by?: string | null
  reported_at?: string | null
}

/** A player in the match told the admin its result is wrong (LINE ⚑).
 *  Mirrors backend app/models/match.py MatchResultFlag. */
export interface MatchResultFlag {
  match_id: string
  player_id: string
  created_at: string
}

/** Mirrors backend app/models/match.py MatchCount. */
export interface MatchCount {
  completed: number
}

/** A player's overall record, shown side-by-side with their match opponents. */
export interface PlayerMatchStat {
  player: Player
  games: number
  wins: number
  draws: number
  losses: number
  score_percent: number
  elo_rank: number
}

/** Mirrors backend app/models/match.py MatchDetail. */
export interface MatchDetail {
  match: Match
  team1: PlayerMatchStat[]
  team2: PlayerMatchStat[]
  duration_minutes: number | null
}
