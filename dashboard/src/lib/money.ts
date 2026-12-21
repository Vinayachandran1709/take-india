const currency = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 0, maximumFractionDigits: 2 })
export function rupees(value: number | string) {
  return currency.format(Number(value))
}

/** Input drafts only: strip zero decimals without rounding genuine legacy fractions. */
export function wholeRupeeDraft(value: string | number): string {
  return String(value).replace(/^(\d+)\.0+$/, '$1')
}
