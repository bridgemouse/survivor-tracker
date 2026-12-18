import { test, expect } from '@playwright/test';

// Other specs may leave a second season in progress, so the card is picked by name.
async function openShow(page) {
  await page.goto('/');
  await page.locator('.show-card', { hasText: 'Coral Reach' }).getByRole('link').click();
  return page.getByRole('dialog', { name: 'Coral Reach', exact: true });
}

// Finishing an episode asks once more before it goes ahead.
async function finishEpisode(page, dialog, n) {
  await dialog.getByRole('button', { name: `Finished episode ${n}` }).click();
  await page.getByRole('alertdialog', { name: `Finish episode ${n}?` }).getByRole('button', { name: `Finish episode ${n}` }).click();
}

test('who’s who: finish episodes, step back, skip ahead, finish the season', async ({ page }) => {
  const dialog = await openShow(page);

  // Episode 1: everyone is in, nobody is out
  await expect(dialog.getByText('Episode 1', { exact: true })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: /Tala/ })).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Out of the game' })).toHaveCount(0);
  await expect(dialog.getByRole('button', { name: 'Ina Joss, Tala' })).toBeVisible();

  // Finishing episode 1 shows who left in it
  await finishEpisode(page, dialog, 1);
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
  await finishEpisode(page, dialog, 3);
  await expect(dialog.getByRole('button', { name: 'Gia Hart, Moku' })).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Pru Quill, out in episode 3' })).toBeVisible();

  // A face opens the bio; Escape closes only the bio
  await dialog.getByRole('button', { name: 'Gia Hart, Moku' }).click();
  const sheet = page.getByRole('dialog', { name: /bio$/ });
  await expect(sheet).toBeVisible();
  // Styles from the screen behind must not reach the sheet
  await expect(sheet.getByRole('heading', { level: 2 })).toHaveCSS('color', 'rgb(43, 31, 18)');
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(dialog).toBeVisible();

  // Finish the season
  await finishEpisode(page, dialog, 4);
  await finishEpisode(page, dialog, 5);
  await expect(dialog.getByText('That was the last episode.')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Mark season watched' })).toBeVisible();
});

test('who’s who: the story tab lists what happened in the finished episodes', async ({ page }) => {
  // Start from a known place whatever ran before: the end of episode 4.
  await page.request.put('/api/seasons/4/episode', { data: { episode: 5, confirm: true } });
  const dialog = await openShow(page);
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
  const dialog = await openShow(page);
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

test('the show screen: full screen, back, reload and the remembered tab', async ({ page }) => {
  await page.request.put('/api/seasons/4/episode', { data: { episode: 5, confirm: true } });
  let dialog = await openShow(page);
  await expect(page).toHaveURL(/#watch\/4$/);
  await expect(page).toHaveTitle('Coral Reach | Survivor Tracker');

  // It fills the phone, with the tabs along the bottom
  const screenBox = await dialog.boundingBox();
  const tabs = await dialog.getByRole('tablist').boundingBox();
  const viewport = page.viewportSize();
  expect(Math.round(screenBox.width)).toBe(viewport.width);
  expect(Math.round(tabs.y + tabs.height)).toBe(viewport.height);

  await dialog.getByRole('tab', { name: 'Scores' }).click();
  await page.reload();
  await expect(dialog.getByRole('table')).toBeVisible();

  // The phone's back button returns home
  await page.goBack();
  await expect(dialog).toHaveCount(0);
  await expect(page).not.toHaveURL(/#watch/);

  // The tab used last is where it opens next time
  dialog = await openShow(page);
  await expect(dialog.getByRole('tab', { name: 'Scores' })).toHaveAttribute('aria-selected', 'true');
  await dialog.getByRole('button', { name: 'Back to home' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page).not.toHaveURL(/#watch/);
});

test('the whole home card opens the show, down to its bottom edge', async ({ page }) => {
  await page.goto('/');
  const card = page.locator('.show-card', { hasText: 'Coral Reach' });
  await expect(card.getByRole('img', { name: /^Left by tribe/ })).toBeVisible();
  const box = await card.boundingBox();
  // On the tribe strip, which must not take taps from the card's link
  await page.mouse.click(box.x + box.width / 2, box.y + box.height - 2);
  await expect(page).toHaveURL(/#watch\/4$/);
});

test('a season address still lands on its card when a card above it grows late', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 420 });
  // Some browsers do not hold the view still when content above it grows; switch that off here.
  await page.addInitScript(() => document.addEventListener('DOMContentLoaded', () => {
    document.head.insertAdjacentHTML('beforeend', '<style>*{overflow-anchor:none !important}</style>');
  }));
  let release;
  const held = new Promise((resolve) => { release = resolve; });
  await page.route('**/api/seasons/4/whos-who', async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await held;
    await route.fulfill({ response, json: { ...body, finished: false, waiting: { through: 1 } } });
  });

  await page.goto('/#season/1');
  await expect(page.locator('#season-1 .cast-strip')).toBeVisible();
  const top = async () => Math.round((await page.locator('#season-1').boundingBox()).y);
  const before = await top();
  release();
  await expect(page.locator('.show-note')).toBeVisible();
  await expect.poll(async () => Math.abs((await top()) - before)).toBeLessThan(3);
});

test('a season address typed into the open app opens that card, and a show leaves it open', async ({ page }) => {
  await page.goto('/#season/1');
  const header = (number) => page.locator(`#season-${number} .card-head`);
  await expect(header(1)).toHaveAttribute('aria-expanded', 'true');
  await page.evaluate(() => { window.location.hash = '#season/2'; });
  await expect(header(2)).toHaveAttribute('aria-expanded', 'true');
  await expect(page).toHaveURL(/#season\/2$/);

  await page.locator('.show-card', { hasText: 'Coral Reach' }).getByRole('link').click();
  await page.getByRole('button', { name: 'Back to home' }).click();
  await expect(page).toHaveURL(/#season\/2$/);
  await expect(header(2)).toHaveAttribute('aria-expanded', 'true');
});

test('who’s who is refused for a season that is neither being watched nor watched', async ({ request }) => {
  await request.put('/api/seasons/1/status', { data: { status: 'unwatched' } });
  const res = await request.get('/api/seasons/1/whos-who');
  expect(res.status()).toBe(409);
});
