import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import AllSeasons from './AllSeasons';

const seasons = [
  { number: 1, title: 'Borneo', status: 'watched' },
  { number: 2, title: 'Outback', status: 'unwatched' },
  { number: 41, title: 'Season 41', status: 'in_progress' },
];

test('seasons are grouped by era with counts, and a number reports the season', async () => {
  const onPick = vi.fn();
  render(<AllSeasons seasons={seasons} onPick={onPick} onClose={() => {}} />);
  expect(screen.getByRole('heading', { name: 'Old Era' })).toBeInTheDocument();
  expect(screen.getByText('1 of 2 watched')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Season 41, Season 41, watching' })).toHaveTextContent('41');
  await userEvent.click(screen.getByRole('button', { name: 'Season 2, Outback, not seen' }));
  expect(onPick).toHaveBeenCalledWith(2);
});

test('Escape closes', () => {
  const onClose = vi.fn();
  render(<AllSeasons seasons={seasons} onPick={() => {}} onClose={onClose} />);
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(onClose).toHaveBeenCalled();
});
