/**
 * NIDDEAW ID as a picture to post: the card drawn on a 1080×1350 canvas
 * (a phone's feed size) — the same parts as on the profile: who, the
 * radar of six self-ratings and the style it reads as, the club's own
 * numbers, and the gear. Shared through the phone's share sheet, or saved.
 */
import { shareImage } from '@/utils/cupShareCard'
import { CARD_NAME, GEAR_SLOTS, RATING_KEYS, gearName, gearPicture, type Catalog, type CourtId } from '@/utils/courtId'

export interface CourtIdImageInput {
  card: CourtId
  player: { nickname: string; avatar_url?: string | null; elo_score?: number | null; created_at?: string | null }
  tier: string | null
  stats: { rank?: number | null; winRate?: number | null; games: number; bestStreak: number }
  catalog: Catalog | null
  skin: 'foil' | 'diamond'
  active: boolean
  /** the card's words, already in the reader's language */
  words: {
    selfRated: string
    styleLabel: string
    style: string
    second: string | null
    strengths: string
    best: string[]
    verified: string
    rank: string
    winRate: string
    games: string
    streak: string
    meta: string
    height: string | null
    expired: string
  }
}

const W = 1080
const H = 1350
const DISPLAY = (w: number, px: number): string => `${w} ${px}px "Chakra Petch", "Mitr", sans-serif`
const BODY = (w: number, px: number): string => `${w} ${px}px "Mitr", sans-serif`
const PINK = '#ea4ca4'
const SOFT = '#f6a9cd'

function load(src: string | null | undefined): Promise<HTMLImageElement | null> {
  if (!src) return Promise.resolve(null)
  return new Promise((resolve) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = src
  })
}

function ellipsis(ctx: CanvasRenderingContext2D, text: string, max: number): string {
  if (ctx.measureText(text).width <= max) return text
  let s = text
  while (s.length > 1 && ctx.measureText(`${s}…`).width > max) s = s.slice(0, -1)
  return `${s}…`
}

function fitFont(ctx: CanvasRenderingContext2D, text: string, font: (px: number) => string, start: number, max: number, min = 28): void {
  let px = start
  ctx.font = font(px)
  while (ctx.measureText(text).width > max && px > min) {
    px -= 2
    ctx.font = font(px)
  }
}

function box(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number, fill: string | CanvasGradient, stroke?: string): void {
  ctx.beginPath()
  ctx.roundRect(x, y, w, h, r)
  ctx.fillStyle = fill
  ctx.fill()
  if (stroke) {
    ctx.strokeStyle = stroke
    ctx.lineWidth = 2
    ctx.stroke()
  }
}

/** an image inside a box, whole and centred */
function contain(ctx: CanvasRenderingContext2D, img: HTMLImageElement, x: number, y: number, w: number, h: number): void {
  // a tall racket in a wide box: lay it on its side
  if (img.naturalHeight > img.naturalWidth * 1.3 && w > h * 1.3) {
    ctx.save()
    ctx.translate(x + w / 2, y + h / 2)
    ctx.rotate(-Math.PI / 2)
    const r = Math.min(h / img.naturalWidth, w / img.naturalHeight)
    ctx.drawImage(img, (-img.naturalWidth * r) / 2, (-img.naturalHeight * r) / 2, img.naturalWidth * r, img.naturalHeight * r)
    ctx.restore()
    return
  }
  const k = Math.min(w / img.naturalWidth, h / img.naturalHeight)
  const iw = img.naturalWidth * k
  const ih = img.naturalHeight * k
  ctx.drawImage(img, x + (w - iw) / 2, y + (h - ih) / 2, iw, ih)
}

function pill(ctx: CanvasRenderingContext2D, x: number, y: number, text: string, color: string, border: string, bg: string): number {
  ctx.font = DISPLAY(600, 26)
  const w = ctx.measureText(text).width + 32
  box(ctx, x, y, w, 44, 22, bg, border)
  ctx.fillStyle = color
  ctx.textAlign = 'left'
  ctx.fillText(text, x + 16, y + 31)
  return w
}

