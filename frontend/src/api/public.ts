import { request } from './client'
import { rememberedLineToken, type CreditPackage } from './line'
import type { PublicCourtId } from '@/utils/courtId'
import type {
  PaymentInfoResponse,
  Product,
  ShopOrder,
  CartLine,
  Quote,
  Sponsor,
  Achievement,
  LiveQueueResponse,
  Match,
  MatchCount,
  MatchDetail,
  Player,
  PlayerCount,
  PlayerProfile,
  PlayerStats,
  Season,
} from '@/types'

// Mirrors backend/app/routers/public/{players,ranking,hall_of_fame,matches,seasons}.py.

export async function getPlayers(
  options: { limit?: number; offset?: number } = {},
): Promise<PlayerStats[]> {
  const params = new URLSearchParams()
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  const query = params.toString()
  return request(`/api/players${query ? `?${query}` : ''}`)
}

export async function getPlayersByIds(ids: string[]): Promise<Player[]> {
  if (ids.length === 0) return []
  const params = new URLSearchParams()
  for (const id of ids) params.append('ids', id)
  const stats = await request<PlayerStats[]>(`/api/players?${params.toString()}`)
  return stats.map((s) => s.player)
}

export async function getPlayer(playerId: string): Promise<Player> {
  return request(`/api/players/${playerId}`)
}

export async function getPlayerProfile(playerId: string): Promise<PlayerProfile> {
  return request(`/api/players/${playerId}/profile`)
}

/** Their NIDDEAW ID, or null when they never made one. */
export async function getPlayerCourtId(playerId: string): Promise<PublicCourtId | null> {
  return request(`/api/players/${playerId}/court-id`)
}

/** Every season the club has played, oldest first — empty before the first
 * session exists. A season is one calendar year; the definition is the
 * backend's so a client can't disagree about which matches belong to it. */
export async function getSeasons(): Promise<Season[]> {
  return request('/api/seasons')
}

/** One member's completed matches, newest first. Omit `season` for their
 * whole history. In-progress and queued matches aren't here — those come
 * from getLiveStatus(), which the profile page polls separately. */
export async function getPlayerMatches(
  playerId: string,
  options: { season?: number; limit?: number; offset?: number } = {},
): Promise<Match[]> {
  const params = new URLSearchParams()
  if (options.season !== undefined) params.set('season', String(options.season))
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  const query = params.toString()
  return request(`/api/players/${playerId}/matches${query ? `?${query}` : ''}`)
}

export async function getRanking(
  period: 'day' | 'year' | 'all' = 'all',
  date?: string,
): Promise<PlayerStats[]> {
  // `date` applies to period="day" only; omitting it there lets the backend
  // resolve the most recent day that has matches.
  const query = date ? `?period=${period}&date=${date}` : `?period=${period}`
  return request(`/api/ranking${query}`)
}

/** Session dates that have at least one completed match, newest first —
 * every one is guaranteed to produce a non-empty daily ranking. */
export async function getPlayDates(): Promise<string[]> {
  return request('/api/ranking/days')
}

export async function getAchievements(playerId?: string): Promise<Achievement[]> {
  return request(playerId ? `/api/achievements?player_id=${playerId}` : '/api/achievements')
}

export async function getMatches(
  options: { sessionId?: string; limit?: number; offset?: number } = {},
): Promise<Match[]> {
  const params = new URLSearchParams()
  if (options.sessionId) params.set('session_id', options.sessionId)
  if (options.limit !== undefined) params.set('limit', String(options.limit))
  if (options.offset !== undefined) params.set('offset', String(options.offset))
  const query = params.toString()
  return request(`/api/matches${query ? `?${query}` : ''}`)
}

/** The club's all-time finished-match tally. Its own endpoint so the home
 * page counter can poll it without pulling match rows. */
export async function getMatchCount(): Promise<MatchCount> {
  return request('/api/matches/count')
}

/** The active roster's size, counted by Postgres rather than measured off a
 *  fetched roster. Unlike the match tally this barely moves, so the home
 *  page reads it once rather than on every poll. */
export async function getPlayerCount(): Promise<PlayerCount> {
  return request('/api/players/count')
}

export async function getMatchDetail(matchId: string): Promise<MatchDetail> {
  return request(`/api/matches/${matchId}/detail`)
}

export async function getLiveStatus(): Promise<LiveQueueResponse> {
  return request('/api/live')
}

// The home page's wallet cards: the packages on sale and the pass price.
export interface WalletOffer {
  packages: CreditPackage[]
  pass_price: number
}

export async function getWalletOffer(): Promise<WalletOffer> {
  return request('/api/wallet-offer')
}

export async function getSponsors(): Promise<Sponsor[]> {
  return request('/api/sponsors')
}

// Shop
export async function getShopProducts(): Promise<Product[]> {
  return request('/api/shop/products')
}

export async function getShopProduct(id: string): Promise<Product> {
  return request(`/api/shop/products/${id}`)
}

/** The /line session this tab came with, if any: the shop sends it so a
 *  Niddeaw Pass holder ordering for themselves gets their discount. */
function lineHeaders(): Record<string, string> {
  const token = rememberedLineToken()
  return token ? { 'X-Line-Token': token } : {}
}

/** `buyerId`: who the order is for — a pass discount is only for a holder
 *  buying for themselves. Left out (the cart, before anyone is picked) it
 *  is whoever this tab's LINE is; null is a guest's order: no pass. */
export async function quoteCart(items: CartLine[], buyerId?: string | null): Promise<Quote> {
  return request('/api/shop/quote', {
    method: 'POST',
    headers: buyerId === null ? {} : lineHeaders(),
    body: JSON.stringify({ items, buyer_id: buyerId ?? null }),
  })
}

export async function getCartPayment(items: CartLine[], buyerId?: string | null): Promise<PaymentInfoResponse> {
  return request('/api/shop/payment', {
    method: 'POST',
    headers: buyerId === null ? {} : lineHeaders(),
    body: JSON.stringify({ items, buyer_id: buyerId ?? null }),
  })
}

/** Who is buying: a member, or someone from outside the club. */
export type ShopBuyer = { playerId: string } | { guestName: string; guestPhone: string }

/** `expectedTotal`: what the page showed and the slip paid; the server
 *  refuses the order if it now comes to something else. */
export async function placeShopOrder(order: {
  buyer: ShopBuyer
  items: CartLine[]
  slip: File
  expectedTotal?: number
}): Promise<ShopOrder> {
  const form = new FormData()
  if ('playerId' in order.buyer) {
    form.append('player_id', order.buyer.playerId)
  } else {
    form.append('guest_name', order.buyer.guestName)
    form.append('guest_phone', order.buyer.guestPhone)
  }
  form.append('items', JSON.stringify(order.items))
  if (order.expectedTotal !== undefined) form.append('expected_total', String(order.expectedTotal))
  form.append('file', order.slip)
  return request('/api/shop/orders', { method: 'POST', headers: lineHeaders(), body: form })
}

export async function getMemberOrders(playerId: string): Promise<ShopOrder[]> {
  return request(`/api/shop/orders?player_id=${playerId}`)
}
