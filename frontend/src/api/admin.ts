import { ApiError, request, requestBlob } from './client'
import type {
  Admin,
  LogoMode,
  LogoPreview,
  PreorderTally,
  ShopRevenue,
  Product,
  ProductFields,
  ShopOrderAdmin,
  OrderStatus,
  Sponsor,
  Achievement,
  AchievementFields,
  AdminActivityLogEntry,
  Billing,
  Checkin,
  ClubSettings,
  DailyRevenue,
  Expense,
  ExpenseCategory,
  IncomeSource,
  AutopilotState,
  LockedPair,
  LoginCredentials,
  LoginResponse,
  Match,
  MatchmakingQueueResponse,
  MatchmakingSuggestionResponse,
  MatchResultFlag,
  MatchWinner,
  MonthlyExpenseSummary,
  OtherIncome,
  PaymentInfoResponse,
  Player,
  Session,
} from '@/types'
import type { CreditPackage, CreditTopup, LedgerEntry } from './line'

// Mirrors backend/app/routers/admin/{auth,sessions,checkins,matchmaking,billing,expenses,other_income,players_admin,settings}.py.

// Render's free tier sleeps after 15 minutes idle (see
// .github/workflows/keep-alive.yml) and can take the better part of a
// minute to wake, so a slow login is normal rather than broken. Without a
// cap, though, a backend that is actually down leaves the request hanging
// until the browser gives up minutes later, which reads as a frozen page.
// 90s matches the budget the keep-alive workflow already allows it.
export const LOGIN_TIMEOUT_MS = 90_000

export async function login(credentials: LoginCredentials): Promise<LoginResponse> {
  // AbortController rather than AbortSignal.timeout(): plenty of members
  // reach this site through LINE's in-app webview, and the same
  // old-browser caution that keeps the palette on hex instead of oklch()
  // applies here — AbortSignal.timeout() throws outright where it is
  // missing, which would break login rather than time it out.
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), LOGIN_TIMEOUT_MS)
  try {
    return await request<LoginResponse>('/api/admin/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
      signal: controller.signal,
    })
  } catch (e) {
    // Asking the controller rather than sniffing the rejection: what an
    // aborted fetch rejects with varies by engine (DOMException here, a
    // plain Error there), and `aborted` is the same fact without the
    // guesswork. Rethrown as an ApiError so the view keeps one error shape
    // to read, the same way it already reads 401 apart from everything else.
    if (controller.signal.aborted) {
      throw new ApiError(408, 'login timed out')
    }
    throw e
  } finally {
    clearTimeout(timer)
  }
}

// Sessions
export async function getSessions(): Promise<Session[]> {
  return request('/api/admin/sessions')
}

export async function createSession(session: {
  date: string
  location: string
  court_fee_per_person: number
  shuttlecock_price_per_game: number
  buffet_price?: number | null
}): Promise<Session> {
  return request('/api/admin/sessions', {
    method: 'POST',
    body: JSON.stringify(session),
  })
}

export async function updateSession(
  sessionId: string,
  updates: Partial<
    Pick<Session, 'location' | 'court_fee_per_person' | 'shuttlecock_price_per_game' | 'buffet_price' | 'status'>
  >,
): Promise<Session> {
  return request(`/api/admin/sessions/${sessionId}`, {
    method: 'PATCH',
    body: JSON.stringify(updates),
  })
}

export async function deleteSession(sessionId: string): Promise<void> {
  return request(`/api/admin/sessions/${sessionId}`, { method: 'DELETE' })
}

// Check-ins
export async function getCheckins(sessionId: string, activeOnly = false): Promise<Checkin[]> {
  return request(`/api/admin/checkins?session_id=${sessionId}&active_only=${activeOnly}`)
}

export async function checkinPlayer(sessionId: string, playerId: string): Promise<Checkin> {
  return request('/api/admin/checkins', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, player_id: playerId }),
  })
}

export async function checkoutPlayer(checkinId: string): Promise<Checkin> {
  return request(`/api/admin/checkins/${checkinId}/checkout`, { method: 'POST' })
}

