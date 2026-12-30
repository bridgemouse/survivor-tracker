import { test, expect } from '@playwright/test';

// Runs before the game spec, which plays the season on. Nothing here votes.
// The Picks tab is one scrolling page: with a big cast the ballot is far down it, and it must still be reachable
// above the tab bar, never hidden behind a dock.
async function openPicks(page, { crowd = 0 } = {}) {
  if (crowd) {
    // A season's first episode has 18 or more players: pad every tribe with invented ones.
    await page.route('**/api/seasons/*/game', async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      for (const tribe of body.tribes ?? []) {
        for (let i = 0; i < crowd; i += 1) {
          tribe.members.push({ person_key: `extra-${tribe.key}-${i}`, name: `Extra ${tribe.key}${i}`, image: null });
        }
      }
      await route.fulfill({ response, json: body });
    });
  }
  await page.goto('/');
  await page.locator('.show-card', { hasText: 'Coral Reach' }).getByRole('link').click();
  const show = page.getByRole('dialog', { name: 'Coral Reach', exact: true });
  await show.getByRole('tab', { name: 'Picks' }).click();
  return show;
}

const box = async (locator) => (await locator.boundingBox());

test('the ballot is part of the page and clears the tab bar', async ({ page }) => {
  const show = await openPicks(page);
  const lock = show.getByRole('button', { name: 'Lock in my vote' });
  await expect(lock).toBeVisible();
  const tabs = await box(show.getByRole('tablist'));
  const at = await box(lock);
  expect(at.y + at.height).toBeLessThan(tabs.y);
  // Nothing is fixed over the tab bar but the tab bar itself
  expect(await show.locator('.panel-foot').count()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test('with a big cast, choosing someone brings the lock into view above the tab bar', async ({ page }) => {
  const show = await openPicks(page, { crowd: 7 });
  await show.getByRole('button', { name: 'One player won instead' }).click();
  const lock = show.getByRole('button', { name: 'Lock in my vote' });
  // Far down the page, off the screen, until someone is chosen
  await expect(lock).not.toBeInViewport();
  await show.locator('.who-face button').first().click();
  await expect(lock).toBeInViewport({ ratio: 1 });
  const tabs = await box(show.getByRole('tablist'));
  const at = await box(lock);
  expect(at.y + at.height).toBeLessThanOrEqual(tabs.y);
});
