<script setup lang="ts">
// A member's trophies from tournaments outside the club, on their profile:
// the podium photo with the medal on it, the event, the place and level.
// Only this member's own: partners are on the Hall of Fame's cabinet, not
// here. Nothing at all for a member without one.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { getAchievements } from '@/api/public'
import type { Achievement } from '@/types'
import { formatDate } from '@/utils/format'
import TrophyPhotoViewer from '@/components/ranking/TrophyPhotoViewer.vue'

const props = defineProps<{ playerId: string }>()
const { t, locale } = useI18n()

const items = ref<Achievement[]>([])
// The one whose photo is open big, if any.
const viewing = ref<Achievement | null>(null)
onMounted(async () => {
  try {
    items.value = await getAchievements(props.playerId)
  } catch {
    // a profile without its trophies still works; nothing to say
  }
})

const MEDAL: Record<number, string> = { 1: '#ffd34d', 2: '#d9dde8', 3: '#e39a6a' }
const medal = (place: number): string => MEDAL[place] ?? '#ff8fd0'
const placeLabel = (place: number): string =>
  place === 1 ? t('achievements.place1') : t('achievements.placeN', { n: place })

const best = computed(() => Math.min(...items.value.map((a) => a.place)))
</script>

<template>
  <section v-if="items.length" class="trophies world-card p-4" :style="{ '--medal': medal(best) }">
    <div class="flex items-baseline justify-between gap-2">
      <div>
        <p class="world-eyebrow">TROPHIES</p>
        <h2 class="world-title mt-0.5 text-lg">{{ t('achievements.profileTitle') }}</h2>
      </div>
      <span class="count" aria-hidden="true">🏆 {{ items.length }}</span>
    </div>

    <ul class="mt-3 space-y-3">
      <li v-for="a in items" :key="a.id" class="row" :style="{ '--medal': medal(a.place) }">
        <button
          v-if="a.photo_url"
          type="button"
          class="thumb cursor-zoom-in"
          :aria-label="t('achievements.photoOpen', { event: a.event_name })"
          @click="viewing = a"
        >
          <img :src="a.photo_url" alt="" loading="lazy" class="h-full w-full object-cover" />
          <span class="medal" aria-hidden="true">{{ a.place }}</span>
        </button>
        <div v-else class="thumb">
          <span class="flex h-full items-center justify-center text-2xl" aria-hidden="true">🏆</span>
          <span class="medal" aria-hidden="true">{{ a.place }}</span>
        </div>
        <div class="min-w-0 flex-1">
          <p class="truncate font-display text-base font-bold leading-tight">{{ a.event_name }}</p>
          <p class="mt-1 flex flex-wrap items-center gap-1.5">
            <span class="place">{{ placeLabel(a.place) }}</span>
            <span v-if="a.level" class="level">{{ t('achievements.level', { level: a.level }) }}</span>
          </p>
          <p class="mt-1 truncate text-xs text-white/60">{{ formatDate(a.event_date, locale) }}</p>
        </div>
      </li>
    </ul>

    <RouterLink to="/hall-of-fame" class="mt-3 inline-flex min-h-11 items-center text-xs font-semibold text-brand-pink-light hover:underline">
      {{ t('achievements.seeAll') }} →
    </RouterLink>

    <TrophyPhotoViewer :achievement="viewing" @close="viewing = null" />
  </section>
</template>

<style scoped>
.trophies {
  border-color: color-mix(in srgb, var(--medal) 50%, transparent);
  box-shadow: 0 16px 34px -18px color-mix(in srgb, var(--medal) 60%, transparent);
}
.count {
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 700;
  color: var(--medal);
}
.row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.thumb {
  position: relative;
  width: 84px;
  flex: none;
  aspect-ratio: 4 / 3;
  overflow: visible;
  border-radius: 12px;
  background: linear-gradient(160deg, #4a2470, #1c0e33);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--medal) 70%, transparent);
}
button.thumb:focus-visible {
  outline: 3px solid var(--medal);
  outline-offset: 2px;
}
.thumb img {
  border-radius: 12px;
  object-position: 50% 30%;
}
.medal {
  position: absolute;
  right: -8px;
  bottom: -8px;
  display: flex;
  width: 30px;
  height: 30px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fff 0%, var(--medal) 45%, color-mix(in srgb, var(--medal) 60%, #000) 100%);
  box-shadow:
    0 0 0 2px rgb(10 4 22 / 0.8),
    0 4px 10px rgb(6 0 20 / 0.6);
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 800;
  color: #1a0f05;
}
.place {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 9px;
  border-radius: 999px;
  background: var(--medal);
  font-size: 12px;
  font-weight: 700;
  color: #1a0f05;
}
.level {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 9px;
  border: 1px solid rgb(255 255 255 / 0.2);
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
</style>
