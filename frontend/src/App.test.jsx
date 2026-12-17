import { act, render, screen } from '@testing-library/react';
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
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  expect(screen.getByPlaceholderText('Search castaways…')).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
});

const openSearch = async () => {
  render(<App />);
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  return screen.getByPlaceholderText('Search castaways…');
};

test('search opens in the title bar and leaves settings in reach', async () => {
  const input = await openSearch();
  expect(input.closest('.masthead')).toHaveClass('searching');
  expect(screen.getByRole('button', { name: 'Open settings' })).toBeInTheDocument();
});

test('the search button closes it again', async () => {
  await openSearch();
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
});

test('search stays on screen until its closing animation ends', async () => {
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  Element.prototype.getAnimations = () => [{ finished }];
  try {
    const input = await openSearch();
    await userEvent.keyboard('{Escape}');
    expect(input).toBeInTheDocument();
    expect(input.closest('.search')).toHaveClass('closing');
    await act(async () => { finish(); });
    expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
  } finally {
    delete Element.prototype.getAnimations;
  }
});

test('opening search again while it is closing keeps it', async () => {
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  Element.prototype.getAnimations = () => [{ finished }];
  try {
    await openSearch();
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
    await act(async () => { finish(); });
    expect(screen.getByPlaceholderText('Search castaways…').closest('.search')).not.toHaveClass('closing');
    expect(screen.getByPlaceholderText('Search castaways…')).toHaveFocus();
  } finally {
    delete Element.prototype.getAnimations;
  }
});

test('search results are announced and their photos are sized', async () => {
  api.search.mockResolvedValue([{ person_key: 'a', name: 'Ann Alpha', image: '/img/a.jpg', watched_seasons: [] }]);
  const input = await openSearch();
  expect(input).toHaveAttribute('name', 'q');
  await userEvent.type(input, 'ann');
  expect(await screen.findByText('Ann Alpha')).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('1 castaway found');
  const photo = document.querySelector('.results img');
  expect(photo).toHaveAttribute('width', '44');
  expect(photo).toHaveAttribute('height', '44');
});

test('settings explain the two ways to update', async () => {
  api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null });
  render(<App />);
  await userEvent.click(screen.getByRole('button', { name: 'Open settings' }));
  expect(screen.getByText(/Update current season only checks the one that is airing/)).toBeInTheDocument();
});
