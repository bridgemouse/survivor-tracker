import { test, expect } from '@playwright/test';

test('the record book opens from the home screen with spoilers protected, and turning them off asks first', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('link', { name: /Record book/ }).click();
  const book = page.getByRole('dialog', { name: 'Record book' });
  await expect(book).toBeVisible();
  await expect(page).toHaveURL(/#records$/);
  const toggle = book.getByRole('switch');
  await expect(toggle).toHaveAttribute('aria-checked', 'true');
  await expect(book.getByRole('region').first()).toBeVisible();

  // Turning spoilers off asks, and keeping them hidden changes nothing
  await toggle.click();
  const ask = page.getByRole('alertdialog', { name: 'Show spoilers?' });
  await expect(ask).toBeVisible();
  await ask.getByRole('button', { name: 'Keep spoilers hidden' }).click();
  await expect(toggle).toHaveAttribute('aria-checked', 'true');

  // Choosing to see them counts every season; turning them on again does not ask
  await toggle.click();
  await ask.getByRole('button', { name: 'Show spoilers' }).click();
  await expect(book.getByText(/Spoilers are showing/)).toBeVisible();
  await toggle.click();
  await expect(book.getByText(/you have watched/)).toBeVisible();

  // The back button closes it, and a reload would have reopened it
  await page.goBack();
  await expect(book).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test('the record book reopens after a reload, and always opens with spoilers protected', async ({ page }) => {
  await page.goto('/#records');
  const book = page.getByRole('dialog', { name: 'Record book' });
  await expect(book).toBeVisible();
  await expect(book.getByRole('switch')).toHaveAttribute('aria-checked', 'true');
});