function section(ctx: CanvasRenderingContext2D, y: number, left: string, right?: string): void {
  ctx.font = DISPLAY(700, 26)
  ctx.textAlign = 'left'
  ctx.fillStyle = 'rgba(255,255,255,0.5)'
  ctx.letterSpacing = '4px'
  ctx.fillText(left, 76, y)
  ctx.letterSpacing = '0px'
  if (right) {
    ctx.textAlign = 'right'
    ctx.fillStyle = '#7ff0b4'
    ctx.fillText(right, W - 76, y)
  }
}

export async function drawCourtIdImage(input: CourtIdImageInput): Promise<Blob> {
  await Promise.all([
    document.fonts.load(DISPLAY(700, 80)),
    document.fonts.load(DISPLAY(600, 40)),
    document.fonts.load(BODY(400, 40)),
    document.fonts.load(BODY(500, 40)),
  ]).catch(() => undefined)
  const { card, player, stats, words } = input
  const gear = GEAR_SLOTS.filter((s) => card.gear[s]).map((slot) => ({
    slot,
    name: gearName(card.gear[slot]),
    tension: slot === 'string' && card.gear[slot]?.tension ? `${card.gear[slot]!.tension} lbs` : null,
    src: gearPicture(input.catalog, slot, card.gear[slot], false),
  }))
  const [face, ...pics] = await Promise.all([load(player.avatar_url), ...gear.map((g) => load(g.src))])

  const canvas = document.createElement('canvas')
  canvas.width = W
  canvas.height = H
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('no canvas')
  ctx.textBaseline = 'alphabetic'

  // the frame, and the card inside it
  ctx.fillStyle = '#0a0410'
  ctx.fillRect(0, 0, W, H)
  const rim = ctx.createLinearGradient(0, 0, W, H)
  const stops =
    input.skin === 'diamond'
      ? ['#ffffff', '#8ff7ff', '#b88cff', '#e8fbff', '#8fffc1', '#ff8fd0', '#ffffff']
      : ['#fff3b0', '#f2c14e', '#ff8fd0', '#8ff7ff', '#b88cff', '#ffe58a', '#f2c14e']
  stops.forEach((c, i) => rim.addColorStop(i / (stops.length - 1), c))
  box(ctx, 24, 24, W - 48, H - 48, 60, rim)
  ctx.save()
  ctx.beginPath()
  ctx.roundRect(32, 32, W - 64, H - 64, 54)
  ctx.clip()
  ctx.fillStyle = '#180e13'
  ctx.fillRect(0, 0, W, H)
  const glow1 = ctx.createRadialGradient(W * 0.8, -60, 20, W * 0.8, -60, 760)
  glow1.addColorStop(0, 'rgba(234,76,164,0.42)')
  glow1.addColorStop(1, 'rgba(234,76,164,0)')
  ctx.fillStyle = glow1
  ctx.fillRect(0, 0, W, H)
  const glow2 = ctx.createRadialGradient(0, H, 20, 0, H, 820)
  glow2.addColorStop(0, 'rgba(121,0,78,0.5)')
  glow2.addColorStop(1, 'rgba(121,0,78,0)')
  ctx.fillStyle = glow2
  ctx.fillRect(0, 0, W, H)
  ctx.restore()

  // header
  ctx.textAlign = 'left'
  ctx.font = DISPLAY(700, 40)
  ctx.letterSpacing = '6px'
  ctx.fillStyle = '#fff'
  const [lead, tail] = CARD_NAME
  ctx.fillText(lead, 76, 112)
  const nw = ctx.measureText(`${lead} `).width
  ctx.fillStyle = PINK
  ctx.fillText(tail, 76 + nw, 112)
  ctx.letterSpacing = '0px'
  const tag = input.skin === 'diamond' ? '◆ LEGEND' : '✦ PASS'
  ctx.font = DISPLAY(700, 26)
  const tw = ctx.measureText(tag).width + 40
  const tagFill = ctx.createLinearGradient(W - 76 - tw, 0, W - 76, 0)
  if (input.skin === 'diamond') {
    tagFill.addColorStop(0, '#e8fbff')
    tagFill.addColorStop(1, '#d6c2ff')
  } else {
    tagFill.addColorStop(0, '#fff3b0')
    tagFill.addColorStop(1, '#f2c14e')
  }
  ctx.beginPath()
  ctx.roundRect(W - 76 - tw, 78, tw, 46, 23)
  ctx.fillStyle = tagFill
  ctx.fill()
  ctx.fillStyle = input.skin === 'diamond' ? '#12203a' : '#2a1a00'
  ctx.textAlign = 'center'
  ctx.fillText(tag, W - 76 - tw / 2, 110)

  // who
  const ax = 156
  const ay = 262
  const ar = 84
  ctx.save()
  ctx.beginPath()
  ctx.arc(ax, ay, ar, 0, Math.PI * 2)
  ctx.clip()
  if (face) {
    const s = Math.max((ar * 2) / face.naturalWidth, (ar * 2) / face.naturalHeight)
    ctx.drawImage(face, ax - (face.naturalWidth * s) / 2, ay - (face.naturalHeight * s) / 2, face.naturalWidth * s, face.naturalHeight * s)
  } else {
    const g = ctx.createLinearGradient(ax - ar, ay - ar, ax + ar, ay + ar)
    g.addColorStop(0, '#ff8fd0')
    g.addColorStop(1, '#79004e')
    ctx.fillStyle = g
    ctx.fillRect(ax - ar, ay - ar, ar * 2, ar * 2)
    ctx.fillStyle = '#fff'
    ctx.font = DISPLAY(700, 72)
    ctx.textAlign = 'center'
    ctx.fillText(Array.from(player.nickname.trim())[0]?.toUpperCase() ?? '?', ax, ay + 26)
  }
  ctx.restore()
  ctx.beginPath()
  ctx.arc(ax, ay, ar + 3, 0, Math.PI * 2)
  ctx.strokeStyle = rim
  ctx.lineWidth = 6
  ctx.stroke()

  const tx = 276
  const maxW = W - 76 - tx
  ctx.textAlign = 'left'
  ctx.fillStyle = '#fff'
  fitFont(ctx, player.nickname, (px) => DISPLAY(700, px), 76, maxW, 40)
  ctx.fillText(ellipsis(ctx, player.nickname, maxW), tx, 240)
  if (words.meta) {
    ctx.font = BODY(400, 28)
    ctx.fillStyle = 'rgba(255,255,255,0.6)'
    ctx.fillText(ellipsis(ctx, words.meta, maxW), tx, 284)
  }
  let cx = tx
  if (input.tier) cx += pill(ctx, cx, 308, input.tier, '#ffe58a', 'rgba(242,193,78,0.5)', 'rgba(242,193,78,0.1)') + 12
  if (player.elo_score) cx += pill(ctx, cx, 308, `ELO ${player.elo_score.toLocaleString('en-US')}`, SOFT, 'rgba(246,169,205,0.45)', 'rgba(234,76,164,0.12)') + 12
  if (words.height && cx < W - 260) pill(ctx, cx, 308, words.height, SOFT, 'rgba(246,169,205,0.45)', 'rgba(234,76,164,0.12)')

  // play style
  section(ctx, 420, `PLAY STYLE · ${words.selfRated}`)
  box(ctx, 64, 440, W - 128, 330, 36, 'rgba(255,255,255,0.04)', 'rgba(255,255,255,0.08)')
  const rx = 250
  const ry = 605
  const R = 118
  const at = (i: number, r: number): [number, number] => {
    const a = ((-90 + 60 * i) * Math.PI) / 180
    return [rx + r * Math.cos(a), ry + r * Math.sin(a)]
  }
  const poly = (pts: [number, number][]): void => {
    ctx.beginPath()
    pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
    ctx.closePath()
  }
  for (let k = 1; k <= 4; k++) {
    poly(RATING_KEYS.map((_, i) => at(i, (R * k) / 4)))
    ctx.strokeStyle = `rgba(255,255,255,${0.08 + 0.04 * k})`
    ctx.lineWidth = 2
    ctx.stroke()
  }
  RATING_KEYS.forEach((_, i) => {
    const [x, y] = at(i, R)
    ctx.beginPath()
    ctx.moveTo(rx, ry)
    ctx.lineTo(x, y)
    ctx.strokeStyle = 'rgba(255,255,255,0.1)'
    ctx.stroke()
  })
  const shape = RATING_KEYS.map((key, i) => at(i, (R * card.ratings[key]) / 10))
  const fill = ctx.createLinearGradient(rx - R, ry - R, rx + R, ry + R)
  fill.addColorStop(0, 'rgba(255,143,208,0.75)')
  fill.addColorStop(1, 'rgba(184,140,255,0.55)')
  ctx.shadowColor = PINK
  ctx.shadowBlur = 18
  poly(shape)
  ctx.fillStyle = fill
  ctx.fill()
  ctx.strokeStyle = '#ff8fd0'
  ctx.lineWidth = 4
  ctx.stroke()
  ctx.shadowBlur = 0
  ctx.fillStyle = '#fff'
  shape.forEach(([x, y]) => {
    ctx.beginPath()
    ctx.arc(x, y, 6, 0, Math.PI * 2)
    ctx.fill()
  })
  const SHORT: Record<string, string> = { power: 'POW', defense: 'DEF', speed: 'SPD', control: 'CTL', footwork: 'FTW', tactics: 'TAC' }
  ctx.font = DISPLAY(700, 22)
  ctx.fillStyle = 'rgba(255,255,255,0.7)'
  ctx.textAlign = 'center'
  RATING_KEYS.forEach((key, i) => {
    const [x, y] = at(i, R + 34)
    ctx.fillText(`${SHORT[key]} ${card.ratings[key]}`, x, y + 8)
  })

  const sx = 470
  const sw = W - 100 - sx
  ctx.textAlign = 'left'
  ctx.font = BODY(400, 26)
  ctx.fillStyle = 'rgba(255,255,255,0.5)'
  ctx.fillText(words.styleLabel, sx, 540)
  ctx.fillStyle = PINK
  ctx.shadowColor = 'rgba(234,76,164,0.7)'
  ctx.shadowBlur = 24
  fitFont(ctx, words.style, (px) => DISPLAY(700, px), 64, sw, 36)
  ctx.fillText(words.style, sx, 606)
  ctx.shadowBlur = 0
  if (words.second) {
    ctx.font = BODY(400, 26)
    ctx.fillStyle = 'rgba(255,255,255,0.65)'
    ctx.fillText(ellipsis(ctx, words.second, sw), sx, 648)
  }
  ctx.font = BODY(400, 24)
  ctx.fillStyle = 'rgba(255,255,255,0.5)'
  ctx.fillText(words.strengths, sx, 700)
  let bx = sx
  ctx.font = DISPLAY(600, 26)
  for (const b of words.best) {
    const w = ctx.measureText(b).width + 32
    if (bx + w > W - 90) break
    box(ctx, bx, 716, w, 44, 22, 'rgba(234,76,164,0.18)', 'rgba(234,76,164,0.45)')
    ctx.fillStyle = '#fff'
    ctx.fillText(b, bx + 16, 747)
    bx += w + 10
  }

  // court stats
  section(ctx, 822, 'COURT STATS', `✓ ${words.verified}`)
  const tiles: [string, string][] = [
    [stats.rank ? `#${stats.rank}` : '–', words.rank],
    [stats.winRate == null ? '–' : `${Math.round(stats.winRate)}%`, words.winRate],
    [stats.games.toLocaleString('en-US'), words.games],
    [String(stats.bestStreak), words.streak],
  ]
  const tw4 = (W - 128 - 3 * 16) / 4
  tiles.forEach(([v, k], i) => {
    const x = 64 + i * (tw4 + 16)
    box(ctx, x, 842, tw4, 130, 28, 'rgba(255,255,255,0.05)', 'rgba(127,240,180,0.25)')
    ctx.textAlign = 'center'
    ctx.fillStyle = '#fff'
    fitFont(ctx, v, (px) => DISPLAY(700, px), 52, tw4 - 24)
    ctx.fillText(v, x + tw4 / 2, 916)
    ctx.font = BODY(400, 24)
    ctx.fillStyle = 'rgba(255,255,255,0.55)'
    ctx.fillText(ellipsis(ctx, k, tw4 - 20), x + tw4 / 2, 952)
  })

  // gear
  if (gear.length) {
    section(ctx, 1024, 'MY GEAR')
    const ri = gear.findIndex((g) => g.slot === 'racket')
    const rest = gear.map((g, i) => ({ ...g, img: pics[i] })).filter((g) => g.slot !== 'racket')
    const top = 1044
    const bottom = 1238
    let listX = 64
    if (ri >= 0) {
      const rw = rest.length ? 470 : W - 128
      box(ctx, 64, top, rw, bottom - top, 30, 'rgba(255,255,255,0.06)', 'rgba(255,255,255,0.1)')
      box(ctx, 76, top + 12, rw - 24, 128, 22, '#ffffff')
      const img = pics[ri]
      if (img) contain(ctx, img, 86, top + 18, rw - 44, 116)
      ctx.textAlign = 'left'
      ctx.fillStyle = '#fff'
      ctx.font = DISPLAY(700, 28)
      ctx.fillText(ellipsis(ctx, gear[ri].name, rw - 36), 82, bottom - 18)
      listX = 64 + rw + 16
    }
    const lw = W - 64 - listX
    const rh = Math.min(60, (bottom - top - (rest.length - 1) * 8) / Math.max(1, rest.length))
    rest.forEach((g, i) => {
      const y = top + i * (rh + 8)
      box(ctx, listX, y, lw, rh, 20, 'rgba(255,255,255,0.05)', 'rgba(255,255,255,0.08)')
      box(ctx, listX + 6, y + 6, rh - 12, rh - 12, 14, '#ffffff')
      if (g.img) contain(ctx, g.img, listX + 9, y + 9, rh - 18, rh - 18)
      const nx = listX + rh + 4
      ctx.textAlign = 'left'
      ctx.font = DISPLAY(700, 16)
      ctx.fillStyle = 'rgba(255,255,255,0.5)'
      ctx.fillText(g.slot.toUpperCase() + (g.tension ? `  ·  ${g.tension}` : ''), nx, y + 22)
      ctx.font = DISPLAY(700, 24)
      ctx.fillStyle = '#fff'
      ctx.fillText(ellipsis(ctx, g.name, lw - rh - 16), nx, y + 48)
    })
  }

  // footer
  ctx.font = DISPLAY(600, 24)
  ctx.fillStyle = 'rgba(255,255,255,0.45)'
  ctx.textAlign = 'left'
  ctx.fillText('niddeaw.fyi', 76, 1290)
  ctx.textAlign = 'right'
  ctx.fillText('NIDDEAW BADMINTON', W - 76, 1290)

  let out = canvas
  if (!input.active) {
    out = document.createElement('canvas')
    out.width = W
    out.height = H
    const o = out.getContext('2d')!
    o.filter = 'grayscale(1) brightness(0.8)'
    o.drawImage(canvas, 0, 0)
    o.filter = 'none'
    o.save()
    o.translate(W / 2, 560)
    o.rotate((-7 * Math.PI) / 180)
    o.font = DISPLAY(700, 48)
    const ew = o.measureText(words.expired).width + 80
    o.beginPath()
    o.roundRect(-ew / 2, -50, ew, 100, 30)
    o.fillStyle = '#26181f'
    o.fill()
    o.strokeStyle = 'rgba(246,169,205,0.6)'
    o.lineWidth = 3
    o.stroke()
    o.fillStyle = SOFT
    o.textAlign = 'center'
    o.fillText(words.expired, 0, 16)
    o.restore()
  }
  return new Promise((resolve, reject) => out.toBlob((b) => (b ? resolve(b) : reject(new Error('no image'))), 'image/png'))
}

export async function shareCourtIdImage(input: CourtIdImageInput, name: string): Promise<'shared' | 'saved'> {
  const blob = await drawCourtIdImage(input)
  const safe = name.replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'player'
  return shareImage(blob, `${CARD_NAME.join('-').toLowerCase()}-${safe}.png`, `${CARD_NAME.join(' ')} · niddeaw.fyi`)
}

