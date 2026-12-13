import { useEffect, useState } from 'react';
import { search } from '../api';

export default function SearchBox({ onJump, onClose }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState([]);

  useEffect(() => {
    if (q.trim().length < 2) { setResults([]); return undefined; }
    let live = true;
    const t = setTimeout(() => search(q).then((r) => live && setResults(r)).catch(() => {}), 200);
    return () => { live = false; clearTimeout(t); };
  }, [q]);

  return (
    <div className="search">
      <input type="search" placeholder="Search castaways" autoFocus value={q} onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Escape') onClose?.(); }} />
      {results.length > 0 && (
        <ul className="results">
          {results.map((p) => (
            <li key={p.person_key}>
              {p.image ? <img src={p.image} alt="" /> : <div className="silhouette small" />}
              <div>
                <strong>{p.name}</strong>
                {p.watched_seasons.length === 0 ? (
                  <span className="muted">No watched seasons</span>
                ) : (
                  <span className="jumps">
                    {p.watched_seasons.map((s) => (
                      <button key={s.number} className="chip" onClick={() => { setQ(''); onJump(s.number); }}>
                        S{s.number} {s.title}
                      </button>
                    ))}
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
