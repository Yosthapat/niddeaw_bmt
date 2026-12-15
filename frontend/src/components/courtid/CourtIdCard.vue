<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'
import { tierMeta } from '@/composables/useEloTier'
import type { EloTier } from '@/types'
import {
  CARD_NAME,
  GEAR_SLOTS,
  RATING_KEYS,
  gearName,
  gearPicture,
  loadCatalog,
  playStyle,
  strengths,
  type Catalog,
  type CourtId,
  type GearSlot,
} from '@/utils/courtId'

// NIDDEAW ID, drawn: who they are, how they say they play (a radar of six
// self-ratings and the style it reads as), what the club's numbers say,
// and the gear they use. Greyed once the pass that made it has run out.
const props = withDefaults(
  defineProps<{
    card: CourtId
    active?: boolean
    player: {
      id: string
      nickname: string
      avatar_url?: string | null
      elo_level?: EloTier | string | null
      elo_score?: number | null
      created_at?: string | null
    }
    stats: { rank?: number | null; winRate?: number | null; games: number; bestStreak: number }
    skin?: 'foil' | 'diamond' | null
  }>(),
  { active: true, skin: 'foil' },
)

const { t, locale } = useI18n()
const catalog = ref<Catalog | null>(null)
// the catalogue's pictures, once there is gear to show (the editor's card
// starts empty and gains it)
watchEffect(() => {
  if (!catalog.value && Object.keys(props.card.gear).length) loadCatalog().then((c) => (catalog.value = c), () => {})
})

const style = computed(() => playStyle(props.card.ratings))
const best = computed(() => strengths(props.card.ratings))
const tier = computed(() => (props.player.elo_level ? tierMeta(props.player.elo_level as EloTier).label : null))
const since = computed(() => {
  if (!props.player.created_at) return null
  return new Date(props.player.created_at).toLocaleDateString(locale.value === 'th' ? 'th-TH' : 'en-GB', {
    month: 'short',
    year: 'numeric',
  })
})
const meta = computed(() =>
  [
    props.card.handle,
    props.card.hand ? t(`courtId.hand_${props.card.hand}`) : null,
    since.value ? t('courtId.since', { when: since.value }) : null,
  ].filter(Boolean),
)

// --- radar ---------------------------------------------------------------
const R = 38
const C = 58
const SHORT: Record<string, string> = { power: 'POW', defense: 'DEF', speed: 'SPD', control: 'CTL', footwork: 'FTW', tactics: 'TAC' }
const pt = (i: number, r: number): [number, number] => {
  const a = ((-90 + 60 * i) * Math.PI) / 180
  return [C + r * Math.cos(a), C + r * Math.sin(a)]
}
const ring = (k: number): string => RATING_KEYS.map((_, i) => pt(i, (R * k) / 4).join(',')).join(' ')
const shape = computed(() => RATING_KEYS.map((key, i) => pt(i, (R * props.card.ratings[key]) / 10).join(',')).join(' '))
const dots = computed(() => RATING_KEYS.map((key, i) => pt(i, (R * props.card.ratings[key]) / 10)))
const labels = computed(() =>
  RATING_KEYS.map((key, i) => {
    const [x, y] = pt(i, R + 11)
    return { x, y: y + 3, text: `${SHORT[key]} ${props.card.ratings[key]}` }
  }),
)

// --- gear ----------------------------------------------------------------
const gear = computed(() =>
  GEAR_SLOTS.filter((s) => props.card.gear[s]).map((slot: GearSlot) => {
    const g = props.card.gear[slot]!
    return {
      slot,
      name: gearName(g),
      tension: slot === 'string' && g.tension ? `${g.tension} lbs` : null,
      pic: gearPicture(catalog.value, slot, g, slot !== 'racket'),
    }
  }),
)
const racket = computed(() => gear.value.find((g) => g.slot === 'racket') ?? null)
const others = computed(() => gear.value.filter((g) => g.slot !== 'racket'))
const ICON: Record<string, string> = { shoe: '👟', string: '〰', grip: '✋', racket: '🏸' }

const pct = computed(() => (props.stats.winRate == null ? '–' : `${Math.round(props.stats.winRate)}%`))
</script>

