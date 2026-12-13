import { useEffect, useState } from 'react';
import { getSeason } from '../api';
import CastWithSheet from './CastWithSheet';

export default function NowWatching({ seasons }) {
  const current = seasons.filter((s) => s.status === 'in_progress');
  const [picked, setPicked] = useState(null);
  const number = current.some((s) => s.number === picked) ? picked : current[0]?.number;
  const [season, setSeason] = useState(null);

  useEffect(() => {
    if (number == null) return undefined;
    let live = true;
    getSeason(number).then((s) => live && setSeason(s)).catch(() => {});
    return () => { live = false; };
  }, [number]);

  if (!current.length) return null;
  return (
    <section className="now" aria-label="Now watching">
      <h2>Now watching</h2>
      <div className="now-tabs">
        {current.map((s) => (
          <button key={s.number} className={s.number === number ? 'now-tab on' : 'now-tab'} aria-pressed={s.number === number} onClick={() => setPicked(s.number)}>
            {s.logo && <img src={s.logo} alt="" />}
            <span>{s.title}</span>
          </button>
        ))}
      </div>
      {season?.number === number && !season.locked && <CastWithSheet key={number} season={season} />}
    </section>
  );
}
