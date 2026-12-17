import { test, expect } from '@playwright/test';

test('who’s who: finish episodes, step back, skip ahead, finish the season', async ({ page }) => {
  await page.goto('/');
  // Other specs may leave a second season in progress; pick ours.
  await page.getByRole('region', { name: 'Now watching' }).getByRole('button', { name: 'Coral Reach' }).click();
  await page.getByRole('button', { name: 'Who’s who' }).click();
  const dialog = page.getByRole('dialog', { name: 'Who’s who, Coral Reach' });

  // Episode 1: everyone is in, nobody is out
  await expect(dialog.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: /Tala/ })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Out of the game' })).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Ina Joss, Tala' })).toBeVisible();

  // Finishing episode 1 shows who left in it
  await dialog.getByRole('button', { name: 'Finished episode 1' }).click();
  await expect(dialog.getByText('Episode 2', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ina Joss, out in episode 1' })).toBeVisible();
  await expect(dialog.getByText('Ep 1', { exact: true })).toBeVisible();

  // Stepping back hides it again
  await dialog.getByRole('button', { name: 'Previous episode' }).click();
  await expect(dialog.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Out of the game' })).toHaveCount(0);

  // The swap in episode 3 only shows once episode 3 is finished
  await dialog.getByRole('button', { name: /^Episode 1/ }).click();
  await dialog.getByLabel('Skip ahead to episode').fill('3');
  await dialog.getByRole('button', { name: 'Go' }).click();
  await dialog.getByRole('button', { name: 'Show episode 3' }).click();
  await expect(dialog.getByText('Episode 3', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Gia Hart, Tala' })).toBeVisible();
  await dialog.getByRole('button', { name: 'Finished episode 3' }).click();
  await expect(dialog.getByRole('button', { name: 'Gia Hart, Moku' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Pru Quill, out in episode 3' })).toBeVisible();

  // A face opens the bio; Escape closes only the bio
  await dialog.getByRole('button', { name: 'Gia Hart, Moku' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(dialog).toBeVisible();

  // Finish the season
  await dialog.getByRole('button', { name: 'Finished episode 4' }).click();
  await dialog.getByRole('button', { name: 'Finished episode 5' }).click();
  await expect(dialog.getByText('That was the last episode.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Mark season watched' })).toBeVisible();
});

test('who’s who: the story tab lists what happened in the finished episodes', async ({ page }) => {
  // Start from a known place whatever ran before: the end of episode 4.
  await page.request.put('/api/seasons/4/episode', { data: { episode: 5, confirm: true } });
  await page.goto('/');
  await page.getByRole('region', { name: 'Now watching' }).getByRole('button', { name: 'Coral Reach' }).click();
  await page.getByRole('button', { name: 'Who’s who' }).click();
  const dialog = page.getByRole('dialog', { name: 'Who’s who, Coral Reach' });
  await dialog.getByRole('tab', { name: 'Story' }).click();

  await expect(dialog.getByRole('heading', { name: 'Episode 4' })).toBeVisible();
  await expect(dialog.getByText('The merge: Rakau, 6 players')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ola Pym returned' })).toBeVisible();
  await expect(dialog.getByText('Tribes swapped')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Pru Quill voted out' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Mae Nox left the game (medical)' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Ina Joss quit' })).toBeVisible();
  await expect(dialog.getByText('Moku won reward and immunity')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Gia Hart won immunity' })).toBeVisible();
  await expect(dialog.getByText('Reward won by')).toBeVisible();

  // A face opens the bio; Escape closes only the bio
  await dialog.getByRole('button', { name: 'Pru Quill voted out' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(dialog).toBeVisible();

  // Stepping back hides what has not happened yet
  await dialog.getByRole('button', { name: 'Previous episode' }).click();
  await expect(dialog.getByText('Episode 4', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Episode 4' })).toHaveCount(0);
  await expect(dialog.getByText('The merge: Rakau, 6 players')).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Pru Quill voted out' })).toBeVisible();
});

test('who’s who: the scores tab counts the finished episodes only', async ({ page }) => {
  await page.request.put('/api/seasons/4/episode', { data: { episode: 5, confirm: true } });
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto('/');
  await page.getByRole('region', { name: 'Now watching' }).getByRole('button', { name: 'Coral Reach' }).click();
  await page.getByRole('button', { name: 'Who’s who' }).click();
  const dialog = page.getByRole('dialog', { name: 'Who’s who, Coral Reach' });
  await dialog.getByRole('tab', { name: 'Scores' }).click();
  const cells = (name) => dialog.getByRole('row', { name: new RegExp(`^${name}`) }).getByRole('cell');

  await expect(cells('Gia Hart')).toHaveText(['1', '0', '0', '3/3']);
  await expect(dialog.getByRole('button', { name: 'Pru Quill out in Ep 3' })).toBeVisible();
  // The board fits the narrowest phone without sideways scrolling
  expect(await dialog.locator('.who-scroll').evaluate((e) => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);

  // The column key opens, and Escape closes only it
  await dialog.getByRole('button', { name: 'What the columns mean' }).click();
  await expect(dialog.getByText(/written against them/)).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(dialog.getByText(/written against them/)).toHaveCount(0);
  await expect(dialog).toBeVisible();

  await dialog.getByRole('button', { name: 'Reward' }).click();
  await expect(dialog.locator('.score-name').first()).toHaveText('Hal Iver');

  await dialog.getByRole('button', { name: 'Gia Hart' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);

  await dialog.getByRole('button', { name: 'Previous episode' }).click();
  await expect(cells('Gia Hart')).toHaveText(['0', '0', '0', '3/3']);
});

test('who’s who is refused for a season that is not in progress', async ({ request }) => {
  const res = await request.get('/api/seasons/1/whos-who');
  expect(res.status()).toBe(409);
});
