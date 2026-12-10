export type PaidStatus = 'unpaid' | 'paid'

export interface Billing {
  id: string
  session_id: string
  player_id: string
  game_count: number
  amount_calc: number
  amount_adjusted: number | null
  paid_status: PaidStatus
  promptpay_ref: string | null
  updated_at: string
  /** A transfer slip the member attached from LINE, for the admin to check. */
  slip_url?: string | null
  slip_sent_at?: string | null
  slip_rejected_at?: string | null
  /** How much of the bill the member paid with club credit; a slip, if any, is for the rest. */
  credit_used?: number
}

/** What is still to transfer once the credit on the bill is taken off. */
export function leftToPay(billing: Billing): number {
  return Math.max(0, Math.round((effectiveAmount(billing) - (billing.credit_used ?? 0)) * 100) / 100)
}

/** effective amount owed = amount_adjusted ?? amount_calc (mirrors Billing.effective_amount) */
export function effectiveAmount(billing: Billing): number {
  return billing.amount_adjusted ?? billing.amount_calc
}

/** Nothing to collect: no games played, or waived by the admin. Such a
 *  bill is settled as it stands — there is no "paid" to wait for. */
export function isFree(billing: Billing): boolean {
  return effectiveAmount(billing) <= 0
}

/** Mirrors backend app/models/billing.py DailyRevenue. */
export interface DailyRevenue {
  date: string
  total_amount: number
  paid_amount: number
  unpaid_amount: number
  session_count: number
  billing_count: number
  /** Of total_amount, what members paid with club credit — counted when they topped up. */
  credit_amount: number
  /** Dues money actually received: paid bills less the credit on them. */
  paid_cash: number
}

export type PromptPayType = 'phone' | 'national_id' | 'ewallet'
export type PaymentMethod = 'promptpay' | 'bank_account' | 'bank_account_qr' | 'uploaded_qr'

export interface ClubSettings {
  payment_method: PaymentMethod
  promptpay_id: string
  promptpay_type: PromptPayType
  bank_name: string | null
  bank_account_number: string | null
  bank_account_name: string | null
  uploaded_qr_url: string | null
  default_court_fee_per_person: number
  default_shuttlecock_price_per_game: number
  /** what the buffet switch fills in when a night is opened */
  default_buffet_price?: number
  /** Credits for a 30-day Niddeaw Pass. */
  pass_price?: number
}

/** Mirrors backend app/routers/admin/billing.py PaymentInfoResponse. */
export interface PaymentInfoResponse {
  method: PaymentMethod
  amount: number
  data_uri: string | null
  bank_name: string | null
  bank_account_number: string | null
  bank_account_name: string | null
  /** The QR as rows of 0/1, for BrandQr (generated QRs only). */
  qr_modules?: string[] | null
}
