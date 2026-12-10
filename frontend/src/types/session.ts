export type SessionStatus = 'open' | 'closed'

export interface Session {
  id: string
  date: string
  location: string
  court_fee_per_person: number
  shuttlecock_price_per_game: number
  /** a buffet night's one price, however many games; null: per game */
  buffet_price?: number | null
  status: SessionStatus
  created_by: string
  created_at: string
}
