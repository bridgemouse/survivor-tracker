import { useEffect, useRef, useState } from 'react';
import { search } from '../api';

export default function SearchBox({ onJump, onOpenBio, onClose, closing = false, onClosed }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState([]);
  const pill = useRef(null);
  const input = useRef(null);

  // autoFocus only runs on mount; reopening while the pill is still closing reuses this input.
  useEffect(() => { if (!closing) input.current?.focus(); }, [closing]);

  // Stay mounted while the pill shrinks back into the icon; with no animation this is immediate.
  useEffect(() => {
    if (!closing) return undefined;
    let live = true;
    const running = pill.current?.getAnimations?.() ?? [];
    Promise.allSettled(running.map((a) => a.finished)).then(() => { if (live) onClosed?.(); });
    return () => { live = false; };
  }, [closing, onClosed]);

  useEffect(() => {
    if (q.trim().length < 2) { setResults([]); return undefined; }
    let live = true;
    const t = setTimeout(() => search(q).then((r) => live && setResults(r)).catch(() => {}), 200);
    return () => { live = false; clearTimeout(t); };
  }, [q]);

  return (
    <div className={closing ? 'search closing' : 'search'}>
      <div className="search-pill" ref={pill}>
        <input ref={input} type="search" name="q" placeholder="Search castaways…" aria-label="Search castaways by name" autoFocus
          autoComplete="off" spellCheck={false} enterKeyHint="search" value={q} onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Escape') onClose?.(); }} />
      </div>
      <p className="visually-hidden" role="status">
        {results.length > 0 && `${results.length} ${results.length === 1 ? 'castaway' : 'castaways'} found`}
      </p>
      {!closing && results.length > 0 && (
        <ul className="results">
          {results.map((p) => (
            <li key={p.person_key}>
              <button className="result-open" onClick={(e) => onOpenBio?.(p, e.currentTarget)} disabled={!p.bio_season}>
                {p.image ? <img src={p.image} alt="" width="44" height="44" loading="lazy" /> : <div className="silhouette small" />}
                <span className="result-text">
                  <strong>{p.name}</strong>
                  {p.ages?.length > 0 && (
                    <span className="muted result-ages">Age {p.ages.map((a) => `${a.age} in S${a.season}`).join(', ')}</span>
                  )}
                  {p.watched_seasons.length === 0 && <span className="muted">No watched seasons</span>}
                </span>
              </button>
              {p.watched_seasons.length > 0 && (
                <span className="jumps">
                  {p.watched_seasons.map((s) => (
                    <button key={s.number} className="chip" onClick={() => { setQ(''); onJump(s.number); }}>
                      S{s.number} {s.title}
                    </button>
                  ))}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