/** Rest a checked-in member: left out of pairings until resumed. */
export async function pauseMember(sessionId: string, playerId: string): Promise<Checkin> {
  return request('/api/admin/checkins/pause', { method: 'POST', body: JSON.stringify({ session_id: sessionId, player_id: playerId }) })
}

export async function resumeMember(sessionId: string, playerId: string): Promise<Checkin> {
  return request('/api/admin/checkins/resume', { method: 'POST', body: JSON.stringify({ session_id: sessionId, player_id: playerId }) })
}

// Matchmaking
export async function suggestPairings(sessionId: string): Promise<MatchmakingSuggestionResponse> {
  return request(`/api/admin/matchmaking/suggest?session_id=${sessionId}`)
}

export async function getMatchmakingQueue(sessionId: string): Promise<MatchmakingQueueResponse> {
  return request(`/api/admin/matchmaking/queue?session_id=${sessionId}`)
}

export async function confirmMatch(match: {
  session_id: string
  type: 'single' | 'double'
  team1_player_ids: string[]
  team2_player_ids: string[]
  status?: 'queued' | 'in_progress'
  court?: string | null
}): Promise<Match> {
  return request('/api/admin/matchmaking/confirm', {
    method: 'POST',
    body: JSON.stringify(match),
  })
}

/** Rewrites a still-queued pairing's players/court in place. The backend
 * rejects anything that isn't queued, so this can't touch a match already on
 * court or one whose result is banked. */
/** Moves a queued match one place up or down the queue. */
export async function moveQueuedMatch(matchId: string, direction: 'up' | 'down'): Promise<MatchmakingQueueResponse> {
  return request(`/api/admin/matchmaking/matches/${matchId}/move`, { method: 'POST', body: JSON.stringify({ direction }) })
}

/** Two players change places: across the net, between queued matches, or
 *  with someone waiting. The same swap again undoes it. */
export async function swapPlayers(sessionId: string, a: string, b: string): Promise<MatchmakingQueueResponse> {
  return request('/api/admin/matchmaking/swap', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, player_a_id: a, player_b_id: b }),
  })
}

export async function editQueuedMatch(
  matchId: string,
  pairing: { team1_player_ids: string[]; team2_player_ids: string[]; court?: string | null },
): Promise<Match> {
  return request(`/api/admin/matchmaking/matches/${matchId}`, {
    method: 'PATCH',
    body: JSON.stringify(pairing),
  })
}

export async function recordMatchResult(matchId: string, winner: MatchWinner): Promise<Match> {
  return request(`/api/admin/matchmaking/matches/${matchId}/result`, {
    method: 'POST',
    body: JSON.stringify({ winner }),
  })
}

/** Corrects a result recorded for the wrong team. The backend reverses the
 * old outcome before applying the new one, so ELO and win/loss counts end
 * up where the right button would have put them. */
export async function editMatchResult(matchId: string, winner: MatchWinner): Promise<Match> {
  return request(`/api/admin/matchmaking/matches/${matchId}/result`, {
    method: 'PATCH',
    body: JSON.stringify({ winner }),
  })
}

export async function getAutopilot(sessionId: string): Promise<AutopilotState> {
  return request(`/api/admin/matchmaking/autopilot?session_id=${sessionId}`)
}

/** courts null turns it off; matches on court carry on either way. */
export async function setAutopilot(sessionId: string, courts: string[] | null, lookahead: number): Promise<AutopilotState> {
  return request('/api/admin/matchmaking/autopilot', {
    method: 'PUT',
    body: JSON.stringify({ session_id: sessionId, courts, lookahead }),
  })
}

/** Tonight's "ผลไม่ถูก" flags from members, for the ⚑ tag on the played list. */
export async function getResultFlags(sessionId: string): Promise<MatchResultFlag[]> {
  return request(`/api/admin/matchmaking/result-flags?session_id=${sessionId}`)
}

/** The result stands as recorded: the flags go, the result and ELO stay. */
export async function dismissResultFlags(matchId: string): Promise<void> {
  await request(`/api/admin/matchmaking/matches/${matchId}/result-flags`, { method: 'DELETE' })
}

