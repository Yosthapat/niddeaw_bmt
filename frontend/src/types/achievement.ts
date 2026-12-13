import type { EloTier } from './player'

/** Mirrors backend app/models/achievement.py AchievementPlayer. */
export interface AchievementPlayer {
  id: string
  nickname: string
  avatar_url: string | null
  elo_level: EloTier
}

/** A tournament outside the club, and the place members took there.
 *  Mirrors backend app/models/achievement.py Achievement. */
export interface Achievement {
  id: string
  event_name: string
  /** YYYY-MM-DD */
  event_date: string
  /** The level (มือ) as the event called it: BGO, N, S… */
  level: string | null
  /** 1 is the winner, 2 the runner-up… */
  place: number
  player_ids: string[]
  /** The members in player_ids, in that order (one deleted since is left out). */
  players: AchievementPlayer[]
  /** Partners from outside the club, by name. */
  guest_names: string[]
  /** A bucket URL, or a path under /achievements/ shipped with the site. */
  photo_url: string | null
  created_at: string
}

export interface AchievementFields {
  event_name: string
  event_date: string
  level: string | null
  place: number
  player_ids: string[]
  guest_names: string[]
}
