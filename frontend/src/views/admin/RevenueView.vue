<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import * as adminApi from '@/api/admin'
import { useConfirmDialog } from '@/composables/useConfirmDialog'
import type { DailyRevenue, Expense, IncomeSource, OtherIncome, ShopRevenue } from '@/types'
import type { CreditSummary, PassAdmin } from '@/api/admin'
import { compressImage } from '@/utils/imageCompression'
import ReceiptThumb from '@/components/admin/ReceiptThumb.vue'
import AdminNav from '@/components/layout/AdminNav.vue'
import { formatDateWithWeekday, money } from '@/utils/format'
import { MAX_BAHT } from '@/utils/limits'
import { apiErrorMessage } from '@/api/errors'

const { t, locale } = useI18n()
const { confirm } = useConfirmDialog()

const SOURCES: IncomeSource[] = ['sponsor', 'investment', 'other']

function todayIso(): string {
  return new Date().toISOString().slice(0, 10)
}

const daily = ref<DailyRevenue[]>([])
const shop = ref<ShopRevenue | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)


function formatDate(isoDate: string): string {
  return formatDateWithWeekday(isoDate, locale.value)
}

// Dues money: bills less what members paid with credit, whose baht is
// counted once, under top-ups, when it came in.
const creditUsed = computed(() => daily.value.reduce((sum, d) => sum + (d.credit_amount ?? 0), 0))
const billingTotal = computed(() => daily.value.reduce((sum, d) => sum + d.total_amount - (d.credit_amount ?? 0), 0))
const grandPaid = computed(() => daily.value.reduce((sum, d) => sum + d.paid_amount, 0))
const grandUnpaid = computed(() => daily.value.reduce((sum, d) => sum + d.unpaid_amount, 0))
const shopTotal = computed(() => shop.value?.total ?? 0)
// Baht taken for club credit, less any paid back (what the credit later
// pays for is not money in again).
const credit = ref<CreditSummary | null>(null)
const creditFailed = ref(false)
const creditTotal = computed(() => (credit.value ? credit.value.cash_in - credit.value.cash_out : 0))
// Niddeaw Pass, bought with credit: its cash is already in creditTotal
const passes = ref<PassAdmin | null>(null)
// What running the club cost, and the dividends paid out apart from it:
// profit is money in less the running cost, never less the dividends.
const expenses = ref<Expense[] | null>(null)
const dividends = computed(() => (expenses.value ?? []).filter((e) => e.category === 'dividend').reduce((n, e) => n + e.amount, 0))
const runningCost = computed(() => (expenses.value ?? []).reduce((n, e) => n + e.amount, 0) - dividends.value)

/** One row per day that had either: the night's bills, the shop's
 * confirmed + delivered orders, or both. Newest first. */
interface Day {
  date: string
  dues: DailyRevenue | null
  shop: { amount: number; orders: number } | null
  credit: number
  /** Niddeaw Passes bought that day: paid with credit, not income */
  pass: { count: number; credits: number } | null
}
const days = computed<Day[]>(() => {
  const byDate = new Map<string, Day>()
  const day = (date: string): Day => {
    let found = byDate.get(date)
    if (!found) byDate.set(date, (found = { date, dues: null, shop: null, credit: 0, pass: null }))
    return found
  }
  for (const d of daily.value) day(d.date).dues = d
  for (const s of shop.value?.daily ?? []) day(s.date).shop = s
  for (const c of credit.value?.daily ?? []) day(c.date).credit += c.cash
  for (const x of passes.value?.daily ?? []) day(x.date).pass = x
  return [...byDate.values()].sort((a, b) => (a.date < b.date ? 1 : -1))
})

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    creditFailed.value = false
    // Credit failing on its own leaves dues and the shop on screen, without
    // waiting for it: the note under the totals says top-ups are missing.
    void adminApi.getCreditSummary().then(
      (summary) => {
        credit.value = summary
      },
      () => {
        credit.value = null
        creditFailed.value = true
      },
    )
    void adminApi.getExpenses().then(
      (e) => (expenses.value = e),
      () => (expenses.value = null),
    )
    // passes are shown beside the money, never added to it
    void adminApi.getPassAdmin().then(
      (p) => (passes.value = p),
      () => (passes.value = null),
    )
    ;[daily.value, shop.value] = await Promise.all([adminApi.getRevenue(), adminApi.getShopRevenue()])
  } catch (e) {
    error.value = apiErrorMessage(e, t('revenue.loadFailed'))
  } finally {
    loading.value = false
  }
}

