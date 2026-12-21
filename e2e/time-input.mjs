export async function fillTime(surface, name, value) {
  const [hour, minute] = value.split(':');
  await surface.getByRole('textbox', { name: `${name} hour`, exact: true }).fill(String(Number(hour) % 12 || 12));
  await surface.getByRole('textbox', { name: `${name} minutes`, exact: true }).fill(minute);
  await surface.getByRole('combobox', { name: `${name} AM or PM`, exact: true }).selectOption(Number(hour) < 12 ? 'AM' : 'PM');
}
