import type { MatchStatus } from './match'

/** Mirrors backend app/models/matchmaking.py. */
export interface PairingSuggestion {
  group_no: number
  team1_player_ids: string[]
  team2_player_ids: string[]
  elo_balance_score: number
  fairness_penalty: number
}

export interface MatchmakingSuggestionResponse {
  suggestions: PairingSuggestion[]
  waiting_player_ids: string[]
}

export interface QueueEntry {
  match_id: string
  team1_player_ids: string[]
  team2_player_ids: string[]
  status: MatchStatus
  court: string | null
  match_no: number | null
  /** Started or paired by the autopilot: the 🤖 tag. */
  autopilot?: boolean
  /** in_progress only: when it went on court. */
  started_at?: string | null
}

/** Mirrors backend AutopilotState. courts null: off. */
export interface AutopilotState {
  courts: string[] | null
  lookahead: number
  suggested_courts: string[]
}

export interface WaitingEntry {
  player_id: string
  queue_position: number
  estimated_wait_minutes: number
}

export interface LockedPair {
  id: string
  session_id: string
  player_a_id: string
  player_b_id: string
  created_at: string
}

/** How often two players have partnered / faced each other tonight. */
export interface PairTonight {
  player_a_id: string
  player_b_id: string
  teammates: number
  opponents: number
}

/** A member resting: checked in, left out of pairings until resumed. */
export interface PausedEntry {
  player_id: string
  paused_at: string
}

export interface MatchmakingQueueResponse {
  in_progress: QueueEntry[]
  queued: QueueEntry[]
  suggestions: PairingSuggestion[]
  waiting: WaitingEntry[]
  avg_match_duration_minutes: number
  locked_pairs: LockedPair[]
  pairs_tonight?: PairTonight[]
  paused?: PausedEntry[]
}

/** Public view: carries the confirmed `queued` pairings where the admin
 * response carries unconfirmed `suggestions`. */
export interface LiveQueueResponse {
  session_id: string | null
  session_date: string | null
  location: string | null
  in_progress: QueueEntry[]
  queued: QueueEntry[]
  waiting: WaitingEntry[]
  avg_match_duration_minutes: number
}
