<script setup lang="ts">
import EloGauge from '@/components/matches/EloGauge.vue'
import { teamElo } from '@/utils/eloOdds'
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useSessionsStore } from '@/stores/sessions'
import { usePlayersStore } from '@/stores/players'
import * as adminApi from '@/api/admin'
import { getMatches } from '@/api/public'
import { useConfirmDialog } from '@/composables/useConfirmDialog'
import { usePolling } from '@/composables/usePolling'
import type {
  Match,
  MatchmakingQueueResponse,
  MatchResultFlag,
  MatchWinner,
  PairingSuggestion,
  QueueEntry,
} from '@/types'
import AdminNav from '@/components/layout/AdminNav.vue'
import SessionPicker from '@/components/layout/SessionPicker.vue'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'
import LineBadge from '@/components/admin/LineBadge.vue'
import { useLineLinksStore } from '@/stores/lineLinks'
import { apiErrorMessage } from '@/api/errors'
import CreditCardMark from '@/components/credit/CreditCardMark.vue'
import TeamNames from '@/components/players/TeamNames.vue'
import AutopilotPanel from '@/components/admin/AutopilotPanel.vue'

const { t, locale } = useI18n()
const { confirm } = useConfirmDialog()
const sessionsStore = useSessionsStore()
const playersStore = usePlayersStore()
const lineLinks = useLineLinksStore()
void lineLinks.load()

const queue = ref<MatchmakingQueueResponse | null>(null)
const queueError = ref<string | null>(null)
const confirming = ref<number | null>(null)
const confirmError = ref<string | null>(null)

const cancelling = ref<string | null>(null)
const cancelError = ref<string | null>(null)

const editingGroup = ref<number | null>(null)
const draftByGroup = ref<Record<number, { team1: string[]; team2: string[]; court: string }>>({})

const creatingCustom = ref(false)
const customConfirming = ref(false)
const customDraft = ref<{ team1: string[]; team2: string[]; court: string }>({
  team1: ['', ''],
  team2: ['', ''],
  court: '',
})

const startingId = ref<string | null>(null)
const startError = ref<string | null>(null)

const editingMatchId = ref<string | null>(null)
const matchDraft = ref<{ team1: string[]; team2: string[]; court: string }>({
  team1: [],
  team2: [],
  court: '',
})
const savingMatchId = ref<string | null>(null)
const editError = ref<string | null>(null)

const lockingPair = ref(false)
const lockConfirming = ref(false)
const lockError = ref<string | null>(null)
const lockDraft = ref<{ a: string; b: string }>({ a: '', b: '' })
const unlockingId = ref<string | null>(null)


// how even a proposed pairing is, on the players' ELO now
function gaugeOf(team1: string[], team2: string[]): { a: number; b: number } | null {
  const eloOf = (id: string): number | undefined => playersStore.byId(id)?.elo_score
  const x = teamElo(team1, eloOf)
  const y = teamElo(team2, eloOf)
  return x === null || y === null ? null : { a: x, b: y }
}

// Tonight's repeats in a proposed pairing: partners again at all, or across
// the net for the third time or more. The suggestion avoids them; this shows
// what is left, and what a hand edit would bring back.
const pairsTonight = computed(() => {
  const m = new Map<string, { teammates: number; opponents: number }>()
  for (const p of queue.value?.pairs_tonight ?? []) m.set([p.player_a_id, p.player_b_id].sort().join('|'), p)
  return m
})
interface Repeat {
  key: string
  text: string
  hot: boolean
}
function repeatsOf(team1: string[], team2: string[]): Repeat[] {
  const seen = (a: string, b: string) => pairsTonight.value.get([a, b].sort().join('|'))
  const out: Repeat[] = []
  for (const team of [team1, team2]) {
    const [a, b] = team
    const n = a && b ? (seen(a, b)?.teammates ?? 0) : 0
    if (a && b && n > 0) out.push({ key: `m${a}${b}`, text: t('matchmaking.repeatMates', { a: nameOf(a), b: nameOf(b), n }), hot: n >= 2 })
  }
  for (const a of team1) {
    for (const b of team2) {
      const n = seen(a, b)?.opponents ?? 0
      if (n >= 2) out.push({ key: `o${a}${b}`, text: t('matchmaking.repeatFoes', { a: nameOf(a), b: nameOf(b), n }), hot: n >= 4 })
    }
  }
  return out
}

function nameOf(playerId: string): string {
  const p = playersStore.byId(playerId)
  return p ? p.nickname : '?'
}

function avatarOf(playerId: string): string | undefined {
  return playersStore.byId(playerId)?.avatar_url ?? undefined
}

// Tonight's finished matches. The admin had nowhere to see them: a result
// tapped for the wrong team could only be reached through the public match
// log, four taps away, which is also where it was noticed in the first
// place. Fetched alongside the queue so it stays current as results land.
const playedMatches = ref<Match[]>([])
// Members' "ผลไม่ถูก" from LINE: a red tag on the row until the admin
// corrects the result or marks it as right.
const resultFlags = ref<MatchResultFlag[]>([])
const flagsOf = (matchId: string): MatchResultFlag[] => resultFlags.value.filter((f) => f.match_id === matchId)
const clockOf = (iso: string): string =>
  new Date(iso).toLocaleTimeString(locale.value === 'th' ? 'th-TH' : 'en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'Asia/Bangkok',
  })

// Collapsed to its heading by default, and the choice is remembered — the
// same idiom as the home page's club tally, and as the locale preference:
// anything but the stored word reads false, so a first-time admin gets the
// default and everyone else gets back whatever they last chose.
const PLAYED_STORAGE_KEY = 'niddeaw-matchmaking-played'
const playedOpen = ref(localStorage.getItem(PLAYED_STORAGE_KEY) === 'open')

function togglePlayed(): void {
  playedOpen.value = !playedOpen.value
  localStorage.setItem(PLAYED_STORAGE_KEY, playedOpen.value ? 'open' : 'closed')
}

// Correcting a result used to mean leaving the admin area altogether: the
// row linked to the public match page, which was the only screen with the
// three buttons on it. The admin is standing on a court with a phone, so
// the correction happens here, in the row that is already open.
const fixingId = ref<string | null>(null)
const savingFix = ref(false)
const fixError = ref<string | null>(null)

function toggleFix(matchId: string): void {
  fixError.value = null
  fixingId.value = fixingId.value === matchId ? null : matchId
}

async function dismissFlags(match: Match): Promise<void> {
  savingFix.value = true
  fixError.value = null
  try {
    await adminApi.dismissResultFlags(match.id)
    resultFlags.value = resultFlags.value.filter((f) => f.match_id !== match.id)
    fixingId.value = null
  } catch (e) {
    fixError.value = apiErrorMessage(e, t('matchRecord.editFailed'))
  } finally {
    savingFix.value = false
  }
}

async function fixResult(match: Match, winner: MatchWinner): Promise<void> {
  if (match.winner === winner) {
    // Pressing the result it already has confirms it: any report goes.
    if (flagsOf(match.id).length) return dismissFlags(match)
    fixingId.value = null
    return
  }
  savingFix.value = true
  fixError.value = null
  try {
    const updated = await adminApi.editMatchResult(match.id, winner)
    playedMatches.value = playedMatches.value.map((m) => (m.id === updated.id ? updated : m))
    // the correction answers any report on it (the backend clears them too)
    resultFlags.value = resultFlags.value.filter((f) => f.match_id !== match.id)
    fixingId.value = null
    // The ratings moved, so every screen reading them is now stale.
    await Promise.all([playersStore.refresh(), refreshQueue()])
  } catch (e) {
    fixError.value = apiErrorMessage(e, t('matchRecord.editFailed'))
  } finally {
    savingFix.value = false
  }
}