export async function cancelMatch(matchId: string): Promise<void> {
  await request(`/api/admin/matchmaking/matches/${matchId}`, { method: 'DELETE' })
}

export async function startMatch(matchId: string): Promise<Match> {
  return request(`/api/admin/matchmaking/matches/${matchId}/start`, { method: 'POST' })
}

export async function createLockedPair(
  sessionId: string,
  playerAId: string,
  playerBId: string,
): Promise<LockedPair> {
  return request('/api/admin/matchmaking/locked-pairs', {
    method: 'POST',
    body: JSON.stringify({ session_id: sessionId, player_a_id: playerAId, player_b_id: playerBId }),
  })
}

export async function deleteLockedPair(lockId: string): Promise<void> {
  await request(`/api/admin/matchmaking/locked-pairs/${lockId}`, { method: 'DELETE' })
}

// Billing
export async function getBillings(sessionId: string): Promise<Billing[]> {
  return request(`/api/admin/billing?session_id=${sessionId}`)
}

export async function closeSessionAndBill(sessionId: string): Promise<Billing[]> {
  return request(`/api/admin/billing/close-session/${sessionId}`, { method: 'POST' })
}

export async function billPlayer(sessionId: string, playerId: string): Promise<Billing> {
  return request(`/api/admin/billing/player/${sessionId}/${playerId}`, { method: 'POST' })
}

export async function getRevenue(): Promise<DailyRevenue[]> {
  return request('/api/admin/billing/revenue')
}

export async function adjustBilling(
  billingId: string,
  amountAdjusted: number | null,
): Promise<Billing> {
  return request(`/api/admin/billing/${billingId}/adjust`, {
    method: 'PATCH',
    body: JSON.stringify({ amount_adjusted: amountAdjusted }),
  })
}

export async function setBillingPaidStatus(
  billingId: string,
  paidStatus: 'unpaid' | 'paid',
): Promise<Billing> {
  return request(`/api/admin/billing/${billingId}/paid-status`, {
    method: 'PATCH',
    body: JSON.stringify({ paid_status: paidStatus }),
  })
}

export async function getBillingPaymentInfo(billingId: string): Promise<PaymentInfoResponse> {
  return request(`/api/admin/billing/${billingId}/payment-info`)
}

// Players (admin CRUD)
export async function getAllPlayers(): Promise<Player[]> {
  return request('/api/admin/players')
}

export async function createPlayer(player: {
  nickname: string
  line_id?: string | null
  dominant_hand?: 'left' | 'right' | null
  tiktok?: string | null
  instagram?: string | null
  quote?: string | null
  elo_score?: number | null
}): Promise<Player> {
  return request('/api/admin/players', {
    method: 'POST',
    body: JSON.stringify(player),
  })
}

export async function updatePlayer(playerId: string, player: Partial<Player>): Promise<Player> {
  return request(`/api/admin/players/${playerId}`, {
    method: 'PATCH',
    body: JSON.stringify(player),
  })
}

export async function deletePlayer(playerId: string): Promise<void> {
  return request(`/api/admin/players/${playerId}`, { method: 'DELETE' })
}

export async function uploadAvatar(playerId: string, file: File): Promise<Player> {
  const formData = new FormData()
  formData.append('file', file)
  return request(`/api/admin/players/${playerId}/avatar`, {
    method: 'POST',
    body: formData,
  })
}

// Expenses
export async function getExpenses(month?: string): Promise<Expense[]> {
  return request(`/api/admin/expenses${month ? `?month=${month}` : ''}`)
}

export async function getExpenseSummary(): Promise<MonthlyExpenseSummary[]> {
  return request('/api/admin/expenses/summary')
}

export async function getExpensePayers(): Promise<Admin[]> {
  return request('/api/admin/expenses/payers')
}

export async function createExpense(expense: {
  expense_date: string
  category: ExpenseCategory
  category_other?: string | null
  amount: number
  paid_by: string
  note?: string | null
}): Promise<Expense> {
  return request('/api/admin/expenses', {
    method: 'POST',
    body: JSON.stringify(expense),
  })
}

