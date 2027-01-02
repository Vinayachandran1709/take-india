export type Merchant = {
  instagram_dm_allowed?: boolean
  customer_messages_allowed?: boolean
  settings_pin_set?: boolean
  morning_message_hour?: number | null
  monthly_report_email?: boolean
  onboarding_status: 'profile' | 'service' | 'policy' | 'complete'
  onboarding_first_service_id: string | null
  business_vertical: string | null
  city: string | null
  logo_url: string | null
  cover_image_url: string | null
  maps_url?: string | null
  review_url?: string | null
  area?: string | null
  owner_alert_phone?: string | null
  google_place_id: string | null
  id: string
  business_name: string
  slug: string
  email_verified?: boolean
  alert_phone?: string
  alert_phone_verified?: boolean
  business_type: string
  owner_name: string
  phone_number: string
  email: string
  address: string | null
  timezone: string
  is_active: boolean
  billing: BillingSummary | null
  customer_cancellations_allowed?: boolean;
  show_staff_to_customers?: boolean;
  change_cutoff_hours: number | null
  retain_advance?: boolean
  advance_rule?: "REFUND_UNTIL" | "KEEP" | null
  advance_refund_hours?: number | null
  upi_button_enabled?: boolean
  slot_interval_minutes?: number | null
  min_notice_minutes?: number | null
  buffer_minutes?: number | null
  station_limit?: number | null
  public_booking_limit?: 3 | 5 | 10
  booking_window_days?: number | null
  upi_id: string | null
  upi_payee_name: string | null
}

export type BillingSummary = {
  subscription_amount_paise?: number | null
  new_plan_amount_paise?: number
  effective_status: 'trialing' | 'payment_pending' | 'active' | 'past_due' | 'expired' | 'cancelled'
  trial_ends_at: string
  days_left: number
  current_period_end: string | null
  grace_ends_at: string | null
  cancel_at_period_end: boolean
  has_subscription: boolean
  locked: boolean
  manual_access_until?: string | null
  authorization_confirmed: boolean
  processing: boolean
}

export type BillingPayment = {
  razorpay_payment_id: string
  amount_paise: number
  currency: string
  status: string
  paid_at: string | null
}

export type BillingDetail = { summary: BillingSummary; payments: BillingPayment[] }

export type TimeWindow = { start: string; end: string }
export type Staff = {
  id: string
  name: string
  is_active: boolean
  created_at: string
  weekly_hours?: Record<string, TimeWindow[]> | null
}
export type PaymentMode = "NONE" | "ADVANCE" | "FULL"
export type BookingMode = 'APPOINTMENT' | 'BATCH' | 'CUSTOM_ORDER'

export type Photo = { id: string; url: string; thumb_url: string; width: number; height: number }
export type MerchantPhoto = Photo & { purpose: 'LOGO' | 'COVER' | 'SERVICE'; service_id: string | null }

export type Service = {
  repeat_after_days?: number | null
  before_visit_note?: string | null
  photos?: Photo[]
  appointment_options?: AppointmentOptions | null
  demo_seats_per_session?: number | null
  is_free_demo: boolean
  id: string
  title: string
  description: string | null
  category: string
  booking_mode: BookingMode
  price: string
  payment_mode?: PaymentMode | null
  advance_token_amount: string
  duration_minutes: number | null
  max_capacity: number | null
  prep_lead_time_hours: number | null
  allow_cancellations: boolean
  reschedule_cutoff_hours: number | null
  cancel_cutoff_hours: number
  is_active: boolean
  staff_member_ids: string[]
}

export type CustomField = {
  id: string
  service_id: string
  field_label: string
  field_type: 'TEXT' | 'DROPDOWN' | 'BOOLEAN' | 'FILE_UPLOAD'
  options: string[] | null
  is_required: boolean
  display_order: number
}

