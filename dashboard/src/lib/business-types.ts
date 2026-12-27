import type { BookingMode } from './types'

export const businessTypes = {
  SALON: { label: 'Salon', bookings: 'Bookings', clients: 'Clients', start: 'APPOINTMENT' },
  NAIL_STUDIO: { label: 'Nail studio', bookings: 'Bookings', clients: 'Clients', start: 'APPOINTMENT' },
  BRIDAL_STUDIO: { label: 'Bridal studio', bookings: 'Bookings', clients: 'Clients', start: 'APPOINTMENT' },
  BEAUTY_CLINIC: { label: 'Beauty clinic', bookings: 'Visits', clients: 'Clients', start: 'APPOINTMENT' },
  HEALTH_WELLNESS: { label: 'Health and wellness clinic', bookings: 'Visits', clients: 'Clients', start: 'APPOINTMENT' },
  YOGA_DANCE: { label: 'Yoga or dance studio', bookings: 'Classes', clients: 'Students', start: 'BATCH' },
  EDUCATION: { label: 'Tuition or music classes', bookings: 'Classes', clients: 'Students', start: 'BATCH' },
  GYM_FITNESS: { label: 'Gym or fitness trainer', bookings: 'Bookings', clients: 'Members', start: 'BATCH' },
  PET_GROOMING: { label: 'Pet grooming', bookings: 'Bookings', clients: 'Clients', start: 'APPOINTMENT' },
  REPAIRS: { label: 'Repair service', bookings: 'Bookings', clients: 'Clients', start: 'APPOINTMENT' },
  PROFESSIONAL: { label: 'Consultant or professional', bookings: 'Appointments', clients: 'Clients', start: 'APPOINTMENT' },
} satisfies Record<string, { label: string; bookings: string; clients: string; start: BookingMode }>

export const businessTypeChoices = Object.entries(businessTypes)

export function businessWords(vertical?: string | null) {
  return businessTypes[vertical as keyof typeof businessTypes] ?? businessTypes.SALON
}

export function isClinic(vertical?: string | null) {
  return vertical === 'BEAUTY_CLINIC' || vertical === 'HEALTH_WELLNESS'
}
