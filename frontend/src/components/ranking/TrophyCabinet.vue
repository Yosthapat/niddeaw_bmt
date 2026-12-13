<script setup lang="ts">
// The Hall of Fame: tournaments members played outside
// the club and the place they took — "Moree & Ballmu, รางวัลที่ 2, มือ BGO,
// MUNDEE CUP". Newest first. One card each: the podium photo with the
// medal pinned to it, the event over the bottom of the photo, then who
// went (members link to their profiles; a partner from outside the club
// is just a name).
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink } from 'vue-router'
import { getAchievements } from '@/api/public'
import type { Achievement } from '@/types'
import PlayerAvatar from '@/components/players/PlayerAvatar.vue'
import HudSkeletonBlock from '@/components/common/HudSkeletonBlock.vue'
import TrophyPhotoViewer from '@/components/ranking/TrophyPhotoViewer.vue'
import { onRevisit } from '@/composables/useRevisit'
import { formatDate } from '@/utils/format'

const { t, locale } = useI18n()

const items = ref<Achievement[]>([])
// The one whose photo is open big, if any.
const viewing = ref<Achievement | null>(null)
const loading = ref(true)
const error = ref(false)

async function load(): Promise<void> {
  try {
    items.value = await getAchievements()
    error.value = false
  } catch {
    // On a revisit, what is already on screen stays rather than an error.
    if (!items.value.length) error.value = true
  } finally {
    loading.value = false
  }
}
onMounted(load)
onRevisit(load)

// Gold, silver, bronze; anything past third in the club's pink.
const MEDAL: Record<number, string> = { 1: '#ffd34d', 2: '#d9dde8', 3: '#e39a6a' }
const medal = (place: number): string => MEDAL[place] ?? '#ff8fd0'

const placeLabel = (place: number): string =>
  place === 1 ? t('achievements.place1') : t('achievements.placeN', { n: place })

function names(a: Achievement): string {
  return [...a.players.map((p) => p.nickname), ...a.guest_names].join(' & ')
}
</script>

<template>
  <section :aria-label="t('achievements.title')">
    <div v-if="loading" class="grid gap-4 sm:grid-cols-2 sm:gap-5">
      <HudSkeletonBlock v-for="i in 2" :key="i" :delay="i * 80" class="aspect-[4/4.2] rounded-[22px]" />
    </div>
    <p v-else-if="error" class="world-card p-5 text-status-error">{{ t('achievements.loadError') }}</p>
    <p v-else-if="!items.length" class="world-card p-5 text-white/65">{{ t('achievements.empty') }}</p>

    <ol v-else class="grid gap-4 sm:gap-5" :class="items.length > 1 ? 'sm:grid-cols-2' : 'mx-auto max-w-[640px]'">
      <li v-for="(a, i) in items" :id="`trophy-${a.id}`" :key="a.id" v-reveal="i" class="scroll-mt-24">
        <article class="trophy flex h-full flex-col" :style="{ '--medal': medal(a.place) }">
          <div class="shot">
            <img
              v-if="a.photo_url"
              :src="a.photo_url"
              :alt="t('achievements.photoAlt', { names: names(a), event: a.event_name })"
              loading="lazy"
              class="h-full w-full object-cover"
            />
            <span v-else class="shot-empty" aria-hidden="true">🏆</span>
            <span class="medal" :aria-label="placeLabel(a.place)">
              <span class="medal-no">{{ a.place }}</span>
            </span>
            <div class="caption">
              <h3 class="truncate font-display text-xl font-bold sm:text-2xl">{{ a.event_name }}</h3>
              <p class="text-xs text-white/75 sm:text-sm">{{ formatDate(a.event_date, locale) }}</p>
            </div>
            <!-- Over the whole photo, so a tap anywhere on it opens it big. -->
            <button
              v-if="a.photo_url"
              type="button"
              class="open"
              :aria-label="t('achievements.photoOpen', { event: a.event_name })"
              @click="viewing = a"
            >
              <span class="open-hint" aria-hidden="true">⤢</span>
            </button>
          </div>

          <div class="flex flex-1 flex-col gap-3 p-3.5 sm:p-4">
            <p class="flex flex-wrap items-center gap-2">
              <span class="place-chip">{{ placeLabel(a.place) }}</span>
              <span v-if="a.level" class="level-chip">{{ t('achievements.level', { level: a.level }) }}</span>
            </p>
            <ul class="flex flex-wrap gap-2">
              <li v-for="p in a.players" :key="p.id">
                <RouterLink :to="`/members/${p.id}`" class="who">
                  <PlayerAvatar :name="p.nickname" :avatar-url="p.avatar_url" :player-id="p.id" size="sm" round />
                  <span class="truncate font-semibold">{{ p.nickname }}</span>
                </RouterLink>
              </li>
              <li v-for="g in a.guest_names" :key="`g-${g}`">
                <span class="who guest">
                  <PlayerAvatar :name="g" size="sm" round />
                  <span class="truncate font-semibold">{{ g }}</span>
                </span>
              </li>
            </ul>
          </div>
        </article>
      </li>
    </ol>

    <TrophyPhotoViewer
      :achievement="viewing"
      :alt="viewing ? t('achievements.photoAlt', { names: names(viewing), event: viewing.event_name }) : undefined"
      @close="viewing = null"
    />
  </section>
