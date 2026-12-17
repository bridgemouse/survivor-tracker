import { useEffect, useRef, useState } from 'react';
import { InfoIcon } from './icons';

const byName = (a, b) => a.name.localeCompare(b.name);
const share = (p) => (p.counted ? p.right / p.counted : -1);

const COLUMNS = [
  { id: 'name', label: 'Player', compare: byName },
  { id: 'immunity', label: 'Immunity', compare: (a, b) => b.immunity - a.immunity || b.reward - a.reward || byName(a, b) },
  { id: 'reward', label: 'Reward', compare: (a, b) => b.reward - a.reward || byName(a, b) },
  { id: 'votes_against', label: 'Votes', compare: (a, b) => b.votes_against - a.votes_against || byName(a, b) },
  { id: 'right', label: 'Right', compare: (a, b) => share(b) - share(a) || b.right - a.right || byName(a, b) },
];

const MEANINGS = [
  ['Immunity', 'Individual immunity wins.'],
  ['Reward', 'Individual reward wins.'],
  ['Votes', 'Votes written against them, including ones an idol cancelled. Revotes are not counted.'],
  ['Right', 'How often they voted for the person who went home: 3/4 is three right out of four. Fire challenges, rock draws and quits don’t count.'],
];

/**
 * The column key: an icon button and its pop-up, placed separately because the button lives in the table head.
 * Escape and a tap outside close it, and Escape goes no further than this.
 */
function useColumnInfo(active) {
  const [open, setOpen] = useState(false);
  const button = useRef(null);
  const popup = useRef(null);

  useEffect(() => {
    if (!active) setOpen(false);
    if (!open || !active) return undefined;
    const away = (e) => {
      if (!button.current?.contains(e.target) && !popup.current?.contains(e.target)) setOpen(false);
    };
    // On window in the capture phase: it runs first wherever focus is, so the dialog never hears this Escape.
    const escape = (e) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      setOpen(false);
    };
    document.addEventListener('pointerdown', away);
    window.addEventListener('keydown', escape, true);
    return () => {
      document.removeEventListener('pointerdown', away);
      window.removeEventListener('keydown', escape, true);
    };
  }, [open, active]);

  return {
    close: () => setOpen(false),
    trigger: (
      <button ref={button} type="button" className="score-info-button" aria-label="What the columns mean"
        aria-expanded={open} onClick={() => setOpen(!open)}>
        <InfoIcon />
      </button>
    ),
    panel: open && (
      <div className="score-info-pop" ref={popup}>
        <dl>
          {MEANINGS.map(([term, meaning]) => (
            <div key={term}>
              <dt>{term}</dt>
              <dd>{meaning}</dd>
            </div>
          ))}
        </dl>
        <p>Immunity and reward stay at 0 until someone wins one alone. Tribe wins are on the Story tab.</p>
      </div>
    ),
  };
}

function Row({ player, onSelect }) {
  const out = player.left_episode != null;
  const [first, ...rest] = player.name.split(' ');
  return (
    <tr className={out ? 'out' : undefined}>
      <th scope="row">
        <button className="score-player" onClick={(e) => onSelect(player, e.currentTarget)}>
          {player.image
            ? <img src={player.image} alt="" width="30" height="40" loading="lazy" />
            : <span className="silhouette" />}
          <span>
            <span className="score-name">
              <span className="score-first">{first}</span>{rest.length > 0 && ' '}
              <span className="score-rest">{rest.join(' ')}</span>
            </span>
            {out && ' '}
            {out && <small><span className="visually-hidden">out in</span> Ep {player.left_episode}</small>}
          </span>
        </button>
      </th>
      {[player.immunity, player.reward, player.votes_against].map((n, i) => (
        <td key={i} className={n ? undefined : 'zero'}>{n}</td>
      ))}
      <td className={player.counted ? undefined : 'zero'}>{player.right}/{player.counted}</td>
    </tr>
  );
}

export default function ScoreTable({ players, episode, tallied, onSelect }) {
  const [sort, setSort] = useState('immunity');
  const [announce, setAnnounce] = useState('');
  const info = useColumnInfo(episode > 1 && tallied);
  // Opening a bio by keyboard fires no pointer event, so the pop-up is closed here as well.
  const pick = (player, trigger) => { info.close(); onSelect(player, trigger); };
  const sortBy = (column) => {
    setSort(column.id);
    setAnnounce(`Sorted by ${column.label}, ${players.length} players.`);
  };

  if (episode <= 1) return <p className="muted">No scores yet. Finish episode 1 to start the board.</p>;
  if (!tallied) return <p className="muted">Scores aren’t available yet. Open settings and press Refresh data.</p>;

  const { compare } = COLUMNS.find((c) => c.id === sort);
  const playing = players.filter((p) => p.left_episode == null).sort(compare);
  const out = players.filter((p) => p.left_episode != null).sort(compare);

  return (
    <div className="score-board">
      {info.panel}
      <table className="scores">
        <caption className="visually-hidden">Scores by player</caption>
        <colgroup>
          {COLUMNS.map((c) => <col key={c.id} className={c.id === 'name' ? undefined : 'num'} />)}
        </colgroup>
        <thead>
          <tr>
            {COLUMNS.map((c) => {
              const heading = (
                <button type="button" aria-description="Sortable" onClick={() => sortBy(c)}>
                  {c.label}
                  <span aria-hidden="true">{sort === c.id ? (c.id === 'name' ? ' ▲' : ' ▼') : ''}</span>
                </button>
              );
              return (
                <th key={c.id} scope="col" aria-label={c.id === 'name' ? c.label : undefined}
                  aria-sort={sort === c.id ? (c.id === 'name' ? 'ascending' : 'descending') : undefined}>
                  {c.id === 'name' ? <div className="score-name-head">{heading}{info.trigger}</div> : heading}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {playing.map((p) => <Row key={p.person_key} player={p} onSelect={pick} />)}
        </tbody>
        {out.length > 0 && (
          <tbody>
            <tr><th className="score-group" colSpan={COLUMNS.length} scope="colgroup">Out of the game</th></tr>
            {out.map((p) => <Row key={p.person_key} player={p} onSelect={pick} />)}
          </tbody>
        )}
      </table>
      <p className="visually-hidden" aria-live="polite">{announce}</p>
    </div>
  );
}