async function refreshQueue(): Promise<void> {
  if (!sessionsStore.currentSessionId) {
    queue.value = null
    playedMatches.value = []
    resultFlags.value = []
    queueError.value = null
    return
  }
  try {
    const sessionId = sessionsStore.currentSessionId
    const [nextQueue, played, flags] = await Promise.all([
      adminApi.getMatchmakingQueue(sessionId),
      // A quiet failure here costs the finished list, not the queue the
      // admin is actually working in.
      getMatches({ sessionId, limit: 50 }).catch(() => playedMatches.value),
      adminApi.getResultFlags(sessionId).catch(() => resultFlags.value),
    ])
    playedMatches.value = played
    resultFlags.value = flags
    queue.value = nextQueue
    now.value = Date.now()
    queueError.value = null
  } catch (e) {
    // Keep the last-known-good queue on screen when a single poll fails (a
    // cold-starting backend, a flaky connection) — the next tick retries in
    // 7s. Only the very first load has nothing to fall back on, and without
    // this the page just stayed blank until that tick landed.
    if (!queue.value) {
      queueError.value = apiErrorMessage(e, t('matchmaking.loadFailed'))
    }
  }
}

async function cancelMatch(matchId: string, team1: string, team2: string): Promise<void> {
  const confirmed = await confirm({
    title: t('matchmaking.cancelMatch'),
    message: t('matchmaking.cancelConfirm', { team1, team2 }),
    confirmLabel: t('matchmaking.cancelMatch'),
    danger: true,
  })
  if (!confirmed) return
  cancelling.value = matchId
  cancelError.value = null
  try {
    await adminApi.cancelMatch(matchId)
    await refreshQueue()
  } catch (e) {
    cancelError.value = apiErrorMessage(e, t('matchmaking.cancelFailed'))
  } finally {
    cancelling.value = null
  }
}

function startLockPair(): void {
  lockDraft.value = { a: '', b: '' }
  lockingPair.value = true
  pollControls.stop()
}

function cancelLockPair(): void {
  lockingPair.value = false
  pollControls.start()
}

function lockDraftIsValid(): boolean {
  return lockDraft.value.a !== '' && lockDraft.value.b !== '' && lockDraft.value.a !== lockDraft.value.b
}

async function confirmLockPair(): Promise<void> {
  if (!sessionsStore.currentSessionId || !lockDraftIsValid()) return
  lockConfirming.value = true
  lockError.value = null
  try {
    await adminApi.createLockedPair(sessionsStore.currentSessionId, lockDraft.value.a, lockDraft.value.b)
  } catch (e) {
    lockError.value = apiErrorMessage(e, t('matchmaking.lockFailed'))
    lockConfirming.value = false
    return
  }
  lockingPair.value = false
  pollControls.start()
  lockConfirming.value = false
  try {
    await refreshQueue()
  } catch {
    // Lock already created; the next poll tick will pick up the queue.
  }
}

async function unlockPair(lockId: string): Promise<void> {
  unlockingId.value = lockId
  lockError.value = null
  try {
    await adminApi.deleteLockedPair(lockId)
  } catch (e) {
    lockError.value = apiErrorMessage(e, t('matchmaking.unlockFailed'))
    unlockingId.value = null
    return
  }
  unlockingId.value = null
  try {
    await refreshQueue()
  } catch {
    // Unlock already succeeded; the next poll tick will pick up the queue.
  }
}

// Every match a caller can build here (custom, locked pair, edited
// suggestion) is created as "queued" — never started immediately — so a
// player currently mid-match is still a valid pick for their *next* one.
// Only players already reserved in a suggestion, the waiting list, or
// another queued match are excluded (can't double-book those).
function availablePool(): { id: string; name: string }[] {
  if (!queue.value) return []
  const ids = new Set<string>()
  for (const s of queue.value.suggestions) {
    for (const id of s.team1_player_ids) ids.add(id)
    for (const id of s.team2_player_ids) ids.add(id)
  }
  for (const w of queue.value.waiting) ids.add(w.player_id)
  for (const m of queue.value.in_progress) {
    for (const id of m.team1_player_ids) ids.add(id)
    for (const id of m.team2_player_ids) ids.add(id)
  }
  return Array.from(ids).map((id) => ({ id, name: nameOf(id) }))
}

/** availablePool() hides everyone already booked into a queued match — which
 * includes the four players of the match being edited. Add them back, or the
 * selects would open on ids that aren't in their own option list and render
 * blank. */
function poolForMatch(m: QueueEntry): { id: string; name: string }[] {
  const pool = availablePool()
  const known = new Set(pool.map((p) => p.id))
  for (const id of [...m.team1_player_ids, ...m.team2_player_ids]) {
    if (!known.has(id)) {
      known.add(id)
      pool.push({ id, name: nameOf(id) })
    }
  }
  return pool
}

function matchDraftHasDuplicate(): boolean {
  const all = [...matchDraft.value.team1, ...matchDraft.value.team2]
  return new Set(all).size !== all.length
}

function startEditMatch(m: QueueEntry): void {
  editingMatchId.value = m.match_id
  matchDraft.value = {
    team1: [...m.team1_player_ids],
    team2: [...m.team2_player_ids],
    court: m.court ?? '',
  }
  editError.value = null
  // The 7s poll replaces queue.value wholesale, which would blow the draft
  // away mid-edit — same reason startEdit()/startCustomMatch() pause it.
  pollControls.stop()
}

function cancelEditMatch(): void {
  editingMatchId.value = null
  editError.value = null
  pollControls.start()
}

async function saveEditedMatch(matchId: string): Promise<void> {
  if (matchDraftHasDuplicate()) return
  savingMatchId.value = matchId
  editError.value = null
  try {
    await adminApi.editQueuedMatch(matchId, {
      team1_player_ids: matchDraft.value.team1,
      team2_player_ids: matchDraft.value.team2,
      court: matchDraft.value.court.trim() || null,
    })
  } catch (e) {
    editError.value = apiErrorMessage(e, t('matchmaking.editFailed'))
    savingMatchId.value = null
    return
  }
  editingMatchId.value = null
  savingMatchId.value = null
  pollControls.start()
  try {
    await refreshQueue()
  } catch {
    // Edit already saved; the next poll tick will pick up the queue.
  }
}

async function startQueuedMatch(matchId: string): Promise<void> {
  startingId.value = matchId
  startError.value = null
  try {
    await adminApi.startMatch(matchId)
    await refreshQueue()
  } catch (e) {
    startError.value = apiErrorMessage(e, t('matchmaking.startFailed'))
  } finally {
    startingId.value = null
  }
}

function draftHasDuplicate(groupNo: number): boolean {
  const d = draftByGroup.value[groupNo]
  if (!d) return false
  const all = [...d.team1, ...d.team2]
  return new Set(all).size !== all.length
}