<template>
  <article class="cid" :class="[active ? `skin-${skin ?? 'foil'}` : 'is-off']">
    <div class="in">
      <header class="top">
        <p class="logo">{{ CARD_NAME[0] }} <i>{{ CARD_NAME[1] }}</i></p>
        <span class="tag">{{ skin === 'diamond' ? '◆ LEGEND' : '✦ PASS' }}</span>
      </header>

      <div class="who">
        <PlayerAvatar :name="player.nickname" :avatar-url="player.avatar_url" :player-id="player.id" size="lg" round />
        <div class="min-w-0">
          <p class="name">{{ player.nickname }}</p>
          <p v-if="meta.length" class="meta">{{ meta.join(' · ') }}</p>
          <p class="chips">
            <span v-if="tier" class="chip g">{{ tier }}</span>
            <span v-if="player.elo_score" class="chip">ELO {{ player.elo_score.toLocaleString('en-US') }}</span>
            <span v-if="card.height_cm" class="chip">{{ t('courtId.heightChip', { cm: card.height_cm }) }}</span>
          </p>
        </div>
      </div>

      <p class="sec"><span>PLAY STYLE · {{ t('courtId.selfRated') }}</span></p>
      <div class="perf">
        <svg viewBox="0 0 116 116" class="radar" aria-hidden="true">
          <defs>
            <linearGradient :id="`rg-${player.id}`" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stop-color="#ff8fd0" stop-opacity=".75" />
              <stop offset="1" stop-color="#b88cff" stop-opacity=".55" />
            </linearGradient>
          </defs>
          <polygon v-for="k in 4" :key="k" :points="ring(k)" fill="none" :stroke="`rgba(255,255,255,${0.08 + 0.04 * k})`" stroke-width=".7" />
          <line v-for="(_, i) in RATING_KEYS" :key="i" :x1="C" :y1="C" :x2="pt(i, R)[0]" :y2="pt(i, R)[1]" stroke="rgba(255,255,255,.1)" stroke-width=".6" />
          <polygon :points="shape" :fill="`url(#rg-${player.id})`" stroke="#ff8fd0" stroke-width="1.2" class="shape" />
          <circle v-for="(d, i) in dots" :key="i" :cx="d[0]" :cy="d[1]" r="1.8" fill="#fff" />
          <text v-for="l in labels" :key="l.text" :x="l.x" :y="l.y" text-anchor="middle" class="lab">{{ l.text }}</text>
        </svg>
        <div class="style">
          <p class="k">{{ t('courtId.styleLabel') }}</p>
          <p class="v">{{ t(`courtId.style_${style.main}`) }}</p>
          <p v-if="style.second" class="v2">{{ t('courtId.secondStyle', { style: t(`courtId.style_${style.second}`) }) }}</p>
          <p class="tops">
            <span>{{ t('courtId.strengths') }}</span>
            <b v-for="k in best" :key="k">{{ t(`courtId.rate_${k}`) }} {{ card.ratings[k] }}</b>
          </p>
        </div>
      </div>

      <p class="sec"><span>COURT STATS</span><em>✓ {{ t('courtId.verified') }}</em></p>
      <dl class="real">
        <div><dd>{{ stats.rank ? `#${stats.rank}` : '–' }}</dd><dt>{{ t('courtId.rank') }}</dt></div>
        <div><dd>{{ pct }}</dd><dt>{{ t('courtId.winRate') }}</dt></div>
        <div><dd>{{ stats.games.toLocaleString('en-US') }}</dd><dt>{{ t('courtId.games') }}</dt></div>
        <div><dd>{{ stats.bestStreak }}</dd><dt>{{ t('courtId.streak') }}</dt></div>
      </dl>

      <template v-if="gear.length">
        <p class="sec"><span>MY GEAR</span></p>
        <div class="gear" :class="{ solo: !racket || !others.length }">
          <figure v-if="racket" class="racket">
            <div class="pic"><img v-if="racket.pic" :src="racket.pic" alt="" loading="lazy" decoding="async" /><span v-else>{{ ICON.racket }}</span></div>
            <figcaption>{{ racket.name }}</figcaption>
          </figure>
          <ul v-if="others.length" class="rows">
            <li v-for="g in others" :key="g.slot">
              <span class="th"><img v-if="g.pic" :src="g.pic" alt="" loading="lazy" decoding="async" /><i v-else>{{ ICON[g.slot] }}</i></span>
              <span class="nm"><small>{{ g.slot.toUpperCase() }}</small><b>{{ g.name }}</b><em v-if="g.tension">{{ g.tension }}</em></span>
            </li>
          </ul>
        </div>
      </template>

      <footer class="foot"><span>niddeaw.fyi</span><span>NIDDEAW BADMINTON</span></footer>
    </div>
    <div v-if="!active" class="off" role="note">
      <b>{{ t('courtId.expired') }}</b>
      <span>{{ t('courtId.expiredHint') }}</span>
    </div>
  </article>