// --- Other income (sponsor payments, investment injections, etc.) ---
const otherIncome = ref<OtherIncome[]>([])
const incomeLoading = ref(true)
const incomeLoadError = ref<string | null>(null)

const otherIncomeTotal = computed(() => otherIncome.value.reduce((sum, i) => sum + i.amount, 0))
// Money owners put in is not earned: left out of the operating profit
// (sponsor and other income stay in it).
const investment = computed(() => otherIncome.value.filter((i) => i.source === 'investment').reduce((sum, i) => sum + i.amount, 0))
const operating = computed(() => grandTotal.value - investment.value - runningCost.value)
// Credit members still hold was paid for but not yet played: the top-up
// counted it as money in, but until it is used it is still theirs, so it is
// not profit yet. What is left of the profit to share out is what has been
// earned less the dividends already paid.
const creditUnearned = computed(() => credit.value?.outstanding_baht ?? 0)
const earned = computed(() => operating.value - creditUnearned.value)
const toShare = computed(() => earned.value - dividends.value)
const grandTotal = computed(() => billingTotal.value + shopTotal.value + creditTotal.value + otherIncomeTotal.value)

function sourceLabel(source: IncomeSource): string {
  return t(`income.sourceLabels.${source}`)
}

async function loadIncome(): Promise<void> {
  incomeLoading.value = true
  incomeLoadError.value = null
  try {
    otherIncome.value = await adminApi.getOtherIncome()
  } catch (e) {
    incomeLoadError.value = apiErrorMessage(e, t('income.loadFailed'))
  } finally {
    incomeLoading.value = false
  }
}

const incomeForm = reactive({
  income_date: todayIso(),
  source: 'sponsor' as IncomeSource,
  source_name: '',
  amount: '',
  note: '',
})
// Behind a button, like every other "add" on the admin side: this page is
// read for its totals far more often than a sponsor payment is entered.
const addingIncome = ref(false)
const incomeFormFile = ref<File | null>(null)
const incomeFormFileInput = ref<HTMLInputElement | null>(null)
const savingIncome = ref(false)
const createIncomeError = ref<string | null>(null)

function onIncomeFormFileSelected(event: Event): void {
  const input = event.target as HTMLInputElement
  // Kept raw and compressed at submit time instead: compressing here lands
  // asynchronously (seconds, for a phone photo) and could set the file back
  // *after* resetIncomeForm() cleared it, silently attaching this slip to
  // whichever entry is saved next.
  incomeFormFile.value = input.files?.[0] ?? null
}

function resetIncomeForm(): void {
  incomeForm.income_date = todayIso()
  incomeForm.source = 'sponsor'
  incomeForm.source_name = ''
  incomeForm.amount = ''
  incomeForm.note = ''
  incomeFormFile.value = null
  // Clearing the ref alone doesn't clear the <input>'s own displayed
  // filename — it's not v-model-bound (file inputs can't be), so the DOM
  // element needs its value reset directly or "Choose File" keeps showing
  // the last pick after a successful save.
  if (incomeFormFileInput.value) incomeFormFileInput.value.value = ''
}

async function submitIncome(): Promise<void> {
  createIncomeError.value = null
  incomeRowError.value = null
  const amount = Number(incomeForm.amount)
  if (!amount || Math.round(amount * 100) <= 0) {
    createIncomeError.value = t('income.amountRequired')
    return
  }
  if (amount > MAX_BAHT) {
    createIncomeError.value = t('validation.tooLarge')
    return
  }
  if (!incomeForm.source_name.trim()) {
    createIncomeError.value = t('income.sourceNameRequired')
    return
  }
  savingIncome.value = true
  try {
    let created = await adminApi.createOtherIncome({
      income_date: incomeForm.income_date,
      source: incomeForm.source,
      source_name: incomeForm.source_name.trim(),
      amount,
      note: incomeForm.note.trim() || null,
    })
    if (incomeFormFile.value) {
      try {
        const slip = await compressImage(incomeFormFile.value)
        created = await adminApi.uploadOtherIncomeSlip(created.id, slip)
      } catch {
        incomeRowError.value = t('income.slipUploadFailed')
      }
    }
    otherIncome.value = [created, ...otherIncome.value]
    resetIncomeForm()
    addingIncome.value = false
  } catch (e) {
    createIncomeError.value = apiErrorMessage(e, t('income.createFailed'))
  } finally {
    savingIncome.value = false
  }
}

