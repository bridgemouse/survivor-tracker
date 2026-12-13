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
