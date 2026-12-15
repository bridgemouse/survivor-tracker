import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import NowWatching from './NowWatching';
import * as api from '../api';

vi.mock('../api');

const seasons = [{ number: 4, title: 'Coral Reach', status: 'in_progress' }];
const season = { number: 4, title: 'Coral Reach', status: 'in_progress', locked: false, cast: [] };

beforeEach(() => {
  api.getSeason.mockResolvedValue(season);
  api.getWhosWho.mockResolvedValue({ episode: 2, data: 'ready', tribes: [], out: [] });
});
afterEach(() => vi.resetAllMocks());

test('the Who’s who button opens the dialog for the season shown', async () => {
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Who’s who' }));
  expect(await screen.findByRole('dialog', { name: 'Who’s who, Coral Reach' })).toBeInTheDocument();
  expect(api.getWhosWho).toHaveBeenCalledWith(4);
});

test('closing the dialog returns to the section', async () => {
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('button', { name: 'Who’s who' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Close who’s who' }));
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
});

test('a locked season has no Who’s who button', async () => {
  api.getSeason.mockResolvedValue({ ...season, locked: true });
  render(<NowWatching seasons={seasons} onChanged={() => {}} />);
  await screen.findByText('Now watching');
  expect(screen.queryByRole('button', { name: 'Who’s who' })).not.toBeInTheDocument();
});
