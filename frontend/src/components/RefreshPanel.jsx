import { useEffect, useState } from 'react';
import { getRefreshStatus, startRefresh } from '../api';

export default function RefreshPanel({ onDone }) {
  const [status, setStatus] = useState(null);

  useEffect(() => { getRefreshStatus().then(setStatus).catch(() => {}); }, []);

  useEffect(() => {
    if (status?.state !== 'running') return undefined;
    const t = setInterval(async () => {
      try {
        const next = await getRefreshStatus();
        setStatus(next);
        if (next.state !== 'running') onDone();
      } catch { /* transient; try again on the next tick */ }
    }, 2000);
    return () => clearInterval(t);
  }, [status?.state, onDone]);

  async function start() {
    try { await startRefresh(); } catch { /* 409: already running */ }
    try { setStatus(await getRefreshStatus()); } catch { /* shown on next poll */ }
  }

  const running = status?.state === 'running';
  const updated = status?.last_refresh_at ? new Date(status.last_refresh_at).toLocaleString() : 'never';
  return (
    <div className="refresh">
      <span className="muted">Data updated {updated}</span>
      <button className="chip" disabled={running} onClick={start}>{running ? 'Refreshing…' : 'Refresh data'}</button>
      {running && status.progress && <span className="muted">{status.progress}</span>}
      {status?.state === 'done' && status.summary && (
        <span className="muted">Done: {status.summary.seasons} seasons, {status.summary.people} new people, {status.summary.images} new images</span>
      )}
      {status?.state === 'done' && status.summary?.episodes?.error && (
        <span className="error">Episode data failed: {status.summary.episodes.error}</span>
      )}
      {status?.state === 'done' && status.summary?.episodes?.ready !== undefined && (
        <span className="muted">
          Episode data for {status.summary.episodes.ready} seasons
          {status.summary.episodes.incomplete > 0 && `, ${status.summary.episodes.incomplete} seasons incomplete`}
        </span>
      )}
      {status?.state === 'failed' && <span className="error">Failed: {status.error}</span>}
    </div>
  );
}
