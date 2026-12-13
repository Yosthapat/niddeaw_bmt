<script setup lang="ts">
// Tournament results outside the club: who went, which event, which level,
// which place. Each one shows in the Hall of Fame's trophy cabinet.
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import * as adminApi from '@/api/admin'
import { apiErrorMessage } from '@/api/errors'
import { useConfirmDialog } from '@/composables/useConfirmDialog'
import type { Achievement, Player } from '@/types'
import { compressImage } from '@/utils/imageCompression'
import { formatDate } from '@/utils/format'
import { localToday, MAX_NAME } from '@/utils/limits'
import AdminNav from '@/components/layout/AdminNav.vue'
import DatePick from '@/components/admin/DatePick.vue'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'

const { t, locale } = useI18n()
const { confirm } = useConfirmDialog()

const MAX_PEOPLE = 4
const PLACES = [1, 2, 3, 4]

const items = ref<Achievement[]>([])
const members = ref<Player[]>([])
const loading = ref(true)
const loadError = ref<string | null>(null)

onMounted(async () => {
  try {
    ;[items.value, members.value] = await Promise.all([adminApi.getAllAchievements(), adminApi.getAllPlayers()])
  } catch (e) {
    loadError.value = apiErrorMessage(e, t('achievementsAdmin.loadFailed'))
  } finally {
    loading.value = false
  }
})

const placeLabel = (place: number): string =>
  place === 1 ? t('achievements.place1') : t('achievements.placeN', { n: place })

function sortItems(list: Achievement[]): Achievement[] {
  return [...list].sort((a, b) => b.event_date.localeCompare(a.event_date) || a.place - b.place)
}

function names(a: Achievement): string {
  return [...a.players.map((p) => p.nickname), ...a.guest_names].join(' & ')
}

// Levels already used, offered back as suggestions — whatever the events
// called them, rather than a list guessed here.
const knownLevels = computed(() => [...new Set(items.value.map((a) => a.level).filter((l): l is string => !!l))])

// ----------------------------------------------------------- add / edit
const formOpen = ref(false)
const editing = ref<Achievement | null>(null)
const form = reactive({
  event_name: '',
  event_date: '',
  level: '',
  place: 1,
  player_ids: [] as string[],
  guest_names: [] as string[],
})
const search = ref('')
const guestDraft = ref('')
const photo = ref<File | null>(null)
const photoPreview = ref<string | null>(null)
const dropPhoto = ref(false)
const saving = ref(false)
const formError = ref<string | null>(null)
const tried = ref(false)

const people = computed(() => form.player_ids.length + form.guest_names.length)
const full = computed(() => people.value >= MAX_PEOPLE)
const eventProblem = computed(() => (form.event_name.trim() ? null : t('achievementsAdmin.eventRequired')))
const dateProblem = computed(() => (form.event_date ? null : t('achievementsAdmin.dateRequired')))
const peopleProblem = computed(() =>
  people.value >= 1 && people.value <= MAX_PEOPLE ? null : t('achievementsAdmin.peopleRequired'),
)

const byId = computed(() => new Map(members.value.map((m) => [m.id, m])))
const chosen = computed(() =>
  form.player_ids.map((id) => {
    const m = byId.value.get(id)
    // a member deleted since: still shown by what the result last knew
    const known = editing.value?.players.find((p) => p.id === id)
    return { id, nickname: m?.nickname ?? known?.nickname ?? '?', avatar_url: m?.avatar_url ?? known?.avatar_url ?? null }
  }),
)
const matches = computed(() => {
  const q = search.value.trim().toLowerCase()
  if (!q) return []
  return members.value
    .filter((m) => !form.player_ids.includes(m.id) && m.nickname.toLowerCase().includes(q))
    .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.nickname.localeCompare(b.nickname))
    .slice(0, 6)
})

const shownPhoto = computed(() => {
  if (photoPreview.value) return photoPreview.value
  if (dropPhoto.value) return null
  return editing.value?.photo_url ?? null
})

function clearPhoto(): void {
  if (photoPreview.value) URL.revokeObjectURL(photoPreview.value)
  photoPreview.value = null
  photo.value = null
}

function openForm(a: Achievement | null): void {
  editing.value = a
  form.event_name = a?.event_name ?? ''
  form.event_date = a?.event_date ?? localToday()
  form.level = a?.level ?? ''
  form.place = a?.place ?? 1
  form.player_ids = [...(a?.player_ids ?? [])]
  form.guest_names = [...(a?.guest_names ?? [])]
  search.value = ''
  guestDraft.value = ''
  clearPhoto()
  dropPhoto.value = false
  formError.value = null
  tried.value = false
  formOpen.value = true
}