export async function updateExpense(
  expenseId: string,
  updates: Partial<{
    expense_date: string
    category: ExpenseCategory
    category_other: string | null
    amount: number
    paid_by: string
    note: string | null
  }>,
): Promise<Expense> {
  return request(`/api/admin/expenses/${expenseId}`, {
    method: 'PATCH',
    body: JSON.stringify(updates),
  })
}

export async function deleteExpense(expenseId: string): Promise<void> {
  await request(`/api/admin/expenses/${expenseId}`, { method: 'DELETE' })
}

export async function markExpensePaid(expenseId: string): Promise<Expense> {
  return request(`/api/admin/expenses/${expenseId}/pay`, { method: 'POST' })
}

export async function uploadReceipt(expenseId: string, file: File): Promise<Expense> {
  const formData = new FormData()
  formData.append('file', file)
  return request(`/api/admin/expenses/${expenseId}/receipt`, {
    method: 'POST',
    body: formData,
  })
}

// Other income (sponsor payments, investment injections, etc.)
export async function getOtherIncome(): Promise<OtherIncome[]> {
  return request('/api/admin/income')
}

export async function createOtherIncome(income: {
  income_date: string
  source: IncomeSource
  source_name: string
  amount: number
  note?: string | null
}): Promise<OtherIncome> {
  return request('/api/admin/income', {
    method: 'POST',
    body: JSON.stringify(income),
  })
}

export async function updateOtherIncome(
  incomeId: string,
  updates: Partial<{
    income_date: string
    source: IncomeSource
    source_name: string
    amount: number
    note: string | null
  }>,
): Promise<OtherIncome> {
  return request(`/api/admin/income/${incomeId}`, {
    method: 'PATCH',
    body: JSON.stringify(updates),
  })
}

export async function deleteOtherIncome(incomeId: string): Promise<void> {
  await request(`/api/admin/income/${incomeId}`, { method: 'DELETE' })
}

export async function uploadOtherIncomeSlip(incomeId: string, file: File): Promise<OtherIncome> {
  const formData = new FormData()
  formData.append('file', file)
  return request(`/api/admin/income/${incomeId}/slip`, {
    method: 'POST',
    body: formData,
  })
}

// Settings
export async function getClubSettings(): Promise<ClubSettings> {
  return request('/api/admin/settings')
}

export async function updateClubSettings(
  settings: Partial<ClubSettings>,
): Promise<ClubSettings> {
  return request('/api/admin/settings', {
    method: 'PUT',
    body: JSON.stringify(settings),
  })
}

export async function uploadPaymentQr(file: File): Promise<ClubSettings> {
  const formData = new FormData()
  formData.append('file', file)
  return request('/api/admin/settings/qr', {
    method: 'POST',
    body: formData,
  })
}

// Activity log
export async function getActivityLog(
  filters: { adminId?: string; date?: string } = {},
): Promise<AdminActivityLogEntry[]> {
  const params = new URLSearchParams()
  if (filters.adminId) params.set('admin_id', filters.adminId)
  if (filters.date) params.set('date', filters.date)
  const query = params.toString()
  return request(`/api/admin/activity-log${query ? `?${query}` : ''}`)
}

export async function getActivityLogAdmins(): Promise<Admin[]> {
  return request('/api/admin/activity-log/admins')
}

// Login-throttle diagnostics
export interface ClientIdentity {
  forwarded_for: string | null
  hops: string[]
  peer: string | null
  throttle_key: string
  recent_failures: number
  retry_after_seconds: number
}

/** What the login throttle makes of this device. Two devices on different
 *  networks should report different `throttle_key` values; the same value
 *  from both means everyone shares one lockout budget. */
export async function getClientIdentity(): Promise<ClientIdentity> {
  return request('/api/admin/auth/whoami')
}

// Stats audit — the profile counters against the matches themselves
export interface StatsRow {
  player_id: string
  nickname: string
  is_active: boolean
  stored_games: number
  real_games: number
  stored_wins: number
  real_wins: number
  stored_draws: number
  real_draws: number
  stored_losses: number
  real_losses: number
}

