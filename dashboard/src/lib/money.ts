const currency = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })
export function rupees(value: number | string) {
  return currency.format(Number(value))
}
