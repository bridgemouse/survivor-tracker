import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import CastWithSheet from './CastWithSheet';
import * as api from '../api';

vi.mock('../api');

const season = {
  number: 1, title: 'One',
  cast: [
    { person_key: 'k1', name: 'Alice', image: '/img/a.jpg', other_watched_seasons: [] },
    { person_key: 'k2', name: 'Bob', image: '/img/b.jpg', other_watched_seasons: [] },
  ],
};
const facts = { age_when_aired: 30, birthdate: null, hometown: null, career: null };
const gated = (text) => ({ facts, bio: { available: true, more_hidden: true, sections: [{ title: null, paragraphs: [text], items: [] }] } });

afterEach(() => vi.resetAllMocks());

async function openAlice() {
  render(<CastWithSheet season={season} />);
  await userEvent.click(screen.getByRole('button', { name: 'Alice' }));
}

test('arrows step through the cast and stop at the ends, gated each time', async () => {
  api.getBio.mockImplementation((key) => Promise.resolve(gated(`bio of ${key}`)));
  await openAlice();
  expect(await screen.findByText('bio of k1')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Previous castaway' })).toBeDisabled();
  await userEvent.click(screen.getByRole('button', { name: 'Next castaway' }));
  expect(await screen.findByText('bio of k2')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Next castaway' })).toBeDisabled();
  expect(api.getBio).toHaveBeenLastCalledWith('k2', 1, false);
});

test('a slow reveal for one person never shows on the next person', async () => {
  let finishReveal;
  api.getBio.mockImplementation((key, season_, reveal) => (reveal
    ? new Promise((resolve) => { finishReveal = resolve; })
    : Promise.resolve(gated(`bio of ${key}`))));
  await openAlice();
  await userEvent.click(await screen.findByRole('button', { name: 'Show full bio anyway' }));
  await userEvent.click(screen.getByRole('button', { name: 'Next castaway' }));
  await screen.findByText('bio of k2');
  finishReveal(gated('REVEALED ALICE'));
  await new Promise((r) => setTimeout(r, 0));
  expect(screen.queryByText('REVEALED ALICE')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Show full bio anyway' })).toBeEnabled();
});

test('tapping the photo opens it full screen and Escape closes only the photo', async () => {
  api.getBio.mockResolvedValue(gated('x'));
  await openAlice();
  await userEvent.click(screen.getByRole('button', { name: 'View full photo of Alice' }));
  expect(screen.getByRole('dialog', { name: 'Photo of Alice' })).toBeInTheDocument();
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(screen.queryByRole('dialog', { name: 'Photo of Alice' })).not.toBeInTheDocument();
  expect(screen.getByRole('dialog', { name: 'Alice bio' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'View full photo of Alice' }));
  await userEvent.click(screen.getByRole('button', { name: 'Close photo' }));
  expect(screen.getByRole('dialog', { name: 'Alice bio' })).toBeInTheDocument();
});
