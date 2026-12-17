import { useEffect, useState } from 'react';
import { getRefreshStatus, startCurrentRefresh, startRefresh } from '../api';

/** One line for what an update of the current season did. */
function currentResult({ season, through, changed }) {
  if (season == null) return 'No season is airing right now.';
  if (changed) return through == null ? `Season ${season} updated.` : `Season ${season} updated: episode data through episode ${through}.`;
  return `Season ${season}: no new episode data yet.${through == null ? '' : ` It runs through episode ${through}.`}`;
}

export default function RefreshPanel({ onDone }) {
  const [status, setStatus] = useState(null);
  const [refused, setRefused] = useState(false);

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

  async function start(run) {
    setRefused(false);
    try { await run(); } catch (err) { if (/^409/.test(err?.message)) setRefused(true); }
    try { setStatus(await getRefreshStatus()); } catch { /* shown on next poll */ }
  }

  const running = status?.state === 'running';
  const updated = status?.last_refresh_at ? new Date(status.last_refresh_at).toLocaleString() : 'never';
  const summary = status?.state === 'done' ? status.summary : null;
  const full = summary && summary.mode !== 'current' ? summary : null;
  const airing = status?.current;
  return (
    <div className="refresh">
      <span className="muted">Data updated {updated}</span>
      <button className="chip" disabled={running} onClick={() => start(startRefresh)}>{running ? 'Refreshing…' : 'Refresh data'}</button>
      <button className="chip" disabled={running} onClick={() => start(startCurrentRefresh)}>Update current season</button>
      <div className="refresh-results" aria-live="polite">
        {refused && <span className="muted">An update is already running. Try again when it finishes.</span>}
        {running && status.progress && <span className="muted">{status.progress}</span>}
        {full && (
          <span className="muted">Done: {full.seasons} seasons, {full.people} new people, {full.images} new images</span>
        )}
        {full?.episodes?.error && (
          <span className="error">Episode data failed: {full.episodes.error}</span>
        )}
        {full?.episodes?.ready !== undefined && (
          <span className="muted">
            Episode data for {full.episodes.ready} seasons
            {full.episodes.incomplete > 0 && `, ${full.episodes.incomplete} seasons incomplete`}
          </span>
        )}
        {summary?.mode === 'current' && <span className="muted">{currentResult(summary)}</span>}
        {airing && (
          <span className="muted">
            {`Season ${airing.season} data runs through episode ${airing.through}.`}
            {airing.checked_at && ` Last checked ${new Date(airing.checked_at).toLocaleString()}.`}
          </span>
        )}
        {status?.state === 'failed' && <span className="error">Failed: {status.error}</span>}
      </div>
    </div>
  );
}
