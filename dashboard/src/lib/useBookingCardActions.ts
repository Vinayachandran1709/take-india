import { useState } from 'react'

import { api, errorMessage } from './api'
import { useConfirm } from './confirm'
import type { OwnerBooking } from './types'

export function useBookingCardActions(reload: () => void) {
  const confirm = useConfirm()
  const [editing, setEditing] = useState('')
  const [choosingCancel, setChoosingCancel] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  async function stopUpdates(booking: OwnerBooking) {
    if (!(await confirm('Stop preparing WhatsApp messages for this client?')).confirmed) return
    setBusy(booking.id); setError('')
    try { await api.post(`/merchant/bookings/${booking.id}/whatsapp/stop`); reload() }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  async function cancel(booking: OwnerBooking, reason: "BUSINESS" | "CUSTOMER_REQUEST", later = false) {
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/cancel`, { reason, ...(later ? { this_and_later: true } : {}) })
      setChoosingCancel("")
      reload()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

  async function attendance(booking: OwnerBooking, attended: boolean) {
    if (!(await confirm('Mark ' + booking.booking_reference + ' as ' + (attended ? 'attended' : 'no-show') + '?')).confirmed) return
    setBusy(booking.id)
    setError('')
    try {
      await api.post(`/merchants/me/bookings/${booking.id}/attendance`, { attended, confirm_correction: !!booking.can_correct })
      reload()
    } catch (requestError) { setError(errorMessage(requestError)) }
    finally { setBusy('') }
  }

  async function changePerson(booking: OwnerBooking, name: string) {
    setBusy(booking.id); setError('')
    try {
      await api.patch('/merchants/me/bookings/' + booking.id + '/person', { name })
      reload()
      return true
    } catch (error) { setError(errorMessage(error)); return false }
    finally { setBusy('') }
  }

  async function undo(booking: OwnerBooking) {
    if (!(await confirm('Return this visit to Not marked?')).confirmed) return
    setBusy(booking.id); setError('')
    try { await api.post('/merchants/me/bookings/' + booking.id + '/attendance/undo'); reload() }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  async function voidMoney(booking: OwnerBooking, id: string) {
    if (!(await confirm('Mark this payment as entered by mistake?')).confirmed) return
    setBusy(booking.id); setError('')
    try { await api.post('/merchants/me/bookings/' + booking.id + '/money/' + id + '/void'); reload() }
    catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  async function paymentAction(booking: OwnerBooking, action: 'received' | 'not-received' | 'refunded' | 'not_received' | 'retained' | 'balance') {
    const messages = {
      balance: 'I received the remaining amount.',
      retained: 'Keep the money under the rule the customer accepted?',
      received: 'I checked my bank or UPI app. The payment was received.',
      'not-received': 'Payment not received. Cancel this booking?',
      refunded: 'I returned the money to the customer.',
      not_received: 'The payment never arrived. Close this?',
    }
    const choice = await confirm(messages[action], {
      note: action === 'retained' ? 'Optional note (300 characters)' : undefined,
    })
    if (!choice.confirmed) return
    setBusy(booking.id); setError('')
    try {
      if (action === 'balance' || action === 'received' || action === 'not-received') await api.post(`/merchants/me/bookings/${booking.id}/payment/${action}`, action !== 'not-received' ? { received: true } : {})
      else await api.post(`/merchants/me/bookings/${booking.id}/refund-resolution`, { outcome: action, owner_attested: true, note: choice.note })
      reload()
    } catch (error) { setError(errorMessage(error)) }
    finally { setBusy('') }
  }

  return { editing, setEditing, choosingCancel, setChoosingCancel, error, busy,
    stopUpdates, cancel, attendance, changePerson, undo, voidMoney, paymentAction, reload }
}
