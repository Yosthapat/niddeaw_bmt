<script setup lang="ts">
/**
 * Niddeaw Pass › NIDDEAW ID: write the player card shown on their profile
 * — how they play, six 0–10 ratings of their own game, and their gear
 * (picked from the catalogue, or typed in with a photo of their own). The
 * card above updates as they go; nothing is kept until they save.
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import * as lineApi from '@/api/line'
import { getPlayerProfile } from '@/api/public'
import { apiErrorMessage } from '@/api/errors'
import type { PlayerProfile } from '@/types'
import { compressImage } from '@/utils/imageCompression'
import { shareCourtIdImage } from '@/utils/courtIdImage'
import { tierMeta } from '@/composables/useEloTier'
import type { EloTier } from '@/types'
import {
  CARD_NAME,
  GEAR_SLOTS,
  RATING_KEYS,
  blankRatings,
  loadCatalog,
  playStyle,
  strengths,
  type Catalog,
  type CourtId,
  type CourtIdIn,
  type Gear,
  type GearIn,
  type GearSlot,
  type Hand,
  type MyCourtId,
} from '@/utils/courtId'
import CourtIdCard from '@/components/courtid/CourtIdCard.vue'
import GearPicker from '@/components/courtid/GearPicker.vue'

const props = defineProps<{ token: string; name: string; avatarUrl?: string | null; card?: 'foil' | 'diamond' | null }>()
const { t, locale } = useI18n()

const mine = ref<MyCourtId | null>(null)
const profile = ref<PlayerProfile | null>(null)
const catalog = ref<Catalog | null>(null)
const busy = ref<string | null>(null)
const problem = ref('')
const saved = ref(false)

const form = reactive<{ hand: Hand | null; height: string; handle: string; ratings: CourtIdIn['ratings']; gear: Partial<Record<GearSlot, GearIn | null>> }>({
  hand: null,
  height: '',
  handle: '',
  ratings: blankRatings(),
  gear: {},
})

function fill(c: CourtId | null): void {
  form.hand = c?.hand ?? null
  form.height = c?.height_cm ? String(c.height_cm) : ''
  form.handle = c?.handle ?? ''
  form.ratings = { ...blankRatings(), ...(c?.ratings ?? {}) }
  form.gear = {}
  for (const s of GEAR_SLOTS) form.gear[s] = c?.gear[s] ? { ...c.gear[s]! } : null
}

onMounted(async () => {
  busy.value = 'load'
  loadCatalog().then((c) => (catalog.value = c), () => {})
  try {
    mine.value = await lineApi.getCourtId(props.token)
    fill(mine.value.card)
    profile.value = await getPlayerProfile(mine.value.player_id).catch(() => null)
  } catch (e) {
    problem.value = apiErrorMessage(e, t('courtId.loadFailed'))
  } finally {
    busy.value = null
  }
})

const payload = computed<CourtIdIn>(() => {
  const h = Number.parseInt(form.height, 10)
  const gear: CourtIdIn['gear'] = {}
  for (const s of GEAR_SLOTS) {
    const g = form.gear[s]
    if (g) gear[s] = { brand: g.brand, model: g.model, custom: g.custom, tension: s === 'string' ? (g.tension ?? null) : null }
  }
  return {
    hand: form.hand,
    height_cm: Number.isFinite(h) && h >= 100 && h <= 230 ? h : null,
    handle: form.handle.trim() || null,
    ratings: { ...form.ratings },
    gear,
  }
})
const savedJson = computed(() => (mine.value?.card ? JSON.stringify(toIn(mine.value.card)) : ''))
const dirty = computed(() => JSON.stringify(payload.value) !== savedJson.value)

function toIn(c: CourtId): CourtIdIn {
  const gear: CourtIdIn['gear'] = {}
  for (const s of GEAR_SLOTS) {
    const g = c.gear[s]
    if (g) gear[s] = { brand: g.brand, model: g.model, custom: g.custom, tension: s === 'string' ? (g.tension ?? null) : null }
  }
  return { hand: c.hand, height_cm: c.height_cm, handle: c.handle, ratings: { ...blankRatings(), ...c.ratings }, gear }
}

// The card as it will look: what's in the form, with the photos already
// on the saved card for the same typed-in items.
const preview = computed<CourtId>(() => {
  const p = payload.value
  const gear: CourtId['gear'] = {}
  for (const s of GEAR_SLOTS) {
    const g = p.gear[s]
    if (!g) continue
    const was: Gear | undefined = mine.value?.card?.gear[s]
    const same = was && was.custom && g.custom && was.model === g.model && was.brand === g.brand
    gear[s] = { ...g, photo_url: same ? was.photo_url : null }
  }
  return { ...p, gear }
})
const stats = computed(() => {
  const pr = profile.value
  return {
    rank: pr?.elo_rank ?? null,
    winRate: pr && pr.games ? (pr.wins / pr.games) * 100 : null,
    games: pr?.games ?? 0,
    bestStreak: mine.value?.best_streak ?? 0,
  }
})
const player = computed(() => ({
  id: mine.value?.player_id ?? 'me',
  nickname: profile.value?.player.nickname ?? props.name,
  avatar_url: profile.value?.player.avatar_url ?? props.avatarUrl ?? null,
  elo_level: profile.value?.player.elo_level ?? null,
  elo_score: profile.value?.player.elo_score ?? null,
  created_at: profile.value?.player.created_at ?? null,
}))
const editable = computed(() => !!mine.value?.editable)

function step(key: (typeof RATING_KEYS)[number], by: number): void {
  form.ratings[key] = Math.max(0, Math.min(10, form.ratings[key] + by))
}

async function save(): Promise<boolean> {
  if (busy.value) return false
  busy.value = 'save'
  problem.value = ''
  saved.value = false
  try {
    mine.value = await lineApi.saveCourtId(props.token, payload.value)
    fill(mine.value.card)
    saved.value = true
    return true
  } catch (e) {
    problem.value = apiErrorMessage(e, t('courtId.saveFailed'))
    return false
  } finally {
    busy.value = null
  }
}

async function addPhoto(slot: GearSlot, ev: Event): Promise<void> {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  // the photo belongs to the item on the saved card
  if (dirty.value && !(await save())) return
  busy.value = `photo-${slot}`
  problem.value = ''
  try {
    const small = await compressImage(file, 1080)
    mine.value = await lineApi.uploadCourtIdPhoto(props.token, slot, small)
    fill(mine.value.card)
  } catch (e) {
    problem.value = apiErrorMessage(e, t('courtId.photoFailed'))
  } finally {
    busy.value = null
  }
}

async function dropPhoto(slot: GearSlot): Promise<void> {
  busy.value = `photo-${slot}`
  try {
    mine.value = await lineApi.clearCourtIdPhoto(props.token, slot)
    fill(mine.value.card)
  } catch (e) {
    problem.value = apiErrorMessage(e, t('courtId.photoFailed'))
  } finally {
    busy.value = null
  }
}

const savedPhoto = (slot: GearSlot): string | null => {
  const g = form.gear[slot]
  const was = mine.value?.card?.gear[slot]
  return g?.custom && was?.custom && was.model === g.model && was.brand === g.brand ? (was.photo_url ?? null) : null
}

const asGear = (slot: GearSlot): Gear | null => {
  const g = form.gear[slot]
  return g ? { ...g, photo_url: savedPhoto(slot) } : null
}

async function download(): Promise<void> {
  if (busy.value) return
  busy.value = 'png'
  try {
    const c = preview.value
    const p = player.value
    const style = playStyle(c.ratings)
    const since = p.created_at
      ? new Date(p.created_at).toLocaleDateString(locale.value === 'th' ? 'th-TH' : 'en-GB', { month: 'short', year: 'numeric' })
      : null
    await shareCourtIdImage(
      {
        card: c,
        player: p,
        tier: p.elo_level ? tierMeta(p.elo_level as EloTier).label : null,
        stats: stats.value,
        catalog: catalog.value,
        skin: props.card ?? 'foil',
        active: editable.value,
        words: {
          selfRated: t('courtId.selfRated'),
          styleLabel: t('courtId.styleLabel'),
          style: t(`courtId.style_${style.main}`),
          second: style.second ? t('courtId.secondStyle', { style: t(`courtId.style_${style.second}`) }) : null,
          strengths: t('courtId.strengths'),
          best: strengths(c.ratings).map((k) => `${t(`courtId.rate_${k}`)} ${c.ratings[k]}`),
          verified: t('courtId.verified'),
          rank: t('courtId.rank'),
          winRate: t('courtId.winRate'),
          games: t('courtId.games'),
          streak: t('courtId.streak'),
          meta: [c.handle, c.hand ? t(`courtId.hand_${c.hand}`) : null, since ? t('courtId.since', { when: since }) : null].filter(Boolean).join(' · '),
          height: c.height_cm ? t('courtId.heightChip', { cm: c.height_cm }) : null,
          expired: t('courtId.expired'),
        },
      },
      p.nickname,
    )
  } catch (e) {
    problem.value = apiErrorMessage(e, t('courtId.pngFailed'))
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <p v-if="busy === 'load'" class="py-8 text-center text-sm text-white/60">{{ t('common.loading') }}</p>
    <template v-else-if="mine">
      <div>
        <p class="sec">{{ CARD_NAME.join(' ') }} <small>{{ t('courtId.sub') }}</small></p>
        <div class="mx-auto max-w-[360px]">
          <CourtIdCard :card="preview" :player="player" :stats="stats" :active="editable" :skin="card ?? 'foil'" />
        </div>
      </div>

      <p v-if="!editable" class="note">{{ t('courtId.readOnly') }}</p>

      <fieldset :disabled="!editable" class="flex flex-col gap-4">
        <div class="pnl">
          <h4>{{ t('courtId.who') }}</h4>
          <div class="grid grid-cols-2 gap-2">
            <label class="fld">
              <span>{{ t('courtId.hand') }}</span>
              <select v-model="form.hand">
                <option :value="null">–</option>
                <option value="right">{{ t('courtId.hand_right') }}</option>
                <option value="left">{{ t('courtId.hand_left') }}</option>
              </select>
            </label>
            <label class="fld">
              <span>{{ t('courtId.height') }}</span>
              <input v-model="form.height" type="number" inputmode="numeric" min="100" max="230" placeholder="cm" />
            </label>
          </div>
          <label class="fld mt-2">
            <span>{{ t('courtId.handle') }}</span>
            <input v-model="form.handle" type="text" maxlength="30" placeholder="@" />
          </label>
        </div>

        <div class="pnl">
          <h4>{{ t('courtId.ratings') }} <small>0–10</small></h4>
          <div v-for="k in RATING_KEYS" :key="k" class="rate">
            <span>{{ t(`courtId.rate_${k}`) }}</span>
            <s :style="{ '--w': `${form.ratings[k] * 10}%` }" />
            <span class="ctl">
              <button type="button" :aria-label="t('courtId.less')" @click="step(k, -1)">−</button>
              <b>{{ form.ratings[k] }}</b>
              <button type="button" :aria-label="t('courtId.more')" @click="step(k, 1)">+</button>
            </span>
          </div>
        </div>

        <div class="pnl">
          <h4>{{ t('courtId.gear') }}</h4>
          <div class="flex flex-col gap-3">
            <div v-for="s in GEAR_SLOTS" :key="s">
              <GearPicker :model-value="asGear(s)" :slot="s" :label="t(`courtId.slot_${s}`)" :catalog="catalog" @update:model-value="form.gear[s] = $event" />
              <label v-if="s === 'string' && form.gear.string" class="fld mt-2 max-w-[150px]">
                <span>{{ t('courtId.tension') }}</span>
                <input
                  :value="form.gear.string.tension ?? ''"
                  type="number"
                  inputmode="numeric"
                  min="10"
                  max="40"
                  placeholder="lbs"
                  @input="form.gear.string!.tension = Number.parseInt(($event.target as HTMLInputElement).value, 10) || null"
                />
              </label>
              <div v-if="form.gear[s]?.custom" class="photo">
                <img v-if="savedPhoto(s)" :src="savedPhoto(s)!" alt="" />
                <span v-else class="ph">📷</span>
                <div class="flex flex-col gap-1.5">
                  <small>{{ t('courtId.photoHint') }}</small>
                  <span class="flex gap-2">
                    <label class="btn">
                      {{ savedPhoto(s) ? t('courtId.photoChange') : t('courtId.photoAdd') }}
                      <input type="file" accept="image/*" class="hidden" :disabled="!!busy" @change="addPhoto(s, $event)" />
                    </label>
                    <button v-if="savedPhoto(s)" type="button" class="btn ghost" :disabled="!!busy" @click="dropPhoto(s)">{{ t('courtId.photoRemove') }}</button>
                  </span>
                </div>
              </div>
            </div>
          </div>
          <p class="credit">{{ t('courtId.credit') }}</p>
        </div>
      </fieldset>

      <p v-if="problem" class="text-sm text-[#ff9db0]">{{ problem }}</p>
      <p v-else-if="saved && !dirty" class="text-sm text-[#7ef0b0]">✓ {{ t('courtId.saved') }}</p>

      <div class="actions">
        <button v-if="editable" type="button" class="save" :disabled="!!busy || !dirty" @click="save">
          {{ busy === 'save' ? t('courtId.saving') : t('courtId.save') }}
        </button>
        <button type="button" class="dl" :disabled="!!busy || !mine.card" @click="download">
          {{ busy === 'png' ? t('courtId.pngMaking') : t('courtId.download') }}
        </button>
      </div>
    </template>
    <p v-else-if="problem" class="text-sm text-[#ff9db0]">{{ problem }}</p>
  </section>
</template>

<style scoped>
.sec {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin: 0 2px 10px;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.sec small {
  color: rgb(255 255 255 / 0.5);
  font-family: var(--font-body);
  font-size: 11px;
  font-weight: 400;
  letter-spacing: 0;
}
.note {
  padding: 10px 12px;
  border-radius: 12px;
  font-size: 12.5px;
  color: #f6a9cd;
  background: rgb(234 76 164 / 0.1);
  border: 1px solid rgb(234 76 164 / 0.35);
}
fieldset:disabled {
  opacity: 0.55;
}
.pnl {
  padding: 12px;
  border-radius: 16px;
  background: rgb(255 255 255 / 0.05);
  border: 1px solid rgb(255 255 255 / 0.1);
}
.pnl h4 {
  margin-bottom: 9px;
  font-family: var(--font-display);
  font-size: 12px;
  letter-spacing: 0.12em;
  color: #f6a9cd;
}
.pnl h4 small {
  color: rgb(255 255 255 / 0.45);
}
.fld {
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: 11px;
  color: rgb(255 255 255 / 0.6);
}
.fld input,
.fld select {
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 14px;
  color: #fff;
  background: rgb(255 255 255 / 0.04);
  border: 1px solid rgb(255 255 255 / 0.15);
}
.fld select option {
  color: #000;
}
.rate {
  display: grid;
  grid-template-columns: 64px 1fr 92px;
  align-items: center;
  gap: 8px;
  margin: 5px 0;
  font-size: 13px;
}
.rate s {
  display: block;
  height: 5px;
  border-radius: 9px;
  text-decoration: none;
  background: linear-gradient(90deg, #ea4ca4 var(--w), rgb(255 255 255 / 0.1) var(--w));
}
.ctl {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: var(--font-display);
  font-weight: 700;
}
.ctl button {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  font-size: 16px;
  background: rgb(255 255 255 / 0.08);
}
.photo {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
  padding: 8px;
  border-radius: 12px;
  border: 1px dashed rgb(246 169 205 / 0.5);
  background: rgb(234 76 164 / 0.05);
}
.photo img,
.photo .ph {
  display: grid;
  place-items: center;
  flex: none;
  width: 64px;
  height: 64px;
  border-radius: 10px;
  object-fit: contain;
  background: #fff;
  font-size: 22px;
}
.photo small {
  font-size: 11px;
  color: rgb(255 255 255 / 0.55);
}
.btn {
  cursor: pointer;
  padding: 5px 11px;
  border-radius: 99px;
  font-size: 12px;
  border: 1px solid rgb(255 255 255 / 0.25);
}
.btn.ghost {
  color: #ff9db0;
  border-color: rgb(255 157 176 / 0.4);
}
.credit {
  margin-top: 10px;
  font-size: 10.5px;
  color: rgb(255 255 255 / 0.4);
}
.actions {
  display: grid;
  gap: 8px;
}
.save,
.dl {
  padding: 12px;
  border-radius: 99px;
  font-weight: 500;
}
.save {
  color: #1a0410;
  background: linear-gradient(#ff8fd0, #ea4ca4);
  box-shadow: 0 4px 14px rgb(234 76 164 / 0.5);
}
.dl {
  border: 1px solid rgb(255 255 255 / 0.25);
}
.save:disabled,
.dl:disabled {
  opacity: 0.45;
  box-shadow: none;
}
</style>
