import { useRef } from 'react';
import SeasonDetail from './SeasonDetail';

/** Year, then what matters about this season for us. */
function summary({ year, themes, status, winner_name: winner }) {
  const note = status === 'watched' ? (winner ? `won by ${winner}` : 'watched') : status === 'in_progress' && 'watching';
  return [year, themes.includes('returnee') && 'returnees', note].filter(Boolean).join(', ');
}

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
          <span className="sub">{summary(season)}</span>
        </span>
        {/* The logo holds this spot until the season is watched; then the winner takes it. */}
        <span className="slot">
          {season.winner_image ? (
            <span className={showedLogo.current ? 'champ revealed' : 'champ'}><img src={season.winner_image} alt="" loading="lazy" /></span>
          ) : (
            season.logo && <img className="card-logo" src={season.logo} alt="" loading="lazy" />
          )}
        </span>
      </button>
      {expanded && <SeasonDetail number={season.number} onStatusChanged={onStatusChanged} />}
    </li>
  );
}
