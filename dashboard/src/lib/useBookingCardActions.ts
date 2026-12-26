import { useState } from 'react'

import { api, errorMessage } from './api'
import type { OwnerBooking } from './types'

export function useBookingCardActions(reload: () => void) {
  const [editing, setEditing] = useState('')
  const [choosingCancel, setChoosingCancel] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  async function stopUpdates(booking: OwnerBooking) {
    if (!window.confirm('Stop customer WhatsApp updates for this booking? Messages already sent cannot be recalled.')) return
    setBusy(booking.id); setError('')
    try { await api.post(`/merchant/bookings/${booking.id}/whatsapp/stop`); reload() }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  async function cancel(booking: OwnerBooking, reason: "BUSINESS" | "CUSTOMER_REQUEST") {
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/cancel`, { reason })
      setChoosingCancel("")
      reload()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

  async function attendance(booking: OwnerBooking, attended: boolean) {
    if (!window.confirm(`Mark ${booking.booking_reference} as ${attended ? 'attended' : 'no-show'}?`)) return
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/attendance`, { attended, confirm_correction: !!booking.can_correct })
      reload()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

  async function paymentAction(booking: OwnerBooking, action: 'received' | 'not-received' | 'refunded' | 'not_received' | 'retained' | 'balance') {
    const messages = { balance:'I received the remaining balance offline.', retained:'Retain the advance under the policy this customer accepted?', received: 'I verified that this advance was received.', 'not-received': 'I did not receive this money. Cancel the booking without a refund obligation.', refunded: 'I have completed the refund directly with the customer, offline.', not_received: 'I checked this claim and did not receive the money. Clear the refund review.' }
    if (!window.confirm(`${booking.booking_reference}: ${messages[action]}`)) return
    setBusy(booking.id); setError('')
    try {
      if (action === 'balance' || action === 'received' || action === 'not-received') await api.post(`/merchants/me/bookings/${booking.id}/payment/${action}`, action !== 'not-received' ? { received: true } : {})
      else await api.post(`/merchants/me/bookings/${booking.id}/refund-resolution`, { outcome: action, owner_attested: true, note: action === 'retained' ? window.prompt('Optional note (300 characters)')?.slice(0,300) : undefined })
      reload()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  return { editing, setEditing, choosingCancel, setChoosingCancel, error, busy,
    stopUpdates, cancel, attendance, paymentAction, reload }
}
