import { useEffect, useState } from 'react';
import { getSeason } from '../api';
import CastWithSheet from './CastWithSheet';
import WhosWho from './WhosWho';

export default function NowWatching({ seasons, onChanged }) {
  const current = seasons.filter((s) => s.status === 'in_progress');
  const [picked, setPicked] = useState(null);
  const number = current.some((s) => s.number === picked) ? picked : current[0]?.number;
  const [season, setSeason] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (number == null) return undefined;
    let live = true;
    getSeason(number).then((s) => live && setSeason(s)).catch(() => {});
    return () => { live = false; };
  }, [number]);

  if (!current.length) return null;
  const shown = season?.number === number && !season.locked;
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
      {shown && <button className="chip who-open" onClick={() => setOpen(true)}>Who’s who</button>}
      {shown && <CastWithSheet key={number} season={season} />}
      {open && shown && <WhosWho season={season} onClose={() => setOpen(false)} onChanged={onChanged} />}
    </section>
  );
}
