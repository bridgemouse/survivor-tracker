import { test, expect } from '@playwright/test';

// A watched season is read back in the same screen as one being watched: from the end of its finale, read-only.
test('a watched season opens from its card at the end of its finale, and can be read back an episode at a time', async ({ page, request }) => {
  await request.put('/api/seasons/4/status', { data: { status: 'watched' } });
  try {
    await page.goto('/');
    await page.locator('#season-4 .card-head').click();
    await page.getByRole('link', { name: 'Story and scores' }).click();
    const show = page.getByRole('dialog', { name: 'Coral Reach', exact: true });
    await expect(show).toBeVisible();
    await expect(page).toHaveURL(/#watch\/4$/);

    // At the end: nothing to finish, nothing ahead
    await expect(show.getByRole('button', { name: /Finished episode|Mark season watched/ })).toHaveCount(0);
    await expect(show.getByRole('button', { name: 'Next episode' })).toBeDisabled();
    await show.getByRole('tab', { name: 'Story' }).click();
    await expect(show.getByRole('tabpanel')).toBeVisible();

    // Stepping back reads that episode, and leaves the household where it was
    const label = show.locator('.ep-label strong');
    const end = await label.innerText();
    await show.getByRole('button', { name: 'Previous episode' }).click();
    await expect(label).not.toHaveText(end);
    await expect(show.getByRole('button', { name: 'Next episode' })).toBeEnabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  } finally {
    await request.put('/api/seasons/4/status', { data: { status: 'in_progress' } });
    await request.put('/api/seasons/4/episode', { data: { episode: 1, confirm: false } });
  }
});
