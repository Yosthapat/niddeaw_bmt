<script setup lang="ts">
// A member's NIDDEAW LICENSE on their profile, for everyone to see: how they
// say they play, the club's numbers, their gear. Nothing without one.
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { getPlayerCourtId } from '@/api/public'
import type { PlayerProfile } from '@/types'
import { usePassStylesStore } from '@/stores/passStyles'
import { CARD_NAME, type PublicCourtId } from '@/utils/courtId'
import CourtIdCard from '@/components/courtid/CourtIdCard.vue'

const props = defineProps<{ profile: PlayerProfile }>()
const { t } = useI18n()
const passStyles = usePassStylesStore()

const card = ref<PublicCourtId | null>(null)
onMounted(async () => {
  try {
    card.value = await getPlayerCourtId(props.profile.player.id)
  } catch {
    // the profile works without it; nothing to say
  }
})

const stats = computed(() => ({
  rank: props.profile.elo_rank || null,
  winRate: props.profile.games ? (props.profile.wins / props.profile.games) * 100 : null,
  games: props.profile.games,
  bestStreak: card.value?.best_streak ?? 0,
}))
</script>

<template>
  <section v-if="card" class="cid-wrap">
    <p class="head">
      <span>{{ CARD_NAME.join(' ') }}</span>
      <small>{{ t('courtId.profileSub') }}</small>
    </p>
    <CourtIdCard
      :card="card"
      :player="profile.player"
      :stats="stats"
      :skin="passStyles.cardOf(profile.player.id) ?? 'member'"
    />
  </section>
</template>

<style scoped>
.head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin: 0 4px 8px;
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.12em;
  color: rgb(255 255 255 / 0.75);
}
.head small {
  font-family: var(--font-body);
  font-weight: 400;
  letter-spacing: 0;
  font-size: 11px;
  color: rgb(255 255 255 / 0.45);
}
</style>
