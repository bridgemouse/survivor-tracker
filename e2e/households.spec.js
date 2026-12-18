import { test, expect } from '@playwright/test';

test.use({ storageState: { cookies: [], origins: [] } });

test('a new person gets their own list, and the first household can take them out again', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Who are you?' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Tester' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

  await page.getByRole('textbox', { name: 'Your name' }).fill('Robin');
  await expect(page.getByRole('radio', { name: 'Start my own list' })).toBeChecked();
  await page.getByRole('button', { name: 'Continue' }).click();

  // Nothing watched, nothing being watched
  await expect(page.locator('li.card').first()).toBeVisible();
  await expect(page.locator('li.card.watched, li.card.in_progress')).toHaveCount(0);
  await expect(page.locator('.show-card')).toHaveCount(0);

  // The cookie survives a reload
  await page.reload();
  await page.getByRole('button', { name: 'Open settings' }).click();
  await expect(page.getByText('You are Robin, with a list of your own.')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Season data' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Switch person' }).click();
  await page.getByRole('button', { name: 'Tester' }).click();
  await expect(page.locator('.show-card').first()).toBeVisible();

  await page.getByRole('button', { name: 'Open settings' }).click();
  await page.getByRole('button', { name: 'Remove Robin' }).click();
  await expect(page.getByText('Their watched list is deleted too.')).toBeVisible();
  await page.getByRole('button', { name: 'Yes, remove Robin' }).click();
  await expect(page.getByRole('button', { name: 'Remove Robin' })).toHaveCount(0);
});