export interface StatsReport {
  applied: boolean
  players_checked: number
  matches_counted: number
  rows: StatsRow[]
  orphan_player_ids: string[]
}

/** Who disagrees with their own match history. Writes nothing. */
export async function checkStats(): Promise<StatsReport> {
  return request('/api/admin/stats-audit')
}

/** Writes each player the record their matches support. An overwrite, so
 *  running it twice changes nothing the second time; ELO is never touched. */
export async function repairStats(): Promise<StatsReport> {
  return request('/api/admin/stats-audit/repair', { method: 'POST' })
}

// Tournament results outside the club (Hall of Fame's trophy cabinet)
export async function getAllAchievements(): Promise<Achievement[]> {
  return request('/api/admin/achievements')
}

export async function createAchievement(fields: AchievementFields): Promise<Achievement> {
  return request('/api/admin/achievements', { method: 'POST', body: JSON.stringify(fields) })
}

export async function updateAchievement(id: string, fields: Partial<AchievementFields>): Promise<Achievement> {
  return request(`/api/admin/achievements/${id}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

export async function uploadAchievementPhoto(id: string, file: File): Promise<Achievement> {
  const formData = new FormData()
  formData.append('file', file)
  return request(`/api/admin/achievements/${id}/photo`, { method: 'POST', body: formData })
}

export async function removeAchievementPhoto(id: string): Promise<Achievement> {
  return request(`/api/admin/achievements/${id}/photo`, { method: 'DELETE' })
}

export async function deleteAchievement(id: string): Promise<void> {
  return request(`/api/admin/achievements/${id}`, { method: 'DELETE' })
}

// Sponsors
export async function getAllSponsors(): Promise<Sponsor[]> {
  return request('/api/admin/sponsors')
}

export async function previewSponsorLogo(file: File, mode: LogoMode = 'shape'): Promise<LogoPreview> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('mode', mode)
  return request('/api/admin/sponsors/logo-preview', { method: 'POST', body: formData })
}

export async function createSponsor(name: string, href: string, file: File, mode: LogoMode = 'shape'): Promise<Sponsor> {
  const formData = new FormData()
  formData.append('name', name)
  if (href.trim()) formData.append('href', href.trim())
  formData.append('file', file)
  formData.append('mode', mode)
  return request('/api/admin/sponsors', { method: 'POST', body: formData })
}

export async function updateSponsor(
  id: string,
  payload: { name?: string; href?: string | null; is_visible?: boolean },
): Promise<Sponsor> {
  return request(`/api/admin/sponsors/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
}

export async function replaceSponsorLogo(id: string, file: File, mode: LogoMode = 'shape'): Promise<Sponsor> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('mode', mode)
  return request(`/api/admin/sponsors/${id}/logo`, { method: 'POST', body: formData })
}

export async function reorderSponsors(ids: string[]): Promise<Sponsor[]> {
  return request('/api/admin/sponsors/order', { method: 'PUT', body: JSON.stringify({ ids }) })
}

export async function deleteSponsor(id: string): Promise<void> {
  return request(`/api/admin/sponsors/${id}`, { method: 'DELETE' })
}

// Shop
export async function getAdminProducts(): Promise<Product[]> {
  return request('/api/admin/shop/products')
}

export async function createProduct(fields: ProductFields): Promise<Product> {
  return request('/api/admin/shop/products', { method: 'POST', body: JSON.stringify(fields) })
}

