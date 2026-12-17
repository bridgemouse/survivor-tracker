import { useEffect, useId, useState } from 'react';
import { getWhosWho } from '../api';
import { NextIcon } from './icons';

const FACES = 4;

/** Beside the title: how many are left. */
function remaining(data) {
  if (!data) return 'Loading…';
  if (data.data !== 'ready' || data.finished) return null;
  return `${data.tribes.reduce((n, t) => n + t.members.length, 0)} left`;
}

/** Its own line, only when there is something to explain. */
function note(data) {
  if (!data) return null;
  if (data.data === 'failed') return 'Could not load this season';
  if (data.data !== 'ready') return 'Episode data isn’t available yet';
  if (data.finished) return 'Ready to mark watched';
  return data.waiting ? 'Results to come' : null;
}

/** How many are left on each tribe, as one bar along the bottom of the card. */
function TribeStrip({ tribes }) {
  if (!tribes.some((t) => t.name)) return null;
  const label = tribes.map((t) => `${t.name ?? 'No tribe'} ${t.members.length}`).join(', ');
  return (
    <span className="show-tribes" role="img" aria-label={`Left by tribe: ${label}`}>
      {tribes.map((t) => <i key={t.name ?? 'none'} style={{ flexGrow: t.members.length, background: t.color || 'var(--mist)' }} />)}
    </span>
  );
}

/** One watched season on the home screen. It only reads: nothing here can move the episode on. */
export default function ShowCard({ season, stamp, onOpen }) {
  const [data, setData] = useState(null);
  const titleId = useId();

  useEffect(() => {
    if (season.locked) return undefined;
    let live = true;
    getWhosWho(season.number)
      .then((result) => { if (live) setData(result); })
      .catch(() => { if (live) setData({ data: 'failed' }); });
    return () => { live = false; };
  }, [season.number, season.locked, stamp]);

  const ready = data?.data === 'ready';
  const faces = ready ? data.tribes.flatMap((t) => t.members).slice(0, FACES) : [];
  const left = season.locked ? null : remaining(data);
  const about = season.locked ? null : note(data);
  return (
    <article className="show-card">
      <div className="show-card-head">
        {season.logo && <img className="show-logo" src={season.logo} alt="" width="56" height="38" />}
        <h3 id={titleId}>{season.title}</h3>
        {left && <span className="show-left">{left}</span>}
      </div>
      {about && <p className="show-note">{about}</p>}
      {season.locked ? (
        <p className="muted">Cast stays hidden until you mark it watched.</p>
      ) : (
        <div className="show-card-foot">
          <span className="show-faces" aria-hidden="true">
            {faces.map((p) => (p.image
              ? <img key={p.person_key} src={p.image} alt="" width="32" height="32" />
              : <span key={p.person_key} className="silhouette" />))}
          </span>
          {/* The link's hit area covers the whole card. */}
          <a className="show-open" href={`#watch/${season.number}`} aria-describedby={titleId} onClick={onOpen}>
            {ready ? `Episode ${data.episode}` : 'Open'}<NextIcon />
          </a>
        </div>
      )}
      {ready && !data.finished && <TribeStrip tribes={data.tribes} />}
    </article>
  );
}
