<script setup lang="ts">
// A trophy's photo, big and whole: the cards crop it to 4:3, this shows
// all of it (the animated ones keep playing). Under it, what it was for —
// the event, the place, the level and the date; no names, so the same
// viewer suits a member's own profile. Tap outside it, the ✕ or Escape to
// close; focus goes back to whatever opened it.
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Achievement } from '@/types'
import { formatDate } from '@/utils/format'

const props = defineProps<{ achievement: Achievement | null; alt?: string }>()
const emit = defineEmits<{ close: [] }>()
const { t, locale } = useI18n()

const closeBtn = ref<HTMLButtonElement | null>(null)
let opener: HTMLElement | null = null

const MEDAL: Record<number, string> = { 1: '#ffd34d', 2: '#d9dde8', 3: '#e39a6a' }
const medal = (place: number): string => MEDAL[place] ?? '#ff8fd0'
const placeLabel = (place: number): string =>
  place === 1 ? t('achievements.place1') : t('achievements.placeN', { n: place })

function onKey(e: KeyboardEvent): void {
  if (e.key === 'Escape') emit('close')
}

watch(
  () => props.achievement,
  async (a) => {
    if (a) {
      opener = document.activeElement as HTMLElement | null
      document.body.style.overflow = 'hidden'
      window.addEventListener('keydown', onKey)
      await nextTick()
      closeBtn.value?.focus()
    } else {
      document.body.style.overflow = ''
      window.removeEventListener('keydown', onKey)
      opener?.focus()
      opener = null
    }
  },
)
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <Transition name="pop">
      <div
        v-if="achievement?.photo_url"
        class="backdrop fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6"
        role="dialog"
        aria-modal="true"
        :aria-label="achievement.event_name"
        @click.self="emit('close')"
      >
        <figure class="sheet" :style="{ '--medal': medal(achievement.place) }">
          <button
            ref="closeBtn"
            type="button"
            class="close"
            :aria-label="t('achievements.photoClose')"
            @click="emit('close')"
          >
            ✕
          </button>
          <img :src="achievement.photo_url" :alt="alt ?? achievement.event_name" class="photo" />
          <figcaption class="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3">
            <span class="medal" aria-hidden="true">{{ achievement.place }}</span>
            <span class="min-w-0 flex-1">
              <span class="block truncate font-display text-lg font-bold leading-tight sm:text-xl">{{ achievement.event_name }}</span>
              <span class="mt-0.5 block text-xs text-white/65 sm:text-sm">{{ formatDate(achievement.event_date, locale) }}</span>
            </span>
            <span class="flex flex-wrap gap-1.5">
              <span class="place">{{ placeLabel(achievement.place) }}</span>
              <span v-if="achievement.level" class="level">{{ t('achievements.level', { level: achievement.level }) }}</span>
            </span>
          </figcaption>
        </figure>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.backdrop {
  padding-top: max(12px, env(safe-area-inset-top, 0px));
  padding-bottom: max(12px, env(safe-area-inset-bottom, 0px));
  background: rgb(6 0 20 / 0.82);
  backdrop-filter: blur(6px);
}
.sheet {
  position: relative;
  display: flex;
  width: min(100%, 1100px);
  max-height: 100%;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--medal) 55%, transparent);
  border-radius: 22px;
  background: rgb(20 8 38 / 0.96);
  box-shadow:
    0 24px 60px -20px color-mix(in srgb, var(--medal) 55%, transparent),
    0 20px 50px rgb(0 0 0 / 0.6);
}
/* Whole, never cropped; as big as the screen allows under the caption. */
.photo {
  display: block;
  width: 100%;
  min-height: 0;
  flex: 1 1 auto;
  object-fit: contain;
  background: #0b0418;
}
.close {
  position: absolute;
  top: 10px;
  right: 10px;
  z-index: 1;
  display: flex;
  width: 44px;
  height: 44px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: rgb(11 5 24 / 0.65);
  font-size: 18px;
  color: #fff;
  box-shadow: 0 0 0 1px rgb(255 255 255 / 0.2);
  backdrop-filter: blur(4px);
}
.close:hover {
  background: rgb(11 5 24 / 0.85);
}
.medal {
  display: flex;
  width: 40px;
  height: 40px;
  flex: none;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fff 0%, var(--medal) 45%, color-mix(in srgb, var(--medal) 60%, #000) 100%);
  box-shadow: 0 0 0 2px rgb(10 4 22 / 0.8);
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 800;
  color: #1a0f05;
}
.place {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 11px;
  border-radius: 999px;
  background: var(--medal);
  font-size: 13px;
  font-weight: 700;
  color: #1a0f05;
}
.level {
  display: inline-flex;
  align-items: center;
  height: 26px;
  padding: 0 11px;
  border: 1px solid rgb(255 255 255 / 0.2);
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
}
.pop-enter-active,
.pop-leave-active {
  transition: opacity 0.2s ease;
}
.pop-enter-active .sheet,
.pop-leave-active .sheet {
  transition: transform 0.25s cubic-bezier(0.2, 0.9, 0.3, 1.2);
}
.pop-enter-from,
.pop-leave-to {
  opacity: 0;
}
.pop-enter-from .sheet,
.pop-leave-to .sheet {
  transform: scale(0.9);
}
@media (prefers-reduced-motion: reduce) {
  .pop-enter-active .sheet,
  .pop-leave-active .sheet {
    transition: none;
  }
}
</style>