function startEdit(s: PairingSuggestion): void {
  editingGroup.value = s.group_no
  draftByGroup.value[s.group_no] = {
    team1: [...s.team1_player_ids],
    team2: [...s.team2_player_ids],
    court: '',
  }
  pollControls.stop()
}

function cancelEdit(groupNo: number): void {
  editingGroup.value = null
  delete draftByGroup.value[groupNo]
  pollControls.start()
}

async function confirmSuggestion(groupNo: number): Promise<void> {
  if (!sessionsStore.currentSessionId || !queue.value) return
  const suggestion = queue.value.suggestions.find((s) => s.group_no === groupNo)
  if (!suggestion) return
  const draft = draftByGroup.value[groupNo]
  const team1 = draft ? draft.team1 : suggestion.team1_player_ids
  const team2 = draft ? draft.team2 : suggestion.team2_player_ids
  if (draft && draftHasDuplicate(groupNo)) return
  confirming.value = groupNo
  confirmError.value = null
  try {
    // Always queued, never started immediately — confirming just books the
    // pairing; the admin explicitly starts it (below, in "คิวถัดไป") once
    // the court is actually free.
    await adminApi.confirmMatch({
      session_id: sessionsStore.currentSessionId,
      type: 'double',
      team1_player_ids: team1,
      team2_player_ids: team2,
      status: 'queued',
      court: draft?.court.trim() || null,
    })
    editingGroup.value = null
    delete draftByGroup.value[groupNo]
    pollControls.start()
    await refreshQueue()
  } catch (e) {
    confirmError.value = apiErrorMessage(e, t('matchmaking.confirmFailed'))
  } finally {
    confirming.value = null
  }
}

function customHasDuplicate(): boolean {
  const all = [...customDraft.value.team1, ...customDraft.value.team2].filter(Boolean)
  return new Set(all).size !== all.length
}

function customIsComplete(): boolean {
  return [...customDraft.value.team1, ...customDraft.value.team2].every((id) => id !== '')
}

function startCustomMatch(): void {
  customDraft.value = { team1: ['', ''], team2: ['', ''], court: '' }
  creatingCustom.value = true
  pollControls.stop()
}

function cancelCustomMatch(): void {
  creatingCustom.value = false
  pollControls.start()
}

async function confirmCustomMatch(): Promise<void> {
  if (!sessionsStore.currentSessionId) return
  if (!customIsComplete() || customHasDuplicate()) return
  customConfirming.value = true
  confirmError.value = null
  try {
    // Always queued — see confirmSuggestion() above for why.
    await adminApi.confirmMatch({
      session_id: sessionsStore.currentSessionId,
      type: 'double',
      team1_player_ids: customDraft.value.team1,
      team2_player_ids: customDraft.value.team2,
      status: 'queued',
      court: customDraft.value.court.trim() || null,
    })
    creatingCustom.value = false
    pollControls.start()
    await refreshQueue()
  } catch (e) {
    confirmError.value = apiErrorMessage(e, t('matchmaking.confirmFailed'))
  } finally {
    customConfirming.value = false
  }
}

watch(
  () => sessionsStore.currentSessionId,
  () => {
    // Drop the previous session's queue before refetching: refreshQueue now
    // holds on to the last-known-good value across a failure, and that value
    // belongs to the session we just switched away from.
    queue.value = null
    queueError.value = null
    void refreshQueue()
  },
)

onMounted(() => {
  // Deliberately not awaited, and no explicit refreshQueue() call after:
  // usePolling's own onMounted (registered below) already fires an
  // immediate fetch once currentSessionId is set (the common case, since
  // it's restored from localStorage before refresh() even resolves), and
  // the watcher above covers the case where refresh() picks a new session.
  sessionsStore.refresh()
  playersStore.ensureLoaded()
})

// Why there is nothing to suggest. "Wait for four to check in" was shown
// whenever the list came back empty, including the usual case on a busy
// night: everyone is already on a court. An admin who believes it goes
// looking for players who are standing right there.
const noSuggestionsReason = computed(() => {
  if (!queue.value) return t('matchmaking.waitingForPlayers')
  const free = queue.value.waiting.length
  const playing = queue.value.in_progress.length + queue.value.queued.length
  const resting = queue.value.paused?.length ?? 0
  const why = free < 4 && playing > 0 ? t('matchmaking.everyoneInAMatch', { n: free }) : t('matchmaking.waitingForPlayers')
  return resting ? `${why} · ${t('matchmaking.pausedNote', { n: resting })}` : why
})

// Fixing a queued pairing without cancelling it. Tap one player in "next up",
// then who they should change places with: someone across the net, in
// another queued match, in a suggestion or waiting. The same swap again
// undoes it, which is what the undo button does.
const swapSel = ref<string | null>(null)
const swapping = ref(false)
const swapError = ref<string | null>(null)
const lastSwap = ref<[string, string] | null>(null)
let toastTimer: ReturnType<typeof setTimeout> | undefined
async function doSwap(a: string, b: string): Promise<boolean> {
  const sessionId = sessionsStore.currentSessionId
  if (!sessionId) return false
  swapping.value = true
  swapError.value = null
  try {
    queue.value = await adminApi.swapPlayers(sessionId, a, b)
    return true
  } catch (e) {
    swapError.value = apiErrorMessage(e, t('matchmaking.swapFailed'))
    return false
  } finally {
    swapping.value = false
  }
}
async function pickSwap(playerId: string): Promise<void> {
  if (swapping.value) return
  if (!swapSel.value || swapSel.value === playerId) {
    swapSel.value = swapSel.value === playerId ? null : playerId
    swapError.value = null
    return
  }
  const a = swapSel.value
  swapSel.value = null
  if (await doSwap(a, playerId)) {
    lastSwap.value = [a, playerId]
    clearTimeout(toastTimer)
    toastTimer = setTimeout(() => (lastSwap.value = null), 6000)
  }
}
async function undoSwap(): Promise<void> {
  if (!lastSwap.value) return
  const [a, b] = lastSwap.value
  lastSwap.value = null
  await doSwap(a, b)
}
const moving = ref(false)
async function moveMatch(matchId: string, direction: 'up' | 'down'): Promise<void> {
  moving.value = true
  swapError.value = null
  try {
    queue.value = await adminApi.moveQueuedMatch(matchId, direction)
  } catch (e) {
    swapError.value = apiErrorMessage(e, t('matchmaking.moveFailed'))
  } finally {
    moving.value = false
  }
}

// Resting: a member who needs a break between games but is not going home.
// They stay checked in (billed as usual) and out of the pairings until the
// admin brings them back.
const pauseBusy = ref<string | null>(null)
const pauseError = ref<string | null>(null)
const now = ref(Date.now())
// A court frees only when someone records the result: a match on far longer
// than a game takes has most likely ended with nobody pressing.
const LONG_MATCH = 25
const playedMinutes = (at: string): number => Math.max(0, Math.floor((now.value - new Date(at).getTime()) / 60000))
const restMinutes = (at: string): number => Math.max(0, Math.floor((now.value - new Date(at).getTime()) / 60000))
async function setResting(playerId: string, rest: boolean): Promise<void> {
  const sessionId = sessionsStore.currentSessionId
  if (!sessionId || !queue.value) return
  pauseBusy.value = playerId
  pauseError.value = null
  try {
    if (rest) await adminApi.pauseMember(sessionId, playerId)
    else await adminApi.resumeMember(sessionId, playerId)
    await refreshQueue()
  } catch (e) {
    pauseError.value = apiErrorMessage(e, t('matchmaking.pauseFailed'))
  } finally {
    pauseBusy.value = null
  }
}

