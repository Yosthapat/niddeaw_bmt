<script setup lang="ts">
// Hall of Fame: tournaments members played outside the club and the place
// they took there (TrophyCabinet). The club's own all-time ranking lives on
// the ranking page, not here.
import { useI18n } from 'vue-i18n'
import PageBanner from '@/components/common/PageBanner.vue'
import TrophyCabinet from '@/components/ranking/TrophyCabinet.vue'

const { t } = useI18n()
</script>

<template>
  <main class="pb-12 sm:pb-20">
    <PageBanner :eyebrow="t('achievements.eyebrow')" title="Hall of Fame" :sub="t('hallOfFame.subtitle')" mascot="/tiers/absinthe.webp" />

    <div class="home-world">
      <div class="mx-auto max-w-[1200px] px-3 pt-6 sm:px-6 sm:pt-10">
        <TrophyCabinet />
      </div>
    </div>
  </main>
</template>
