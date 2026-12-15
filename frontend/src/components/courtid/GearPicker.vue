<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { findItem, gearName, gearPicture, type Catalog, type Gear, type GearIn, type GearSlot } from '@/utils/courtId'

// One piece of gear: pick it from the catalogue (search, or narrow by
// brand) or type it in when it isn't there. The list opens in place
// rather than floating, so a LINE window never clips it.
const props = defineProps<{ slot: GearSlot; label: string; catalog: Catalog | null; modelValue: Gear | null }>()
const emit = defineEmits<{ 'update:modelValue': [GearIn | null] }>()
const { t } = useI18n()

const open = ref(false)
const query = ref('')
const brand = ref<string | null>(null)
const box = ref<HTMLInputElement | null>(null)
const SHOW = 40

const items = computed(() => props.catalog?.items[props.slot] ?? [])
const brands = computed(() => [...new Set(items.value.map((i) => i.brand))])
const norm = (s: string): string => s.toLowerCase().replace(/[\s\-_.]+/g, '')
const matches = computed(() => {
  const q = norm(query.value)
  return items.value.filter(
    (i) => (!brand.value || i.brand === brand.value) && (!q || norm(`${i.brand}${i.model}`).includes(q) || norm(i.model).includes(q)),
  )
})
const shown = computed(() => matches.value.slice(0, SHOW))
const typed = computed(() => query.value.trim())
const current = computed(() => (props.modelValue ? gearName(props.modelValue) : ''))
const picture = computed(() => gearPicture(props.catalog, props.slot, props.modelValue, true))
const known = computed(() => !!findItem(props.catalog, props.slot, props.modelValue))

async function toggle(): Promise<void> {
  open.value = !open.value
  if (open.value) {
    query.value = ''
    await nextTick()
    box.value?.focus()
  }
}
function pick(i: { brand: string; model: string }): void {
  emit('update:modelValue', { brand: i.brand, model: i.model, custom: false, tension: props.modelValue?.tension ?? null })
  open.value = false
}
function useTyped(): void {
  if (!typed.value) return
  emit('update:modelValue', { brand: brand.value, model: typed.value.slice(0, 60), custom: true, tension: props.modelValue?.tension ?? null })
  open.value = false
}
function clear(): void {
  emit('update:modelValue', null)
  open.value = false
}
const hl = (model: string): { pre: string; hit: string; post: string } => {
  const q = typed.value.toLowerCase()
  const at = q ? model.toLowerCase().indexOf(q) : -1
  return at < 0 ? { pre: model, hit: '', post: '' } : { pre: model.slice(0, at), hit: model.slice(at, at + q.length), post: model.slice(at + q.length) }
}
</script>

<template>
  <div class="gp">
    <p class="lb">{{ label }}</p>
    <button type="button" class="cb" :class="{ open }" :aria-expanded="open" @click="toggle">
      <span class="th"><img v-if="picture" :src="picture" alt="" /><i v-else aria-hidden="true">+</i></span>
      <span class="q" :class="{ ph: !current }">{{ current || t('courtId.pickPlaceholder') }}</span>
      <span v-if="modelValue?.custom" class="own">{{ t('courtId.typedTag') }}</span>
      <span class="car" aria-hidden="true">{{ open ? '▴' : '▾' }}</span>
    </button>

    <div v-if="open" class="dd">
      <input
        ref="box"
        v-model="query"
        class="search"
        type="search"
        maxlength="60"
        :placeholder="t('courtId.searchPlaceholder')"
        @keydown.enter.prevent="shown.length === 1 ? pick(shown[0]!) : useTyped()"
      />
      <div class="brands">
        <button type="button" :class="{ on: !brand }" @click="brand = null">{{ t('courtId.allBrands') }}</button>
        <button v-for="b in brands" :key="b" type="button" :class="{ on: brand === b }" @click="brand = brand === b ? null : b">{{ b }}</button>
      </div>
      <ul class="list" role="listbox">
        <li v-for="i in shown" :key="`${i.brand}|${i.model}`">
          <button
            type="button"
            role="option"
            :aria-selected="!!modelValue && !modelValue.custom && modelValue.model === i.model && modelValue.brand === i.brand"
            @click="pick(i)"
          >
            <span class="th"><img :src="i.thumb" alt="" loading="lazy" decoding="async" /></span>
            <span class="nm">
              <small>{{ i.brand }}</small>
              <b>{{ hl(i.model).pre }}<mark>{{ hl(i.model).hit }}</mark>{{ hl(i.model).post }}</b>
            </span>
          </button>
        </li>
        <li v-if="!shown.length" class="none">{{ t('courtId.noMatch') }}</li>
        <li v-if="matches.length > SHOW" class="more">{{ t('courtId.moreMatches', { n: matches.length - SHOW }) }}</li>
      </ul>
      <button v-if="typed" type="button" class="typed" @click="useTyped">＋ {{ t('courtId.useTyped', { text: typed }) }}</button>
      <p v-else class="hint">✎ {{ t('courtId.typeHint') }}</p>
      <button v-if="modelValue" type="button" class="clear" @click="clear">{{ t('courtId.clearGear') }}</button>
    </div>
    <p v-if="modelValue && !modelValue.custom && catalog && !known" class="warn">{{ t('courtId.unknownGear') }}</p>
  </div>
