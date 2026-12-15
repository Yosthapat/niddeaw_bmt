// NIDDEAW LICENSE: a member's player card (backend services/court_id.py).
// The types the API sends, the play style read off the six ratings, and
// the gear catalogue the site ships in /gear (catalog.json + pictures).

/** The card's name, in two parts: the second is drawn in the club's pink. */
export const CARD_NAME: [string, string] = ['NIDDEAW', 'LICENSE']
/** The card's edge: a member's pink, or the face of the pass card they wear. */
export type CardSkin = 'member' | 'foil' | 'diamond'

export type Hand = 'right' | 'left'
export type GearSlot = 'racket' | 'shoe' | 'string' | 'grip'
export const GEAR_SLOTS: GearSlot[] = ['racket', 'shoe', 'string', 'grip']

export const RATING_KEYS = ['power', 'defense', 'speed', 'control', 'footwork', 'tactics'] as const
export type RatingKey = (typeof RATING_KEYS)[number]
export type Ratings = Record<RatingKey, number>

export interface GearIn {
  brand: string | null
  model: string
  custom: boolean
  tension?: number | null
}
export interface Gear extends GearIn {
  photo_url?: string | null
}

export interface CourtIdIn {
  hand: Hand | null
  height_cm: number | null
  handle: string | null
  ratings: Ratings
  gear: Partial<Record<GearSlot, GearIn>>
}
export interface CourtId extends Omit<CourtIdIn, 'gear'> {
  gear: Partial<Record<GearSlot, Gear>>
  updated_at?: string | null
}
export interface PublicCourtId extends CourtId {
  best_streak: number
}
export interface MyCourtId {
  player_id: string
  card: CourtId | null
  best_streak: number
}

export const blankRatings = (): Ratings => ({ power: 5, defense: 5, speed: 5, control: 5, footwork: 5, tactics: 5 })

// --- play style --------------------------------------------------------------

export type Style = 'attacker' | 'defender' | 'speedster' | 'tactician' | 'allrounder'

/** The kind of player the six ratings describe: smash power, defence, pace
 * (speed and footwork) or touch (control and tactics). Close to level
 * everywhere reads as an all-rounder; a near second is the backup style. */
export function playStyle(r: Ratings): { main: Style; second: Style | null } {
  const groups: [Style, number][] = [
    ['attacker', r.power],
    ['defender', r.defense],
    ['speedster', (r.speed + r.footwork) / 2],
    ['tactician', (r.control + r.tactics) / 2],
  ]
  const sorted = [...groups].sort((a, b) => b[1] - a[1])
  const top = sorted[0]!
  const low = sorted[sorted.length - 1]!
  if (top[1] - low[1] <= 1) return { main: 'allrounder', second: null }
  const next = sorted[1]!
  return { main: top[0], second: top[1] - next[1] <= 1.5 ? next[0] : null }
}

/** The two things they rate themselves best at, highest first. */
export function strengths(r: Ratings, n = 2): RatingKey[] {
  return [...RATING_KEYS].sort((a, b) => r[b] - r[a]).slice(0, n)
}

// --- the gear catalogue ------------------------------------------------------

export interface CatalogItem {
  brand: string
  model: string
  /** Picture from the brand itself (else a shop's). */
  official: boolean
  img: string
  thumb: string
}
export type Catalog = { brands: string[]; items: Record<GearSlot, CatalogItem[]> }

interface CatalogFile {
  brands: [string, string][]
  gear: Record<GearSlot, [number, string, 0 | 1][]>
}

export const gearSlug = (s: string): string =>
  s
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')

let loading: Promise<Catalog> | null = null

/** Fetched once, and only by the pages that show or pick gear. */
export function loadCatalog(): Promise<Catalog> {
  loading ??= fetch('/gear/catalog.json')
    .then((r) => {
      if (!r.ok) throw new Error(`catalog ${r.status}`)
      return r.json() as Promise<CatalogFile>
    })
    .then((file) => {
      const items = {} as Record<GearSlot, CatalogItem[]>
      for (const slot of GEAR_SLOTS) {
        items[slot] = (file.gear[slot] ?? []).map(([b, model, official]) => {
          const [brand, key] = file.brands[b]!
          const base = `/gear/${key}/${slot}/${gearSlug(model)}`
          return { brand, model, official: official === 1, img: `${base}.webp`, thumb: `${base}.t.webp` }
        })
      }
      return { brands: file.brands.map(([b]) => b), items }
    })
    .catch((e: unknown) => {
      loading = null
      throw e
    })
  return loading
}

const same = (a: string | null | undefined, b: string | null | undefined): boolean =>
  (a ?? '').toLowerCase() === (b ?? '').toLowerCase()

export function findItem(catalog: Catalog | null, slot: GearSlot, gear: GearIn | null | undefined): CatalogItem | null {
  if (!catalog || !gear || gear.custom) return null
  return catalog.items[slot].find((i) => same(i.brand, gear.brand) && same(i.model, gear.model)) ?? null
}

/** What to show for a piece of gear: the catalogue's picture, else the
 * member's own photo of something they typed in. */
export function gearPicture(catalog: Catalog | null, slot: GearSlot, gear: Gear | null | undefined, thumb = false): string | null {
  if (!gear) return null
  if (gear.custom) return gear.photo_url ?? null
  const item = findItem(catalog, slot, gear)
  return item ? (thumb ? item.thumb : item.img) : null
}

export const gearName = (g: GearIn | null | undefined): string => (g ? [g.brand, g.model].filter(Boolean).join(' ') : '')
