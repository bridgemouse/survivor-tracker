import { useRef } from 'react';
import SeasonDetail from './SeasonDetail';

const LABELS = { unwatched: 'Not seen', in_progress: 'Watching', watched: 'Watched' };

export default function SeasonCard({ season, expanded, onToggle, onStatusChanged }) {
  // Only animate a face that takes over from the logo, not every one on page load.
  const showedLogo = useRef(false);
  if (!season.winner_image) showedLogo.current = true;
  return (
    <li id={`season-${season.number}`} className={`card ${season.status}${expanded ? ' open' : ''}`}>
      <button className="card-head" aria-expanded={expanded} onClick={onToggle}>
        <span className="num">{season.number}</span>
        <span className="title">
          {season.title}
          <span className="sub">
            {season.year}
            {season.themes.includes('returnee') && <span className="badge">Returnees</span>}
            {season.status !== 'unwatched' && <span className="state">{LABELS[season.status]}</span>}
          </span>
        </span>
        {/* The logo holds this spot until the season is watched; then the winner takes it. */}
        <span className="slot">
          {season.winner_image ? (
            <span className={showedLogo.current ? 'champ revealed' : 'champ'}><img src={season.winner_image} alt="" loading="lazy" /></span>
          ) : (
            season.logo && <img className="card-logo" src={season.logo} alt="" loading="lazy" />
          )}
        </span>
        <span className="chev" aria-hidden="true" />
      </button>
      {expanded && <SeasonDetail number={season.number} onStatusChanged={onStatusChanged} />}
    </li>
  );
}
