"use client";
import { useEffect, useRef, useState } from 'react'
import { canonicalTime } from '@/lib/time'

type Props = { value?: string; defaultValue?: string; name?: string; required?: boolean; disabled?: boolean;
  min?: string; max?: string; className?: string; 'aria-label'?: string; onChange?: (event: { target: { value: string } }) => void }
function split(value: string) {
  if (!value) return { hour: '', minute: '', period: 'AM' }
  const [hour, minute] = value.split(':')
  return { hour: String(Number(hour) % 12 || 12), minute: minute ?? '', period: Number(hour) < 12 ? 'AM' : 'PM' }
}
export function TimeInput(props: Props) {
  const [parts, setParts] = useState(() => split(props.value ?? props.defaultValue ?? ''))
  const [seen, setSeen] = useState(props.value)
  const ref = useRef<HTMLInputElement>(null)
  if (props.value !== undefined && props.value !== seen) { setSeen(props.value); setParts(split(props.value)) }
  const value = canonicalTime(parts.hour, parts.minute, parts.period)
  const incomplete = Boolean(parts.hour || parts.minute) && !value
  const outside = value && ((props.min && value < props.min.slice(0, 5)) || (props.max && value > props.max.slice(0, 5)))
  useEffect(() => { ref.current?.setCustomValidity(incomplete ? 'Enter an hour, two-digit minutes and AM or PM.' : outside ? 'Choose a time within the available hours.' : '') }, [incomplete, outside])
  useEffect(() => {
    const form = ref.current?.form
    function reset() { if (props.value === undefined) setParts(split(props.defaultValue ?? '')) }
    form?.addEventListener('reset', reset)
    return () => form?.removeEventListener('reset', reset)
  }, [props.value, props.defaultValue])
  function change(patch: Partial<typeof parts>) {
    const next = { ...parts, ...patch }
    setParts(next)
    const nextValue = canonicalTime(next.hour, next.minute, next.period)
    if (props.value !== undefined) setSeen(nextValue)
    props.onChange?.({ target: { value: nextValue } })
  }
  const label = props['aria-label'] ?? props.name ?? 'Time'
  const fieldClass = 'h-10 min-w-0 w-full rounded-lg border border-[#bdccc3] bg-white px-1 text-sm'
  return <span className={`block min-w-0 ${props.className ?? ''}`}>
    <input type="hidden" name={props.name} value={value} disabled={props.disabled} />
    <span className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_minmax(0,1.5fr)] items-center gap-1">
      <input className={fieldClass} ref={ref} aria-label={`${label} hour`} type="text" inputMode="numeric" pattern="0?[1-9]|1[0-2]" placeholder="hh" maxLength={2} required={props.required} disabled={props.disabled} value={parts.hour} onChange={event => { if (/^\d*$/.test(event.target.value)) change({ hour: event.target.value }) }} />
      <span aria-hidden="true">:</span>
      <input className={fieldClass} aria-label={`${label} minutes`} type="text" inputMode="numeric" pattern="[0-5][0-9]" placeholder="mm" maxLength={2} required={props.required} disabled={props.disabled} value={parts.minute} onChange={event => { if (/^\d*$/.test(event.target.value)) change({ minute: event.target.value }) }} />
      <select className={fieldClass} aria-label={`${label} AM or PM`} disabled={props.disabled} value={parts.period} onChange={event => change({ period: event.target.value })}><option>AM</option><option>PM</option></select>
    </span>
  </span>
}
