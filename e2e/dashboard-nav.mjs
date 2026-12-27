export async function openDashboardPage(page, label) {
  await page.getByRole('navigation', { name: 'Dashboard', exact: true })
    .getByRole('link', { name: 'More', exact: true }).click();
  await page.getByRole('main').getByRole('link', { name: label, exact: true }).click();
}