export type AgendaBooking = {
  id: string
  booking_reference: string
  booking_date: string
  start_time: string
  end_time: string
  booking_status: 'CONFIRMED' | 'PAYMENT_UNDER_REVIEW'
  staff_name?: string
  advance_status?: string
  has_answers?: boolean
  service_title: string
  customer_name: string
  customer_phone: string
}

export type AgendaResponse = {
  today: string
  tomorrow: string
  timezone: string
  bookings: AgendaBooking[]
}

export type MessageKind = 'CONFIRMED' | 'MOVED' | 'CANCELLED_BY_BUSINESS' | 'CANCELLED_AS_ASKED' |
  'PAYMENT_NOT_RECEIVED' | 'REMINDER' | 'PAYMENT_LINK' | 'NEXT_VISIT' | 'REVIEW' | 'TRIAL_FOLLOW_UP' | 'FEE_DUE' | 'SESSIONS_LEFT' | 'PLAN_READY'

export type OwnerBooking = {
  client_name?: string | null
  person_name?: string | null
  plan_name?: string | null
  next_visit_on?: string | null
  customer_id?: string | null
  person_id?: string | null
  repeat_after_days?: number | null
  offers_consent?: boolean
  again_url?: string | null
  can_request_review?: boolean
  plan_sessions_left?: number | null
  plan_no_show_counts?: boolean
  money?: { id: string; amount: string; received_on: string; method: string; kind: string; can_void?: boolean }[]
  series_visits?: { id: string; date: string; start: string; status: string }[]
  client_plan_id?: string | null
  source?: 'STORE' | 'OWNER' | 'PLAN'
  seats?: number
  batch_schedule_id?: string | null
  series_id?: string | null
  last_message_kind?: MessageKind | null
  reference_used_before?: boolean
  pending_message_kind?: MessageKind | null
  can_send_reminder?: boolean
  payment_claimed_at?: string | null
  can_send_payment_link?: boolean
  appointment_items?: { label: string; price: string; minutes: number }[] | null
  is_demo: boolean
  id: string
  booking_reference: string
  service_id: string
  service_title: string
  staff_member_id: string | null
  customer_name: string
  customer_phone: string
  booking_date: string
  start_time: string
  end_time: string
  staff_name?: string
  intake_responses?: Record<string, unknown>
  customer_note?: string
  staff_requested?: boolean | null
  can_mark_attendance?: boolean
  can_correct?: boolean
  can_retain?: boolean
  review_may_retain?: boolean
  can_message?: boolean
  auto_message?: { kind: string; status: 'SENDING' | 'SENT' | 'DELIVERED' | 'READ' | 'UNKNOWN' | 'NOT_SENT'; at: string } | null
  refund_resolution?: string
  booking_status: string
  payment_status: string
  total_amount: string
  amount_paid: string
  payment_review_required: boolean
  refund_due: boolean
  advance_status: string
  amount_to_pay: string
  hold_expires_at: string | null
  payment_txn_ref: string | null
}

export type OwnerBookingPage = {
  items: OwnerBooking[]; total: number; offset: number; limit: number; timezone: string
  merchant_slug: string
}

export type CustomerPage = {
  items: { id: string; full_name: string; phone_number: string; booking_count: number; attended_count: number; no_show_count: number;
    last_visit_date: string | null }[]
  total: number
  offset: number
  limit: number
}

export type AppointmentChoice = {
  id: string
  label: string
  price: string
  minutes?: number | null
  exclusive_group?: string | null
}

export type AppointmentOptions = {
  variants: AppointmentChoice[]
  add_ons: AppointmentChoice[]
  allow_combination: boolean
}

export type OperatingHour = {
  additional_windows?: TimeWindow[] | null
  id?: string
  day_of_week: number
  open_time: string | null
  close_time: string | null
  is_closed: boolean
}

export type BatchSchedule = {
  students?: number
  staff_member_id: string | null
  one_off_date: string | null
  id: string
  service_id: string
  day_of_week: number
  start_time: string
  end_time: string
  max_capacity: number
  is_active: boolean
}
