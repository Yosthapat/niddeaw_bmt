<script setup lang="ts">
/**
 * "แมตช์ของคุณ" on the LINE home: their match on court, with buttons that
 * record its result worded from their own side (ทีมคุณชนะ / เสมอ / แพ้).
 *
 * Whoever in the match presses first counts, at once — so the press asks
 * once more (a sheet with what it does to everyone's ELO) before it goes.
 * After that the result is the admin's to change: a member can only flag
 * it ("⚑ แจ้งแอดมิน"), which changes nothing by itself.
 *
 * With the autopilot on it is also how they hear it's their turn: "คู่ถัดไป
 * ของคุณ" while they wait, a big "คอร์ต 2" once they're put on, and the
 * พร้อมเล่น / พัก switch that keeps them out of pairings while they rest.
 *
 * Shows nothing when they aren't checked in and have no match.
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import * as lineApi from '@/api/line'
import type { LineMatch, LineMatchPlayer, LineMatchState, MatchOutcome } from '@/api/line'
import { ApiError } from '@/api/client'
import { apiErrorMessage } from '@/api/errors'
import { usePolling } from '@/composables/usePolling'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'

const props = defineProps<{ token: string }>()
const { t, locale } = useI18n()

const state = ref<LineMatchState | null>(null)
const match = computed<LineMatch | null>(() => state.value?.match ?? null)
const asking = ref<MatchOutcome | null>(null)
const busy = ref(false)
const error = ref('')
const now = ref(Date.now())

async function load(): Promise<void> {
  if (!props.token || busy.value) return
  try {
    state.value = await lineApi.getMyMatch(props.token)
  } catch {
    // a missed poll keeps what is on screen; the next one catches up
  }
}
// Someone else on the court may press first: keep up without a refresh.
usePolling(load, 15000)
const tick = setInterval(() => (now.value = Date.now()), 30000)
onUnmounted(() => clearInterval(tick))

const names = (ps: LineMatchPlayer[]): string => ps.map((p) => p.nickname).join(' + ')
const signed = (n: number): string => (n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '±0')
const since = (iso: string | null | undefined): number =>
  iso ? Math.max(0, Math.floor((now.value - new Date(iso).getTime()) / 60000)) : 0
const minutes = computed(() => since(match.value?.started_at))
// A court frees only when someone records the result.
const LONG_MATCH = 25
// "ถึงคิวคุณแล้ว": the autopilot just put them on.
const CALLED_FOR = 3
const called = computed(
  () => match.value?.status === 'in_progress' && match.value.autopilot && minutes.value < CALLED_FOR,
)
// Buzz once when they're put on court while the page is open.
watch(
  () => (match.value?.status === 'in_progress' ? match.value.match_id : null),
  (id, before) => {
    if (id && before !== undefined && id !== before && called.value) navigator.vibrate?.([200, 100, 200])
  },
)
const longest = computed(() => {
  const on = (state.value?.courts ?? []).filter((c) => c.started_at)
  return on.length ? on.reduce((a, b) => (since(a.started_at) >= since(b.started_at) ? a : b)).court : null
})

async function setReady(ready: boolean): Promise<void> {
  busy.value = true
  error.value = ''
  try {
    state.value = await lineApi.setMyReady(props.token, ready)
  } catch (e) {
    error.value = apiErrorMessage(e, t('lineMatch.failed'))
  } finally {
    busy.value = false
  }
}
const clock = (iso: string | null): string =>
  iso
    ? new Date(iso).toLocaleTimeString(locale.value === 'th' ? 'th-TH' : 'en-GB', {
        hour: '2-digit',
        minute: '2-digit',
        timeZone: 'Asia/Bangkok',
      })
    : ''

const where = computed(() => {
  const m = match.value
  if (!m) return ''
  const parts = []
  if (m.court) parts.push(t('lineMatch.court', { court: m.court }))
  if (m.match_no) parts.push(t('lineMatch.matchNo', { no: m.match_no }))
  return parts.join(' · ')
})

const sheetMoves = computed(() => {
  const m = match.value
  if (!m?.preview || !asking.value) return []
  const move = m.preview[asking.value]
  return [
    ...m.mates.map((p) => ({ p, d: move.mine })),
    ...m.opponents.map((p) => ({ p, d: move.theirs })),
  ]
})

async function confirm(): Promise<void> {
  const m = match.value
  if (!m || !asking.value) return
  busy.value = true
  error.value = ''
  try {
    state.value = await lineApi.recordMyMatch(props.token, m.match_id, asking.value)
    asking.value = null
  } catch (e) {
    asking.value = null
    error.value = e instanceof ApiError && e.status === 409 ? t('lineMatch.taken') : apiErrorMessage(e, t('lineMatch.failed'))
    busy.value = false
    await load()
  } finally {
    busy.value = false
  }
}

async function flag(): Promise<void> {
  const m = match.value
  if (!m) return
  busy.value = true
  error.value = ''
  try {
    state.value = await lineApi.flagMyMatch(props.token, m.match_id)
  } catch (e) {
    error.value = apiErrorMessage(e, t('lineMatch.failed'))
  } finally {
    busy.value = false
  }
}

const resultWord = (o: MatchOutcome | null): string =>
  o === 'win' ? t('lineMatch.win') : o === 'lose' ? t('lineMatch.lose') : t('lineMatch.draw')
const doneTitle = computed(() => {
  const m = match.value
  if (!m) return ''
  const result = resultWord(m.outcome)
  if (m.reported_by_me) return t('lineMatch.savedMine', { result })
  if (m.reported_by_name) return t('lineMatch.savedBy', { name: m.reported_by_name, result })
  return t('lineMatch.savedAdmin', { result })
})
const doneLine = computed(() => {
  const m = match.value
  if (!m) return ''
  const mine = names(m.mates)
  const theirs = names(m.opponents)
  const score =
    m.outcome === 'draw'
      ? t('lineMatch.lineDraw', { mine, theirs })
      : m.outcome === 'win'
        ? t('lineMatch.lineWin', { a: mine, b: theirs })
        : t('lineMatch.lineWin', { a: theirs, b: mine })
  const by = m.reported_by_me ? t('lineMatch.byYou', { time: clock(m.reported_at) }) : clock(m.reported_at)
  return [m.court ? t('lineMatch.court', { court: m.court }) : '', score, by].filter(Boolean).join(' · ')
})
</script>

<template>
  <section v-if="state && (match || state.next || state.checked_in)" class="flex w-full flex-col gap-2.5 text-left" aria-live="polite">
    <!-- just put on court by the autopilot -->
    <div v-if="called && match" class="call" role="status">
      <p class="k">{{ t('lineMatch.called') }}</p>
      <p class="cno">{{ match.court ? t('lineMatch.court', { court: match.court }) : t('lineMatch.title') }}</p>
      <p class="sm">{{ names(match.mates) }} vs {{ names(match.opponents) }}</p>
    </div>

    <!-- on court: who's playing, and the three buttons -->
    <div v-if="match && match.status === 'in_progress'" class="mcard">
      <div class="mh">
        <b>{{ where || t('lineMatch.title') }}</b>
        <span class="live">{{ t('lineMatch.playing', { min: minutes }) }}</span>
      </div>
      <div class="teams">
        <div class="team mine">
          <small>{{ t('lineMatch.yourTeam') }}</small>
          <div v-for="p in match.mates" :key="p.id" class="p">
            <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" size="sm" round />{{ p.nickname }}
          </div>
        </div>
        <div class="vs">VS</div>
        <div class="team">
          <small>{{ t('lineMatch.opponents') }}</small>
          <div v-for="p in match.opponents" :key="p.id" class="p">
            <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" size="sm" round />{{ p.nickname }}
          </div>
        </div>
      </div>
      <p class="q">{{ t('lineMatch.ask') }}</p>
      <div class="btns">
        <button type="button" class="b win" :disabled="busy" @click="asking = 'win'">{{ t('lineMatch.win') }}<small aria-hidden="true">🏆</small></button>
        <button type="button" class="b draw" :disabled="busy" @click="asking = 'draw'">{{ t('lineMatch.draw') }}<small aria-hidden="true">🤝</small></button>
        <button type="button" class="b lose" :disabled="busy" @click="asking = 'lose'">{{ t('lineMatch.lose') }}<small aria-hidden="true">😵</small></button>
      </div>
      <p v-if="minutes >= LONG_MATCH" class="hint long">⏱ {{ t('lineMatch.longHint') }}</p>
      <p v-else class="hint">{{ state.autopilot ? t('lineMatch.hintAuto') : t('lineMatch.hint') }}</p>
    </div>

    <!-- finished: what it was, who pressed it, and the way to object -->
    <div v-else-if="match" class="done" :class="{ bad: match.outcome === 'lose' }">
      <p class="dt">
        <span class="ok" aria-hidden="true">{{ match.outcome === 'lose' ? '✕' : match.outcome === 'draw' ? '=' : '✓' }}</span>{{ doneTitle }}
      </p>
      <p class="by">{{ doneLine }}</p>
      <p v-if="match.my_delta !== null" class="deltas">
        <span>{{ t('lineMatch.yourElo') }} <b :class="match.my_delta >= 0 ? 'up' : 'dn'">{{ signed(match.my_delta) }}</b> → {{ match.my_elo.toLocaleString() }}</span>
      </p>
      <div class="undo">
        <template v-if="match.flagged_by_me"><span>{{ t('lineMatch.flagged') }}</span></template>
        <template v-else>
          <span>{{ match.reported_by_me ? t('lineMatch.wrongMine') : t('lineMatch.wrongTheirs') }}</span>
          <button type="button" class="l" :disabled="busy" @click="flag">⚑ {{ t('lineMatch.flag') }}</button>
        </template>
      </div>
    </div>

    <!-- queued: who they'll play, and what the courts are doing -->
    <div v-if="state.next" class="wait">
      <p class="wk">{{ t('lineMatch.nextTitle') }}<template v-if="state.next.match_no"> · #{{ state.next.match_no }}</template></p>
      <div class="teams mt-2">
        <div class="team mine">
          <small>{{ t('lineMatch.yourTeam') }}</small>
          <div v-for="p in state.next.mates" :key="p.id" class="p">
            <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" size="sm" round />{{ p.nickname }}
          </div>
        </div>
        <div class="vs">VS</div>
        <div class="team">
          <small>{{ t('lineMatch.opponents') }}</small>
          <div v-for="p in state.next.opponents" :key="p.id" class="p">
            <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" size="sm" round />{{ p.nickname }}
          </div>
        </div>
      </div>
      <ul v-if="state.courts.length" class="pos">
        <li v-for="c in state.courts" :key="c.court" :class="{ on: c.court === longest, free: !c.started_at }">
          {{ t('lineMatch.court', { court: c.court }) }} · {{ c.started_at ? `${since(c.started_at)}′` : t('lineMatch.courtFree') }}
        </li>
      </ul>
      <p class="hint">{{ t('lineMatch.nextHint') }}</p>
    </div>

    <!-- resting: left out of pairings until they switch back -->
    <div v-if="state.checked_in && !state.ready" class="zz">
      <p class="text-3xl" aria-hidden="true">😮‍💨</p>
      <p class="big2">{{ t('lineMatch.resting') }}</p>
      <p class="by">{{ t('lineMatch.restingFor', { min: since(state.rest_since) }) }}</p>
      <p v-if="state.next" class="by">{{ t('lineMatch.restingNext') }}</p>
    </div>
    <div v-if="state.checked_in" class="rest">
      <span>
        {{ t('lineMatch.ready') }}
        <small class="block text-white/50">{{ t('lineMatch.readyHint') }}</small>
      </span>
      <button
        type="button"
        role="switch"
        class="sw"
        :class="{ off: !state.ready }"
        :aria-checked="state.ready"
        :aria-label="t('lineMatch.ready')"
        :disabled="busy"
        @click="setReady(!state.ready)"
      />
    </div>
    <p v-if="error" class="mt-2 text-sm text-status-error" role="alert">{{ error }}</p>

    <!-- once more before it counts: a press can't be taken back by a member -->
    <Teleport to="body">
      <div v-if="asking && match && match.status === 'in_progress'" class="scrim" @click.self="asking = null">
        <div class="sheet" role="dialog" aria-modal="true" :aria-label="t('lineMatch.confirmTitle')">
          <h3>{{ t('lineMatch.confirmTitle') }}</h3>
          <p class="big">
            <template v-if="asking === 'draw'">{{ t('lineMatch.bigDraw', { mine: names(match.mates), theirs: names(match.opponents) }) }}</template>
            <template v-else>{{ names(match.mates) }} <em :class="asking">{{ resultWord(asking) }}</em></template>
          </p>
          <p v-if="asking !== 'draw'" class="vsl">{{ names(match.opponents) }}<template v-if="match.court"> · {{ t('lineMatch.court', { court: match.court }) }}</template></p>
          <ul class="elo">
            <li v-for="m in sheetMoves" :key="m.p.id">{{ m.p.nickname }} <span :class="m.d >= 0 ? 'up' : 'dn'">{{ signed(m.d) }}</span></li>
          </ul>
          <button type="button" class="go" :class="asking" :disabled="busy" @click="confirm">
            {{ busy ? t('common.saving') : t('lineMatch.confirm', { result: resultWord(asking) }) }}
          </button>
          <button type="button" class="glass-pill mt-2 w-full justify-center" :disabled="busy" @click="asking = null">{{ t('common.cancel') }}</button>
        </div>
      </div>
    </Teleport>
  </section>
</template>

<style scoped>
.call {
  border-radius: 20px;
  padding: 16px 14px;
  text-align: center;
  background: linear-gradient(160deg, rgba(127, 240, 180, 0.28), rgba(255, 255, 255, 0.05));
  border: 1px solid rgba(127, 240, 180, 0.7);
  box-shadow: 0 0 28px rgba(127, 240, 180, 0.35);
  animation: glow 1.6s ease-in-out infinite alternate;
}
@keyframes glow {
  to {
    box-shadow: 0 0 10px rgba(127, 240, 180, 0.15);
  }
}
@media (prefers-reduced-motion: reduce) {
  .call {
    animation: none;
  }
}
.call .k {
  font-family: var(--font-display);
  letter-spacing: 0.14em;
  font-size: 12px;
  color: #7ff0b4;
}
.call .cno {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 44px;
  line-height: 1.1;
  margin: 4px 0 2px;
}
.call .sm {
  font-size: 13px;
  color: rgba(255, 255, 255, 0.75);
}
.wait {
  border-radius: 20px;
  padding: 13px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 229, 138, 0.45);
}
.wk {
  font-size: 12px;
  color: #ffe58a;
  font-family: var(--font-display);
  letter-spacing: 0.08em;
}
.pos {
  display: flex;
  gap: 6px;
  margin-top: 10px;
}
.pos li {
  flex: 1;
  border-radius: 10px;
  padding: 6px 2px;
  text-align: center;
  font-size: 11.5px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(255, 255, 255, 0.6);
}
.pos li.on {
  background: #ffe58a;
  color: #2a2000;
  font-weight: 600;
}
.pos li.free {
  color: #7ff0b4;
}
.zz {
  border-radius: 20px;
  padding: 14px;
  text-align: center;
  background: rgba(140, 160, 255, 0.1);
  border: 1px solid rgba(160, 175, 255, 0.45);
}
.big2 {
  font-size: 20px;
  font-weight: 600;
  margin: 2px 0;
}
.rest {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 16px;
  background: rgba(0, 0, 0, 0.25);
  font-size: 14px;
}
.rest small {
  font-size: 11.5px;
}
.sw {
  position: relative;
  flex: none;
  width: 50px;
  height: 30px;
  border-radius: 99px;
  background: #23b574;
}
.sw::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 23px;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #fff;
  transition: left 0.15s;
}
.sw.off {
  background: rgba(255, 255, 255, 0.2);
}
.sw.off::after {
  left: 3px;
}
.hint.long {
  color: #ffc85a;
}
.mcard {
  border-radius: 20px;
  padding: 13px;
  background: linear-gradient(160deg, rgba(234, 76, 164, 0.22), rgba(255, 255, 255, 0.04));
  border: 1px solid rgba(246, 169, 205, 0.5);
  box-shadow: 0 0 22px rgba(234, 76, 164, 0.25);
}
.mh {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
  margin-bottom: 10px;
}
.mh b {
  font-family: var(--font-display);
  color: #ffe58a;
  letter-spacing: 0.06em;
}
.live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #7ff0b4;
  white-space: nowrap;
}
.live::before {
  content: '';
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #7ff0b4;
  box-shadow: 0 0 8px #7ff0b4;
}
.teams {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  gap: 6px;
  align-items: center;
}
.team {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 8px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.1);
}
.team.mine {
  border-color: rgba(255, 229, 138, 0.5);
  background: rgba(255, 229, 138, 0.06);
}
.team small {
  font-size: 10px;
  letter-spacing: 0.1em;
  color: rgba(255, 255, 255, 0.5);
  font-family: var(--font-display);
}
.team.mine small {
  color: #ffe58a;
}
.p {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.vs {
  font-family: var(--font-display);
  font-weight: 700;
  color: rgba(255, 255, 255, 0.4);
  font-size: 13px;
}
.q {
  text-align: center;
  font-size: 14px;
  margin: 12px 0 8px;
  color: rgba(255, 255, 255, 0.85);
}
.btns {
  display: grid;
  grid-template-columns: 1fr 0.8fr 1fr;
  gap: 7px;
}
.b {
  min-height: 56px;
  border-radius: 16px;
  padding: 10px 4px;
  font-weight: 600;
  font-size: 15px;
  line-height: 1.2;
}
.b small {
  display: block;
  font-size: 12px;
  margin-top: 2px;
}
.b:disabled,
.go:disabled {
  opacity: 0.6;
}
.win {
  background: linear-gradient(#7ff0b4, #23b574);
  color: #042516;
  box-shadow: 0 4px 14px rgba(35, 181, 116, 0.45);
}
.draw {
  background: rgba(255, 255, 255, 0.1);
  border: 1px solid rgba(255, 255, 255, 0.25);
  color: #fff;
}
.lose {
  background: linear-gradient(#ff9db0, #e0456b);
  color: #2a0410;
  box-shadow: 0 4px 14px rgba(224, 69, 107, 0.4);
}
.hint {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.5);
  text-align: center;
  margin-top: 9px;
}
.done {
  border-radius: 20px;
  padding: 14px;
  background: linear-gradient(160deg, rgba(127, 240, 180, 0.2), rgba(255, 255, 255, 0.04));
  border: 1px solid rgba(127, 240, 180, 0.5);
}
.done.bad {
  background: linear-gradient(160deg, rgba(255, 157, 176, 0.18), rgba(255, 255, 255, 0.04));
  border-color: rgba(255, 157, 176, 0.5);
}
.dt {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 600;
}
.ok {
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #23b574;
  color: #042516;
  font-size: 14px;
}
.done.bad .ok {
  background: #e0456b;
  color: #2a0410;
}
.by {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.6);
  margin-top: 4px;
}
.deltas {
  display: flex;
  gap: 6px;
  margin-top: 10px;
  flex-wrap: wrap;
}
.deltas span {
  font-size: 12px;
  border-radius: 99px;
  padding: 3px 9px;
  background: rgba(255, 255, 255, 0.07);
}
.up {
  color: #7ff0b4;
  font-family: var(--font-display);
  font-weight: 700;
}
.dn {
  color: #ff9db0;
  font-family: var(--font-display);
  font-weight: 700;
}
.undo {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 9px 11px;
  border-radius: 14px;
  background: rgba(0, 0, 0, 0.25);
  font-size: 12px;
}
.undo .l {
  flex: none;
  min-height: 36px;
  color: #ff8fd0;
  border: 1px solid rgba(255, 143, 208, 0.5);
  border-radius: 99px;
  padding: 4px 12px;
}
.scrim {
  position: fixed;
  inset: 0;
  z-index: 60;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: rgba(0, 0, 0, 0.55);
}
.sheet {
  width: 100%;
  max-width: 480px;
  padding: 18px 16px calc(20px + env(safe-area-inset-bottom));
  border-radius: 26px 26px 0 0;
  background: #221326;
  border-top: 1px solid rgba(246, 169, 205, 0.45);
  box-shadow: 0 -12px 40px rgba(0, 0, 0, 0.6);
  color: #fff;
}
.sheet h3 {
  font-family: var(--font-display);
  font-size: 12px;
  letter-spacing: 0.14em;
  color: #f6a9cd;
  text-align: center;
}
.big {
  text-align: center;
  margin: 10px 0 4px;
  font-size: 22px;
  font-weight: 600;
}
.big em {
  font-style: normal;
  background: none;
  box-shadow: none;
}
.big em.win {
  color: #7ff0b4;
}
.big em.lose {
  color: #ff9db0;
}
.vsl {
  text-align: center;
  font-size: 13px;
  color: rgba(255, 255, 255, 0.65);
}
.elo {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  margin: 14px 0;
}
.elo li {
  border-radius: 12px;
  padding: 7px 9px;
  background: rgba(255, 255, 255, 0.05);
  font-size: 13px;
  display: flex;
  justify-content: space-between;
}
.go {
  width: 100%;
  min-height: 50px;
  border-radius: 99px;
  font-weight: 600;
  font-size: 15px;
}
</style>