const pollControls = usePolling(refreshQueue, 7000)
</script>

<template>
  <AdminNav />
  <main class="mx-auto max-w-4xl px-4 py-6">
    <h1 class="sr-only">{{ t('admin.nav.matchmaking') }}</h1>
    <div class="mt-4">
      <SessionPicker />
    </div>

    <p v-if="confirmError" class="mt-4 text-sm text-status-error">{{ confirmError }}</p>
    <p v-if="cancelError" class="mt-4 text-sm text-status-error">{{ cancelError }}</p>

    <p v-if="!sessionsStore.currentSessionId" class="mt-8 text-white/60">
      {{ t('matchmaking.selectSessionFirst') }}
    </p>

    <p v-else-if="queueError" class="mt-8 text-sm text-status-error">{{ queueError }}</p>

    <template v-else-if="queue">
      <AutopilotPanel :session-id="sessionsStore.currentSessionId" class="mt-6" @changed="refreshQueue" />
      <section class="mt-6">
        <h2 class="text-sm font-semibold text-white/70">{{ t('matchmaking.inProgress') }} ({{ queue.in_progress.length }})</h2>
        <ul class="mt-2 space-y-2">
          <li
            v-for="m in queue.in_progress"
            :key="m.match_id"
            class="hud-hover hud-panel border border-status-success/55 bg-brand-surface px-4 py-3"
          >
            <!-- Colour is the fast signal; the words are the reliable one.
                 Green and red are the pair colour-blind readers confuse most
                 (roughly one man in twelve), so neither card is left leaning
                 on hue alone. The filled, pulsing dot here against the
                 hollow ring on a waiting card is a third cue that survives
                 with the colour taken away entirely. -->
            <span
              class="mb-2 inline-flex items-center gap-1.5 rounded-full border border-status-success/40 bg-status-success/10 px-2 py-0.5 text-xs font-semibold tracking-wide text-status-success uppercase"
            >
              <span class="relative flex h-1.5 w-1.5">
                <span class="absolute inline-flex h-full w-full animate-ping rounded-full bg-status-success opacity-75" />
                <span class="relative inline-flex h-1.5 w-1.5 rounded-full bg-status-success" />
              </span>
              {{ t('matchmaking.badgePlaying') }}
            </span>
            <span
              v-if="typeof m.match_no === 'number'"
              class="mb-2 ml-2 font-mono text-xs font-semibold text-white/45"
              :title="t('matches.matchNo', { n: m.match_no })"
            >#{{ m.match_no }}</span>
            <div class="flex items-center justify-between gap-3">
              <div class="flex flex-1 flex-col items-center gap-1.5">
                <div class="flex gap-2">
                  <LineBadge v-for="pid in m.team1_player_ids" :key="pid" :linked="lineLinks.isLinked(pid)" size="md">
                    <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                  </LineBadge>
                </div>
                <span class="text-center font-medium text-white/80"><TeamNames :ids="m.team1_player_ids" :name-of="nameOf" /></span>
              </div>

              <div class="flex shrink-0 flex-col items-center gap-1">
                <span class="hud-panel border border-brand-pink/20 bg-brand-black px-2.5 py-1 text-xs font-semibold text-white/50 uppercase">
                  {{ t('matches.inProgress') }}
                </span>
                <span v-if="m.court" class="text-xs text-white/40">{{ t('matchmaking.courtLabel') }} {{ m.court }}</span>
              </div>

              <div class="flex flex-1 flex-col items-center gap-1.5">
                <div class="flex gap-2">
                  <LineBadge v-for="pid in m.team2_player_ids" :key="pid" :linked="lineLinks.isLinked(pid)" size="md">
                    <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                  </LineBadge>
                </div>
                <span class="text-center font-medium text-white/80"><TeamNames :ids="m.team2_player_ids" :name-of="nameOf" /></span>
              </div>
            </div>
            <!-- how long it's been on, and whether the autopilot put it there -->
            <div v-if="m.started_at || m.autopilot" class="mt-2 flex flex-wrap items-center justify-center gap-1.5 text-xs">
              <span v-if="m.autopilot" class="bot-tag">🤖 {{ t('matchmaking.autoTag') }}</span>
              <span v-if="m.started_at" :class="playedMinutes(m.started_at) >= LONG_MATCH ? 'long-tag' : 'text-white/45'">
                ⏱ {{ t('matchmaking.playingFor', { min: playedMinutes(m.started_at) }) }}<template v-if="playedMinutes(m.started_at) >= LONG_MATCH"> · {{ t('matchmaking.longMatch') }}</template>
              </span>
            </div>
            <div class="mt-2 flex items-center justify-center gap-2">
              <RouterLink
                :to="{
                  path: '/admin/matches/record',
                  query: {
                    match_id: m.match_id,
                    team1: m.team1_player_ids.join(','),
                    team2: m.team2_player_ids.join(','),
                  },
                }"
                class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black"
              >
                {{ t('matchmaking.recordResult') }}
              </RouterLink>
              <button
                :disabled="cancelling === m.match_id"
                class="tap rounded-full border border-white/20 px-3 text-xs text-white/60 hover:border-status-error hover:text-status-error disabled:opacity-50"
                @click="
                  cancelMatch(m.match_id, m.team1_player_ids.map(nameOf).join(' & '), m.team2_player_ids.map(nameOf).join(' & '))
                "
              >
                {{ cancelling === m.match_id ? t('matchmaking.cancelling') : t('matchmaking.cancelMatch') }}
              </button>
            </div>
          </li>
          <li v-if="queue.in_progress.length === 0" class="text-sm text-white/40">{{ t('matchmaking.noneInProgress') }}</li>
        </ul>
      </section>

      <section v-if="queue.queued.length > 0" class="mt-8">
        <h2 class="text-sm font-semibold text-white/70">{{ t('matchmaking.queuedNext') }} ({{ queue.queued.length }})</h2>
        <p v-if="!swapSel" class="mt-1 text-xs text-white/45">{{ t('matchmaking.swapHint') }}</p>
        <div v-else class="swap-bar" role="status">
          <span>{{ t('matchmaking.swapPicked', { name: nameOf(swapSel) }) }}</span>
          <button type="button" class="text-xs text-white/70 underline" @click="swapSel = null">{{ t('common.cancel') }}</button>
        </div>
        <p v-if="startError" class="mt-2 text-xs text-status-error">{{ startError }}</p>
        <p v-if="swapError" role="alert" class="mt-2 text-xs text-status-error">{{ swapError }}</p>
        <ul class="mt-2 space-y-2">
          <li
            v-for="m in queue.queued"
            :key="m.match_id"
            class="hud-hover hud-panel border border-status-error/55 bg-brand-surface px-4 py-3"
          >
            <div v-if="editingMatchId !== m.match_id">
              <span
                class="mb-2 inline-flex items-center gap-1.5 rounded-full border border-status-error/40 bg-status-error/10 px-2 py-0.5 text-xs font-semibold tracking-wide text-status-error uppercase"
              >
                <!-- Hollow, and still: the shape alone separates it from a
                     playing card for a reader who cannot tell the two
                     borders apart. -->
                <span class="h-1.5 w-1.5 rounded-full border border-status-error" />
                {{ t('matchmaking.badgeWaiting') }}
              </span>
              <span
                v-if="typeof m.match_no === 'number'"
                class="mb-2 ml-2 font-mono text-xs font-semibold text-white/45"
                :title="t('matches.matchNo', { n: m.match_no })"
              >#{{ m.match_no }}</span>
              <span v-if="m.autopilot" class="bot-tag mb-2 ml-2">🤖 {{ t('matchmaking.autoTag') }}</span>
              <div class="flex items-center justify-between gap-3">
                <div class="flex flex-1 flex-col items-center gap-1.5">
                  <div class="flex gap-2">
                    <button
                      v-for="pid in m.team1_player_ids"
                      :key="pid"
                      type="button"
                      class="swap-pick"
                      :class="{ picked: swapSel === pid, target: !!swapSel && swapSel !== pid }"
                      :aria-pressed="swapSel === pid"
                      :aria-label="nameOf(pid)"
                      @click="pickSwap(pid)"
                    >
                      <LineBadge :linked="lineLinks.isLinked(pid)" size="md">
                        <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                      </LineBadge>
                    </button>
                  </div>
                  <span class="text-center text-sm text-white/70"><TeamNames :ids="m.team1_player_ids" :name-of="nameOf" /></span>
                </div>

                <div class="flex shrink-0 flex-col items-center gap-1">
                  <span class="hud-panel border border-brand-pink-dark/30 bg-brand-black px-2.5 py-1 text-xs font-semibold text-white/40 uppercase">
                    {{ t('matchmaking.queued') }}
                  </span>
                  <span v-if="m.court" class="text-xs text-white/40">{{ t('matchmaking.courtLabel') }} {{ m.court }}</span>
                </div>

                <div class="flex flex-1 flex-col items-center gap-1.5">
                  <div class="flex gap-2">
                    <button
                      v-for="pid in m.team2_player_ids"
                      :key="pid"
                      type="button"
                      class="swap-pick"
                      :class="{ picked: swapSel === pid, target: !!swapSel && swapSel !== pid }"
                      :aria-pressed="swapSel === pid"
                      :aria-label="nameOf(pid)"
                      @click="pickSwap(pid)"
                    >
                      <LineBadge :linked="lineLinks.isLinked(pid)" size="md">
                        <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                      </LineBadge>
                    </button>
                  </div>
                  <span class="text-center text-sm text-white/70"><TeamNames :ids="m.team2_player_ids" :name-of="nameOf" /></span>
                </div>
              </div>
              <div class="mt-2 flex flex-wrap items-center justify-center gap-2">
                <button
                  v-if="queue.queued.length > 1"
                  type="button"
                  class="move-btn"
                  :disabled="moving || queue.queued[0]?.match_id === m.match_id"
                  :aria-label="t('matchmaking.moveUp')"
                  :title="t('matchmaking.moveUp')"
                  @click="moveMatch(m.match_id, 'up')"
                >
                  ▲
                </button>
                <button
                  v-if="queue.queued.length > 1"
                  type="button"
                  class="move-btn"
                  :disabled="moving || queue.queued[queue.queued.length - 1]?.match_id === m.match_id"
                  :aria-label="t('matchmaking.moveDown')"
                  :title="t('matchmaking.moveDown')"
                  @click="moveMatch(m.match_id, 'down')"
                >
                  ▼
                </button>
                <button
                  :disabled="startingId === m.match_id"
                  class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50"
                  @click="startQueuedMatch(m.match_id)"
                >
                  {{ startingId === m.match_id ? '...' : t('matchmaking.startMatch') }}
                </button>
                <button
                  class="tap rounded-full border border-white/20 px-3 text-xs text-white/60 hover:border-brand-pink hover:text-brand-pink"
                  @click="startEditMatch(m)"
                >
                  {{ t('matchmaking.editPair') }}
                </button>
                <button
                  :disabled="cancelling === m.match_id"
                  class="tap rounded-full border border-white/20 px-3 text-xs text-white/60 hover:border-status-error hover:text-status-error disabled:opacity-50"
                  @click="
                    cancelMatch(m.match_id, m.team1_player_ids.map(nameOf).join(' & '), m.team2_player_ids.map(nameOf).join(' & '))
                  "
                >
                  {{ cancelling === m.match_id ? t('matchmaking.cancelling') : t('matchmaking.cancelMatch') }}
                </button>
              </div>
            </div>

            <div v-else class="space-y-3">
              <div class="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 1</p>
                  <select
                    v-for="(_, i) in matchDraft.team1"
                    :key="'m1-' + i"
                    v-model="matchDraft.team1[i]"
                    class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
                  >
                    <option v-for="p in poolForMatch(m)" :key="p.id" :value="p.id">{{ p.name }}</option>
                  </select>
                </div>
                <div>
                  <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 2</p>
                  <select
                    v-for="(_, i) in matchDraft.team2"
                    :key="'m2-' + i"
                    v-model="matchDraft.team2[i]"
                    class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
                  >
                    <option v-for="p in poolForMatch(m)" :key="p.id" :value="p.id">{{ p.name }}</option>
                  </select>
                </div>
              </div>
              <input
                v-model="matchDraft.court"
                :placeholder="t('matchmaking.courtPlaceholder')"
                class="w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1 text-xs"
              />
              <p v-if="matchDraftHasDuplicate()" class="text-xs text-status-error">
                {{ t('matchmaking.duplicatePlayer') }}
              </p>
              <p v-if="editError" class="text-xs text-status-error">{{ editError }}</p>
              <div class="flex gap-2">
                <button
                  :disabled="savingMatchId === m.match_id || matchDraftHasDuplicate()"
                  class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50"
                  @click="saveEditedMatch(m.match_id)"
                >
                  {{ savingMatchId === m.match_id ? '...' : t('matchmaking.saveEdit') }}
                </button>
                <button class="text-xs text-white/50" @click="cancelEditMatch">{{ t('common.cancel') }}</button>
              </div>
            </div>
          </li>
        </ul>
      </section>

      <section v-if="playedMatches.length > 0" class="mt-8">
        <!-- Shut by default. This is the only list on the screen that is
             not work in hand: the admin opens it when a result was tapped
             for the wrong team, which is rare, and the rest of the night
             it would push the queue down the page for nothing. The count
             in the heading is the part that is worth seeing at a glance. -->
        <button
          type="button"
          class="tap flex w-full items-center gap-2 text-left text-sm font-semibold text-white/70"
          :aria-expanded="playedOpen"
          @click="togglePlayed"
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            stroke-linejoin="round"
            class="h-4 w-4 shrink-0 transition-transform duration-200"
            :class="playedOpen ? 'rotate-90' : ''"
            aria-hidden="true"
          >
            <path d="m9 6 6 6-6 6" />
          </svg>
          {{ t('matchmaking.playedToday') }} ({{ playedMatches.length }})
          <span v-if="resultFlags.length" class="flag-tag">{{ t('matchmaking.flagsWaiting', { n: resultFlags.length }) }}</span>
        </button>
        <ul v-show="playedOpen" class="mt-2 space-y-2">
          <li v-for="m in playedMatches" :key="m.id">
            <!-- The row opens the correction in place rather than linking
                 out to the public match page: the mistake is noticed here,
                 and this is where the admin already is. -->
            <button
              type="button"
              class="hud-hover hud-panel flex w-full min-h-11 items-center gap-2 border border-brand-pink/15 bg-brand-surface px-3 py-2 text-left text-sm hover:border-brand-pink/40"
              :aria-expanded="fixingId === m.id"
              @click="toggleFix(m.id)"
            >
              <span v-if="typeof m.match_no === 'number'" class="font-mono text-xs text-brand-pink/70">
                #{{ m.match_no }}
              </span>
              <span class="flex-1 truncate" :class="m.winner === 'team1' ? 'text-white' : 'text-white/50'">
                {{ m.team1_player_ids.map(nameOf).join(' & ') }}
              </span>
              <span
                class="shrink-0 text-xs"
                :class="m.winner === 'draw' ? 'text-white/60' : 'text-white/30'"
              >
                {{ m.winner === 'draw' ? t('common.draw') : 'vs' }}
              </span>
              <span class="flex-1 truncate text-right" :class="m.winner === 'team2' ? 'text-white' : 'text-white/50'">
                {{ m.team2_player_ids.map(nameOf).join(' & ') }}
              </span>
              <span class="shrink-0 text-xs font-semibold text-brand-pink/70">
                {{ t('matchmaking.fixResult') }}
              </span>
            </button>
            <!-- who recorded it from LINE, and whether a player says it's wrong -->
            <div v-if="m.reported_by || flagsOf(m.id).length" class="mt-1 flex flex-wrap gap-1.5 px-1">
              <span v-if="m.reported_by" class="line-tag">
                {{ t('matchmaking.reportedBy', { name: nameOf(m.reported_by), time: m.reported_at ? clockOf(m.reported_at) : '' }) }}
              </span>
              <span v-if="flagsOf(m.id).length" class="flag-tag">
                {{ t('matchmaking.flaggedBy', { names: flagsOf(m.id).map((f) => nameOf(f.player_id)).join(', ') }) }}
              </span>
            </div>

            <div
              v-if="fixingId === m.id"
              class="hud-panel mt-1.5 border border-brand-pink/25 bg-brand-black p-3"
            >
              <p class="text-xs text-white/50">{{ t('matchRecord.editResultHint') }}</p>
              <div class="mt-2 grid gap-2">
                <button
                  v-for="choice in [
                    { winner: 'team1' as MatchWinner, label: m.team1_player_ids.map(nameOf).join(' & ') },
                    { winner: 'draw' as MatchWinner, label: t('common.draw') },
                    { winner: 'team2' as MatchWinner, label: m.team2_player_ids.map(nameOf).join(' & ') },
                  ]"
                  :key="choice.winner"
                  type="button"
                  :disabled="savingFix"
                  class="tap rounded-full border px-3 text-sm font-semibold disabled:opacity-50"
                  :class="
                    m.winner === choice.winner
                      ? 'border-brand-pink bg-brand-pink/15 text-brand-pink'
                      : 'border-white/15 text-white/70 hover:border-white/40 hover:text-white'
                  "
                  @click="fixResult(m, choice.winner)"
                >
                  {{ choice.winner === 'draw' ? choice.label : `${choice.label} ${t('matchRecord.wins')}` }}
                  <span v-if="m.winner === choice.winner" class="ml-1 text-xs font-normal">
                    ({{ t('matchmaking.currentResult') }})
                  </span>
                </button>
              </div>
              <button
                v-if="flagsOf(m.id).length"
                type="button"
                :disabled="savingFix"
                class="tap mt-2 w-full rounded-full border border-white/15 px-3 text-xs text-white/70 hover:border-white/40 disabled:opacity-50"
                @click="dismissFlags(m)"
              >
                {{ t('matchmaking.dismissFlags') }}
              </button>
              <p v-if="savingFix" class="mt-2 text-xs text-white/50">{{ t('common.saving') }}</p>
              <p v-if="fixError" class="mt-2 text-xs text-status-error">{{ fixError }}</p>
            </div>
          </li>
        </ul>
      </section>

      <section class="mt-8">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold text-white/70">
            {{ t('matchmaking.lockedPairs') }} ({{ queue.locked_pairs.length }})
          </h2>
          <button
            v-if="!lockingPair"
            class="tap rounded-full border border-brand-pink/40 px-3 text-xs text-brand-pink hover:bg-brand-pink hover:text-brand-black"
            @click="startLockPair"
          >
            {{ t('matchmaking.lockPair') }}
          </button>
        </div>

        <div v-if="lockingPair" class="hud-panel mt-2 border border-brand-pink/20 bg-brand-surface px-4 py-3">
          <div class="grid grid-cols-2 gap-3 text-xs">
            <select v-model="lockDraft.a" class="w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1">
              <option value="" disabled>{{ t('matchmaking.pickPlayer') }}</option>
              <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
            <select v-model="lockDraft.b" class="w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1">
              <option value="" disabled>{{ t('matchmaking.pickPlayer') }}</option>
              <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </div>
          <p v-if="lockDraft.a && lockDraft.a === lockDraft.b" class="mt-2 text-xs text-status-error">
            {{ t('matchmaking.duplicatePlayer') }}
          </p>
          <div class="mt-3 flex gap-2">
            <button
              :disabled="lockConfirming || !lockDraftIsValid()"
              class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50"
              @click="confirmLockPair"
            >
              {{ lockConfirming ? '...' : t('matchmaking.confirm') }}
            </button>
            <button class="text-xs text-white/50" @click="cancelLockPair">{{ t('common.cancel') }}</button>
          </div>
        </div>

        <p v-if="lockError" class="mt-2 text-xs text-status-error">{{ lockError }}</p>

        <ul class="mt-2 flex flex-wrap gap-2">
          <li
            v-for="lp in queue.locked_pairs"
            :key="lp.id"
            class="flex items-center gap-2 rounded-full border border-brand-pink/25 bg-brand-surface px-3 py-1.5 text-sm"
          >
            {{ nameOf(lp.player_a_id) }} &amp; {{ nameOf(lp.player_b_id) }}
            <button
              :disabled="unlockingId === lp.id"
              class="text-xs text-white/50 hover:text-status-error disabled:opacity-50"
              @click="unlockPair(lp.id)"
            >
              {{ unlockingId === lp.id ? '...' : t('matchmaking.unlock') }}
            </button>
          </li>
          <li v-if="queue.locked_pairs.length === 0" class="text-sm text-white/40">
            {{ t('matchmaking.noLockedPairs') }}
          </li>
        </ul>
      </section>

      <section class="mt-8">
        <div class="flex items-center justify-between">
          <h2 class="text-sm font-semibold text-white/70">{{ t('matchmaking.nextSuggestion') }}</h2>
          <button
            v-if="!creatingCustom"
            class="tap rounded-full border border-brand-pink/40 px-3 text-xs text-brand-pink hover:bg-brand-pink hover:text-brand-black"
            @click="startCustomMatch"
          >
            {{ t('matchmaking.createCustom') }}
          </button>
        </div>
        <p class="mt-1 text-xs text-white/40">{{ t('matchmaking.confirmGoesToQueueHint') }}</p>

        <div v-if="creatingCustom" class="hud-panel mt-2 border border-brand-pink/20 bg-brand-surface px-4 py-3">
          <div class="grid grid-cols-2 gap-3 text-xs">
            <div>
              <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 1</p>
              <select
                v-for="(_, i) in customDraft.team1"
                :key="'c1-' + i"
                v-model="customDraft.team1[i]"
                class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
              >
                <option value="" disabled>{{ t('matchmaking.pickPlayer') }}</option>
                <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
              </select>
            </div>
            <div>
              <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 2</p>
              <select
                v-for="(_, i) in customDraft.team2"
                :key="'c2-' + i"
                v-model="customDraft.team2[i]"
                class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
              >
                <option value="" disabled>{{ t('matchmaking.pickPlayer') }}</option>
                <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
              </select>
            </div>
          </div>
          <input
            v-model="customDraft.court"
            :placeholder="t('matchmaking.courtPlaceholder')"
            class="mt-2 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1 text-xs"
          />
          <p v-if="customHasDuplicate()" class="mt-2 text-xs text-status-error">
            {{ t('matchmaking.duplicatePlayer') }}
          </p>
          <div class="mt-3 flex gap-2">
            <button
              :disabled="customConfirming || !customIsComplete() || customHasDuplicate()"
              class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50"
              @click="confirmCustomMatch"
            >
              {{ customConfirming ? '...' : t('matchmaking.confirm') }}
            </button>
            <button class="text-xs text-white/50" @click="cancelCustomMatch">{{ t('common.cancel') }}</button>
          </div>
        </div>

        <ul class="mt-2 space-y-2">
          <li
            v-for="s in queue.suggestions"
            :key="s.group_no"
            class="hud-hover hud-panel border border-brand-pink/20 bg-brand-surface px-4 py-3"
          >
            <div v-if="editingGroup !== s.group_no">
              <div class="flex items-center justify-between gap-3">
                <div class="flex flex-1 flex-col items-center gap-1.5">
                  <div class="flex gap-2">
                    <button
                      v-for="pid in s.team1_player_ids"
                      :key="pid"
                      type="button"
                      class="swap-pick"
                      :class="{ picked: swapSel === pid, target: !!swapSel && swapSel !== pid }"
                      :aria-pressed="swapSel === pid"
                      :aria-label="nameOf(pid)" :disabled="!swapSel"
                      @click="pickSwap(pid)"
                    >
                      <LineBadge :linked="lineLinks.isLinked(pid)" size="md">
                        <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                      </LineBadge>
                    </button>
                  </div>
                  <span class="text-center text-sm text-white/80"><TeamNames :ids="s.team1_player_ids" :name-of="nameOf" /></span>
                </div>
                <span class="text-xs text-white/40">VS</span>
                <div class="flex flex-1 flex-col items-center gap-1.5">
                  <div class="flex gap-2">
                    <button
                      v-for="pid in s.team2_player_ids"
                      :key="pid"
                      type="button"
                      class="swap-pick"
                      :class="{ picked: swapSel === pid, target: !!swapSel && swapSel !== pid }"
                      :aria-pressed="swapSel === pid"
                      :aria-label="nameOf(pid)" :disabled="!swapSel"
                      @click="pickSwap(pid)"
                    >
                      <LineBadge :linked="lineLinks.isLinked(pid)" size="md">
                        <PlayerAvatar :name="nameOf(pid)" :avatar-url="avatarOf(pid)" size="md" />
                      </LineBadge>
                    </button>
                  </div>
                  <span class="text-center text-sm text-white/80"><TeamNames :ids="s.team2_player_ids" :name-of="nameOf" /></span>
                </div>
              </div>
              <EloGauge
                v-if="gaugeOf(s.team1_player_ids, s.team2_player_ids)"
                class="mt-3"
                :elo1="gaugeOf(s.team1_player_ids, s.team2_player_ids)!.a"
                :elo2="gaugeOf(s.team1_player_ids, s.team2_player_ids)!.b"
              />
              <ul v-if="repeatsOf(s.team1_player_ids, s.team2_player_ids).length" class="repeats mt-2">
                <li v-for="r in repeatsOf(s.team1_player_ids, s.team2_player_ids)" :key="r.key" :class="{ hot: r.hot }">{{ r.text }}</li>
              </ul>
              <div class="mt-2 flex items-center justify-center gap-2">
                <button
                  class="tap rounded-full border border-white/20 px-3 text-xs text-white/60 hover:border-brand-pink hover:text-brand-pink"
                  @click="startEdit(s)"
                >
                  {{ t('matchmaking.editPair') }}
                </button>
                <button
                  :disabled="confirming === s.group_no"
                  class="tap rounded-full border border-brand-pink px-3 text-xs text-brand-pink hover:bg-brand-pink hover:text-brand-black disabled:opacity-50"
                  @click="confirmSuggestion(s.group_no)"
                >
                  {{ confirming === s.group_no ? '...' : t('matchmaking.confirm') }}
                </button>
              </div>
            </div>

            <div v-else class="space-y-3">
              <div class="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 1</p>
                  <select
                    v-for="(_, i) in draftByGroup[s.group_no]?.team1 ?? []"
                    :key="'t1-' + i"
                    v-model="draftByGroup[s.group_no].team1[i]"
                    class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
                  >
                    <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
                  </select>
                </div>
                <div>
                  <p class="mb-1 text-white/40">{{ t('matchmaking.team') }} 2</p>
                  <select
                    v-for="(_, i) in draftByGroup[s.group_no]?.team2 ?? []"
                    :key="'t2-' + i"
                    v-model="draftByGroup[s.group_no].team2[i]"
                    class="mb-1 w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1"
                  >
                    <option v-for="p in availablePool()" :key="p.id" :value="p.id">{{ p.name }}</option>
                  </select>
                </div>
              </div>
              <input
                v-model="draftByGroup[s.group_no].court"
                :placeholder="t('matchmaking.courtPlaceholder')"
                class="w-full rounded border border-brand-pink/25 bg-brand-black px-2 py-1 text-xs"
              />
              <ul v-if="draftByGroup[s.group_no] && repeatsOf(draftByGroup[s.group_no].team1, draftByGroup[s.group_no].team2).length" class="repeats">
                <li
                  v-for="r in repeatsOf(draftByGroup[s.group_no].team1, draftByGroup[s.group_no].team2)"
                  :key="r.key"
                  :class="{ hot: r.hot }"
                >
                  {{ r.text }}
                </li>
              </ul>
              <p v-if="draftHasDuplicate(s.group_no)" class="text-xs text-status-error">
                {{ t('matchmaking.duplicatePlayer') }}
              </p>
              <div class="flex gap-2">
                <button
                  :disabled="confirming === s.group_no || draftHasDuplicate(s.group_no)"
                  class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50"
                  @click="confirmSuggestion(s.group_no)"
                >
                  {{ confirming === s.group_no ? '...' : t('matchmaking.confirmEdited') }}
                </button>
                <button class="text-xs text-white/50" @click="cancelEdit(s.group_no)">{{ t('common.cancel') }}</button>
              </div>
            </div>
          </li>
          <li v-if="queue.suggestions.length === 0" class="text-sm text-white/40">
            {{ noSuggestionsReason }}
          </li>
        </ul>
      </section>

      <section v-if="queue.paused?.length" class="mt-8" aria-labelledby="resting-title">
        <h2 id="resting-title" class="rest-title text-sm font-semibold">☕ {{ t('matchmaking.resting') }} ({{ queue.paused.length }})</h2>
        <p class="mt-1 text-xs text-white/45">{{ t('matchmaking.restingHint') }}</p>
        <ul class="mt-2 space-y-2">
          <li v-for="r in queue.paused" :key="r.player_id" class="rest-card">
            <span class="rest-av">
              <PlayerAvatar :name="nameOf(r.player_id)" :avatar-url="avatarOf(r.player_id)" size="sm" />
              <span class="cup" aria-hidden="true">☕</span>
            </span>
            <span class="min-w-0 flex-1">
              <b class="block truncate font-medium">{{ nameOf(r.player_id) }}</b>
              <small class="text-xs text-white/50">
                {{ restMinutes(r.paused_at) < 1 ? t('matchmaking.restingJust') : t('matchmaking.restingFor', { n: restMinutes(r.paused_at) }) }}
              </small>
            </span>
            <button
              type="button"
              class="tap shrink-0 rounded-full bg-brand-pink px-4 text-sm font-semibold text-brand-black disabled:opacity-50"
              :disabled="pauseBusy === r.player_id"
              @click="setResting(r.player_id, false)"
            >
              ▶ {{ t('matchmaking.resume') }}
            </button>
          </li>
        </ul>
      </section>

      <p v-if="pauseError" role="alert" class="mt-3 text-sm text-status-error">{{ pauseError }}</p>

      <section class="mt-8">
        <h2 class="text-sm font-semibold text-white/70">{{ t('matchmaking.inQueue') }} ({{ queue.waiting.length }})</h2>
        <ul class="mt-2 flex flex-wrap gap-2">
          <li
            v-for="w in queue.waiting"
            :key="w.player_id"
            class="flex items-center gap-2 rounded-full border border-brand-pink/25 bg-brand-surface px-3 py-1.5 text-sm"
          >
            <button
              type="button"
              class="swap-chip"
              :class="{ target: !!swapSel }"
              :disabled="!swapSel"
              :aria-label="nameOf(w.player_id)"
              @click="pickSwap(w.player_id)"
            >
              <LineBadge :linked="lineLinks.isLinked(w.player_id)">
                <PlayerAvatar :name="nameOf(w.player_id)" :avatar-url="avatarOf(w.player_id)" size="sm" />
              </LineBadge>
              {{ nameOf(w.player_id) }}
            </button>
            <CreditCardMark :player-id="w.player_id" />
            <span class="text-xs text-white/40">~{{ Math.round(w.estimated_wait_minutes) }} {{ t('matches.minutes') }}</span>
            <button
              type="button"
              class="pause-btn"
              :aria-label="t('matchmaking.pauseAria', { name: nameOf(w.player_id) })"
              :title="t('matchmaking.pauseAria', { name: nameOf(w.player_id) })"
              :disabled="pauseBusy === w.player_id"
              @click="setResting(w.player_id, true)"
            >
              <svg viewBox="0 0 24 24" width="14" height="14" fill="currentColor" aria-hidden="true"><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></svg>
            </button>
          </li>
        </ul>
      </section>
    </template>

    <p v-else class="mt-8 text-white/50">{{ t('common.loading') }}</p>

    <div v-if="lastSwap" class="swap-toast" role="status">
      <span>{{ t('matchmaking.swapDone', { a: nameOf(lastSwap[0]), b: nameOf(lastSwap[1]) }) }}</span>
      <button type="button" class="font-semibold text-[#ffcf4d]" :disabled="swapping" @click="undoSwap">{{ t('matchmaking.swapUndo') }}</button>
    </div>
  </main>
