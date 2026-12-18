<script setup lang="ts">
/**
 * 🤖 โหมดออโต้ on the matchmaking page: on, the night runs its own courts —
 * every recorded result puts the next match on the freed court, and a
 * pairing is kept queued ahead. The admin picks tonight's courts (and can
 * change them mid-night: a court taken out finishes its match and gets no
 * new one) and how many pairings to keep ahead.
 *
 * Every change saves at once; there is no separate save button, because
 * the admin sets this standing on court with a racket in the other hand.
 */
import { computed, nextTick, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import * as adminApi from '@/api/admin'
import { apiErrorMessage } from '@/api/errors'
import type { AutopilotState } from '@/types'

const props = defineProps<{ sessionId: string | null }>()
const emit = defineEmits<{ changed: [] }>()
const { t } = useI18n()

const state = ref<AutopilotState | null>(null)
// The courts ticked in the picker. While it's on, the same as state.courts.
const picked = ref<string[]>([])
const lookahead = ref(1)
const adding = ref('')
// "+ เพิ่มคอร์ต" opens a name box with its own add button.
const addOpen = ref(false)
const addInput = ref<HTMLInputElement | null>(null)
const saving = ref(false)
const error = ref('')

// The club's five courts are always on offer; tick the ones open tonight.
// A court by another name ("+ เพิ่มคอร์ต") joins them.
const COURTS = ['1', '2', '3', '4', '5']

const isOn = computed(() => !!state.value?.courts)
const choices = computed(() => {
  const all = [...COURTS, ...(state.value?.suggested_courts ?? []), ...picked.value]
  return [...new Set(all)].sort((a, b) => a.length - b.length || a.localeCompare(b))
})

async function load(): Promise<void> {
  if (!props.sessionId) return
  try {
    const s = await adminApi.getAutopilot(props.sessionId)
    state.value = s
    picked.value = [...(s.courts ?? s.suggested_courts)]
    lookahead.value = s.lookahead
  } catch (e) {
    error.value = apiErrorMessage(e, t('autopilot.failed'))
  }
}
watch(() => props.sessionId, () => void load(), { immediate: true })

async function save(courts: string[] | null): Promise<void> {
  if (!props.sessionId) return
  saving.value = true
  error.value = ''
  try {
    const s = await adminApi.setAutopilot(props.sessionId, courts, lookahead.value)
    state.value = s
    if (s.courts) picked.value = [...s.courts]
    emit('changed')
  } catch (e) {
    error.value = apiErrorMessage(e, t('autopilot.failed'))
  } finally {
    saving.value = false
  }
}

function ordered(courts: string[]): string[] {
  return choices.value.filter((c) => courts.includes(c))
}

async function toggleOn(): Promise<void> {
  if (isOn.value) return save(null)
  if (!picked.value.length) {
    error.value = t('autopilot.pickOne')
    return
  }
  return save(ordered(picked.value))
}

async function toggleCourt(court: string): Promise<void> {
  const next = picked.value.includes(court) ? picked.value.filter((c) => c !== court) : [...picked.value, court]
  if (isOn.value && !next.length) {
    error.value = t('autopilot.keepOne')
    return
  }
  picked.value = ordered(next)
  if (isOn.value) await save(picked.value)
}

async function openAdd(): Promise<void> {
  addOpen.value = true
  await nextTick()
  addInput.value?.focus()
}

async function addCourt(): Promise<void> {
  const name = adding.value.trim().slice(0, 12)
  if (!name) return
  adding.value = ''
  addOpen.value = false
  if (picked.value.includes(name)) return
  picked.value = [...picked.value, name]
  if (isOn.value) await save(ordered(picked.value))
}

async function setLookahead(n: number): Promise<void> {
  lookahead.value = Math.min(3, Math.max(0, n))
  if (isOn.value) await save(state.value?.courts ?? null)
}
</script>

<template>
  <section v-if="state" class="ap hud-panel" :class="{ on: isOn }" aria-labelledby="ap-title">
    <div class="flex items-center justify-between gap-3">
      <div>
        <h2 id="ap-title" class="text-sm font-semibold" :class="isOn ? 'text-[#7ff0b4]' : 'text-white/80'">
          🤖 {{ t('autopilot.title') }} · {{ isOn ? t('autopilot.running') : t('autopilot.off') }}
        </h2>
        <p class="mt-0.5 text-xs text-white/50">{{ isOn ? t('autopilot.onHint') : t('autopilot.offHint') }}</p>
      </div>
      <button
        type="button"
        role="switch"
        :aria-checked="isOn"
        :aria-label="t('autopilot.title')"
        :disabled="saving"
        class="switch"
        :class="{ on: isOn }"
        @click="toggleOn"
      />
    </div>

    <p class="mt-3 text-xs text-white/55">{{ t('autopilot.courts') }}</p>
    <div class="mt-1.5 flex flex-wrap gap-1.5">
      <button
        v-for="c in choices"
        :key="c"
        type="button"
        class="chip"
        :class="{ picked: picked.includes(c) }"
        :aria-pressed="picked.includes(c)"
        :disabled="saving"
        @click="toggleCourt(c)"
      >
        {{ t('autopilot.court', { court: c }) }}
      </button>
      <button v-if="!addOpen" type="button" class="chip add" :disabled="saving" @click="openAdd">
        {{ t('autopilot.addCourt') }}
      </button>
      <form v-else class="flex items-center gap-1.5" @submit.prevent="addCourt">
        <input
          ref="addInput"
          v-model="adding"
          class="name"
          maxlength="12"
          enterkeyhint="done"
          :placeholder="t('autopilot.courtName')"
          :aria-label="t('autopilot.courtName')"
        />
        <button type="submit" class="chip go" :disabled="saving || !adding.trim()">{{ t('autopilot.add') }}</button>
        <button type="button" class="chip" :aria-label="t('common.cancel')" @click="addOpen = false; adding = ''">✕</button>
      </form>
    </div>

    <div class="mt-3 flex items-center gap-2 text-xs text-white/55">
      <span>{{ t('autopilot.lookahead') }}</span>
      <button type="button" class="step" :disabled="saving || lookahead <= 0" :aria-label="t('autopilot.less')" @click="setLookahead(lookahead - 1)">−</button>
      <b class="w-4 text-center text-sm text-white">{{ lookahead }}</b>
      <button type="button" class="step" :disabled="saving || lookahead >= 3" :aria-label="t('autopilot.more')" @click="setLookahead(lookahead + 1)">+</button>
      <span>{{ t('autopilot.pairs') }}</span>
    </div>
    <p v-if="error" class="mt-2 text-xs text-status-error" role="alert">{{ error }}</p>
  </section>
</template>

<style scoped>
.ap {
  padding: 12px 14px;
  border: 1px solid rgba(255, 255, 255, 0.15);
  background: var(--color-brand-surface, #1a1020);
}
.ap.on {
  border-color: rgba(127, 240, 180, 0.6);
  box-shadow: 0 0 18px rgba(127, 240, 180, 0.15);
}
.switch {
  position: relative;
  flex: none;
  width: 48px;
  height: 28px;
  border-radius: 99px;
  background: rgba(255, 255, 255, 0.2);
  transition: background 0.15s;
}
.switch::after {
  content: '';
  position: absolute;
  top: 3px;
  left: 3px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.15s;
}
.switch.on {
  background: #23b574;
}
.switch.on::after {
  transform: translateX(20px);
}
.chip {
  min-height: 34px;
  border-radius: 99px;
  padding: 0 12px;
  font-size: 13px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  color: rgba(255, 255, 255, 0.6);
}
.chip.picked {
  border-color: rgba(127, 240, 180, 0.6);
  background: rgba(127, 240, 180, 0.12);
  color: #7ff0b4;
}
.chip.add {
  border-style: dashed;
  border-color: rgba(255, 255, 255, 0.35);
  color: #fff;
}
.chip.go {
  border-color: #23b574;
  background: #23b574;
  color: #0b1a12;
  font-weight: 600;
}
.chip.go:disabled {
  opacity: 0.4;
}
.name {
  width: 120px;
  min-height: 34px;
  border-radius: 99px;
  padding: 0 12px;
  font-size: 13px;
  border: 1px solid rgba(127, 240, 180, 0.6);
  background: transparent;
  color: #fff;
}
.step {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.25);
  color: #fff;
  font-size: 16px;
}
.step:disabled,
.chip:disabled,
.switch:disabled {
  opacity: 0.5;
}
</style>
