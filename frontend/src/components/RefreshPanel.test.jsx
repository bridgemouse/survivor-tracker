import { render, screen, act } from '@testing-library/react';
import { vi } from 'vitest';
import RefreshPanel from './RefreshPanel';
import * as api from '../api';

vi.mock('../api');

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

test('shows the progress text next to Refreshing while running', async () => {
  api.getRefreshStatus.mockResolvedValue({ state: 'running', progress: 'season 12', last_refresh_at: null });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText('season 12')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Refreshing/ })).toBeDisabled();
});

test('a failing poll does not crash and the next poll recovers', async () => {
  vi.useFakeTimers();
  const onDone = vi.fn();
  api.getRefreshStatus
    .mockResolvedValueOnce({ state: 'running', progress: 'season 1', last_refresh_at: null })
    .mockRejectedValueOnce(new Error('network down'))
    .mockResolvedValue({ state: 'done', summary: { seasons: 1, people: 0, images: 0 }, last_refresh_at: null });
  render(<RefreshPanel onDone={onDone} />);
  await act(async () => { await vi.advanceTimersByTimeAsync(0); });
  expect(screen.getByText('season 1')).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(onDone).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: /Refreshing/ })).toBeInTheDocument();
  await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
  expect(onDone).toHaveBeenCalled();
});

test('the summary mentions episode data', async () => {
  api.getRefreshStatus.mockResolvedValue({
    state: 'done', last_refresh_at: null,
    summary: { seasons: 51, people: 0, images: 0, episodes: { ready: 49, incomplete: 2 } },
  });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(/Episode data for 49 seasons/)).toBeInTheDocument();
  expect(screen.getByText(/2 seasons incomplete/)).toBeInTheDocument();
});

test('a failed episode import is named but does not fail the refresh', async () => {
  api.getRefreshStatus.mockResolvedValue({
    state: 'done', last_refresh_at: null,
    summary: { seasons: 51, people: 0, images: 0, episodes: { error: 'network error contacting episode data' } },
  });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(/Episode data failed: network error contacting episode data/)).toBeInTheDocument();
  expect(screen.getByText(/Done: 51 seasons/)).toBeInTheDocument();
});

const current = (summary, line = null) => ({ state: 'done', last_refresh_at: null, summary: { mode: 'current', ...summary }, current: line });

test('the current season can be updated on its own', async () => {
  api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null });
  api.startCurrentRefresh.mockResolvedValue({});
  render(<RefreshPanel onDone={() => {}} />);
  screen.getByRole('button', { name: 'Update current season' }).click();
  await vi.waitFor(() => expect(api.startCurrentRefresh).toHaveBeenCalled());
  expect(api.startRefresh).not.toHaveBeenCalled();
});

test.each([
  [{ season: 51, through: 12, changed: true }, 'Season 51 updated: episode data through episode 12.'],
  [{ season: 51, through: 12, changed: false }, 'Season 51: no new episode data yet. It runs through episode 12.'],
  [{ season: 51, through: null, changed: true }, 'Season 51 updated.'],
  [{ season: null, through: null, changed: false }, 'No season is airing right now.'],
])('says what an update of the current season did', async (summary, text) => {
  api.getRefreshStatus.mockResolvedValue(current(summary));
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(text)).toBeInTheDocument();
  expect(screen.queryByText(/Done:/)).not.toBeInTheDocument();
});

test('says how far the airing season’s data goes and when it was checked', async () => {
  api.getRefreshStatus.mockResolvedValue({
    state: 'idle', last_refresh_at: null, current: { season: 51, through: 12, checked_at: '2026-12-16T13:00:00+00:00' },
  });
  render(<RefreshPanel onDone={() => {}} />);
  expect(await screen.findByText(/^Season 51 data runs through episode 12\. Last checked .+\.$/)).toBeInTheDocument();
});

test.each(['Refresh data', 'Update current season'])('says so when %s is refused because an update is running', async (name) => {
  api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null });
  api.startRefresh.mockRejectedValue(new Error('409 Conflict'));
  api.startCurrentRefresh.mockRejectedValue(new Error('409 Conflict'));
  render(<RefreshPanel onDone={() => {}} />);
  screen.getByRole('button', { name }).click();
  expect(await screen.findByText('An update is already running. Try again when it finishes.')).toBeInTheDocument();
});

test('results are announced', async () => {
  api.getRefreshStatus.mockResolvedValue(current({ season: null, through: null, changed: false }));
  render(<RefreshPanel onDone={() => {}} />);
  const line = await screen.findByText('No season is airing right now.');
  expect(line.closest('[aria-live="polite"]')).not.toBeNull();
});
