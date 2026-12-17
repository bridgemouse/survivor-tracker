async function request(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
  return res.json();
}

export const getSeasons = () => request('/api/seasons');
export const getSeason = (n) => request(`/api/seasons/${n}`);
export const setStatus = (n, status) =>
  request(`/api/seasons/${n}/status`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status }),
  });
export const getRoads = () => request('/api/roads');
export const getWhosWho = (n) => request(`/api/seasons/${n}/whos-who`);
export const getStory = (n) => request(`/api/seasons/${n}/story`);
export const getScores = (n) => request(`/api/seasons/${n}/scores`);
export const setEpisode = (n, episode, confirm = false) =>
  request(`/api/seasons/${n}/episode`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ episode, confirm }),
  });
export const search = (q) => request(`/api/search?q=${encodeURIComponent(q)}`);
export const startRefresh = () =>
  request('/api/refresh', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
export const startCurrentRefresh = () =>
  request('/api/refresh/current', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
export const getRefreshStatus = () => request('/api/refresh/status');
export const getBio = (personKey, season, reveal = false) =>
  request(`/api/people/${encodeURIComponent(personKey)}/bio?season=${season}&reveal=${reveal ? 1 : 0}`);