function closeForm(): void {
  clearPhoto()
  formOpen.value = false
}

function addMember(m: Player): void {
  if (full.value) return
  form.player_ids.push(m.id)
  search.value = ''
}

function addGuest(): void {
  const name = guestDraft.value.trim()
  if (!name || full.value || form.guest_names.includes(name)) return
  form.guest_names.push(name.slice(0, MAX_NAME))
  guestDraft.value = ''
}

async function onPhoto(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const picked = input.files?.[0]
  input.value = ''
  if (!picked) return
  clearPhoto()
  photo.value = await compressImage(picked)
  photoPreview.value = URL.createObjectURL(photo.value)
  dropPhoto.value = false
}

function removePhoto(): void {
  clearPhoto()
  dropPhoto.value = true
}

function upsert(a: Achievement): void {
  items.value = sortItems([...items.value.filter((x) => x.id !== a.id), a])
}

async function save(): Promise<void> {
  tried.value = true
  addGuest()
  if (eventProblem.value || dateProblem.value || peopleProblem.value) return
  saving.value = true
  formError.value = null
  const fields = {
    event_name: form.event_name.trim(),
    event_date: form.event_date,
    level: form.level.trim() || null,
    place: form.place,
    player_ids: form.player_ids,
    guest_names: form.guest_names,
  }
  let saved: Achievement
  try {
    saved = editing.value
      ? await adminApi.updateAchievement(editing.value.id, fields)
      : await adminApi.createAchievement(fields)
    upsert(saved)
  } catch (e) {
    formError.value = apiErrorMessage(e, t('achievementsAdmin.saveFailed'))
    saving.value = false
    return
  }
  // The result is saved; a photo that fails is said so without losing it.
  try {
    if (photo.value) upsert(await adminApi.uploadAchievementPhoto(saved.id, photo.value))
    else if (dropPhoto.value && saved.photo_url) upsert(await adminApi.removeAchievementPhoto(saved.id))
    closeForm()
  } catch (e) {
    editing.value = items.value.find((a) => a.id === saved.id) ?? saved
    formError.value = apiErrorMessage(e, t('achievementsAdmin.photoSavedLater'))
  } finally {
    saving.value = false
  }
}

