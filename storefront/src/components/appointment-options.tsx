import { rupees } from "@/lib/api";
import type { AppointmentTotal, Service } from "@/lib/types";

export type AppointmentSelection = {
  variant_id: string | null;
  add_on_ids: string[];
  additional_service_ids: string[];
};

export function AppointmentOptions({ service, otherServices, selection, quote, onChange }: {
  service: Service;
  otherServices: Service[];
  selection: AppointmentSelection;
  quote?: AppointmentTotal | null;
  onChange: (selection: AppointmentSelection) => void;
}) {
  const options = service.appointment_options;
  if (!options) return null;
  const extras = otherServices.filter(item => item.id !== service.id &&
    item.booking_mode === "APPOINTMENT" && !item.is_free_demo && item.appointment_options?.allow_combination
    && !item.appointment_options.variants.length && !item.appointment_options.add_ons.length
    && !item.custom_fields.length);
  function toggle(list: string[], id: string) {
    return list.includes(id) ? list.filter(item => item !== id) : [...list, id];
  }
  return <section className="rounded-3xl border bg-white p-5 sm:p-7">
    <h2 className="text-lg font-bold">Customize your appointment</h2>
    {!!options.variants.length && <label className="mt-3 block">Service option
      <select className="mt-2 block w-full rounded-xl border p-3" value={selection.variant_id ?? ""}
        onChange={event => onChange({ ...selection, variant_id: event.target.value || null })}>
        <option value="">Standard · {rupees(service.price)}</option>
        {options.variants.map(item => <option value={item.id} key={item.id}>{item.label} · {rupees(item.price)} · {item.minutes ?? service.duration_minutes} min</option>)}
      </select>
    </label>}
    {!!options.add_ons.length && <fieldset className="mt-4 space-y-2">
      <legend className="font-semibold">Add-ons</legend>
      {options.add_ons.map(item => {
        const active = selection.add_on_ids.includes(item.id);
        const group = item.exclusive_group?.toLowerCase();
        const incompatible = group && options.add_ons.some(choice => choice.id !== item.id &&
          selection.add_on_ids.includes(choice.id) && choice.exclusive_group?.toLowerCase() === group);
        return <label key={item.id} className="flex gap-2">
          <input type="checkbox" checked={active} disabled={!active && (Boolean(incompatible) || selection.add_on_ids.length >= 3)}
            onChange={() => onChange({ ...selection, add_on_ids: toggle(selection.add_on_ids, item.id) })} />
          {item.label} · +{rupees(item.price)}{item.minutes ? ` · +${item.minutes} min` : ""}
        </label>;
      })}
    </fieldset>}
    {options.allow_combination && !!extras.length && <fieldset className="mt-4 space-y-2">
      <legend className="font-semibold">Add another service</legend>
      <p className="text-sm">One professional completes all selected services in the same visit.</p>
      {extras.map(item => <label key={item.id} className="flex gap-2">
        <input type="checkbox" checked={selection.additional_service_ids.includes(item.id)}
          disabled={selection.additional_service_ids.length >= 3 && !selection.additional_service_ids.includes(item.id)}
          onChange={() => onChange({ ...selection, additional_service_ids: toggle(selection.additional_service_ids, item.id) })} />
        {item.title} · {rupees(item.price)} · {item.duration_minutes} min
      </label>)}
    </fieldset>}
    {quote && <div className="mt-4 rounded-xl bg-[#eff8f0] p-3" aria-live="polite">
      <p className="font-semibold">{rupees(quote.total_price)} · {quote.duration_minutes} min</p>
      {Number(quote.advance) > 0 && <p>{rupees(quote.advance)} advance</p>}
    </div>}
  </section>;
}
