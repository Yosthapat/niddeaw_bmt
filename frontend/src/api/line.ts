import { request } from './client'
import type { PaymentInfoResponse, Player } from '@/types'
import type { CourtIdIn, GearSlot, MyCourtId } from '@/utils/courtId'

/** Calls made from the /line page, with the member's LINE token rather than
 *  the admin's (api/client.ts keeps an Authorization it is given). */

export interface LineConfig {
  enabled: boolean
  liff_id: string | null
}

export interface LinkRequest {
  id: string
  player: Player
  created_at: string
}

export interface JoinApplication {
  id: string
  nickname: string
  dominant_hand: 'left' | 'right' | null
  instagram: string | null
  tiktok: string | null
  quote: string | null
  photo_url: string | null
  created_at: string
}

export interface JoinForm {
  nickname: string
  dominant_hand: 'left' | 'right' | null
  instagram: string | null
  tiktok: string | null
  quote: string | null
  use_line_photo: boolean
}

export interface LineStatus {
  line_name: string
  line_picture: string | null
  player: Player | null
  pending: LinkRequest | null
  application: JoinApplication | null
  token?: string | null
}

export interface LinkOption {
  id: string
  nickname: string
  member_code: string
  elo_level: Player['elo_level']
  avatar_url: string | null
  games: number
  taken: boolean
}

const auth = (token: string): RequestInit => ({ headers: { Authorization: `Bearer ${token}` } })

export function getLineConfig(): Promise<LineConfig> {
  return request('/api/line/config')
}

export function startLineSession(idToken: string): Promise<LineStatus> {
  return request('/api/line/session', { method: 'POST', body: JSON.stringify({ id_token: idToken }) })
}

/** Where this LINE account stands now (linked, waiting, nothing yet). */
export function getLineMe(token: string): Promise<LineStatus> {
  return request('/api/line/me', auth(token))
}

export function getLinkOptions(token: string): Promise<LinkOption[]> {
  return request('/api/line/link/options', auth(token))
}

export function requestLink(token: string, playerId: string): Promise<LineStatus> {
  return request('/api/line/link', { ...auth(token), method: 'POST', body: JSON.stringify({ player_id: playerId }) })
}

export function cancelLink(token: string): Promise<LineStatus> {
  return request('/api/line/link', { ...auth(token), method: 'DELETE' })
}

export function sendJoin(token: string, form: JoinForm): Promise<LineStatus> {
  return request('/api/line/join', { ...auth(token), method: 'POST', body: JSON.stringify(form) })
}

export function uploadJoinPhoto(token: string, file: File): Promise<LineStatus> {
  const body = new FormData()
  body.append('file', file)
  return request('/api/line/join/photo', { ...auth(token), method: 'POST', body })
}

export function cancelJoin(token: string): Promise<LineStatus> {
  return request('/api/line/join', { ...auth(token), method: 'DELETE' })
}

export interface LineCheckinState {
  state: 'ready' | 'in' | 'expired' | 'unlinked'
  night: { id: string; date: string; location: string } | null
  player: Player | null
  checkin_time: string | null
}

export function getCheckin(token: string, code: string): Promise<LineCheckinState> {
  return request(`/api/line/checkin?c=${encodeURIComponent(code)}`, auth(token))
}

export function checkInTonight(token: string, code: string): Promise<LineCheckinState> {
  return request('/api/line/checkin', { ...auth(token), method: 'POST', body: JSON.stringify({ code }) })
}

export interface GeoFix {
  lat: number
  lng: number
  accuracy: number
}

export interface LineGpsCheckin {
  state: 'in' | 'far' | 'none' | 'weak' | 'unlinked'
  night: { id: string; date: string; location: string } | null
  player: Player | null
  checkin_time: string | null
  distance_m: number | null
  radius_m: number | null
}

/** Check in to tonight by where this phone is. Who comes from the token. */
export function checkInNearby(token: string, fix: GeoFix): Promise<LineGpsCheckin> {
  return request('/api/line/checkin/nearby', { ...auth(token), method: 'POST', body: JSON.stringify(fix) })
}

export interface LineNight {
  id: string
  date: string
  location: string
  /** a buffet night's one price; null on a per-game night */
  buffet_price?: number | null
}

export interface LineBill {
  id: string
  night: LineNight
  game_count: number
  amount: number
  paid_status: 'unpaid' | 'paid'
  slip_url: string | null
  slip_sent_at: string | null
  slip_rejected_at: string | null
  /** How much of it club credit paid. */
  credit_used: number
  /** Still to transfer: amount less credit_used (0 once paid). */
  left: number
}

export interface LineBillCredit {
  bill: LineBill
  balance: number
}

export interface LineTonight {
  state: 'none' | 'in' | 'out'
  night: LineNight | null
  player: Player | null
  games: number
  court_fee: number
  shuttle_price: number
  amount: number
  busy: boolean
  bill: LineBill | null
}

export interface LineBills {
  player: Player
  due: number
  bills: LineBill[]
}

export function getTonight(token: string): Promise<LineTonight> {
  return request('/api/line/tonight', auth(token))
}