export async function updateProduct(id: string, fields: ProductFields): Promise<Product> {
  return request(`/api/admin/shop/products/${id}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

export async function deleteProduct(id: string): Promise<void> {
  return request(`/api/admin/shop/products/${id}`, { method: 'DELETE' })
}

export async function addProductImage(id: string, file: File): Promise<Product> {
  const form = new FormData()
  form.append('file', file)
  return request(`/api/admin/shop/products/${id}/images`, { method: 'POST', body: form })
}

export async function removeProductImage(id: string, url: string): Promise<Product> {
  return request(`/api/admin/shop/products/${id}/images?url=${encodeURIComponent(url)}`, { method: 'DELETE' })
}

/** The turnaround clip the product page opens on (MP4 or WebM, 15 MB at most). */
export async function setProductVideo(id: string, file: File): Promise<Product> {
  const form = new FormData()
  form.append('file', file)
  return request(`/api/admin/shop/products/${id}/video`, { method: 'POST', body: form })
}

/** A close-up for the cinematic page, with its label and the line under it. */
export async function addProductDetail(id: string, file: File, label: string, note: string): Promise<Product> {
  const form = new FormData()
  form.append('file', file)
  form.append('label', label)
  form.append('note', note)
  return request(`/api/admin/shop/products/${id}/details`, { method: 'POST', body: form })
}

export async function removeProductDetail(id: string, url: string): Promise<Product> {
  return request(`/api/admin/shop/products/${id}/details?url=${encodeURIComponent(url)}`, { method: 'DELETE' })
}

export async function removeProductVideo(id: string): Promise<Product> {
  return request(`/api/admin/shop/products/${id}/video`, { method: 'DELETE' })
}

export async function getShopOrders(status?: OrderStatus): Promise<ShopOrderAdmin[]> {
  return request(`/api/admin/shop/orders${status ? `?status=${status}` : ''}`)
}

export async function updateShopOrderItem(
  orderId: string,
  itemId: string,
  change: { size?: string; qty?: number },
): Promise<ShopOrderAdmin> {
  return request(`/api/admin/shop/orders/${orderId}/items/${itemId}`, { method: 'PATCH', body: JSON.stringify(change) })
}

/** Gone for good: the admin's own password is asked again. */
export async function deleteShopOrder(id: string, password: string): Promise<void> {
  return request(`/api/admin/shop/orders/${id}/delete`, { method: 'POST', body: JSON.stringify({ password }) })
}

export async function updateShopOrder(id: string, status: OrderStatus, note?: string): Promise<ShopOrderAdmin> {
  return request(`/api/admin/shop/orders/${id}`, { method: 'PATCH', body: JSON.stringify({ status, note }) })
}

export async function getShopRevenue(): Promise<ShopRevenue> {
  return request('/api/admin/shop/revenue')
}

export async function getPreorderTally(): Promise<PreorderTally[]> {
  return request('/api/admin/shop/preorder-tally')
}

/** The last backup an admin downloaded, read back from the activity log. */
export interface LastBackup {
  at: string | null
  by: string | null
  rows: number | null
}

export async function getLastBackup(): Promise<LastBackup> {
  return request('/api/admin/backup/last')
}

/** Every table as one ZIP (data.json + a CSV per table). */
export async function downloadBackup(): Promise<Blob> {
  return requestBlob('/api/admin/backup', { method: 'POST' })
}

/** The Google Sheets copy as it is set up on the server. */
export interface SheetsStatus {
  has_key: boolean
  has_sheet: boolean
  /** Whom to share the sheet with, once the key is in. */
  account_email: string | null
  sheet_url: string | null
  /** The weekly GitHub Action has its secret on the server. */
  weekly: boolean
  problem: string | null
  last: { at: string; by: string; rows: number | null; snapshot: string } | null
}

export interface SheetsSyncDone {
  at: string
  rows: number
  snapshot: string
  removed_snapshots: string[]
  url: string
}

export async function getSheetsStatus(): Promise<SheetsStatus> {
  return request('/api/admin/sheets')
}

export async function syncSheets(): Promise<SheetsSyncDone> {
  return request('/api/admin/sheets/sync', { method: 'POST' })
}

// LINE links: members pick their own name on /line; an admin confirms it.
export interface LineLinkRequest {
  id: string
  line_name: string
  line_picture: string | null
  player: Player
  created_at: string
}

export interface LineLink {
  player_id: string
  line_name: string | null
}

export async function getLineRequests(): Promise<LineLinkRequest[]> {
  return request('/api/admin/line/requests')
}

export async function approveLineRequest(requestId: string): Promise<Player> {
  return request(`/api/admin/line/requests/${requestId}/approve`, { method: 'POST' })
}

export async function rejectLineRequest(requestId: string): Promise<void> {
  return request(`/api/admin/line/requests/${requestId}/reject`, { method: 'POST' })
}

export async function getLineLinks(): Promise<LineLink[]> {
  return request('/api/admin/line/links')
}

export interface LineInvite {
  url: string
  qr_modules: string[]
}

export async function getLineInvite(): Promise<LineInvite> {
  return request('/api/admin/line/invite')
}

export async function unlinkLine(playerId: string): Promise<Player> {
  return request(`/api/admin/line/players/${playerId}/unlink`, { method: 'POST' })
}

export interface LineJoinRequest {
  id: string
  line_name: string
  nickname: string
  dominant_hand: 'left' | 'right' | null
  instagram: string | null
  tiktok: string | null
  quote: string | null
  photo_url: string | null
  created_at: string
}

export async function getLineJoins(): Promise<LineJoinRequest[]> {
  return request('/api/admin/line/joins')
}

export async function approveLineJoin(joinId: string, eloScore: number | null): Promise<Player> {
  return request(`/api/admin/line/joins/${joinId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ elo_score: eloScore }),
  })
}

