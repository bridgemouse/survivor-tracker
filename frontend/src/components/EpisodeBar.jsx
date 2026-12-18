import { useState } from 'react';
import { NextIcon, PrevIcon } from './icons';

// `end` is set for a watched season, which is read back: any episode up to it, and nothing to skip ahead to.
// `over` is set when that end is the result of a finished season: the whole of it, to the winner.
export default function EpisodeBar({ episode, through, busy, onGo, end = null, over = false }) {
  const [open, setOpen] = useState(false);
  const [skip, setSkip] = useState('');
  const [ask, setAsk] = useState(null);

  function finish(target, confirm) {
    setAsk(null);
    setOpen(false);
    setSkip('');
    if (confirm) onGo(target, true);
    else onGo(target);
  }

  function submit(e) {
    e.preventDefault();
    const target = Number.parseInt(skip, 10);
    if (!Number.isInteger(target) || target < 1 || target === episode) return;
    if (target > episode + 1) setAsk(target);
    else finish(target);
  }

  const earlier = end != null
    ? Array.from({ length: end }, (_, i) => i + 1).filter((n) => n !== episode)
    : Array.from({ length: episode - 1 }, (_, i) => i + 1);
  return (
    <>
      <div className="ep-bar">
        <button className="icon-btn" aria-label="Previous episode" disabled={busy || episode <= 1} onClick={() => onGo(episode - 1)}><PrevIcon /></button>
        <button className="ep-label" aria-expanded={open} onClick={() => setOpen(!open)}>
          {over && episode === end ? (
            <>
              <strong>The result</strong>
              <span>Shows the whole season, through to the winner</span>
            </>
          ) : (
            <>
              <strong>Episode {episode}</strong>
              <span>{episode > 1 ? `Shows everything through episode ${through ?? episode - 1}` : 'Shows the cast before the first episode'}</span>
            </>
          )}
        </button>
        <button className="icon-btn" aria-label="Next episode" disabled={busy || (end != null && episode >= end)} onClick={() => onGo(episode + 1)}><NextIcon /></button>
      </div>
      {open && (
        <div className="ep-picker">
          {earlier.length > 0 && (
            <>
              <p className="muted">{end != null ? 'Go to' : 'Go back to'}</p>
              <div className="ep-numbers">
                {earlier.map((n) => (
                  over && n === end
                    ? <button key={n} className="chip" onClick={() => finish(n)}>Result</button>
                    : <button key={n} className="chip" aria-label={`Episode ${n}`} onClick={() => finish(n)}>{n}</button>
                ))}
              </div>
            </>
          )}
          {end == null && <form onSubmit={submit}>
            <label htmlFor="skip-ahead">Skip ahead to episode</label>
            <input id="skip-ahead" name="episode" inputMode="numeric" pattern="[0-9]*" enterKeyHint="go" autoComplete="off" autoCorrect="off" spellCheck={false} value={skip} onChange={(e) => setSkip(e.target.value)} />
            <button className="chip">Go</button>
          </form>}
          {ask && (
            <div className="ep-ask" role="alert">
              <p>Skip ahead to episode {ask}? That shows who has left through episode {ask - 1}.</p>
              <button className="chip" onClick={() => finish(ask, true)}>Show episode {ask}</button>
              <button className="chip" onClick={() => setAsk(null)}>Stay on episode {episode}</button>
            </div>
          )}
        </div>
      )}
    </>
  );
}
