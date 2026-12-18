import { test, expect } from '@playwright/test';

test('cards, cast strip, bio sheet with spoiler gating, status, locked season, search', async ({ page }) => {
  const blocked = [];
  page.on('console', (m) => { if (/Content Security Policy|Refused to/i.test(m.text())) blocked.push(m.text()); });
  await page.goto('/');
  await expect(page.getByText('Borneo')).toBeVisible();
  // One-digit numbers sit in the middle of the number column
  await expect(page.locator('.card-head .num').first()).toHaveCSS('text-align', 'center');

  // Unwatched season: the strip shows names, no winner label
  await page.getByRole('button', { name: /Borneo/ }).click();
  // A swipe glides freely: the strip never locks onto a face
  await expect(page.locator('#season-1 .cast-strip')).toHaveCSS('scroll-snap-type', 'none');
  await expect(page.getByRole('button', { name: 'Ann Alpha' })).toBeVisible();
  await expect(page.getByText('Sole Survivor', { exact: true })).toHaveCount(0);

  // Mark watched (accept the confirm dialog) -> winner appears
  await page.getByRole('group', { name: 'Watch status' }).getByRole('button', { name: 'Watched', exact: true }).click();
  await page.getByRole('button', { name: 'Read the votes' }).click();
  await page.getByRole('dialog', { name: 'Sole Survivor' }).getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Sole Survivor', { exact: true })).toBeVisible();

  // Finish order: every photo is one size on one line, however far a name wraps
  const ranked = page.locator('#season-1 .cast-strip');
  await ranked.locator('.tile .name').nth(1).evaluate((n) => { n.textContent = 'Bartholomew Featherstonehaugh'; });
  const photos = await ranked.locator('.photo').evaluateAll((els) => els.map((el) => {
    const r = el.getBoundingClientRect();
    return `top ${Math.round(r.top)}, ${Math.round(r.width)}x${Math.round(r.height)}`;
  }));
  expect(photos.length).toBeGreaterThan(1);
  expect(photos).toEqual(photos.map(() => photos[0]));

  // Single-season player in a watched season: facts and full bio, no warning
  await page.getByRole('button', { name: 'Cy Gamma' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet.getByText('Age at filming')).toBeVisible();
  await expect(sheet.locator('.sheet-body')).toHaveCSS('overscroll-behavior-y', 'contain');
  await expect(sheet.getByText('May 17, 1990')).toBeVisible();
  await expect(sheet.getByText('Cy Gamma SURVIVOR text.')).toBeVisible();
  await expect(sheet.getByText('Spoiler warning.')).toHaveCount(0);

  // Full photo opens over the sheet; Escape closes only the photo
  await page.getByRole('button', { name: 'View full photo of Cy Gamma' }).click();
  await expect(page.getByRole('dialog', { name: 'Photo of Cy Gamma' })).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog', { name: 'Photo of Cy Gamma' })).toHaveCount(0);
  await expect(sheet).toBeVisible();
  await page.getByRole('button', { name: 'Close', exact: true }).click();
  await expect(sheet).toHaveCount(0);

  // Refresh data lives in the settings drawer
  await expect(page.getByRole('button', { name: 'Refresh data' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Open settings' }).click();
  await expect(page.getByRole('button', { name: 'Refresh data' })).toBeVisible();
  await page.getByRole('button', { name: 'Close settings' }).click();

  // Player in an unwatched season: facts load, the bio is gated behind a warning
  await page.getByRole('button', { name: /Outback/ }).click();
  await page.getByRole('button', { name: 'Dee Delta' }).click();
  await expect(sheet.getByText('Age at filming')).toBeVisible();
  await expect(sheet.getByText('Spoiler warning.')).toBeVisible();
  await expect(sheet.getByText('Dee Delta SURVIVOR text.')).toHaveCount(0);
  await sheet.getByRole('button', { name: 'Show full bio anyway' }).click();
  await expect(sheet.getByText('Dee Delta SURVIVOR text.')).toBeVisible();
  await expect(sheet.getByText('Spoiler warning.')).toHaveCount(0);
  await page.mouse.click(10, 10); // backdrop
  await expect(sheet).toHaveCount(0);

  // A season being watched gets a card on the home screen; its show opens from there
  await page.getByRole('group', { name: 'Watch status' }).getByRole('button', { name: 'Watching' }).click();
  const card = page.getByRole('region', { name: 'Now watching' }).locator('.show-card', { hasText: 'Outback' });
  await expect(card).toContainText('Episode data isn’t available yet');
  await card.getByRole('link', { name: 'Open' }).click();
  const outback = page.getByRole('dialog', { name: 'Outback', exact: true });
  await expect(outback).toBeVisible();
  await page.goBack();
  await expect(outback).toHaveCount(0);

  // Filters panel: the road to the winners season keeps only the season its player won
  await page.getByRole('button', { name: 'Filters' }).click();
  const panel = page.getByRole('dialog', { name: 'Filters' });
  await panel.getByRole('button', { name: /Winners/ }).click();
  await panel.getByRole('button', { name: /Show 1 season/ }).click();
  await expect(page.locator('.card')).toHaveCount(1);
  await expect(page.locator('.card')).toContainText('Borneo');
  await page.getByRole('button', { name: 'Remove filter: Winners' }).click();
  await expect(page.locator('.card')).toHaveCount(4);

  // Season 3 is locked until watched
  await page.getByRole('button', { name: /Winners/ }).click();
  await expect(page.getByText(/cast hidden until watched/i)).toBeVisible();

  // Torches open the season grid; a number jumps to that season's card
  await page.getByRole('button', { name: /All seasons$/ }).click();
  await page.getByRole('dialog', { name: 'All seasons' }).getByRole('button', { name: 'Season 2, Outback, watching' }).click();
  await expect(page.getByRole('dialog', { name: 'All seasons' })).toHaveCount(0);
  await expect(page.locator('#season-2 .card-head')).toHaveAttribute('aria-expanded', 'true');
  await expect(page.locator('#season-2 .card-head')).toBeInViewport();

  // The title artwork really loads
  expect(await page.getByRole('img', { name: 'Survivor Tracker' }).evaluate((i) => i.naturalWidth)).toBeGreaterThan(0);

  // Search: Ben Beta appears in watched S1 only
  await page.getByRole('button', { name: 'Search castaways' }).click();
  await page.getByPlaceholder('Search castaways…').fill('ben');
  await expect(page.getByRole('button', { name: /S1 Borneo/ })).toBeVisible();
  await expect(page.locator('.results .chip', { hasText: 'S2' })).toHaveCount(0);
  // The whole result opens the bio, not just a season pill
  await page.locator('.results .result-open', { hasText: 'Ben Beta' }).click();
  const found = page.getByRole('dialog', { name: 'Ben Beta bio' });
  await expect(found).toBeVisible();
  await expect(found.getByText('Age at filming')).toBeVisible();
  await found.getByRole('button', { name: 'Close' }).click();
  await expect(found).toHaveCount(0);
  // The search grows across the title and stops short of settings, which stays usable
  await page.waitForTimeout(300);
  const pill = await page.locator('.search-pill').boundingBox();
  const gear = await page.getByRole('button', { name: 'Open settings' }).boundingBox();
  expect(pill.x + pill.width).toBeLessThanOrEqual(gear.x + 1);
  await page.getByRole('button', { name: 'Search castaways' }).click();
  await expect(page.getByPlaceholder('Search castaways…')).toHaveCount(0);

  expect(blocked).toEqual([]); // nothing the app needs is blocked by its own policy
});

test('home-screen app: the manifest and every icon it names are served at their stated size', async ({ page, request }) => {
  await page.goto('/');
  await expect(page.locator('link[rel="manifest"]')).toHaveCount(1);
  const manifest = await (await request.get(await page.locator('link[rel="manifest"]').getAttribute('href'))).json();
  expect(manifest).toMatchObject({ name: 'Survivor Tracker', display: 'standalone', start_url: '/' });
  expect(manifest.icons.map((i) => i.purpose)).toContain('maskable');

  const apple = { src: await page.locator('link[rel="apple-touch-icon"]').getAttribute('href'), sizes: '180x180' };
  for (const icon of [...manifest.icons, apple]) {
    const size = await page.evaluate(async (src) => {
      const img = new Image();
      img.src = src;
      await img.decode();
      return `${img.naturalWidth}x${img.naturalHeight}`;
    }, icon.src);
    expect([icon.src, size]).toEqual([icon.src, icon.sizes]);
  }
});