const incomeRowError = ref<string | null>(null)
const deletingIncomeId = ref<string | null>(null)
const uploadingSlipId = ref<string | null>(null)
const editingIncomeId = ref<string | null>(null)
const editIncomeForm = reactive({
  income_date: '',
  source: 'sponsor' as IncomeSource,
  source_name: '',
  amount: '',
  note: '',
})
const savingIncomeEdit = ref(false)

function startEditIncome(income: OtherIncome): void {
  editingIncomeId.value = income.id
  editIncomeForm.income_date = income.income_date
  editIncomeForm.source = income.source
  editIncomeForm.source_name = income.source_name
  editIncomeForm.amount = String(income.amount)
  editIncomeForm.note = income.note ?? ''
}

async function saveIncomeEdit(income: OtherIncome): Promise<void> {
  const amount = Number(editIncomeForm.amount)
  if (!amount || Math.round(amount * 100) <= 0) {
    incomeRowError.value = t('income.amountRequired')
    return
  }
  if (amount > MAX_BAHT) {
    incomeRowError.value = t('validation.tooLarge')
    return
  }
  if (!editIncomeForm.source_name.trim()) {
    incomeRowError.value = t('income.sourceNameRequired')
    return
  }
  savingIncomeEdit.value = true
  incomeRowError.value = null
  try {
    const updated = await adminApi.updateOtherIncome(income.id, {
      income_date: editIncomeForm.income_date,
      source: editIncomeForm.source,
      source_name: editIncomeForm.source_name.trim(),
      amount,
      note: editIncomeForm.note.trim() || null,
    })
    otherIncome.value = otherIncome.value.map((i) => (i.id === updated.id ? updated : i))
    editingIncomeId.value = null
  } catch (e) {
    incomeRowError.value = apiErrorMessage(e, t('income.updateFailed'))
  } finally {
    savingIncomeEdit.value = false
  }
}

async function removeIncome(income: OtherIncome): Promise<void> {
  if (!(await confirm({ title: t('common.delete'), message: t('income.deleteConfirm'), danger: true }))) return
  deletingIncomeId.value = income.id
  incomeRowError.value = null
  try {
    await adminApi.deleteOtherIncome(income.id)
    otherIncome.value = otherIncome.value.filter((i) => i.id !== income.id)
  } catch (e) {
    incomeRowError.value = apiErrorMessage(e, t('income.deleteFailed'))
  } finally {
    deletingIncomeId.value = null
  }
}

async function onRowSlipSelected(event: Event, income: OtherIncome): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  incomeRowError.value = null
  uploadingSlipId.value = income.id
  try {
    const updated = await adminApi.uploadOtherIncomeSlip(income.id, await compressImage(file))
    otherIncome.value = otherIncome.value.map((i) => (i.id === updated.id ? updated : i))
  } catch (e) {
    incomeRowError.value = apiErrorMessage(e, t('income.slipUploadFailed'))
  } finally {
    uploadingSlipId.value = null
    input.value = ''
  }
}

onMounted(async () => {
  await Promise.all([load(), loadIncome()])
})
</script>

