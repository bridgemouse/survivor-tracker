async function request(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    // The server no longer knows this device: the gate asks who it is again.
    if (res.status === 401) window.dispatchEvent(new Event('signed-out'));
    const error = new Error(`${res.status} ${res.statusText}`);
    error.code = await res.json().then((body) => body.detail).catch(() => undefined);
    throw error;
  }
  return res.json();
}

const post = (path, body) => request(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export const getSession = () => request('/api/session');
export const pickViewer = (id) => post('/api/session', { viewer_id: id });
export const addViewer = (name, join) => post('/api/session', { name, join });
export const leaveSession = () => request('/api/session', { method: 'DELETE' });
export const removeViewer = (id) => request(`/api/viewers/${id}`, { method: 'DELETE' });

export const getSeasons = () => request('/api/seasons');
export const getSeason = (n) => request(`/api/seasons/${n}`);
export const setStatus = (n, status) =>
  request(`/api/seasons/${n}/status`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
export const getRoads = () => request('/api/roads');
// A watched season can be read at any episode; one being watched is always read where the household is.
const at = (episode) => (episode == null ? '' : `?episode=${episode}`);
export const getWhosWho = (n, episode) => request(`/api/seasons/${n}/whos-who${at(episode)}`);
export const getStory = (n, episode) => request(`/api/seasons/${n}/story${at(episode)}`);
export const getScores = (n, episode) => request(`/api/seasons/${n}/scores${at(episode)}`);
export const setEpisode = (n, episode, confirm = false) =>
  request(`/api/seasons/${n}/episode`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ episode, confirm }),
  });
export const getOverallScore = () => request('/api/score');
// spoilers 'off' counts every season, so it is only ever asked for on purpose.
export const getRecords = (spoilers = 'on') => request(`/api/records?spoilers=${spoilers}`);
export const getGame = (n) => request(`/api/seasons/${n}/game`);
const put = (path, body) => request(path, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
export const putVote = (n, body) => put(`/api/seasons/${n}/vote`, body);
export const putResult = (n, body) => put(`/api/seasons/${n}/result`, body);
export const putSteps = (n, body) => put(`/api/seasons/${n}/steps`, body);
export const putFinishStep = (n, body) => put(`/api/seasons/${n}/finish-step`, body);
export const putUndo = (n) => put(`/api/seasons/${n}/undo`, {});
export const search = (q) => request(`/api/search?q=${encodeURIComponent(q)}`);
export const startRefresh = () =>
  request('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
export const startCurrentRefresh = () =>
  request('/api/refresh/current', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
export const getRefreshStatus = () => request('/api/refresh/status');
export const getBio = (personKey, season, reveal = false) =>
  request(`/api/people/${encodeURIComponent(personKey)}/bio?season=${season}&reveal=${reveal ? 1 : 0}`);
