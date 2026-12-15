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
