import type { PaymentMode } from '../lib/types'

export function ServicePaymentFields({ mode, onChange, disabled = false, advance = '' }: {
  mode: PaymentMode; onChange: (mode: PaymentMode) => void; disabled?: boolean; advance?: string
}) {
  return <>
    <label>How do customers pay?<select name="payment_mode" value={disabled ? 'NONE' : mode}
      disabled={disabled} onChange={event => onChange(event.target.value as PaymentMode)}>
      <option value="NONE">At the visit</option>
      <option value="ADVANCE">A fixed advance now (UPI)</option>
      <option value="FULL">The full amount now (UPI)</option>
    </select></label>
    {!disabled && mode === 'ADVANCE' && <label>Advance amount (₹)<input name="advance"
      key={advance} required type="text" inputMode="numeric" pattern="[0-9]+" defaultValue={advance} /></label>}
  </>
}