</template>

<style scoped>
.trophy {
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--medal) 55%, transparent);
  border-radius: 22px;
  background:
    linear-gradient(160deg, rgb(255 255 255 / 0.12), rgb(255 255 255 / 0.03) 55%),
    rgb(30 12 56 / 0.75);
  box-shadow:
    inset 0 1px 1px rgb(255 255 255 / 0.25),
    0 18px 36px -18px color-mix(in srgb, var(--medal) 60%, transparent),
    0 10px 24px rgb(6 0 20 / 0.5);
}
.shot {
  position: relative;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  background:
    radial-gradient(70% 60% at 50% 35%, color-mix(in srgb, var(--medal) 35%, transparent), transparent),
    linear-gradient(160deg, #4a2470, #1c0e33);
}
.shot img {
  object-position: 50% 30%;
}
.shot-empty {
  display: flex;
  height: 100%;
  align-items: center;
  justify-content: center;
  font-size: 72px;
  filter: drop-shadow(0 8px 16px rgb(6 0 20 / 0.6));
}
.open {
  position: absolute;
  inset: 0;
  cursor: zoom-in;
}
.open:focus-visible {
  outline: 3px solid var(--medal);
  outline-offset: -3px;
  border-radius: 22px 22px 0 0;
}
/* Says the photo opens: a small corner badge, brighter on hover. */
.open-hint {
  position: absolute;
  top: 12px;
  right: 12px;
  display: flex;
  width: 36px;
  height: 36px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: rgb(11 5 24 / 0.55);
  box-shadow: 0 0 0 1px rgb(255 255 255 / 0.25);
  font-size: 18px;
  color: #fff;
  backdrop-filter: blur(4px);
  transition: background 0.2s, transform 0.2s;
}
.open:hover .open-hint {
  background: rgb(11 5 24 / 0.8);
  transform: scale(1.08);
}
/* The event's name sits over the bottom of the photo. */
.caption {
  position: absolute;
  inset: auto 0 0;
  padding: 36px 14px 10px;
  background: linear-gradient(transparent, rgb(10 4 22 / 0.92) 70%);
}
.caption h3 {
  line-height: 1.1;
  text-shadow: 0 2px 10px rgb(6 0 20 / 0.8);
}
.medal {
  position: absolute;
  top: 10px;
  left: 10px;
  display: flex;
  width: 52px;
  height: 52px;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fff 0%, var(--medal) 45%, color-mix(in srgb, var(--medal) 60%, #000) 100%);
  box-shadow:
    0 0 0 3px rgb(10 4 22 / 0.7),
    0 8px 18px rgb(6 0 20 / 0.6),
    0 0 26px color-mix(in srgb, var(--medal) 55%, transparent);
}
.medal-no {
  font-family: var(--font-display);
  font-size: 26px;
  font-weight: 800;
  color: #1a0f05;
}
.place-chip {
  display: inline-flex;
  align-items: center;
  height: 28px;
  padding: 0 12px;
  border-radius: 999px;
  background: var(--medal);
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 700;
  color: #1a0f05;
}
.level-chip {
  display: inline-flex;
  align-items: center;
  height: 28px;
  padding: 0 12px;
  border: 1px solid rgb(255 255 255 / 0.2);
  border-radius: 999px;
  background: rgb(255 255 255 / 0.07);
  font-size: 13px;
  font-weight: 600;
}
.who {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 4px 14px 4px 4px;
  border: 1px solid rgb(255 255 255 / 0.14);
  border-radius: 999px;
  background: rgb(255 255 255 / 0.06);
  transition: background 0.2s, border-color 0.2s;
}
a.who:hover {
  border-color: rgb(255 143 208 / 0.6);
  background: rgb(255 143 208 / 0.12);
}
.who.guest {
  color: rgb(255 255 255 / 0.8);
}
@media (min-width: 640px) {
  .medal {
    width: 60px;
    height: 60px;
  }
  .medal-no {
    font-size: 30px;
  }
}
</style>