export async function rejectLineJoin(joinId: string): Promise<void> {
  return request(`/api/admin/line/joins/${joinId}/reject`, { method: 'POST' })
}

// Tonight's check-in QR (members scan it in LINE).
export interface CheckinQr {
  night: { id: string; date: string; location: string }
  code: string
  url: string
  qr: string
  qr_modules: string[]
}

export async function getCheckinQr(sessionId: string): Promise<CheckinQr> {
  return request(`/api/admin/line/checkin-qr?session_id=${sessionId}`)
}

export async function rotateCheckinQr(sessionId: string): Promise<CheckinQr> {
  return request(`/api/admin/line/checkin-qr/rotate?session_id=${sessionId}`, { method: 'POST' })
}

/** Tonight's pin for checking in by location, as set from an admin's phone. */
export interface CheckinSpot {
  lat: number
  lng: number
  radius_m: number
  accuracy_m: number | null
  pinned_at: string | null
}

export async function getCheckinSpot(sessionId: string): Promise<CheckinSpot | null> {
  return request(`/api/admin/line/checkin-spot?session_id=${sessionId}`)
}

export async function pinCheckinSpot(
  sessionId: string,
  spot: { lat: number; lng: number; accuracy: number; radius_m: number },
): Promise<CheckinSpot> {
  return request(`/api/admin/line/checkin-spot?session_id=${sessionId}`, { method: 'PUT', body: JSON.stringify(spot) })
}

export async function unpinCheckinSpot(sessionId: string): Promise<void> {
  await request(`/api/admin/line/checkin-spot?session_id=${sessionId}`, { method: 'DELETE' })
}

export async function rejectBillSlip(billingId: string): Promise<Billing> {
  return request(`/api/admin/billing/${billingId}/reject-slip`, { method: 'POST' })
}

// --- club credit (routers/admin/credit_admin.py) ----------------------------

export interface CreditTopupAdmin extends CreditTopup {
  player_nickname: string
  player_code: string
}

export interface MemberCredit {
  player_id: string
  nickname: string
  member_code: string
  balance: number
}

export interface CreditBalances {
  outstanding: number
  members: MemberCredit[]
}

export interface MemberLedger {
  player: Player
  balance: number
  history: LedgerEntry[]
}

/** cash_in: baht received for credit; cash_out: paid back; outstanding:
 *  credit members still hold — money in the account that is still theirs. */
export interface CreditSummary {
  cash_in: number
  cash_out: number
  outstanding: number
  /** what the credit still held was bought for, in baht: not yet earned */
  outstanding_baht: number
  pending_topups: number
  daily: { date: string; cash: number }[]
}

export async function getCreditTopups(which: 'waiting' | 'done' = 'waiting'): Promise<CreditTopupAdmin[]> {
  return request(`/api/admin/credit/topups?which=${which}`)
}

export async function approveCreditTopup(id: string): Promise<CreditTopupAdmin> {
  return request(`/api/admin/credit/topups/${id}/approve`, { method: 'POST' })
}

