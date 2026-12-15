import { renderHook, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import useWakeLock from './useWakeLock';

afterEach(() => { delete navigator.wakeLock; });

function install(request) {
  Object.defineProperty(navigator, 'wakeLock', { value: { request }, configurable: true });
}

test('keeps the screen on while mounted and lets go on unmount', async () => {
  const release = vi.fn(() => Promise.resolve());
  const request = vi.fn(() => Promise.resolve({ release }));
  install(request);
  const { unmount } = renderHook(() => useWakeLock());
  await waitFor(() => expect(request).toHaveBeenCalledWith('screen'));
  unmount();
  await waitFor(() => expect(release).toHaveBeenCalled());
});

test('a lock that arrives after unmount is released at once', async () => {
  const release = vi.fn(() => Promise.resolve());
  let arrive;
  install(() => new Promise((resolve) => { arrive = () => resolve({ release }); }));
  const { unmount } = renderHook(() => useWakeLock());
  unmount();
  arrive();
  await waitFor(() => expect(release).toHaveBeenCalled());
});

test('asks again when the page becomes visible', async () => {
  const request = vi.fn(() => Promise.resolve({ release: () => Promise.resolve() }));
  install(request);
  Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
  renderHook(() => useWakeLock());
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  document.dispatchEvent(new Event('visibilitychange'));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
});

test('does nothing where the browser has no wake lock', () => {
  expect(() => renderHook(() => useWakeLock())).not.toThrow();
});

test('a refused request is ignored', async () => {
  const request = vi.fn(() => Promise.reject(new Error('NotAllowedError')));
  install(request);
  expect(() => renderHook(() => useWakeLock())).not.toThrow();
  await waitFor(() => expect(request).toHaveBeenCalled());
});

test('asking again releases the lock it already holds', async () => {
  const releases = [];
  const request = vi.fn(() => {
    const release = vi.fn(() => Promise.resolve());
    releases.push(release);
    return Promise.resolve({ release });
  });
  install(request);
  Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
  renderHook(() => useWakeLock());
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1));
  document.dispatchEvent(new Event('visibilitychange'));
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2));
  expect(releases[0]).toHaveBeenCalled();
});