export function checkOut(token: string, sessionId: string): Promise<LineTonight> {
  return request('/api/line/checkout', { ...auth(token), method: 'POST', body: JSON.stringify({ session_id: sessionId }) })
}

export function getBills(token: string): Promise<LineBills> {
  return request('/api/line/bills', auth(token))
}

export function getPayInfo(token: string, billId: string): Promise<PaymentInfoResponse> {
  return request(`/api/line/bills/${billId}/pay`, auth(token))
}

/** Pay with club credit: all of it, or all the balance with the rest to transfer. */
export function payWithCredit(token: string, billId: string): Promise<LineBillCredit> {
  return request(`/api/line/bills/${billId}/credit`, { ...auth(token), method: 'POST' })
}

export function sendSlip(token: string, billId: string, file: File): Promise<LineBill> {
  const body = new FormData()
  body.append('file', file)
  return request(`/api/line/bills/${billId}/slip`, { ...auth(token), method: 'POST', body })
}

// --- club credit (routers/line_credit.py) -----------------------------------

export interface CreditPackage {
  id: string
  credits: number
  price: number
  is_active: boolean
  sort_order: number
}

export interface CreditTopup {
  id: string
  player_id: string
  credits: number
  price: number
  slip_url: string | null
  slip_sent_at: string | null
  status: 'pending' | 'approved' | 'rejected'
  note: string | null
  decided_at: string | null
  created_at: string
}

export type LedgerKind = 'topup' | 'bill' | 'refund' | 'adjust' | 'pass'

export interface LedgerEntry {
  id: string
  delta: number
  balance_after: number
  kind: LedgerKind
  cash: number | null
  note: string | null
  created_at: string
}

export type CardTier = 'pink' | 'black'

/** The card held while credit lasts: pink for a 1,000 pack bought in LINE,
 *  black for 5,000. `since` changes with each new card. */
export interface CreditCardState {
  tier: CardTier
  since: string
}

export interface LineCredit {
  player: Player
  balance: number
  card: CreditCardState | null
  packages: CreditPackage[]
  pending: CreditTopup | null
  rejected: CreditTopup | null
  history: LedgerEntry[]
}

/** {player_id: tier} for everyone holding a card (public). */
export function getCreditCards(): Promise<Record<string, CardTier>> {
  return request('/api/credit-cards')
}

export function getCredit(token: string): Promise<LineCredit> {
  return request('/api/line/credit', auth(token))
}

export function startTopup(token: string, packageId: string): Promise<LineCredit> {
  return request('/api/line/credit/topups', { ...auth(token), method: 'POST', body: JSON.stringify({ package_id: packageId }) })
}

export function getTopupPayInfo(token: string, topupId: string): Promise<PaymentInfoResponse> {
  return request(`/api/line/credit/topups/${topupId}/pay`, auth(token))
}

export function sendTopupSlip(token: string, topupId: string, file: File): Promise<LineCredit> {
  const body = new FormData()
  body.append('file', file)
  return request(`/api/line/credit/topups/${topupId}/slip`, { ...auth(token), method: 'POST', body })
}

export function cancelTopup(token: string, topupId: string): Promise<LineCredit> {
  return request(`/api/line/credit/topups/${topupId}`, { ...auth(token), method: 'DELETE' })
}

// Niddeaw Pass: bought with credit by card holders (backend pass_service)
export interface PassPerson {
  player_id: string
  nickname: string
  avatar_url: string | null
}

export interface LinePass {
  price: number
  days: number
  balance: number
  /** Holds a credit card: bought a 1,000 pack or more through LINE. */
  eligible: boolean
  /** When their pass ends; null when none runs. */
  ends_at: string | null
  max_blocks: number
  /** In tonight: blocks can be chosen. */
  checked_in: boolean
  blocks: PassPerson[]
  candidates: PassPerson[]
  /** The look they chose; it shows only while open below. */
  frame: PassFrame | null
  card: PassCard | null
  /** What they may wear now: pass looks while one runs, and earned ones. */
  frames_open: PassFrame[]
  cards_open: PassCard[]
  /** Passes in a row up to now; 0 when none runs. */
  streak: number
  best_streak: number
}

export type PassFrame = 'gold' | 'neon' | 'crown' | 'moon' | 'king' | 'legend'
export type PassCard = 'foil' | 'diamond'
export interface PassLook {
  frame: PassFrame | null
  card: PassCard | null
}

export interface PassMate {
  player: PassPerson
  wins: number
  games: number
}

export interface PassStats {
  elo: number
  series: { at: string; elo: number; delta: number; upset: boolean }[]
  partner: PassMate | null
  rival: PassMate | null
  form: { bucket: 'early' | 'mid' | 'late'; wins: number; games: number }[]
  last: ('W' | 'L' | 'D')[]
  best_streak: number
  games: number
}

export interface PassNight {
  date: string
  nickname: string
  frame: PassFrame | null
  games: number
  wins: number
  draws: number
  elo_before: number
  elo_after: number
  upset: { rivals: PassPerson[]; odds: number } | null
  partner: PassMate | null
}