export async function rejectCreditTopup(id: string, note: string | null): Promise<CreditTopupAdmin> {
  return request(`/api/admin/credit/topups/${id}/reject`, { method: 'POST', body: JSON.stringify({ note }) })
}

export async function getCreditBalances(): Promise<CreditBalances> {
  return request('/api/admin/credit/balances')
}

export async function getMemberLedger(playerId: string): Promise<MemberLedger> {
  return request(`/api/admin/credit/players/${playerId}`)
}

export async function adjustCredit(
  playerId: string,
  body: { delta: number; cash: number | null; note: string },
): Promise<MemberLedger> {
  return request(`/api/admin/credit/players/${playerId}/adjust`, { method: 'POST', body: JSON.stringify(body) })
}

export async function getCreditPackages(): Promise<CreditPackage[]> {
  return request('/api/admin/credit/packages')
}

export async function createCreditPackage(body: { credits: number; price: number; is_active: boolean; sort_order: number }): Promise<CreditPackage> {
  return request('/api/admin/credit/packages', { method: 'POST', body: JSON.stringify(body) })
}

export async function updateCreditPackage(id: string, body: Partial<CreditPackage>): Promise<CreditPackage> {
  return request(`/api/admin/credit/packages/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export async function deleteCreditPackage(id: string): Promise<void> {
  return request(`/api/admin/credit/packages/${id}`, { method: 'DELETE' })
}

export async function getCreditSummary(): Promise<CreditSummary> {
  return request('/api/admin/credit/summary')
}

/** One Niddeaw Pass bought. Mirrors backend models/niddeaw_pass.py PassSale. */
export interface PassSale {
  id: string
  player_id: string
  nickname: string
  member_code: string
  avatar_url: string | null
  starts_at: string
  ends_at: string
  credits: number
  created_at: string
  /** the one running now */
  running: boolean
  /** which pass in the member's unbroken run (1 = a fresh start) */
  in_a_row: number
}

/** Niddeaw Pass for the admin. Paid with credit, whose cash was counted
 *  when it was topped up: none of it is income on top of that. */
export interface PassAdmin {
  holders: number
  month_count: number
  month_credits: number
  total_count: number
  total_credits: number
  latest_at: string | null
  /** newest first */
  sales: PassSale[]
  /** newest first, Bangkok days */
  daily: { date: string; count: number; credits: number }[]
}

export async function getPassAdmin(): Promise<PassAdmin> {
  return request('/api/admin/credit/passes')
}

// The newest pass this browser's admin has looked at, so the dashboard can
// say how many came in since.
const PASS_SEEN_KEY = 'niddeaw_admin_pass_seen'
export function passSeenAt(): string | null {
  try {
    return localStorage.getItem(PASS_SEEN_KEY)
  } catch {
    return null
  }
}
export function markPassesSeen(latest: string | null): void {
  if (!latest) return
  try {
    localStorage.setItem(PASS_SEEN_KEY, latest)
  } catch {
    // private mode: the dot just stays
  }
}
/** Passes bought after the last look (all of them if never looked). */
export function unseenPasses(data: PassAdmin, seen: string | null = passSeenAt()): number {
  const since = seen ? Date.parse(seen) : 0
  return data.sales.filter((s) => Date.parse(s.created_at) > since).length
}

// --- slip QR checks (backend services/slip_check.py) -------------------------

export type SlipKind = 'bill' | 'topup' | 'order'

export interface SlipCheck {
  target_id: string
  status: 'ok' | 'duplicate' | 'no_qr' | 'not_slip' | 'unchecked'
  bank: string | null
  ref: string | null
  used_before: { kind: SlipKind; target_id: string; who: string | null; when: string | null; amount: number | null; gone: boolean } | null
  used_count: number
}

export async function getSlipChecks(kind: SlipKind, ids: string[]): Promise<SlipCheck[]> {
  return request(`/api/admin/slip-checks?kind=${kind}&ids=${ids.map(encodeURIComponent).join(',')}`)
}

/** Read the next few slips sent before slips were read; call until remaining is 0. */
export async function backfillSlipChecks(): Promise<{ done: number; remaining: number }> {
  return request('/api/admin/slip-checks/backfill', { method: 'POST' })
}