async function remove(): Promise<void> {
  const a = editing.value
  if (!a) return
  const ok = await confirm({
    title: t('achievementsAdmin.deleteConfirmTitle'),
    message: t('achievementsAdmin.deleteConfirm', { event: a.event_name }),
    danger: true,
  })
  if (!ok) return
  saving.value = true
  try {
    await adminApi.deleteAchievement(a.id)
    items.value = items.value.filter((x) => x.id !== a.id)
    closeForm()
  } catch (e) {
    formError.value = apiErrorMessage(e, t('achievementsAdmin.saveFailed'))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <AdminNav />
  <main class="mx-auto max-w-2xl px-4 py-6">
    <h1 class="sr-only">{{ t('achievementsAdmin.title') }}</h1>

    <p v-if="loading" class="text-white/60">{{ t('common.loading') }}</p>
    <p v-else-if="loadError" class="text-status-error">{{ loadError }}</p>

    <template v-else-if="!formOpen">
      <p v-if="items.length === 0" class="text-sm text-white/60">{{ t('achievementsAdmin.empty') }}</p>
      <ul class="space-y-2">
        <li v-for="a in items" :key="a.id">
          <button
            type="button"
            class="hud-panel flex w-full items-center gap-3 border border-brand-pink/20 bg-brand-surface p-2 text-left hover:border-brand-pink/50"
            :aria-label="t('achievementsAdmin.edit', { event: a.event_name })"
            @click="openForm(a)"
          >
            <div class="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-white/10 bg-[#140a2b] text-2xl">
              <img v-if="a.photo_url" :src="a.photo_url" alt="" class="h-full w-full object-cover" />
              <span v-else aria-hidden="true">🏆</span>
            </div>
            <div class="min-w-0 flex-1">
              <p class="truncate font-semibold">{{ a.event_name }}</p>
              <p class="truncate text-sm text-white/75">{{ names(a) }}</p>
              <p class="truncate text-xs text-white/55">
                {{ placeLabel(a.place) }}<template v-if="a.level"> · {{ t('achievements.level', { level: a.level }) }}</template>
                · {{ formatDate(a.event_date, locale) }}
              </p>
            </div>
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="mr-2 shrink-0 text-white/60" aria-hidden="true">
              <path d="M4 20h4L19 9l-4-4L4 16v4zM14 6l4 4" />
            </svg>
          </button>
        </li>
      </ul>

      <button
        type="button"
        class="tap mt-6 w-full rounded-full bg-brand-pink px-4 font-semibold text-brand-black"
        @click="openForm(null)"
      >
        + {{ t('achievementsAdmin.add') }}
      </button>
    </template>

    <!-- Add / edit -->
    <form v-else class="space-y-5" novalidate @submit.prevent="save">
      <h2 class="text-lg font-semibold">
        {{ editing ? t('achievementsAdmin.editTitle', { event: editing.event_name }) : t('achievementsAdmin.addTitle') }}
      </h2>

      <label class="flex flex-col gap-1 text-sm text-white/70">
        {{ t('achievementsAdmin.eventName') }}
        <input
          v-model="form.event_name"
          :maxlength="MAX_NAME"
          :placeholder="t('achievementsAdmin.eventPlaceholder')"
          :aria-invalid="tried && !!eventProblem"
          class="min-h-11 rounded-lg border border-brand-pink/25 bg-brand-black px-3 text-white"
        />
        <span v-if="tried && eventProblem" class="text-xs text-status-error">{{ eventProblem }}</span>
      </label>

      <div class="flex flex-col gap-1 text-sm text-white/70">
        {{ t('achievementsAdmin.eventDate') }}
        <DatePick v-model="form.event_date" :aria-label="t('achievementsAdmin.eventDate')" />
        <span v-if="tried && dateProblem" class="text-xs text-status-error">{{ dateProblem }}</span>
      </div>

      <div>
        <p class="text-sm text-white/70">{{ t('achievementsAdmin.place') }}</p>
        <div class="mt-2 flex flex-wrap items-center gap-2" role="radiogroup" :aria-label="t('achievementsAdmin.place')">
          <button
            v-for="p in PLACES"
            :key="p"
            type="button"
            role="radio"
            :aria-checked="form.place === p"
            class="min-h-11 min-w-11 rounded-full border px-4 text-sm font-semibold"
            :class="form.place === p ? 'border-brand-pink bg-brand-pink text-brand-black' : 'border-brand-pink/25 text-white/80'"
            @click="form.place = p"
          >
            {{ placeLabel(p) }}
          </button>
          <label class="flex items-center gap-2 text-xs text-white/60">
            {{ t('achievementsAdmin.placeOther') }}
            <input
              type="number"
              min="5"
              max="16"
              inputmode="numeric"
              :value="form.place > 4 ? form.place : ''"
              class="min-h-11 w-16 rounded-lg border border-brand-pink/25 bg-brand-black px-2 text-center text-white"
              @input="(e) => { const n = Number((e.target as HTMLInputElement).value); if (n >= 5 && n <= 16) form.place = Math.round(n) }"
            />
          </label>
        </div>
      </div>

      <label class="flex flex-col gap-1 text-sm text-white/70">
        {{ t('achievementsAdmin.level') }}
        <input
          v-model="form.level"
          maxlength="40"
          list="achievement-levels"
          autocapitalize="characters"
          :placeholder="t('achievementsAdmin.levelPlaceholder')"
          class="min-h-11 rounded-lg border border-brand-pink/25 bg-brand-black px-3 text-white"
        />
        <datalist id="achievement-levels">
          <option v-for="l in knownLevels" :key="l" :value="l" />
        </datalist>
      </label>

      <div>
        <p class="text-sm text-white/70">{{ t('achievementsAdmin.players') }}</p>
        <ul v-if="chosen.length" class="mt-2 flex flex-wrap gap-2">
          <li v-for="p in chosen" :key="p.id" class="flex items-center gap-2 rounded-full border border-brand-pink/30 bg-brand-pink/10 py-1 pr-1 pl-1">
            <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" size="sm" round />
            <span class="text-sm font-semibold">{{ p.nickname }}</span>
            <button
              type="button"
              class="flex h-9 w-9 items-center justify-center rounded-full text-white/60 hover:bg-white/10 hover:text-white"
              :aria-label="t('achievementsAdmin.removePlayer', { name: p.nickname })"
              @click="form.player_ids = form.player_ids.filter((id) => id !== p.id)"
            >
              ✕
            </button>
          </li>
        </ul>
        <input
          v-model="search"
          type="search"
          :disabled="full"
          :placeholder="t('achievementsAdmin.searchPlayer')"
          autocomplete="off"
          class="mt-2 min-h-11 w-full rounded-lg border border-brand-pink/25 bg-brand-black px-3 text-white disabled:opacity-40"
        />
        <ul v-if="matches.length" class="mt-1 overflow-hidden rounded-lg border border-white/10 bg-brand-surface">
          <li v-for="m in matches" :key="m.id">
            <button
              type="button"
              class="flex min-h-11 w-full items-center gap-2 px-2 text-left hover:bg-white/5"
              @click="addMember(m)"
            >
              <PlayerAvatar :name="m.nickname" :avatar-url="m.avatar_url" size="sm" round />
              <span :class="{ 'text-white/50': !m.is_active }">{{ m.nickname }}</span>
            </button>
          </li>
        </ul>
        <p v-else-if="search.trim()" class="mt-1 text-xs text-white/50">{{ t('achievementsAdmin.noMatch') }}</p>
      </div>

      <div>
        <p class="text-sm text-white/70">{{ t('achievementsAdmin.guests') }}</p>
        <ul v-if="form.guest_names.length" class="mt-2 flex flex-wrap gap-2">
          <li v-for="g in form.guest_names" :key="g" class="flex items-center gap-2 rounded-full border border-white/20 py-1 pr-1 pl-3">
            <span class="text-sm">{{ g }}</span>
            <button
              type="button"
              class="flex h-9 w-9 items-center justify-center rounded-full text-white/60 hover:bg-white/10 hover:text-white"
              :aria-label="t('achievementsAdmin.removePlayer', { name: g })"
              @click="form.guest_names = form.guest_names.filter((x) => x !== g)"
            >
              ✕
            </button>
          </li>
        </ul>
        <div class="mt-2 flex gap-2">
          <input
            v-model="guestDraft"
            :disabled="full"
            :maxlength="MAX_NAME"
            :placeholder="t('achievementsAdmin.guestPlaceholder')"
            class="min-h-11 flex-1 rounded-lg border border-brand-pink/25 bg-brand-black px-3 text-white disabled:opacity-40"
            @keydown.enter.prevent="addGuest"
          />
          <button
            type="button"
            :disabled="full || !guestDraft.trim()"
            class="tap rounded-full border border-brand-pink/40 px-4 text-sm font-semibold text-brand-pink disabled:opacity-40"
            @click="addGuest"
          >
            {{ t('achievementsAdmin.addGuest') }}
          </button>
        </div>
        <p v-if="tried && peopleProblem" class="mt-1 text-xs text-status-error">{{ peopleProblem }}</p>
      </div>

      <div>
        <p class="text-sm text-white/70">{{ t('achievementsAdmin.photo') }}</p>
        <div v-if="shownPhoto" class="mt-2 overflow-hidden rounded-xl border border-white/10">
          <img :src="shownPhoto" alt="" class="aspect-[4/3] w-full object-cover" style="object-position: 50% 30%" />
        </div>
        <div class="mt-2 flex gap-2">
          <label class="tap flex-1 cursor-pointer rounded-full border border-brand-pink/40 px-4 text-sm font-semibold text-brand-pink">
            {{ shownPhoto ? t('achievementsAdmin.changePhoto') : t('achievementsAdmin.pickPhoto') }}
            <input type="file" accept="image/*" class="sr-only" @change="onPhoto" />
          </label>
          <button
            v-if="shownPhoto"
            type="button"
            class="tap rounded-full border border-white/20 px-4 text-sm text-white/70"
            @click="removePhoto"
          >
            {{ t('achievementsAdmin.removePhoto') }}
          </button>
        </div>
      </div>

      <p v-if="formError" class="text-sm text-status-error" role="alert">{{ formError }}</p>

      <div class="flex flex-wrap gap-2">
        <button
          type="submit"
          :disabled="saving"
          class="tap flex-1 rounded-full bg-brand-pink px-5 font-semibold text-brand-black disabled:opacity-50"
        >
          {{ saving ? t('common.saving') : editing ? t('achievementsAdmin.save') : t('achievementsAdmin.saveNew') }}
        </button>
        <button type="button" class="tap rounded-full border border-white/20 px-5 text-sm text-white/60" @click="closeForm">
          {{ t('common.cancel') }}
        </button>
      </div>
      <button
        v-if="editing"
        type="button"
        :disabled="saving"
        class="tap w-full rounded-full bg-status-error/15 px-4 text-sm font-semibold text-status-error disabled:opacity-50"
        @click="remove"
      >
        {{ t('achievementsAdmin.delete') }}
      </button>
    </form>
  </main>
</template>