</template>

<style scoped>
.bot-tag {
  display: inline-flex;
  align-items: center;
  border-radius: 99px;
  padding: 1px 8px;
  font-size: 11px;
  line-height: 1.6;
  background: rgba(140, 160, 255, 0.12);
  border: 1px solid rgba(160, 175, 255, 0.45);
  color: #b8c3ff;
}
.long-tag {
  color: #ffc85a;
  font-weight: 600;
}
.line-tag,
.flag-tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border-radius: 99px;
  padding: 1px 8px;
  font-size: 11px;
  line-height: 1.6;
}
.line-tag {
  background: rgba(127, 240, 180, 0.1);
  border: 1px solid rgba(127, 240, 180, 0.35);
  color: #7ff0b4;
}
.flag-tag {
  background: rgba(255, 92, 122, 0.12);
  border: 1px solid rgba(255, 92, 122, 0.45);
  color: #ff8fa3;
}
/* swapping: the picked player glows gold; who it can go to rings faintly */
.swap-pick {
  border-radius: 999px;
  transition:
    box-shadow 0.15s,
    transform 0.15s;
}
.swap-pick:disabled {
  cursor: default;
}
.swap-pick.picked {
  box-shadow: 0 0 0 3px #ffcf4d, 0 0 16px rgb(255 207 77 / 0.6);
  transform: scale(1.08);
}
.swap-pick.target,
.swap-chip.target {
  box-shadow: 0 0 0 2px rgb(255 207 77 / 0.45);
}
.swap-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border-radius: 999px;
}
.swap-chip:disabled {
  cursor: default;
}
.swap-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 6px;
  padding: 8px 12px;
  border-radius: 12px;
  font-size: 12px;
  color: #ffe7a6;
  background: rgb(255 207 77 / 0.1);
  border: 1px solid rgb(255 207 77 / 0.35);
}
.move-btn {
  display: grid;
  place-items: center;
  width: 36px;
  min-height: 36px;
  border-radius: 999px;
  font-size: 12px;
  color: rgb(255 255 255 / 0.7);
  border: 1px solid rgb(255 255 255 / 0.2);
}
.move-btn:disabled {
  opacity: 0.3;
}
.swap-toast {
  position: fixed;
  left: 50%;
  bottom: calc(96px + env(safe-area-inset-bottom));
  z-index: 60;
  display: flex;
  align-items: center;
  gap: 14px;
  translate: -50% 0;
  padding: 10px 16px;
  border-radius: 14px;
  font-size: 13px;
  white-space: nowrap;
  background: #26181f;
  border: 1px solid rgb(255 207 77 / 0.35);
  box-shadow: 0 10px 30px rgb(0 0 0 / 0.5);
}
/* resting is light blue, apart from the pink of playing */
.pause-btn {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  margin-right: -6px;
  border-radius: 50%;
  color: #7fd3ff;
  background: rgb(127 211 255 / 0.1);
  border: 1px solid rgb(127 211 255 / 0.35);
}
.pause-btn:disabled {
  opacity: 0.5;
}
.rest-title {
  color: #7fd3ff;
}
.rest-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 16px;
  border: 1px dashed rgb(127 211 255 / 0.35);
  background: linear-gradient(90deg, rgb(127 211 255 / 0.08), transparent);
}
.rest-av {
  position: relative;
  filter: grayscale(0.6);
  opacity: 0.8;
}
.rest-av .cup {
  position: absolute;
  right: -6px;
  bottom: -6px;
  font-size: 13px;
}
.repeats {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 4px 6px;
  font-size: 11px;
}
.repeats li {
  border-radius: 999px;
  padding: 2px 8px;
  color: #ffd98a;
  background: rgb(255 196 77 / 0.12);
  border: 1px solid rgb(255 196 77 / 0.3);
}
.repeats li::before {
  content: '↻ ';
}
.repeats li.hot {
  color: #ffb3b3;
  background: rgb(255 92 92 / 0.14);
  border-color: rgb(255 92 92 / 0.4);
}
</style>