</template>

<style scoped>
.lb {
  margin-bottom: 3px;
  font-family: var(--font-display);
  font-size: 10px;
  letter-spacing: 0.1em;
  color: rgb(255 255 255 / 0.55);
}
.cb {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 8px;
  padding: 5px 9px 5px 5px;
  border-radius: 10px;
  text-align: left;
  border: 1px solid rgb(255 255 255 / 0.16);
  background: rgb(255 255 255 / 0.03);
}
.cb.open {
  border-color: #ea4ca4;
  box-shadow: 0 0 0 3px rgb(234 76 164 / 0.2);
}
.th {
  display: grid;
  place-items: center;
  flex: none;
  width: 30px;
  height: 30px;
  overflow: hidden;
  border-radius: 7px;
  background: #fff;
}
.th img {
  max-width: 100%;
  max-height: 100%;
  object-fit: contain;
}
.th i {
  font-style: normal;
  color: #ea4ca4;
  font-weight: 700;
}
.q {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}
.q.ph {
  color: rgb(255 255 255 / 0.4);
}
.own {
  flex: none;
  font-size: 9.5px;
  padding: 1px 6px;
  border-radius: 99px;
  color: #7ff0b4;
  background: rgb(127 240 180 / 0.12);
  border: 1px solid rgb(127 240 180 / 0.35);
}
.car {
  color: rgb(255 255 255 / 0.5);
  font-size: 10px;
}
.dd {
  margin-top: 5px;
  overflow: hidden;
  border-radius: 12px;
  border: 1px solid rgb(234 76 164 / 0.45);
  background: #1e1218;
  box-shadow: 0 12px 30px rgb(0 0 0 / 0.6);
}
.search {
  display: block;
  width: 100%;
  padding: 9px 11px;
  font-size: 14px;
  color: #fff;
  background: transparent;
  border-bottom: 1px solid rgb(255 255 255 / 0.08);
  outline: none;
}
.brands {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 7px 10px 4px;
}
.brands button {
  font-size: 10.5px;
  padding: 2px 8px;
  border-radius: 99px;
  border: 1px solid rgb(255 255 255 / 0.15);
  color: rgb(255 255 255 / 0.75);
}
.brands button.on {
  border-color: #ea4ca4;
  color: #fff;
  background: rgb(234 76 164 / 0.25);
}
.list {
  max-height: 260px;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.list button {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 9px;
  padding: 5px 10px;
  text-align: left;
}
.list button[aria-selected='true'] {
  background: rgb(234 76 164 / 0.18);
}
.nm {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.2;
}
.nm small {
  font-family: var(--font-display);
  font-size: 9px;
  letter-spacing: 0.12em;
  color: #f6a9cd;
}
.nm b {
  font-size: 12.5px;
  font-weight: 500;
}
mark {
  background: none;
  color: #ff8fd0;
  font-weight: 700;
}
.none,
.more {
  padding: 8px 11px;
  font-size: 11.5px;
  color: rgb(255 255 255 / 0.45);
}
.typed,
.hint {
  display: block;
  width: 100%;
  padding: 9px 11px;
  text-align: left;
  font-size: 12px;
  color: #7ff0b4;
  border-top: 1px solid rgb(255 255 255 / 0.08);
}
.hint {
  color: rgb(255 255 255 / 0.5);
}
.clear {
  display: block;
  width: 100%;
  padding: 8px 11px;
  text-align: left;
  font-size: 11.5px;
  color: #ff9db0;
  border-top: 1px solid rgb(255 255 255 / 0.08);
}
.warn {
  margin-top: 3px;
  font-size: 10.5px;
  color: #ffcf7a;
}
</style>
