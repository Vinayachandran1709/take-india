import { test, expect } from './fixtures.mjs';
import { API, DASH, STORE, DAY, createOwner, result, snapshot } from '../full/helpers.mjs';

for (const mode of ['APPOINTMENT', 'BATCH']) {
  test(`owner browser creates edits configures and books ${mode} services`, async ({ page }) => {
    const owner = await createOwner(page.request, { mode, vertical: mode === 'BATCH' ? 'YOGA_DANCE' : 'SALON' });
    await page.goto(`${DASH}/dashboard/settings`);
    await page.getByLabel('Address', { exact: true }).fill('Synthetic test street');
    await page.getByRole('button', { name: 'Save profile', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'Profile saved.' })).toBeVisible();
    await page.getByLabel('UPI ID', { exact: true }).fill('synthetic@upi');
    await page.getByLabel('Payee name', { exact: true }).fill('Synthetic Studio');
    await page.getByRole('button', { name: 'Save UPI details', exact: true }).click();
    await expect(page.getByRole('status').filter({ hasText: 'UPI details saved.' })).toBeVisible();
    await page.getByRole('link', { name: 'Services', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Services & staff', exact: true })).toBeVisible();
    const staffForm = page.locator('form').filter({ has: page.getByPlaceholder('Staff name', { exact: true }) });
    await staffForm.getByPlaceholder('Staff name').fill('Synthetic Browser Teacher');
    await staffForm.getByRole('button', { name: 'Add', exact: true }).click();
    await expect(page.getByText('Synthetic Browser Teacher', { exact: true }).first()).toBeVisible();
    const form = page.locator('form').filter({ has: page.getByRole('button', { name: 'Create service', exact: true }) });
    await form.getByRole('button', { name: 'Create service', exact: true }).click();
    expect(await form.locator(':invalid').count()).toBeGreaterThan(0);
    await form.getByLabel('Title', { exact: true }).fill('Synthetic browser service');
    await form.getByLabel('Category', { exact: true }).fill(mode === 'BATCH' ? 'Classes' : 'Services');
    await form.getByRole('combobox', { name: 'Booking mode', exact: true }).selectOption(mode);
    await form.getByLabel('Price', { exact: true }).fill('150');
    await form.getByLabel('UPI advance (₹)', { exact: true }).fill('0');
    if (mode === 'APPOINTMENT') {
      await form.getByLabel('Duration (minutes)', { exact: true }).fill('60');
      await form.getByRole('checkbox', { name: 'Synthetic Browser Teacher', exact: true }).check();
    } else await form.getByLabel('Default capacity', { exact: true }).fill('3');
    const created = page.waitForResponse(response => response.url() === `${API}/services` && response.request().method() === 'POST');
    await form.getByRole('button', { name: 'Create service', exact: true }).click();
    const service = await result(await created, 201);
    expect(service.booking_mode).toBe(mode);
    expect(service.staff_member_ids.length).toBe(mode === 'APPOINTMENT' ? 1 : 0);
    const card = page.getByRole('article').filter({ has: page.getByRole('heading', { name: service.title, exact: true }) });
    await card.getByLabel('Price (₹)', { exact: true }).fill('175');
    await card.getByLabel('Direct UPI advance (₹)', { exact: true }).fill(mode === 'BATCH' ? '25' : '0');
    const edited = page.waitForResponse(response => response.url() === `${API}/services/${service.id}` && response.request().method() === 'PATCH');
    await card.getByRole('button', { name: 'Save price and demo setting', exact: true }).click();
    const updated = await result(await edited);
    expect(Number(updated.price)).toBe(175);
    if (mode === 'BATCH') {
      await page.getByRole('link', { name: 'Schedules', exact: true }).click();
      await page.getByRole('combobox', { name: 'Batch service', exact: true }).selectOption(service.id);
      await page.getByRole('combobox', { name: 'Day', exact: true }).selectOption('1');
      await page.getByLabel('Starts', { exact: true }).fill('12:00');
      await page.getByLabel('Ends', { exact: true }).fill('13:00');
      await page.getByLabel('Capacity', { exact: true }).fill('3');
      await page.getByLabel('Schedule teacher', { exact: true }).selectOption({ label: 'Synthetic Browser Teacher' });
      const schedule = page.waitForResponse(response => response.url().endsWith(`/services/${service.id}/batch-schedules`) && response.request().method() === 'POST');
      await page.getByRole('button', { name: 'Add schedule', exact: true }).click();
      expect((await schedule).status()).toBe(201);
      await expect(page.getByText('Capacity 3 · Synthetic Browser Teacher', { exact: true })).toBeVisible();
      // Existing edit control turns a paid class into a server-enforced free demo.
      await page.getByRole('link', { name: 'Services', exact: true }).click();
      const demoCard = page.getByRole('article').filter({ has: page.getByRole('heading', { name: owner.service.title, exact: true }) });
      await demoCard.getByRole('checkbox', { name: /Free demo ·/ }).check();
      const demo = page.waitForResponse(response => response.url() === `${API}/services/${owner.service.id}` && response.request().method() === 'PATCH');
      await demoCard.getByRole('button', { name: 'Save price and demo setting' }).click();
      const savedDemo = await result(await demo);
      expect(savedDemo.is_free_demo && Number(savedDemo.price) === 0 && Number(savedDemo.advance_token_amount) === 0).toBe(true);
    }
    await page.goto(`${STORE}/${owner.merchant.slug}`);
    await expect(page.getByText('Synthetic test street', { exact: true })).toBeVisible();
    await expect(page.getByRole('link', { name: /Synthetic browser service/ }).first()).toBeVisible();
    await page.goto(`${STORE}/${owner.merchant.slug}/services/${service.id}?date=${DAY}`);
    await page.getByRole('button', { name: mode === 'BATCH' ? /12:00–13:00/ : '12:00', exact: mode !== 'BATCH' }).click();
    await page.getByLabel('Full name').fill('Synthetic Browser Customer');
    await page.getByLabel('Mobile number').fill('9000000002');
    expect(await page.getByRole('checkbox', { name: /WhatsApp/ }).isChecked()).toBe(false);
    const confirmed = page.waitForResponse(response => response.url() === `${API}/bookings/initiate` && response.request().method() === 'POST');
    await page.getByRole('button', { name: 'Confirm booking', exact: true }).click();
    await result(await confirmed, 201);
    if (mode === 'BATCH') {
      await expect(page.getByRole('heading', { name: 'Advance ₹25.00', exact: true })).toBeVisible();
      await page.getByRole('button', { name: 'I’ve paid', exact: true }).click();
      await expect(page.getByText('Your payment claim still needs owner verification.', { exact: false })).toBeVisible();
    } else await expect(page.getByText('Booking confirmed!', { exact: true })).toBeVisible();
    const persisted = await snapshot(owner);
    expect(persisted.bookings.length).toBe(1);
    expect(persisted.bookings[0].status).toBe('CONFIRMED');
    expect(persisted.bookings[0].advance).toBe(mode === 'BATCH' ? 'CLAIMED' : 'PAY_AT_VENUE');
    await page.getByRole('link', { name: 'View or manage this booking', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Manage your booking', exact: true })).toBeVisible();
    await page.goBack(); await page.goForward(); await page.reload();
    await expect(page.getByRole('heading', { name: 'Manage your booking', exact: true })).toBeVisible();
  });
}
