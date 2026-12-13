<script setup lang="ts">
// The place a trophy was for, as a crown: gold for the champion, silver
// for second, bronze for third. A tall five-point crown, tipped a little
// as if set down on the photo, with a sparkle. Past third there is no
// crown to give, so the place stays a number on a pink disc.
import { computed, useId } from 'vue'

const props = defineProps<{ place: number }>()
const id = useId()

// light → mid → dark, a metal lit from the top left
const METAL: Record<number, [string, string, string]> = {
  1: ['#fff6c2', '#ffcf3a', '#b77a06'],
  2: ['#ffffff', '#d4d9e4', '#7d8597'],
  3: ['#ffd9bd', '#d98a55', '#8a4a22'],
}
const metal = computed(() => METAL[props.place])
</script>

<template>
  <span class="place-crown">
    <svg v-if="metal" viewBox="0 0 72 60" aria-hidden="true">
      <defs>
        <linearGradient :id="`${id}-m`" x1="0.15" y1="0" x2="0.85" y2="1">
          <stop offset="0" :stop-color="metal[0]" />
          <stop offset="0.45" :stop-color="metal[1]" />
          <stop offset="1" :stop-color="metal[2]" />
        </linearGradient>
        <linearGradient :id="`${id}-b`" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" :stop-color="metal[1]" />
          <stop offset="1" :stop-color="metal[2]" />
        </linearGradient>
      </defs>
      <g transform="rotate(-14 36 34)">
        <g stroke="#1a0f05" stroke-width="2.2" stroke-linejoin="round">
          <!-- the five points -->
          <path d="M10 44 Q8 28 6 16 L18 30 L26 10 L36 28 L46 10 L54 30 L66 16 Q64 28 62 44 Z" :fill="`url(#${id}-m)`" />
          <!-- the band -->
          <path d="M9 42 Q36 36 63 42 L63 52 Q36 46 9 52 Z" :fill="`url(#${id}-b)`" />
          <circle cx="6" cy="14" r="3.4" :fill="metal[0]" />
          <circle cx="26" cy="8" r="3.6" :fill="metal[0]" />
          <circle cx="46" cy="8" r="3.6" :fill="metal[0]" />
          <circle cx="66" cy="14" r="3.4" :fill="metal[0]" />
          <path d="M36 14 L39 21 L36 28 L33 21 Z" fill="#ff4fa8" />
        </g>
        <!-- jewels on the band, and a shine down the left -->
        <circle cx="22" cy="46.5" r="2.4" fill="#5ad1ff" />
        <circle cx="36" cy="45" r="2.8" fill="#ff4fa8" />
        <circle cx="50" cy="46.5" r="2.4" fill="#5ad1ff" />
        <path d="M13 38 Q11.5 30 10.5 23" fill="none" stroke="#fff" stroke-opacity="0.6" stroke-width="2" stroke-linecap="round" />
      </g>
      <path class="sparkle" d="M66 0 L68 6 L74 8 L68 10 L66 16 L64 10 L58 8 L64 6 Z" fill="#fff" />
    </svg>
    <span v-else class="disc">{{ place }}</span>
  </span>
</template>

<style scoped>
.place-crown {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  container-type: inline-size;
}
.place-crown svg {
  width: 100%;
  height: auto;
  overflow: visible;
  filter: drop-shadow(0 3px 6px rgb(6 0 20 / 0.7));
}
.sparkle {
  transform-box: fill-box;
  transform-origin: center;
  animation: twinkle 2.4s ease-in-out infinite;
}
@keyframes twinkle {
  0%, 100% { opacity: 0.9; transform: scale(1); }
  50% { opacity: 0.35; transform: scale(0.6); }
}
@media (prefers-reduced-motion: reduce) {
  .sparkle {
    animation: none;
  }
}
.disc {
  display: flex;
  width: 80%;
  aspect-ratio: 1;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: radial-gradient(circle at 35% 30%, #fff 0%, #ff8fd0 45%, #a34b80 100%);
  box-shadow:
    0 0 0 2px rgb(10 4 22 / 0.8),
    0 4px 10px rgb(6 0 20 / 0.6);
  font-family: var(--font-display);
  font-size: 40cqi;
  font-weight: 800;
  color: #1a0f05;
}
</style>
