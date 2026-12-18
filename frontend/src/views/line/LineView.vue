<script setup lang="ts">
/**
 * What the club's LINE Official Account opens (a LIFF app): the member is
 * signed in by LINE, and links that LINE account to their name in the club.
 *
 * They pick a name; an admin confirms it at the court (ManageMembersView's
 * LineLinkPanel). Until then nothing is linked, so nobody can claim someone
 * else. Once linked, this page is where check-in and bills will live.
 *
 * Who they are comes from LINE, never from the page: the ID token LIFF
 * gives is checked by our backend with LINE before it believes it.
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import * as lineApi from '@/api/line'
import type { LineCheckinState, LineStatus, LineTonight, LinkOption } from '@/api/line'
import { apiErrorMessage } from '@/api/errors'
import { closeLiff, liffCanScan, liffIdToken, liffScanCheckinCode, liffSignInAgain, liffSignedIn } from '@/composables/useLiff'
import { ApiError } from '@/api/client'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'
import TierMascot from '@/components/players/TierMascot.vue'
import LineJoinForm from '@/components/line/LineJoinForm.vue'
import LineCheckin from '@/components/line/LineCheckin.vue'
import LineGpsCheckin from '@/components/line/LineGpsCheckin.vue'
import LineCheckout from '@/components/line/LineCheckout.vue'
import LineBills from '@/components/line/LineBills.vue'
import LineCredit from '@/components/line/LineCredit.vue'
import LineBadges from '@/components/line/LineBadges.vue'
import LinePass from '@/components/line/LinePass.vue'
import LineLicense from '@/components/line/LineLicense.vue'
import LineTournament from '@/components/line/LineTournament.vue'
import LineMatchCard from '@/components/line/LineMatchCard.vue'
import LineBadgeCelebrate from '@/components/line/LineBadgeCelebrate.vue'
import LineCardCelebrate from '@/components/line/LineCardCelebrate.vue'
import PlayerShopOrders from '@/components/shop/PlayerShopOrders.vue'
import CreditCardMark from '@/components/credit/CreditCardMark.vue'
import { usePassStylesStore } from '@/stores/passStyles'
import { CARD_NAME } from '@/utils/courtId'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const passStyles = usePassStylesStore()
// the face of a pass card they wear, for their NIDDEAW LICENSE's edge
void passStyles.load()

type Phase = 'loading' | 'off' | 'error' | 'ready'
const phase = ref<Phase>('loading')
const problem = ref('')
const token = ref('')
const me = ref<LineStatus | null>(null)
const options = ref<LinkOption[]>([])
const query = ref('')
const wantPack = ref('')
// The pass page's tab to open on: "night" from checking out.
const passTab = ref<'perks' | 'night' | undefined>(undefined)
function openNight(): void {
  passTab.value = 'night'
  void go('pass')
}
const picked = ref<string | null>(null)
const sending = ref(false)
const actionError = ref('')
// The sign-up form is open. The OA's "สมัครสมาชิก" button opens
// /line/register (the LIFF URL with /register on the end), straight to it.
const joining = ref(false)
const joinWarning = ref('')
// Tonight's QR, scanned: /line/checkin?c=<code> (or LINE's own scanner,
// from the linked card). Shown over everything else until they close it.
const checkin = ref<LineCheckinState | null>(null)
const checkinCode = ref('')
const canScan = ref(false)
// Checking in by where the phone is: the OA menu's "เช็คอิน" opens
// /line/checkin with no code, which goes straight to it for a linked member.
const gpsCheckin = ref(false)
// A linked member's other screens: tonight's checkout and their bills
// (/line/checkout, /line/bills — the OA menu's "เช็คเอาท์ จ่ายเงิน").
type Screen = 'home' | 'checkout' | 'bills' | 'credit' | 'badges' | 'pass' | 'tournament' | 'license'
const screen = ref<Screen>('home')
const tonight = ref<LineTonight | null>(null)
const badgeCount = ref(0)
// the new-card celebration waits for the medals' to finish
const badgesDone = ref(false)

async function start(): Promise<void> {
  phase.value = 'loading'
  try {
    const config = await lineApi.getLineConfig()
    if (!config.enabled || !config.liff_id) {
      phase.value = 'off'
      return
    }
    const idToken = await liffIdToken(config.liff_id)
    if (!idToken) return // LINE is taking them to log in; the page comes back
    let status: LineStatus
    try {
      status = await lineApi.startLineSession(idToken)
    } catch (e) {
      if (e instanceof ApiError && e.status === 401 && liffSignInAgain()) return
      throw e
    }
    liffSignedIn()
    canScan.value = liffCanScan()
    token.value = status.token ?? ''
    if (status.token) lineApi.rememberLineToken(status.token)
    // /line/shop (the OA menu's shop button): only here to learn who this
    // is, then on to the shop, where a linked member's checkout skips "who".
    if (route.params.section === 'shop') {
      void router.replace('/shop')
      return
    }
    me.value = status
    if (!status.player) await loadOptions()
    joining.value = route.params.section === 'register' && !status.player && !status.pending && !status.application
    const code = typeof route.query.c === 'string' ? route.query.c : ''
    if (route.params.section === 'checkin' && code) await openCheckin(code)
    else if (route.params.section === 'checkin' && status.player) gpsCheckin.value = true
    // /line/profile (the OA menu's profile button) is this page: their LINE
    // card, with checkout, bills, credit and badges.
    if (route.params.section === 'profile') void router.replace('/line')
    // The home page's package chips open /line/credit?pack=<id>: that pack
    // starts picked. Read before go() replaces the address.
    if (typeof route.query.pack === 'string') wantPack.value = route.query.pack
    if (status.player && (route.params.section === 'checkout' || route.params.section === 'bills' || route.params.section === 'credit' || route.params.section === 'badges' || route.params.section === 'pass' || route.params.section === 'tournament' || route.params.section === 'license')) {
      await go(route.params.section)
    }
    phase.value = 'ready'
  } catch (e) {
    problem.value = apiErrorMessage(e, t('line.startFailed'))
    phase.value = 'error'
  }
}

async function loadOptions(): Promise<void> {
  options.value = await lineApi.getLinkOptions(token.value)
}

const shown = computed(() => {
  const q = query.value.trim().toLowerCase()
  const list = q
    ? options.value.filter((o) => o.nickname.toLowerCase().includes(q) || o.member_code.toLowerCase().includes(q))
    : options.value
  return list.slice(0, 60)
})
const pickedOption = computed(() => options.value.find((o) => o.id === picked.value) ?? null)

async function confirm(): Promise<void> {
  if (!pickedOption.value || sending.value) return
  sending.value = true
  actionError.value = ''
  try {
    me.value = await lineApi.requestLink(token.value, pickedOption.value.id)
  } catch (e) {
    actionError.value = apiErrorMessage(e, t('line.pickFailed'))
    await loadOptions()
  } finally {
    sending.value = false
  }
}

async function pickAgain(): Promise<void> {
  sending.value = true
  try {
    me.value = await lineApi.cancelLink(token.value)
    picked.value = null
    query.value = ''
    await loadOptions()
  } catch (e) {
    actionError.value = apiErrorMessage(e, t('line.pickFailed'))
  } finally {
    sending.value = false
  }
}

function onSent(status: LineStatus, warning: string): void {
  me.value = status
  joinWarning.value = warning
  joining.value = false
}

async function withdrawJoin(): Promise<void> {
  sending.value = true
  actionError.value = ''
  try {
    me.value = await lineApi.cancelJoin(token.value)
    joinWarning.value = ''
  } catch (e) {
    actionError.value = apiErrorMessage(e, t('line.pickFailed'))
  } finally {
    sending.value = false
  }
}

async function openCheckin(code: string): Promise<void> {
  checkinCode.value = code
  checkin.value = await lineApi.getCheckin(token.value, code)
}

async function scan(): Promise<void> {
  actionError.value = ''
  try {
    const code = await liffScanCheckinCode()
    if (!code) {
      actionError.value = t('lineCheckin.notOurQr')
      checkin.value = null
      return
    }
    void router.replace({ path: '/line/checkin', query: { c: code } })
    await openCheckin(code)
  } catch (e) {
    actionError.value = apiErrorMessage(e, t('lineCheckin.scanFailed'))
  }
}

async function go(next: Screen): Promise<void> {
  actionError.value = ''
  try {
    if (next === 'checkout') tonight.value = await lineApi.getTonight(token.value)
  } catch (e) {
    // Stay where they are and say why, rather than a button that does nothing.
    actionError.value = apiErrorMessage(e, t('lineCheckout.loadFailed'))
    if (phase.value === 'ready') return
    next = 'home'
  }
  screen.value = next
  void router.replace(next === 'home' ? '/line' : `/line/${next}`)
}

function openGps(): void {
  actionError.value = ''
  gpsCheckin.value = true
  void router.replace('/line/checkin')
}

function gpsToScan(): void {
  gpsCheckin.value = false
  void router.replace('/line')
  void scan()
}

function leaveGps(): void {
  gpsCheckin.value = false
  void router.replace('/line')
  void closeLiff()
}

function leaveCheckin(next: 'link' | 'join' | 'done'): void {
  checkin.value = null
  joining.value = next === 'join'
  void router.replace('/line')
  if (next === 'done') void closeLiff()
}

onMounted(start)

// While a link request or a sign-up waits for the admin, look again every
// few seconds (and as soon as the page is shown again), so the member lands
// on their home screen the moment they're accepted, without reopening LINE.
// A refusal puts them back at the picker.
const WAIT_MS = 5000
const justLinked = ref(false)
let waitTimer: ReturnType<typeof setInterval> | null = null
const waiting = computed(
  () => phase.value === 'ready' && !joining.value && !!me.value && !me.value.player && !!(me.value.pending || me.value.application),
)
async function checkWaiting(): Promise<void> {
  if (!waiting.value || document.visibilityState === 'hidden') return
  try {
    const now = await lineApi.getLineMe(token.value)
    if (!waiting.value) return
    if (now.player) {
      me.value = now
      justLinked.value = true
      screen.value = 'home'
      void router.replace('/line')
    } else if (!now.pending && !now.application) {
      me.value = now
      await loadOptions()
    }
  } catch {
    // offline for a moment: the next look will tell
  }
}
function onVisible(): void {
  if (document.visibilityState === 'visible') void checkWaiting()
}
watch(
  waiting,
  (on) => {
    if (on && waitTimer === null) waitTimer = setInterval(() => void checkWaiting(), WAIT_MS)
    if (!on && waitTimer !== null) {
      clearInterval(waitTimer)
      waitTimer = null
    }
  },
  { immediate: true },
)
document.addEventListener('visibilitychange', onVisible)
onUnmounted(() => {
  if (waitTimer !== null) clearInterval(waitTimer)
  document.removeEventListener('visibilitychange', onVisible)
})
</script>

<template>
  <main class="no-enter-fx home-world min-h-dvh">
    <div class="mx-auto flex min-h-dvh max-w-md flex-col gap-4 px-4 pt-5 pb-[calc(20px+env(safe-area-inset-bottom,0px))]">
      <div class="flex items-center gap-2.5">
        <img src="/pwa-icons/pwa-64x64.png" alt="" width="36" height="36" class="h-9 w-9 rounded-full" />
        <span class="font-display text-lg font-bold">นิดเดียว<span class="text-brand-pink">BMT</span></span>
      </div>

      <!-- starting -->
      <div v-if="phase === 'loading'" class="world-card flex flex-1 items-center justify-center p-8 text-white/65" role="status">
        {{ t('line.starting') }}
      </div>

      <!-- LINE not set up on the server yet -->
      <div v-else-if="phase === 'off'" class="world-card p-6 text-center">
        <img src="/hero/cat-color.webp" alt="" width="120" height="120" class="mx-auto h-28 w-28 object-contain" />
        <h1 class="world-title mt-3 text-xl">{{ t('line.offTitle') }}</h1>
        <p class="mt-2 text-sm text-white/70">{{ t('line.offBody') }}</p>
      </div>

      <div v-else-if="phase === 'error'" class="world-card p-6 text-center">
        <h1 class="world-title text-xl">{{ t('line.errorTitle') }}</h1>
        <p class="mt-2 text-sm text-white/70" role="alert">{{ problem }}</p>
        <button type="button" class="glass-pill mx-auto mt-4" @click="start">{{ t('line.retry') }}</button>
      </div>

      <template v-else-if="me">
        <div class="flex items-center gap-3 rounded-2xl border border-[#06c755]/40 bg-[#06c755]/10 p-3">
          <span class="ring-line shrink-0 rounded-full">
            <PlayerAvatar :name="me.line_name" :avatar-url="me.line_picture" size="md" round />
          </span>
          <span class="min-w-0">
            <span class="block text-xs text-white/65">{{ t('line.signedInAs') }}</span>
            <span class="block truncate font-medium">{{ me.line_name }}</span>
          </span>
        </div>

        <!-- tonight's QR, scanned -->
        <LineCheckin
          v-if="checkin"
          :key="checkinCode"
          :token="token"
          :code="checkinCode"
          :initial="checkin"
          :waiting="!!(me.pending || me.application)"
          :can-scan="canScan"
          @link="leaveCheckin('link')"
          @join="leaveCheckin('join')"
          @scan="scan"
          @done="leaveCheckin('done')"
        />

        <!-- checking in by where the phone is -->
        <LineGpsCheckin v-else-if="gpsCheckin && me.player" :token="token" :can-scan="canScan" @scan="gpsToScan" @done="leaveGps" />

        <template v-else-if="me.player && screen === 'checkout' && tonight">
          <button type="button" class="-mb-2 flex min-h-11 w-fit items-center gap-1 text-sm text-white/70" @click="go('home')">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6" /></svg>
            {{ t('lineCheckout.back') }}
          </button>
          <LineCheckout :token="token" :initial="tonight" @bills="go('bills')" @credit="go('credit')" @night="openNight" />
        </template>
        <LineBills v-else-if="me.player && screen === 'bills'" :token="token" @back="go('home')" @credit="go('credit')" />

        <LineCredit v-else-if="me.player && screen === 'credit'" :token="token" :pack="wantPack" @back="go('home')" />

        <LineBadges v-else-if="me.player && screen === 'badges'" :token="token" @back="go('home')" />

        <LinePass
          v-else-if="me.player && screen === 'pass'"
          :token="token"
          :name="me.player.nickname"
          :avatar-url="me.player.avatar_url"
          :tier="me.player.elo_level"
          :code="me.player.member_code"
          :tab="passTab"
          @back="go('home')" @credit="go('credit')" />

        <LineTournament v-else-if="me.player && screen === 'tournament'" :token="token" @back="go('home')" />

        <LineLicense
          v-else-if="me.player && screen === 'license'"
          :token="token"
          :name="me.player.nickname"
          :avatar-url="me.player.avatar_url"
          :skin="passStyles.cardOf(me.player.id) ?? 'member'"
          @back="go('home')" />

        <!-- linked: who they are, and what's coming -->
        <section v-else-if="me.player" class="world-card flex flex-col items-center gap-3 p-6 text-center">
          <!-- on court: record the result from here; nothing when they aren't -->
          <LineMatchCard :token="token" class="mb-2" />
          <p v-if="justLinked" class="linked-now" role="status">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
            {{ t('line.linkedNow') }}
          </p>
          <p class="world-eyebrow mb-2">LINKED</p>
          <PlayerAvatar :player-id="me.player.id" :name="me.player.nickname" :avatar-url="me.player.avatar_url" size="lg" round />
          <h1 class="world-title flex items-center gap-2 text-2xl">{{ me.player.nickname }}<CreditCardMark :player-id="me.player.id" size="md" /></h1>
          <span class="inline-flex items-center gap-1.5 text-sm text-white/70">
            <TierMascot :tier="me.player.elo_level" :size="22" :interactive="false" />
            {{ me.player.member_code }}
          </span>
          <p class="text-sm text-white/70">{{ canScan ? t('line.linkedBodyScan') : t('line.linkedBody') }}</p>
          <button type="button" class="gps-cta flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl font-display text-base font-bold" @click="openGps">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5Z" /></svg>
            {{ t('checkinGps.open') }}
          </button>
          <button v-if="canScan" type="button" class="scan-cta flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl font-display text-base font-bold" @click="scan">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M4 12h16" /></svg>
            {{ t('lineCheckin.scan') }}
          </button>
          <div class="grid w-full grid-cols-2 gap-2">
            <button type="button" class="glass-pill justify-center" @click="go('checkout')">{{ t('lineCheckout.open') }}</button>
            <button type="button" class="glass-pill justify-center" @click="go('bills')">{{ t('lineCheckout.myBills') }}</button>
            <button type="button" class="credit-pill col-span-full justify-center" @click="go('credit')">
              <span class="coin-dot" aria-hidden="true">฿</span>{{ t('lineCredit.open') }}<CreditCardMark :player-id="me.player.id" class="ml-1" />
            </button>
            <button type="button" class="pass-pill col-span-full justify-center" @click="go('pass')">✦ Niddeaw Pass</button>
            <button type="button" class="license-pill col-span-full justify-center gap-2" @click="go('license')">
              <b>{{ CARD_NAME[0] }} <i>{{ CARD_NAME[1] }}</i></b><span class="text-white/60">· {{ t('courtId.open') }}</span>
            </button>
            <button type="button" class="glass-pill col-span-full justify-center gap-2" @click="go('tournament')">{{ t('cup.line.open') }}</button>
            <button type="button" class="glass-pill col-span-full justify-center gap-2" @click="go('badges')">
              <img src="/badges/fire_10.webp" alt="" width="64" height="64" class="h-7 w-7 object-contain" />
              {{ t('quests.mine') }}<span v-if="badgeCount" class="text-[#f2c14e]">· {{ badgeCount }}</span>
            </button>
          </div>
          <p v-if="actionError" class="text-sm text-status-error" role="alert">{{ actionError }}</p>
          <RouterLink :to="`/members/${me.player.id}`" class="glass-pill">{{ t('line.myProfile') }}</RouterLink>
          <!-- what they bought in the shop and where each order stands; nothing when they never have -->
          <PlayerShopOrders :player-id="me.player.id" class="!mt-2 w-full text-left" />
          <LineBadgeCelebrate :token="token" @count="badgeCount = $event" @done="badgesDone = true" />
          <LineCardCelebrate v-if="badgesDone" :token="token" :name="me.player.nickname" />
        </section>

        <!-- signing up: not in the club yet -->
        <LineJoinForm
          v-else-if="joining"
          :token="token"
          :line-name="me.line_name"
          :line-picture="me.line_picture"
          :application="me.application"
          :members="options"
          @sent="onSent"
          @back="joining = false"
        />

        <!-- signed up, waiting for the admin -->
        <section v-else-if="me.application" class="flex flex-1 flex-col items-center gap-3 text-center">
          <span class="sent-ring mt-2 rounded-full">
            <PlayerAvatar :name="me.application.nickname" :avatar-url="me.application.photo_url" size="xl" round />
          </span>
          <h1 class="world-title text-2xl">{{ t('lineJoin.sentTitle') }}</h1>
          <p class="text-white/80">
            <b class="font-display font-bold text-[#ff9fd6]">{{ me.application.nickname }}</b>
            <template v-if="me.application.dominant_hand">
              · {{ me.application.dominant_hand === 'left' ? t('lineJoin.leftHanded') : t('lineJoin.rightHanded') }}
            </template>
          </p>
          <p v-if="joinWarning" class="text-sm text-[#ffd34d]" role="alert">{{ joinWarning }}</p>
          <ul class="world-card w-full space-y-2 p-4 text-left text-sm">
            <li><span class="text-[#ffd34d]">●</span> {{ t('lineJoin.sentWait') }}</li>
            <li><span class="text-white/40">●</span> {{ t('lineJoin.sentMeanwhile') }}</li>
          </ul>
          <p v-if="actionError" class="text-sm text-status-error" role="alert">{{ actionError }}</p>
          <div class="mt-auto flex w-full flex-col gap-2">
            <button type="button" class="glass-pill w-full justify-center" :disabled="sending" @click="joining = true">
              {{ t('lineJoin.edit') }}
            </button>
            <button type="button" class="min-h-11 text-sm text-white/60" :disabled="sending" @click="withdrawJoin">
              {{ t('lineJoin.withdraw') }}
            </button>
          </div>
        </section>

        <!-- picked, waiting for the admin -->
        <section v-else-if="me.pending" class="flex flex-1 flex-col items-center gap-3 text-center">
          <img src="/hero/cat-color.webp" alt="" width="140" height="140" class="h-32 w-32 object-contain drop-shadow-[0_14px_18px_rgb(234_76_164/0.45)]" />
          <h1 class="world-title text-2xl">{{ t('line.sentTitle') }}</h1>
          <p class="text-white/80">
            {{ t('line.sentFor') }}
            <b class="font-medium text-[#ff9fd6]">{{ me.pending.player.nickname }} ({{ me.pending.player.member_code }})</b>
          </p>
          <ul class="world-card w-full space-y-2 p-4 text-left text-sm">
            <li><span class="text-[#ffd34d]">●</span> {{ t('line.sentWait') }}</li>
            <li><span class="text-white/40">●</span> {{ t('line.sentAfter') }}</li>
          </ul>
          <p v-if="actionError" class="text-sm text-status-error" role="alert">{{ actionError }}</p>
          <button type="button" class="glass-pill mt-auto w-full justify-center" :disabled="sending" @click="pickAgain">
            {{ t('line.pickAgain') }}
          </button>
        </section>

        <!-- who are you? -->
        <section v-else class="flex flex-1 flex-col gap-3">
          <div>
            <p class="world-eyebrow">LINK LINE</p>
            <h1 class="world-title mt-1 text-2xl">{{ t('line.whoTitle') }}</h1>
            <p class="mt-1 text-sm text-white/70">{{ t('line.whoBody') }}</p>
          </div>
          <input
            v-model="query"
            type="search"
            :placeholder="t('line.searchPlaceholder')"
            :aria-label="t('line.searchPlaceholder')"
            class="min-h-12 rounded-2xl border border-white/20 bg-white/10 px-4 text-base text-white outline-none placeholder:text-white/50 focus:border-brand-pink"
          />
          <ul class="flex flex-col gap-2" role="radiogroup" :aria-label="t('line.whoTitle')">
            <li v-for="o in shown" :key="o.id">
              <button
                type="button"
                role="radio"
                :aria-checked="picked === o.id"
                :disabled="o.taken"
                class="pick flex min-h-16 w-full items-center gap-3 rounded-2xl border px-3 py-2 text-left disabled:opacity-45"
                :class="picked === o.id ? 'on' : ''"
                @click="picked = o.id"
              >
                <PlayerAvatar :name="o.nickname" :avatar-url="o.avatar_url" size="md" round />
                <span class="min-w-0 flex-1">
                  <span class="block truncate font-display font-bold">{{ o.nickname }}</span>
                  <span class="block text-xs text-white/60">
                    {{ o.member_code }} · {{ o.taken ? t('line.taken') : t('line.games', { n: o.games }) }}
                  </span>
                </span>
                <TierMascot :tier="o.elo_level" :size="30" :interactive="false" />
                <span class="radio" aria-hidden="true" />
              </button>
            </li>
            <li v-if="shown.length === 0" class="world-card p-4 text-center text-sm text-white/60">{{ t('line.noMatch') }}</li>
          </ul>
          <div class="sticky bottom-0 mt-auto flex flex-col gap-2 bg-gradient-to-t from-[#0b0518] via-[#0b0518]/95 to-transparent pt-4 pb-1">
            <p v-if="actionError" class="text-sm text-status-error" role="alert">{{ actionError }}</p>
            <button
              type="button"
              class="cta min-h-14 rounded-2xl font-display text-base font-bold"
              :disabled="!pickedOption || sending"
              @click="confirm"
            >
              {{ pickedOption ? t('line.itsMe', { name: pickedOption.nickname }) : t('line.pickFirst') }}
            </button>
            <button type="button" class="min-h-11 text-sm font-medium text-[#ff9fd6] underline-offset-4 hover:underline" @click="joining = true">
              {{ t('line.notListed') }}
            </button>
          </div>
        </section>

        <button v-if="me.player && !checkin && !gpsCheckin && screen === 'home'" type="button" class="glass-pill mt-auto w-full justify-center" @click="closeLiff">{{ t('line.close') }}</button>
      </template>
    </div>
  </main>
</template>

<style scoped>
.linked-now {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border-radius: 14px;
  border: 1px solid rgb(6 199 85 / 0.45);
  background: rgb(6 199 85 / 0.14);
  padding: 10px 12px;
  font-size: 14px;
  font-weight: 600;
  color: #7dffb0;
  animation: linked-in 0.5s ease-out both;
}
@keyframes linked-in {
  from {
    opacity: 0;
    transform: translateY(-6px);
  }
}
@media (prefers-reduced-motion: reduce) {
  .linked-now {
    animation: none;
  }
}
.pass-pill {
  display: flex;
  align-items: center;
  min-height: 48px;
  border-radius: 999px;
  font-family: var(--font-display);
  font-weight: 700;
  letter-spacing: 0.06em;
  color: #fff1b8;
  background: linear-gradient(135deg, #2a1a05, #5a3a08 50%, #2a1a05);
  border: 1px solid rgb(255 207 77 / 0.55);
  box-shadow: 0 0 18px rgb(255 207 77 / 0.15);
}
.license-pill {
  display: flex;
  align-items: center;
  min-height: 48px;
  border-radius: 999px;
  font-size: 13px;
  background: linear-gradient(135deg, #2a0a1c, #4a0f33 50%, #2a0a1c);
  border: 1px solid rgb(246 169 205 / 0.55);
  box-shadow: 0 0 18px rgb(234 76 164 / 0.18);
}
.license-pill b {
  font-family: var(--font-display);
  letter-spacing: 0.08em;
}
.license-pill i {
  font-style: normal;
  color: #ea4ca4;
}
.credit-pill {
  display: flex;
  min-height: 48px;
  align-items: center;
  gap: 8px;
  border-radius: 999px;
  border: 1px solid rgb(255 211 77 / 0.55);
  background: linear-gradient(135deg, rgb(255 197 49 / 0.22), rgb(255 197 49 / 0.06));
  color: #ffe9a8;
  font-weight: 500;
}
.coin-dot {
  display: inline-flex;
  width: 22px;
  height: 22px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fff2b3, #ffc531 45%, #c98500);
  color: #4a2d00;
  font: 700 12px 'Chakra Petch', sans-serif;
}
.gps-cta {
  background: linear-gradient(#a9e6ff, #3fb6f0);
  color: #03202e;
  box-shadow: 0 8px 22px rgb(63 182 240 / 0.4);
}
.scan-cta {
  background: linear-gradient(#5dffa0, #06c755);
  color: #02240f;
  box-shadow: 0 8px 22px rgb(6 199 85 / 0.4);
}
.sent-ring {
  box-shadow:
    0 0 0 3px #ffd34d,
    0 0 30px rgb(255 211 77 / 0.45);
}
.ring-line {
  box-shadow: 0 0 0 2px #06c755;
}
.pick {
  border-color: rgb(255 255 255 / 0.12);
  background: rgb(255 255 255 / 0.05);
}
.pick.on {
  border-color: #ff8fd0;
  background: rgb(234 76 164 / 0.16);
  box-shadow: 0 0 0 1px rgb(255 143 208 / 0.4);
}
.radio {
  display: flex;
  width: 22px;
  height: 22px;
  flex: none;
  border-radius: 50%;
  border: 2px solid rgb(255 255 255 / 0.35);
}
.on .radio {
  border-color: #ff8fd0;
  background: #ff8fd0;
  box-shadow: inset 0 0 0 4px #2a0d22;
}
.cta {
  background: linear-gradient(#ff8fd0, #ea4ca4);
  color: #1a0410;
  box-shadow: 0 8px 22px rgb(234 76 164 / 0.45);
}
/* Solid, not faded: the list scrolls under this bar, and a see-through
   button let the names behind it show through its label. */
.cta:disabled {
  background: #3a1d3a;
  color: rgb(255 255 255 / 0.5);
  box-shadow: none;
}
</style>
