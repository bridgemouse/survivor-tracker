import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import App from './App';
import * as api from './api';

vi.mock('./api');

const season = (number, title, status) => ({ number, title, status, year: 2000, location: '', themes: [] });

beforeEach(() => {
  api.getSeasons.mockResolvedValue([season(1, 'Borneo', 'unwatched'), season(41, 'Season 41', 'unwatched')]);
  api.getRoads.mockResolvedValue([]);
  api.search.mockResolvedValue([]);
});
afterEach(() => vi.resetAllMocks());

test('the list is headed by era', async () => {
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Old Era' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'New Era' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Open Era' })).not.toBeInTheDocument();
});

test('search opens from its button and closes again', async () => {
  render(<App />);
  expect(screen.queryByPlaceholderText('Search castaways')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  expect(screen.getByPlaceholderText('Search castaways')).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByPlaceholderText('Search castaways')).not.toBeInTheDocument();
});
