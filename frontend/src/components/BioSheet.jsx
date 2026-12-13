import { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { getBio } from '../api';
import { ordinal } from '../cast';
import { SeasonNav } from '../nav';
import { CloseIcon, NextIcon, PrevIcon } from './icons';
import Lightbox from './Lightbox';

const SWIPE_CLOSE_PX = 80;

function formatBirthdate(iso) {
  if (!iso) return null;
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString('en-US', { year: 'numeric', month: 'long', day: 'numeric' });
}

function Fact({ label, value }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value ?? '—'}</dd>
    </div>
  );
}

export default function BioSheet({ person, season, returnFocusTo, onClose, onPrev = null, onNext = null, prevName, nextName }) {
  const [data, setData] = useState(null);
  const [phase, setPhase] = useState('loading');
  const [revealing, setRevealing] = useState(false);
  const [revealError, setRevealError] = useState(false);
  const [zoom, setZoom] = useState(false);
  const alive = useRef(true);
  const showing = useRef(person.person_key);
  showing.current = person.person_key;
  const sheetRef = useRef(null);
  const startY = useRef(null);

  useEffect(() => () => { alive.current = false; }, []);

  const load = useCallback(async () => {
    const key = person.person_key;
    const current = () => alive.current && showing.current === key;
    setPhase('loading');
    setData(null);
    setZoom(false);
    setRevealError(false);
    setRevealing(false);
    try {
      const result = await getBio(key, season.number, false);
      if (current()) { setData(result); setPhase('ready'); }
    } catch {
      if (current()) setPhase('error');
    }
  }, [person.person_key, season.number]);

  useEffect(() => { load(); }, [load]);

  async function reveal() {
    const key = person.person_key;
    const current = () => alive.current && showing.current === key;
    setRevealing(true);
    setRevealError(false);
    try {
      const result = await getBio(key, season.number, true);
      if (current()) setData(result);
    } catch {
      if (current()) setRevealError(true);
    } finally {
      if (current()) setRevealing(false);
    }
  }

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') { if (zoom) setZoom(false); else onClose(); }
      if (zoom) return;
      if (e.key === 'ArrowLeft') onPrev?.();
      if (e.key === 'ArrowRight') onNext?.();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose, onPrev, onNext, zoom]);

  useEffect(() => {
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    sheetRef.current?.focus();
    return () => {
      document.body.style.overflow = previous;
      returnFocusTo?.focus?.({ preventScroll: true });
    };
  }, [returnFocusTo]);

  const bio = data?.bio;
  const nav = useContext(SeasonNav);
  const others = person.other_watched_seasons ?? [];
  // Places only arrive with watched casts.
  const place = person.is_winner ? 'Sole Survivor' : person.finish_position && `${ordinal(person.finish_position)} place`;
  const where = `Season ${season.number}, ${season.title}${place ? `. ${place}.` : ''}`;
  return (
    <div className="sheet-backdrop" data-testid="sheet-backdrop" onClick={onClose}>
      <div
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-label={`${person.name} bio`}
        tabIndex={-1}
        ref={sheetRef}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="sheet-top"
          data-testid="sheet-top"
          onPointerDown={(e) => {
            if (e.target.closest?.('button')) return; // capturing would swallow the button's click
            startY.current = e.clientY;
            try { e.currentTarget.setPointerCapture?.(e.pointerId); } catch { /* pointer already gone */ }
          }}
          onPointerUp={(e) => {
            if (startY.current != null && e.clientY - startY.current > SWIPE_CLOSE_PX) onClose();
            startY.current = null;
          }}
        >
          <div className="sheet-handle" aria-hidden="true"><span /></div>
          <header className="sheet-head">
            {person.image ? (
              <button className="snapshot" aria-label={`View full photo of ${person.name}`} onClick={() => setZoom(true)}>
                <img src={person.image} alt="" />
              </button>
            ) : <div className="silhouette" />}
            <div>
              <h2>{person.name}</h2>
              <p className="muted">{where}</p>
              {others.length > 0 && (nav.jump ? (
                <div className="also-row">
                  {others.map((n) => (
                    <button key={n} className="also" onClick={() => { onClose(); nav.jump(n); }}>Also in {nav.titleOf(n) ?? `S${n}`}</button>
                  ))}
                </div>
              ) : (
                <p className="muted">Also on {others.map((n) => `S${n}`).join(', ')}</p>
              ))}
            </div>
            <button className="icon-btn" aria-label="Close" onClick={onClose}><CloseIcon /></button>
          </header>
        </div>

        <div className="sheet-body" key={person.person_key} aria-busy={phase === 'loading'}>
          {phase === 'loading' && <p className="muted">Loading…</p>}
          {phase === 'error' && (
            <div>
              <p className="error">Could not load this bio.</p>
              <button className="chip" onClick={load}>Retry</button>
            </div>
          )}
          {phase === 'ready' && data && (
            <>
              <dl className="facts">
                <Fact label="Age when aired" value={data.facts.age_when_aired} />
                <Fact label="Birthdate" value={formatBirthdate(data.facts.birthdate)} />
                <Fact label="Hometown" value={data.facts.hometown} />
                <Fact label="Career" value={data.facts.career} />
              </dl>
              {bio.more_hidden && (
                <div className="spoiler-warning" role="note">
                  <strong>Spoiler warning.</strong>
                  <p>The rest of this bio covers results and seasons you haven't marked as watched.</p>
                  <button className="chip" onClick={reveal} disabled={revealing}>
                    {revealing ? 'Loading…' : 'Show full bio anyway'}
                  </button>
                  {revealError && <p className="error">Could not load the full bio. Try again.</p>}
                </div>
              )}
              {!bio.available && <p className="muted">Bio unavailable right now.</p>}
              {bio.sections.length > 0 && (
                <p className="muted credit">
                  Bio text from the Survivor Wiki, <a href="https://www.fandom.com/licensing" target="_blank" rel="noreferrer">CC BY-SA</a>.
                </p>
              )}
              {bio.sections.map((s, i) => (
                <section className="bio-section" key={`${s.title ?? 'lead'}-${i}`}>
                  {s.title && <h3>{s.title}</h3>}
                  {s.paragraphs.map((p, j) => <p key={j}>{p}</p>)}
                  {s.items.length > 0 && <ul>{s.items.map((it, j) => <li key={j}>{it}</li>)}</ul>}
                </section>
              ))}
            </>
          )}
        </div>
        {(onPrev || onNext) && (
          <nav className="sheet-nav" aria-label="Castaways">
            <button className="nav-btn" aria-label="Previous castaway" disabled={!onPrev} onClick={onPrev ?? undefined}><PrevIcon /><span>{prevName}</span></button>
            <button className="nav-btn" aria-label="Next castaway" disabled={!onNext} onClick={onNext ?? undefined}><span>{nextName}</span><NextIcon /></button>
          </nav>
        )}
      </div>
      {zoom && (
        <Lightbox
          thumb={person.image}
          fullSrc={`/api/people/${person.person_key}/photo?season=${season.number}`}
          name={person.name}
          onClose={() => setZoom(false)}
        />
      )}
    </div>
  );
}
