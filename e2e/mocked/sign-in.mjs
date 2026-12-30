import { expect } from '@playwright/test';

const DASH = 'http://127.0.0.1:3517';

export async function signIn(page, request) {
  await request.post('http://127.0.0.1:3999/__reset');
  await page.goto(DASH + '/login');
  await page.getByLabel('Email address').fill('owner@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-browser-password');
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page).toHaveURL(DASH + '/dashboard');
}