</template>

<style scoped>
.cid {
  position: relative;
  border-radius: 22px;
  padding: 2px;
  font-family: var(--font-body);
  color: #fff;
  background: conic-gradient(from 210deg, #fff3b0, #f2c14e, #ff8fd0, #8ff7ff, #b88cff, #ffe58a, #f2c14e, #fff3b0);
  box-shadow:
    0 0 26px rgb(242 193 78 / 0.4),
    0 0 50px rgb(255 143 208 / 0.2),
    0 14px 32px rgb(6 0 20 / 0.55);
}
.cid.skin-diamond {
  background: conic-gradient(from 210deg, #fff, #8ff7ff, #b88cff, #e8fbff, #8fffc1, #ff8fd0, #fff);
  box-shadow:
    0 0 28px rgb(143 247 255 / 0.45),
    0 0 56px rgb(184 140 255 / 0.25),
    0 14px 32px rgb(6 0 20 / 0.55);
}
.cid.is-off {
  background: linear-gradient(160deg, #7a7a7a, #3a3a3a);
  box-shadow: 0 14px 32px rgb(6 0 20 / 0.55);
}
.cid.is-off .in {
  filter: grayscale(1) brightness(0.8);
}
.in {
  position: relative;
  overflow: hidden;
  border-radius: 20px;
  padding: 14px 16px 10px;
  background:
    radial-gradient(120% 60% at 80% -10%, rgb(234 76 164 / 0.35), transparent 60%),
    radial-gradient(90% 50% at 0% 100%, rgb(121 0 78 / 0.45), transparent 70%),
    #180e13;
}
.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.logo {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.14em;
}
.logo i {
  font-style: normal;
  color: #ea4ca4;
}
.tag {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 9px;
  letter-spacing: 0.12em;
  color: #2a1a00;
  background: linear-gradient(90deg, #fff3b0, #f2c14e);
  padding: 3px 8px;
  border-radius: 99px;
}
.skin-diamond .tag {
  color: #12203a;
  background: linear-gradient(90deg, #e8fbff, #8ff7ff 50%, #d6c2ff);
}
.who {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 8px;
}
.name {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 26px;
  line-height: 1.05;
  overflow-wrap: anywhere;
}
.meta {
  font-size: 10.5px;
  color: rgb(255 255 255 / 0.6);
  margin-top: 2px;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 6px;
}
.chip {
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 9.5px;
  padding: 2px 7px;
  border-radius: 99px;
  border: 1px solid rgb(246 169 205 / 0.45);
  color: #f6a9cd;
  background: rgb(234 76 164 / 0.12);
}
.chip.g {
  border-color: rgb(242 193 78 / 0.5);
  color: #ffe58a;
  background: rgb(242 193 78 / 0.1);
}
.sec {
  display: flex;
  justify-content: space-between;
  margin: 9px 0 4px;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 9.5px;
  letter-spacing: 0.14em;
  color: rgb(255 255 255 / 0.5);
}
.sec em {
  font-style: normal;
  color: #7ff0b4;
  letter-spacing: 0.04em;
}
.perf {
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 3px 8px;
  border-radius: 14px;
  background: rgb(255 255 255 / 0.04);
  border: 1px solid rgb(255 255 255 / 0.08);
}
.radar {
  width: 100px;
  height: 100px;
  flex: none;
}
.radar .shape {
  filter: drop-shadow(0 0 4px #ea4ca4);
}
.radar .lab {
  font-size: 7px;
  font-family: var(--font-display);
  font-weight: 700;
  fill: rgb(255 255 255 / 0.65);
}
.style {
  min-width: 0;
  flex: 1;
}
.style .k {
  font-size: 9px;
  color: rgb(255 255 255 / 0.5);
}
.style .v {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 21px;
  line-height: 1.05;
  color: #ea4ca4;
  text-shadow: 0 0 12px rgb(234 76 164 / 0.6);
}
.style .v2 {
  font-size: 9.5px;
  color: rgb(255 255 255 / 0.65);
}
.tops {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  align-items: center;
  margin-top: 6px;
  font-size: 9px;
  color: rgb(255 255 255 / 0.5);
}
.tops b {
  font-family: var(--font-display);
  font-weight: 600;
  font-size: 10px;
  color: #fff;
  background: rgb(234 76 164 / 0.18);
  border: 1px solid rgb(234 76 164 / 0.4);
  border-radius: 99px;
  padding: 1px 7px;
}
.real {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 5px;
}
.real div {
  display: flex;
  flex-direction: column-reverse;
  align-items: center;
  padding: 3px 0;
  border-radius: 10px;
  background: rgb(255 255 255 / 0.05);
  border: 1px solid rgb(127 240 180 / 0.22);
}
.real dd {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 15px;
  line-height: 1.15;
}
.real dt {
  font-size: 8.5px;
  color: rgb(255 255 255 / 0.55);
}
.gear {
  display: grid;
  grid-template-columns: 1.1fr 1fr;
  gap: 6px;
}
.gear.solo {
  grid-template-columns: 1fr;
}
.racket {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 5px;
  border-radius: 12px;
  background: rgb(255 255 255 / 0.06);
  border: 1px solid rgb(255 255 255 / 0.1);
}
.racket .pic {
  position: relative;
  display: grid;
  place-items: center;
  height: 92px;
  border-radius: 9px;
  background: #fff;
  overflow: hidden;
  font-size: 30px;
}
.racket img {
  position: absolute;
  inset: 4px;
  width: calc(100% - 8px);
  height: calc(100% - 8px);
  object-fit: contain;
}
.racket figcaption {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 10px;
  line-height: 1.2;
}
.rows {
  display: grid;
  gap: 4px;
  align-content: start;
}
.rows li {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
  padding: 3px 6px 3px 3px;
  border-radius: 9px;
  background: rgb(255 255 255 / 0.05);
  border: 1px solid rgb(255 255 255 / 0.08);
}
.th {
  display: grid;
  place-items: center;
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: 7px;
  background: #fff;
  overflow: hidden;
}
.th img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.th i {
  font-style: normal;
  font-size: 14px;
}
.nm {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.15;
}
.nm small {
  font-family: var(--font-display);
  font-size: 7.5px;
  letter-spacing: 0.12em;
  color: rgb(255 255 255 / 0.5);
}
.nm b {
  font-family: var(--font-display);
  font-size: 10px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.nm em {
  font-style: normal;
  font-size: 8.5px;
  color: #f6a9cd;
}
.foot {
  display: flex;
  justify-content: space-between;
  margin-top: 8px;
  font-family: var(--font-display);
  font-size: 8.5px;
  letter-spacing: 0.06em;
  color: rgb(255 255 255 / 0.45);
}
.off {
  position: absolute;
  left: 50%;
  top: 42%;
  transform: translate(-50%, -50%) rotate(-7deg);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 8px 14px;
  border-radius: 12px;
  background: #26181f;
  border: 1px solid rgb(246 169 205 / 0.5);
  box-shadow: 0 8px 24px rgb(0 0 0 / 0.6);
  white-space: nowrap;
  text-align: center;
}
.off b {
  font-family: var(--font-display);
  color: #f6a9cd;
  font-size: 14px;
}
.off span {
  font-size: 11px;
  color: rgb(255 255 255 / 0.7);
}
</style>