<template>
  <AdminNav />
  <main class="mx-auto max-w-3xl px-4 py-6">
    <h1 class="sr-only">{{ t('admin.nav.revenue') }}</h1>

    <p v-if="loading" class="mt-6 text-white/60">{{ t('common.loading') }}</p>
    <p v-else-if="error" class="mt-6 text-status-error">{{ error }}</p>
    <p v-if="!loading && !error && creditFailed" class="mt-6 text-sm text-[#ffb08a]" role="status">{{ t('dashboard.creditMissing') }}</p>

    <template v-else>
      <div v-if="days.length > 0 || otherIncome.length > 0" class="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-5 sm:gap-2.5">
        <div class="hud-panel col-span-2 border border-brand-pink/40 bg-brand-surface p-3 text-center sm:col-span-1">
          <p class="text-xs tracking-wide text-white/40 uppercase">{{ t('revenue.grandTotal') }}</p>
          <p class="mt-1 font-display text-xl font-bold text-brand-pink">{{ money(grandTotal) }}</p>
        </div>
        <div class="hud-panel border border-brand-pink/20 bg-brand-surface px-2 py-3 text-center sm:p-3">
          <p class="text-xs tracking-wide text-white/40 uppercase">{{ t('revenue.fromBilling') }}</p>
          <p class="mt-1 font-display text-base font-bold sm:text-xl">{{ money(billingTotal) }}</p>
          <p v-if="creditUsed > 0" class="mt-0.5 text-[11px] text-[#ffe9a8]/80">{{ t('revenue.paidByCredit', { amount: money(creditUsed) }) }}</p>
        </div>
        <RouterLink to="/admin/shop" class="hud-panel border border-[#199e70]/50 bg-brand-surface px-2 py-3 text-center sm:p-3">
          <p class="flex items-center justify-center gap-1.5 text-xs tracking-wide text-white/40 uppercase">
            <span class="h-2 w-2 rounded-full bg-[#199e70]" aria-hidden="true" />{{ t('revenue.fromShop') }}
          </p>
          <p class="mt-1 font-display text-base font-bold sm:text-xl">{{ money(shopTotal) }}</p>
        </RouterLink>
        <RouterLink to="/admin/credit" class="hud-panel border border-[#ffc531]/45 bg-brand-surface px-2 py-3 text-center sm:p-3">
          <p class="flex items-center justify-center gap-1.5 text-xs tracking-wide text-white/40 uppercase">
            <span class="h-2 w-2 rounded-full bg-[#ffc531]" aria-hidden="true" />{{ t('revenue.fromCredit') }}
          </p>
          <p class="mt-1 font-display text-base font-bold sm:text-xl">{{ money(creditTotal) }}</p>
        </RouterLink>
        <div class="hud-panel border border-brand-pink/20 bg-brand-surface px-2 py-3 text-center sm:p-3">
          <p class="text-xs tracking-wide text-white/40 uppercase">{{ t('revenue.fromOtherIncome') }}</p>
          <p class="mt-1 font-display text-base font-bold sm:text-xl">{{ money(otherIncomeTotal) }}</p>
        </div>
      </div>

      <!-- profit from running the club: money in less the running cost;
           dividends paid out are named apart, not taken off it -->
      <div v-if="expenses" class="hud-panel mt-2.5 border border-brand-pink/20 bg-brand-surface p-3">
        <dl class="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-sm">
          <dt class="text-white/60">{{ t('revenue.runningCost') }}</dt>
          <dd class="text-right font-display">{{ money(runningCost) }}</dd>
          <dt class="font-medium">{{ operating >= 0 ? t('revenue.runningProfit') : t('revenue.runningLoss') }}</dt>
          <dd class="text-right font-display text-lg font-bold" :class="operating >= 0 ? 'text-status-success' : 'text-status-error'">
            {{ operating >= 0 ? '+' : '' }}{{ money(operating) }}
          </dd>
          <template v-if="investment > 0">
            <dt class="text-white/45">{{ t('revenue.investmentApart') }}</dt>
            <dd class="text-right text-white/55">{{ money(investment) }}</dd>
          </template>
          <!-- with credit loaded the dividends come off in the box below -->
          <template v-if="dividends > 0 && !credit">
            <dt class="text-white/45">{{ t('revenue.dividendsPaid') }}</dt>
            <dd class="text-right text-white/55">{{ money(dividends) }}</dd>
          </template>
        </dl>
        <!-- what is left to share: credit not yet played is not profit, and
             the dividends already paid have come out of it -->
        <dl v-if="credit" class="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 border-t border-white/10 pt-2 text-sm">
          <template v-if="creditUnearned > 0">
            <dt class="text-white/60">{{ t('revenue.creditUnearned', { credits: credit.outstanding.toLocaleString('en-US') }) }}</dt>
            <dd class="text-right font-display text-[#ffe9a8]">−{{ money(creditUnearned) }}</dd>
            <dt class="text-white/60">{{ t('revenue.earnedProfit') }}</dt>
            <dd class="text-right font-display">{{ money(earned) }}</dd>
          </template>
          <template v-if="dividends > 0">
            <dt class="text-white/60">{{ t('revenue.lessDividends') }}</dt>
            <dd class="text-right font-display">−{{ money(dividends) }}</dd>
          </template>
          <dt class="font-medium">{{ toShare >= 0 ? t('revenue.toShare') : t('revenue.overShared') }}</dt>
          <dd class="text-right font-display text-lg font-bold" :class="toShare >= 0 ? 'text-status-success' : 'text-status-error'">
            {{ toShare >= 0 ? '+' : '−' }}{{ money(Math.abs(toShare)) }}
          </dd>
        </dl>
        <p v-if="credit && creditUnearned > 0" class="mt-1.5 text-[11px] text-white/40">{{ t('revenue.creditUnearnedNote') }}</p>
      </div>

      <!-- Niddeaw Pass: what was bought with credit, beside the money -->
      <RouterLink v-if="passes && passes.total_count > 0" to="/admin/credit?tab=passes" class="pass-strip mt-2.5">
        <span class="pass-chip">✦ Niddeaw Pass</span>
        <span class="flex-1 sm:hidden" />
        <span class="order-last w-full sm:order-none sm:w-auto sm:min-w-0 sm:flex-1">
          <b class="block text-sm">{{ t('revenue.passLine', { month: passes.month_count, credits: passes.month_credits.toLocaleString('en-US'), holders: passes.holders }) }}</b>
          <span class="block text-[11px] text-white/55">{{ t('revenue.passNote', { n: passes.total_count, credits: passes.total_credits.toLocaleString('en-US') }) }}</span>
        </span>
        <span class="text-white/50" aria-hidden="true">→</span>
      </RouterLink>

      <div v-if="daily.length > 0" class="mt-2.5 grid grid-cols-2 gap-2.5">
        <div class="hud-panel border border-brand-pink/20 bg-brand-surface p-3 text-center">
          <p class="text-xs tracking-wide text-white/40 uppercase">{{ t('billing.paid') }}</p>
          <p class="mt-1 font-display text-xl font-bold text-status-success">{{ money(grandPaid) }}</p>
        </div>
        <div class="hud-panel border border-brand-pink/20 bg-brand-surface p-3 text-center">
          <p class="text-xs tracking-wide text-white/40 uppercase">{{ t('billing.unpaid') }}</p>
          <p class="mt-1 font-display text-xl font-bold text-status-error">{{ money(grandUnpaid) }}</p>
        </div>
      </div>

      <p v-if="days.length === 0" class="mt-6 text-sm text-white/40">{{ t('revenue.empty') }}</p>
      <ul v-else class="mt-6 space-y-2">
        <li
          v-for="d in days"
          :key="d.date"
          class="hud-panel border border-brand-pink/20 bg-brand-surface px-4 py-3"
        >
          <div class="flex items-center justify-between gap-3">
            <span class="font-medium">{{ formatDate(d.date) }}</span>
            <span class="font-display text-lg font-bold text-brand-pink">{{ money((d.dues?.total_amount ?? 0) - (d.dues?.credit_amount ?? 0) + (d.shop?.amount ?? 0) + d.credit) }}</span>
          </div>
          <div v-if="d.dues" class="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-white/50">
            <span v-if="d.shop" class="flex items-center gap-1.5 text-white/70">
              <span class="h-2 w-2 rounded-full bg-[#3987e5]" aria-hidden="true" />{{ t('revenue.fromBilling') }} {{ money(d.dues.total_amount - (d.dues.credit_amount ?? 0)) }}
            </span>
            <span>{{ d.dues.session_count }} session{{ d.dues.session_count > 1 ? 's' : '' }}</span>
            <span>·</span>
            <span>{{ d.dues.billing_count }} {{ t('revenue.bills') }}</span>
            <span>·</span>
            <span class="text-status-success">{{ t('billing.paid') }} {{ money(d.dues.paid_amount) }}</span>
            <span v-if="(d.dues.credit_amount ?? 0) > 0" class="text-[#ffe9a8]/80">🪙 {{ t('revenue.paidByCredit', { amount: money(d.dues.credit_amount) }) }}</span>
            <span v-if="d.dues.unpaid_amount > 0" class="text-status-error">
              {{ t('revenue.outstanding') }} {{ money(d.dues.unpaid_amount) }}
            </span>
          </div>
          <div v-if="d.shop" class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-white/70">
            <span class="flex items-center gap-1.5">
              <span class="h-2 w-2 rounded-full bg-[#199e70]" aria-hidden="true" />{{ t('revenue.fromShop') }} {{ money(d.shop.amount) }}
            </span>
            <span class="text-white/50">{{ t('revenue.shopOrders', { n: d.shop.orders }) }}</span>
          </div>
          <div v-if="d.credit !== 0" class="mt-1 flex items-center gap-1.5 text-xs text-white/70">
            <span class="h-2 w-2 rounded-full bg-[#ffc531]" aria-hidden="true" />{{ t('revenue.fromCredit') }} {{ money(d.credit) }}
          </div>
          <div v-if="d.pass" class="mt-1 flex items-center gap-1.5 text-xs text-[#ffe9a8]/85">
            <span aria-hidden="true">✦</span>{{ t('revenue.passDay', { n: d.pass.count, credits: d.pass.credits.toLocaleString('en-US') }) }}
          </div>
        </li>
      </ul>
    </template>

    <!-- Other income (sponsor payments, investment injections, etc.) -->
    <section class="mt-10">
      <h2 class="text-sm font-semibold text-white/70">{{ t('revenue.otherIncomeTitle') }}</h2>

      <button
        v-if="!addingIncome"
        type="button"
        class="tap hud-hover mt-3 w-full rounded-full border border-brand-pink/40 px-4 text-sm font-semibold text-brand-pink"
        @click="addingIncome = true"
      >
        + {{ t('income.addTitle') }}
      </button>

      <div v-else class="hud-panel mt-3 border border-brand-pink/20 bg-brand-surface p-4">
        <h3 class="text-sm font-semibold text-white/70">{{ t('income.addTitle') }}</h3>
        <p v-if="createIncomeError" class="mt-2 text-sm text-status-error">{{ createIncomeError }}</p>

        <div class="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
          <label class="flex flex-col gap-1 text-xs text-white/50">
            {{ t('income.date') }}
            <input v-model="incomeForm.income_date" type="date" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
          </label>
          <label class="flex flex-col gap-1 text-xs text-white/50">
            {{ t('income.source') }}
            <select v-model="incomeForm.source" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white">
              <option v-for="src in SOURCES" :key="src" :value="src">{{ sourceLabel(src) }}</option>
            </select>
          </label>
          <label class="flex flex-col gap-1 text-xs text-white/50">
            {{ t('income.amount') }}
            <input v-model="incomeForm.amount" type="number" min="0" step="0.01" placeholder="0.00" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
          </label>
          <label class="col-span-2 flex flex-col gap-1 text-xs text-white/50 sm:col-span-2">
            {{ t('income.sourceName') }}
            <input v-model="incomeForm.source_name" type="text" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
          </label>
          <label class="col-span-2 flex flex-col gap-1 text-xs text-white/50 sm:col-span-3">
            {{ t('income.note') }}
            <input v-model="incomeForm.note" type="text" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
          </label>
          <label class="col-span-2 flex flex-col gap-1 text-xs text-white/50 sm:col-span-3">
            {{ t('income.slip') }}
            <span class="hud-panel cursor-pointer border border-brand-pink/30 bg-brand-black px-3 py-2 text-sm text-brand-pink">
              {{ incomeFormFile ? incomeFormFile.name : t('common.chooseFile') }}
              <input ref="incomeFormFileInput" type="file" accept="image/*" class="hidden" @change="onIncomeFormFileSelected" />
            </span>
          </label>
        </div>

        <div class="mt-4 flex items-center gap-3">
          <button
            type="button"
            :disabled="savingIncome"
            class="tap rounded-full bg-brand-pink px-5 text-sm font-semibold text-brand-black disabled:opacity-50"
            @click="submitIncome"
          >
            {{ savingIncome ? t('income.saving') : t('income.addIncome') }}
          </button>
          <button type="button" class="tap rounded-full border border-white/20 px-4 text-sm text-white/60" @click="addingIncome = false">
            {{ t('common.cancel') }}
          </button>
        </div>
      </div>

      <p v-if="incomeRowError" class="mt-4 text-sm text-status-error">{{ incomeRowError }}</p>
      <p v-if="incomeLoading" class="mt-6 text-white/60">{{ t('common.loading') }}</p>
      <p v-else-if="incomeLoadError" class="mt-6 text-status-error">{{ incomeLoadError }}</p>
      <p v-else-if="otherIncome.length === 0" class="mt-6 text-sm text-white/40">{{ t('income.empty') }}</p>

      <ul v-else class="mt-6 space-y-3">
        <li v-for="i in otherIncome" :key="i.id" class="hud-hover hud-panel border border-brand-pink/15 bg-brand-surface p-4">
          <template v-if="editingIncomeId === i.id">
            <div class="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              <input v-model="editIncomeForm.income_date" type="date" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
              <select v-model="editIncomeForm.source" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white">
                <option v-for="src in SOURCES" :key="src" :value="src">{{ sourceLabel(src) }}</option>
              </select>
              <input v-model="editIncomeForm.amount" type="number" min="0" step="0.01" class="rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white" />
              <input v-model="editIncomeForm.source_name" type="text" class="col-span-2 rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white sm:col-span-3" />
              <input v-model="editIncomeForm.note" type="text" :placeholder="t('income.note')" class="col-span-2 rounded border border-brand-pink-dark/40 bg-brand-black px-2 py-1.5 text-sm text-white sm:col-span-3" />
            </div>
            <div class="mt-3 flex gap-2">
              <button :disabled="savingIncomeEdit" class="tap rounded-full bg-brand-pink px-3 text-xs font-semibold text-brand-black disabled:opacity-50" @click="saveIncomeEdit(i)">
                {{ t('income.save') }}
              </button>
              <button class="tap rounded-full border border-white/20 px-3 text-xs text-white/60" @click="editingIncomeId = null">
                {{ t('income.cancel') }}
              </button>
            </div>
          </template>

          <template v-else>
            <div class="flex items-start gap-3">
              <ReceiptThumb v-if="i.slip_url" :url="i.slip_url" :alt="t('expenses.receipt')" />
              <div class="flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="rounded-full bg-brand-black px-2 py-0.5 text-xs font-semibold tracking-wide text-brand-pink/80 uppercase">
                    {{ sourceLabel(i.source) }}
                  </span>
                  <span class="font-medium">{{ i.source_name }}</span>
                </div>
                <p class="mt-0.5 text-xs text-white/40">{{ formatDate(i.income_date) }}</p>
                <p v-if="i.note" class="mt-0.5 text-xs text-white/40">{{ i.note }}</p>
              </div>
              <span class="shrink-0 font-bold text-brand-pink">{{ money(i.amount) }}</span>
            </div>
            <div class="mt-3 flex items-center gap-2">
              <button class="min-h-11 rounded-full border border-brand-pink/40 px-4 text-xs font-semibold text-brand-pink" @click="startEditIncome(i)">{{ t('income.edit') }}</button>
              <label
                class="min-h-11 rounded-full border border-brand-pink/40 px-4 text-xs font-semibold text-brand-pink flex cursor-pointer items-center"
                :class="{ 'pointer-events-none opacity-50': uploadingSlipId === i.id }"
              >
                <template v-if="uploadingSlipId === i.id">{{ t('income.uploadingSlip') }}</template>
                <template v-else>{{ i.slip_url ? t('income.replaceSlip') : t('income.addSlip') }}</template>
                <input
                  type="file"
                  accept="image/*"
                  class="hidden"
                  :disabled="uploadingSlipId === i.id"
                  @change="onRowSlipSelected($event, i)"
                />
              </label>
              <button
                :disabled="deletingIncomeId === i.id"
                class="ml-auto min-h-11 rounded-full bg-status-error/20 px-4 text-xs font-semibold text-status-error disabled:opacity-50"
                @click="removeIncome(i)"
              >
                {{ t('common.delete') }}
              </button>
            </div>
          </template>
        </li>
      </ul>
    </section>
  </main>
</template>

<style scoped>
.pass-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  border: 1px solid rgb(255 211 77 / 0.45);
  border-radius: 14px;
  background: linear-gradient(120deg, rgb(255 211 77 / 0.12), rgb(255 255 255 / 0.02));
  padding: 10px 12px;
}
.pass-chip {
  flex: none;
  border-radius: 999px;
  background: linear-gradient(#ffe58a, #f2c14e);
  padding: 3px 9px;
  color: #3a2600;
  font-family: var(--font-display);
  font-size: 11px;
  font-weight: 700;
}
</style>
