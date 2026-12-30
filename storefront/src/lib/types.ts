export type BookingMode = "APPOINTMENT" | "BATCH" | "CUSTOM_ORDER";
export type CustomFieldType = "TEXT" | "DROPDOWN" | "BOOLEAN" | "FILE_UPLOAD";

export type CustomField = {
  id: string;
  service_id: string;
  field_label: string;
  field_type: CustomFieldType;
  options: string[] | null;
  is_required: boolean;
  display_order: number;
};

export type AppointmentChoice = {
  id: string;
  label: string;
  price: string;
  minutes?: number | null;
  exclusive_group?: string | null;
};

export type AppointmentItem = { service_id: string; label: string; price: string; minutes: number; kind: string };
export type AppointmentTotal = { items: AppointmentItem[]; total_price: string; advance: string; duration_minutes: number };

export type Photo = { id: string; url: string; thumb_url: string; width: number; height: number };

export type Service = {
  workshop_date?: string | null;
  photos?: Photo[];
  demo_seats_per_session?: number | null;
  appointment_options?: {
    allow_combination: boolean;
    variants: AppointmentChoice[];
    add_ons: AppointmentChoice[];
  } | null;
  is_free_demo: boolean;
  id: string;
  title: string;
  description: string | null;
  category: string;
  booking_mode: BookingMode;
  price: string;
  payment_mode?: "NONE" | "ADVANCE" | "FULL" | null;
  advance_token_amount: string;
  duration_minutes: number | null;
  max_capacity: number | null;
  prep_lead_time_hours: number | null;
  custom_fields: CustomField[];
  allow_cancellations: boolean;
  cancel_cutoff_hours: number;
  reschedule_cutoff_hours: number | null;
};

export type PublicFaq = { question: string; answer: string };

export type DemoPreviews = {
  message: string | null;
  owner: { title: string; when: string; customer: string; status: string; money: string };
};

export type Storefront = {
  faqs?: PublicFaq[];
  merchant: {
    is_demo_store?: boolean;
  today?: string | null;
    advance_rule?: "REFUND_UNTIL" | "KEEP" | null;
    advance_refund_hours?: number | null;
    min_notice_minutes?: number | null;
    booking_window_days?: number | null;
    booking_window_end?: string | null;
    business_name: string;
    slug: string;
    business_type: string;
    logo_url: string | null;
    cover_image_url: string | null;
    address: string | null;
    timezone: string;
    accepting_bookings: boolean;
    phone_number: string;
    business_vertical: string | null;
    city: string | null;
    maps_url?: string | null;
    area?: string | null;
    google_place_id: string | null;
    customer_cancellations_allowed?: boolean;
  show_staff_to_customers?: boolean;
  change_cutoff_hours: number | null;
  };
  hours: {
    day_of_week: number;
    is_closed: boolean;
    open_time: string | null;
    close_time: string | null;
    additional_windows?: { start: string; end: string }[] | null;
  }[];
  categories: string[];
  services: Service[];
};

export type AvailabilitySlot = {
  demo_seats_remaining?: number;
  start_time: string;
  latest_start_time?: string;
  end_time: string;
  available: boolean;
  available_staff?: { id: string; name: string }[];
  batch_schedule_id?: string;
  teacher_name?: string | null;
  max_capacity?: number;
  remaining_capacity?: number;
  business_open_time?: string;
  business_close_time?: string;
};

export type Availability = {
  appointment_total?: AppointmentTotal | null;
  service_id: string;
  booking_mode: BookingMode;
  date: string;
  available_slots: AvailabilitySlot[];
  earliest_allowed_at: string | null;
};

export type BookingResult = {
  seats?: number;
  management_token: string;
  booking_reference: string;
  booking_status: "CONFIRMED" | "PENDING_PAYMENT" | "PAYMENT_UNDER_REVIEW";
  advance_status: string;
  amount_to_pay: string;
  payment: PaymentInstructions | null;
  hold_expires_at: string | null;
  server_now: string;
  booking_date: string;
  start_time: string;
  end_time: string;
  staff_member_id: string | null;
  batch_schedule_id: string | null;
};

export type ManagedBooking = {
  demo_previews?: DemoPreviews | null;
  person_name?: string | null;
  attendee_names?: string[];
  plan_name?: string | null;
  before_visit_note?: string | null;
  seats?: number;
  booking_reference: string;
  service_id: string;
  merchant_id: string;
  merchant_slug: string;
  booking_mode: BookingMode;
  booking_date: string;
  start_time: string;
  end_time: string;
  booking_status: "CONFIRMED" | "CANCELLED" | "COMPLETED" | "NO_SHOW" | "EXPIRED" | "PENDING_PAYMENT" | "PAYMENT_UNDER_REVIEW";
  service_title: string;
  appointment_items?: AppointmentItem[] | null;
  business_name: string;
  business_phone?: string | null;
  business_vertical?: string | null;
  customer_name?: string | null;
  whatsapp_updates_enabled?: boolean;
  timezone: string;
  can_cancel: boolean;
  customer_cancellations_allowed?: boolean;
  can_reschedule: boolean;
  change_cutoff_hours?: number | null;
  policy_transition?: boolean;
  refund_due?: boolean;
  total_amount?: string;
  refund_resolution?: string;
  advance_status?: string;
  refund_message?: string | null;
  advance_rule?: "REFUND_UNTIL" | "KEEP";
  advance_refund_hours?: number;
  booking_window_end?: string | null;
  amount_to_pay: string;
  amount_paid: string;
  hold_expires_at: string | null;
  server_now: string;
  payment: PaymentInstructions | null;
};

export type PaymentInstructions = {
  mode?: "DEMO";
  upi_id: string; payee_name: string; amount: string; reference: string;
  upi_uri: string | null; qr_image: string;
};