export function setPassStyle(token: string, look: PassLook): Promise<LinePass> {
  return request('/api/line/pass/style', { ...auth(token), method: 'PUT', body: JSON.stringify(look) })
}

export function getPassStats(token: string): Promise<PassStats> {
  return request('/api/line/pass/stats', auth(token))
}

export function getPassNight(token: string): Promise<PassNight | null> {
  return request('/api/line/pass/night', auth(token))
}

/** Everyone wearing a pass look now: {player_id: {frame, card}}. Public. */
export function getPassStyles(): Promise<Record<string, PassLook>> {
  return request('/api/pass-styles')
}

export function getPass(token: string): Promise<LinePass> {
  return request('/api/line/pass', auth(token))
}

export function buyPass(token: string): Promise<LinePass> {
  return request('/api/line/pass/buy', { ...auth(token), method: 'POST' })
}

export function addPassBlock(token: string, playerId: string): Promise<LinePass> {
  return request('/api/line/pass/blocks', { ...auth(token), method: 'POST', body: JSON.stringify({ player_id: playerId }) })
}

export function removePassBlock(token: string, playerId: string): Promise<LinePass> {
  return request(`/api/line/pass/blocks/${playerId}`, { ...auth(token), method: 'DELETE' })
}

/** The member's LINE token for this tab, kept so their own profile page can
 *  show their credit. Session storage: it ends with the tab, and the
 *  server checks it on every call anyway. */
const TOKEN_KEY = 'niddeaw_line_token'

export function rememberLineToken(token: string): void {
  try {
    sessionStorage.setItem(TOKEN_KEY, token)
  } catch {
    // private mode / storage off: the profile just won't show credit
  }
}

export function rememberedLineToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

// --- NIDDEAW ID (routers/line_pass.py) ---------------------------------------

export function getCourtId(token: string): Promise<MyCourtId> {
  return request('/api/line/pass/court-id', auth(token))
}

export function saveCourtId(token: string, card: CourtIdIn): Promise<MyCourtId> {
  return request('/api/line/pass/court-id', { ...auth(token), method: 'PUT', body: JSON.stringify(card) })
}

export function uploadCourtIdPhoto(token: string, slot: GearSlot, file: File): Promise<MyCourtId> {
  const body = new FormData()
  body.append('file', file)
  return request(`/api/line/pass/court-id/photo/${slot}`, { ...auth(token), method: 'POST', body })
}

export function clearCourtIdPhoto(token: string, slot: GearSlot): Promise<MyCourtId> {
  return request(`/api/line/pass/court-id/photo/${slot}`, { ...auth(token), method: 'DELETE' })
}

// --- their own match: record the result from LINE ---------------------------

export type MatchOutcome = 'win' | 'draw' | 'lose'

export interface LineMatchPlayer {
  id: string
  nickname: string
  avatar_url: string | null
}

export interface LineMatch {
  match_id: string
  match_no: number | null
  court: string | null
  status: 'queued' | 'in_progress' | 'completed'
  /** in_progress: when it went on court; queued: when it was paired. */
  started_at: string
  /** Their own side, them first. */
  mates: LineMatchPlayer[]
  opponents: LineMatchPlayer[]
  /** in_progress: what each button would move their side and the other by. */
  preview: Record<MatchOutcome, { mine: number; theirs: number }> | null
  /** completed: how it went for their side. */
  outcome: MatchOutcome | null
  my_delta: number | null
  my_elo: number
  reported_by_name: string | null
  reported_by_me: boolean
  reported_at: string | null
  flagged_by_me: boolean
  /** Put on court (or paired) by the autopilot. */
  autopilot: boolean
}

export interface CourtNow {
  court: string
  /** null: standing free */
  started_at: string | null
  match_no: number | null
  mine: boolean
}

export interface LineMatchState {
  /** On court now, or just finished. */
  match: LineMatch | null
  /** The pairing they're queued in. */
  next: LineMatch | null
  checked_in: boolean
  /** checked in and not resting */
  ready: boolean
  rest_since: string | null
  autopilot: boolean
  courts: CourtNow[]
}

/** Their night on court: the match they're in, the next one, resting or not. */
export function getMyMatch(token: string): Promise<LineMatchState> {
  return request('/api/line/match', auth(token))
}

/** The first press in the match counts, at once. A late one gets a 409. */
export function recordMyMatch(token: string, matchId: string, outcome: MatchOutcome): Promise<LineMatchState> {
  return request(`/api/line/match/${matchId}/result`, { ...auth(token), method: 'POST', body: JSON.stringify({ outcome }) })
}

/** "ผลไม่ถูก": tells the admin; the result stays until they correct it. */
export function flagMyMatch(token: string, matchId: string): Promise<LineMatchState> {
  return request(`/api/line/match/${matchId}/flag`, { ...auth(token), method: 'POST' })
}

/** "พร้อมเล่น" off = resting: left out of pairings until switched back on. */
export function setMyReady(token: string, ready: boolean): Promise<LineMatchState> {
  return request('/api/line/match/ready', { ...auth(token), method: 'POST', body: JSON.stringify({ ready }) })
}
