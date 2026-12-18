import { test, expect } from '@playwright/test';

// Runs before the other specs, so it hands the season back the way it found it.
async function openPicks(page) {
  await page.goto('/');
  await page.locator('.show-card', { hasText: 'Coral Reach' }).getByRole('link').click();
  const show = page.getByRole('dialog', { name: 'Coral Reach', exact: true });
  await show.getByRole('tab', { name: 'Picks' }).click();
  return show;
}

const lock = (show) => show.getByRole('button', { name: 'Lock in my vote' }).click();
const home = (show) => show.getByRole('region', { name: 'Who goes home?' }).getByRole('button').first().click();
const tribe = (show, name) => show.getByRole('button', { name, exact: true }).click();
const wentHome = (show) => show.getByRole('region', { name: 'Who went home?' }).getByRole('button').first().click();

// Finishing a step asks once more; when the data has no result for it, the result is typed in first.
async function finishStep(show, label, answer) {
  await show.getByRole('button', { name: `Finish ${label}`, exact: true }).click();
  const sure = show.getByRole('button', { name: `Yes, finish ${label}`, exact: true });
  const next = show.getByRole('button', { name: 'Continue', exact: true });
  await sure.or(next).first().waitFor();
  if (await next.isVisible()) { await answer(); await next.click(); }
  await sure.click();
}

// So does finishing the episode.
async function finishEpisode(show, n) {
  await show.getByRole('button', { name: `Finished episode ${n}`, exact: true }).click();
  await show.page().getByRole('alertdialog', { name: `Finish episode ${n}?` }).getByRole('button', { name: `Finish episode ${n}` }).click();
}

test('two people play an episode a step at a time on their own phones, undo a mistaken finish, and get scored', async ({ page, browser, request }) => {
  const sam = await browser.newContext({ baseURL: 'http://localhost:8299', viewport: { width: 390, height: 844 }, storageState: { cookies: [], origins: [] } });
  const phone = await sam.newPage();
  await phone.goto('/');
  await phone.getByRole('textbox', { name: 'Your name' }).fill('Sam');
  await phone.getByRole('radio', { name: 'Watch with Tester' }).check();
  await phone.getByRole('button', { name: 'Continue' }).click();

  // The Reward Challenge is the first step; nothing else is open yet
  const mine = await openPicks(page);
  await expect(mine.getByRole('heading', { name: 'Who wins the reward?' })).toBeVisible();
  await expect(mine.getByRole('heading', { name: 'Who wins immunity?' })).toHaveCount(0);
  await tribe(mine, 'Tala');
  await lock(mine);
  await expect(mine.getByText('In the urn until Sam locks.')).toBeVisible();

  // Sam cannot see it
  const theirs = await openPicks(phone);
  await expect(theirs.getByRole('button', { name: 'Lock in my vote' })).toBeDisabled();
  await tribe(theirs, 'Moku');
  await lock(theirs);

  // Both locked: the step is read out on both phones, and finishing it opens the next
  const read = (show, step) => show.locator('.done-step', { hasText: step });
  await expect(read(theirs, 'Reward Challenge')).toContainText('Tala');
  await expect(read(mine, 'Reward Challenge')).toContainText('Moku', { timeout: 15000 });
  await finishStep(mine, 'Reward Challenge', () => tribe(mine, 'Tala'));
  await expect(mine.getByRole('region', { name: 'So far this episode' })).toContainText('Reward Challenge');
  await expect(mine.getByRole('heading', { name: 'Who wins immunity?' })).toBeVisible();
  await tribe(mine, 'Tala');
  await lock(mine);
  await expect(theirs.getByRole('heading', { name: 'Who wins immunity?' })).toBeVisible({ timeout: 15000 });
  await tribe(theirs, 'Moku');
  await lock(theirs);
  await expect(mine.getByRole('button', { name: 'Finish Immunity Challenge', exact: true })).toBeVisible({ timeout: 15000 });
  await finishStep(mine, 'Immunity Challenge', () => tribe(mine, 'Tala'));

  // A curveball adds a second Tribal Council at the end, and the last step added can be taken away again
  await mine.getByRole('button', { name: 'Change the steps' }).click();
  const sheet = mine.getByRole('dialog', { name: 'Change the steps' });
  await expect(sheet.getByRole('button', { name: /reward/ })).toHaveCount(0);
  await sheet.getByRole('button', { name: 'Add a Tribal Council' }).click();
  await expect(mine.getByRole('listitem').filter({ hasText: 'Second Tribal Council' })).toBeVisible();
  await mine.getByRole('button', { name: 'Change the steps' }).click();
  await mine.getByRole('dialog', { name: 'Change the steps' }).getByRole('button', { name: 'Remove the last step' }).click();
  await expect(mine.getByRole('listitem').filter({ hasText: 'Second Tribal Council' })).toHaveCount(0);

  // The Tribal Council, then the episode is finished by mistake and the finish is undone
  await home(mine);
  await lock(mine);
  await expect(theirs.getByRole('heading', { name: 'Who goes home?' })).toBeVisible({ timeout: 15000 });
  await home(theirs);
  await lock(theirs);
  await expect(mine.getByRole('button', { name: 'Finish Tribal Council', exact: true })).toBeVisible({ timeout: 15000 });
  await finishStep(mine, 'Tribal Council', () => wentHome(mine));
  await expect(mine.getByText('Every step is finished.')).toBeVisible();
  const finished = mine.getByRole('button', { name: 'Finished episode 1', exact: true });
  await expect(finished).toBeVisible();
  await finishEpisode(mine, 1);
  await expect(mine.getByText('Episode 2', { exact: true })).toBeVisible();
  await mine.getByRole('button', { name: 'Undo finishing episode 1' }).click();
  await expect(mine.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(mine.getByRole('button', { name: 'Undo finishing episode 1' })).toHaveCount(0);
  await expect(finished).toBeVisible();

  // Finish it again, step back with the arrow, and reopen the finished episode
  await finishEpisode(mine, 1);
  await expect(mine.getByText('Episode 2', { exact: true })).toBeVisible();
  await mine.getByRole('button', { name: 'Previous episode' }).click();
  await expect(mine.getByText('Voting closed because episode 1 was already finished.')).toBeVisible();
  await mine.getByRole('button', { name: 'Reopen voting for episode 1' }).click();
  await expect(mine.getByText('Voting closed because episode 1 was already finished.')).toHaveCount(0);
  await expect(finished).toBeVisible();
  await finishEpisode(mine, 1);
  await expect(mine.getByText('Episode 2', { exact: true })).toBeVisible();
  await mine.getByRole('button', { name: /See the score/ }).click();
  const tally = mine.getByRole('table', { name: 'Season score' });
  await expect(tally.getByRole('row').first()).toBeVisible();
  expect((await tally.boundingBox()).width).toBeGreaterThan(300); // the table spans the screen
  await expect(mine.getByText(/won immunity/).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);

  // Leave things as they were for the other specs
  await request.put('/api/seasons/4/episode', { data: { episode: 1, confirm: false } });
  await request.delete('/api/viewers/2');
  await sam.close();
});
