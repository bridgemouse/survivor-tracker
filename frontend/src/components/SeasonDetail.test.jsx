import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import SeasonDetail from './SeasonDetail';
import * as api from '../api';

vi.mock('../api');

const base = { number: 1, title: 'One', status: 'unwatched', locked: false, cast_reveals_winners: false };
const cast = [
  { person_key: 'k1', name: 'Alice', age: 30, occupation: 'Chef', image: '/img/a1.jpg', other_watched_seasons: [] },
  { person_key: 'k2', name: 'Bob', age: 25, occupation: 'Pilot', image: null, other_watched_seasons: [31] },
];

afterEach(() => vi.restoreAllMocks());

test('renders the cast as a strip with names and no winner label when unwatched', async () => {
  api.getSeason.mockResolvedValue({ ...base, cast });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  expect(await screen.findByText('Alice')).toBeInTheDocument();
  expect(screen.getByText('Bob')).toBeInTheDocument();
  expect(screen.queryByText('Sole Survivor')).not.toBeInTheDocument();
});

test('winner is highlighted when the season is watched', async () => {
  api.getSeason.mockResolvedValue({
    ...base, status: 'watched',
    cast: [{ ...cast[0], finish_position: 1, is_winner: true }, { ...cast[1], finish_position: 2, is_winner: false }],
  });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  expect(await screen.findByText('Sole Survivor')).toBeInTheDocument();
});

test('locked season shows the locked card and no cast', async () => {
  api.getSeason.mockResolvedValue({ ...base, number: 40, locked: true, cast_reveals_winners: true, cast: [] });
  render(<SeasonDetail number={40} onStatusChanged={() => {}} />);
  expect(await screen.findByText(/cast hidden until watched/i)).toBeInTheDocument();
});

test('marking watched reads the votes first, then reveals the winner once', async () => {
  api.getSeason
    .mockResolvedValueOnce({ ...base, cast })
    .mockResolvedValue({ ...base, status: 'watched', cast: [{ ...cast[0], finish_position: 1, is_winner: true }, cast[1]] });
  api.setStatus.mockResolvedValue({ ...base, status: 'watched' });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await screen.findByText('Alice');

  await userEvent.click(screen.getByRole('button', { name: 'Watched' }));
  await userEvent.click(screen.getByRole('button', { name: 'Not yet' }));
  expect(api.setStatus).not.toHaveBeenCalled();

  await userEvent.click(screen.getByRole('button', { name: 'Watched' }));
  await userEvent.click(screen.getByRole('button', { name: 'Read the votes' }));
  await waitFor(() => expect(api.setStatus).toHaveBeenCalledWith(1, 'watched'));
  expect(await screen.findByRole('dialog', { name: 'Sole Survivor' })).toHaveTextContent('Sole Survivor of One');
  await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
  expect(screen.queryByRole('dialog', { name: 'Sole Survivor' })).not.toBeInTheDocument();
});

test('a failing setStatus shows an inline error instead of silently doing nothing', async () => {
  api.getSeason.mockResolvedValue({ ...base, cast });
  api.setStatus.mockRejectedValue(new Error('500 Internal Server Error'));
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await screen.findByText('Alice');
  await userEvent.click(screen.getByRole('button', { name: 'Watching' }));
  expect(await screen.findByText(/could not update status/i)).toBeInTheDocument();
});

test('a failing reload after a status change shows an inline error', async () => {
  api.getSeason.mockResolvedValueOnce({ ...base, cast });
  api.setStatus.mockResolvedValue({ ...base, status: 'in_progress' });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await screen.findByText('Alice');
  api.getSeason.mockRejectedValueOnce(new Error('boom'));
  await userEvent.click(screen.getByRole('button', { name: 'Watching' }));
  expect(await screen.findByText(/could not refresh/i)).toBeInTheDocument();
});

test('tapping a headshot opens the bio sheet for that person and closing returns to the strip', async () => {
  api.getSeason.mockResolvedValue({ ...base, cast });
  api.getBio.mockResolvedValue({
    facts: { age_when_aired: 30, birthdate: null, hometown: null, career: null },
    bio: { available: true, more_hidden: true, sections: [] }, revealed: false,
  });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Alice' }));
  expect(await screen.findByRole('dialog')).toBeInTheDocument();
  expect(api.getBio).toHaveBeenCalledWith('k1', 1, false);
  await userEvent.click(screen.getByRole('button', { name: 'Close' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

test.each([
  ['a returnee season', ['returnee'], 1],
  ['any other season', [], 0],
])('%s carries the returnee badge or not', async (_, themes, count) => {
  api.getSeason.mockResolvedValue({ ...base, themes, cast });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await screen.findByText('Alice');
  expect(screen.queryAllByText('Returnee season')).toHaveLength(count);
});

test('a watched season links to its story and scores; others do not', async () => {
  api.getSeason.mockResolvedValue({ ...base, status: 'watched', cast });
  const { unmount } = render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  const link = await screen.findByRole('link', { name: 'Story and scores' });
  expect(link).toHaveAttribute('href', '#watch/1');
  unmount();
  api.getSeason.mockResolvedValue({ ...base, status: 'in_progress', cast });
  render(<SeasonDetail number={1} onStatusChanged={() => {}} />);
  await screen.findByText('Alice');
  expect(screen.queryByRole('link', { name: 'Story and scores' })).not.toBeInTheDocument();
});
