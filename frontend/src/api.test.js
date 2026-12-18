import { vi } from 'vitest';
import * as api from './api';

const reply = (status, body) => ({ ok: status < 400, status, statusText: 'x', json: async () => body });
afterEach(() => vi.unstubAllGlobals());

test('a refused request carries the reason the server gave', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply(409, { detail: 'name_taken' })));
  await expect(api.addViewer('Ann', null)).rejects.toMatchObject({ code: 'name_taken' });
});

test('being told we are nobody is announced, so the app can ask again', async () => {
  const heard = vi.fn();
  window.addEventListener('signed-out', heard);
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(reply(401, { detail: 'who_are_you' })));
  await expect(api.getSeasons()).rejects.toThrow('401');
  expect(heard).toHaveBeenCalled();
  window.removeEventListener('signed-out', heard);
});

test('other refusals are not taken for being signed out', async () => {
  const heard = vi.fn();
  window.addEventListener('signed-out', heard);
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 502, statusText: 'Bad Gateway', json: async () => { throw new Error('not json'); } }));
  await expect(api.getSeasons()).rejects.toThrow('502 Bad Gateway');
  expect(heard).not.toHaveBeenCalled();
  window.removeEventListener('signed-out', heard);
});

test('signing in, out and removing someone send what the server expects', async () => {
  const fetch = vi.fn().mockResolvedValue(reply(200, {}));
  vi.stubGlobal('fetch', fetch);
  await api.pickViewer(3);
  await api.addViewer('Ben', 2);
  await api.leaveSession();
  await api.removeViewer(4);
  expect(fetch.mock.calls.map(([url, o]) => [url, o.method, o.body])).toEqual([
    ['/api/session', 'POST', '{"viewer_id":3}'],
    ['/api/session', 'POST', '{"name":"Ben","join":2}'],
    ['/api/session', 'DELETE', undefined],
    ['/api/viewers/4', 'DELETE', undefined],
  ]);
});
