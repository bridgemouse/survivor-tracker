import { useId } from 'react';
import { tribesIn, ordinal } from '../cast';

function placeOf(person) {
  if (person.is_winner) return 'Sole Survivor';
  return person.finish_position ? ordinal(person.finish_position) : null;
}

function Tile({ person, onSelect }) {
  const id = useId();
  const place = placeOf(person);
  const { tribe } = person;
  const described = [place && `${id}-place`, tribe && `${id}-tribe`].filter(Boolean).join(' ');
  return (
    <li className={person.is_winner ? 'tile winner' : 'tile'}>
      <button className="tile-btn" aria-label={person.name} aria-describedby={described || undefined} onClick={(e) => onSelect(person, e.currentTarget)}>
        <span className="photo">
          {person.image ? <img src={person.image} alt="" loading="lazy" /> : <span className="silhouette" />}
          {tribe && <span className="band" style={{ background: tribe.color }} />}
        </span>
        <span className="name">{person.name}</span>
        {place && <span className="place" id={`${id}-place`}>{place}</span>}
        {tribe && <span id={`${id}-tribe`} hidden>{tribe.name} tribe</span>}
      </button>
    </li>
  );
}

export default function CastStrip({ cast, onSelect, ranked = false }) {
  const tribes = tribesIn(cast);
  return (
    <>
      {tribes.length > 0 && (
        <ul className="tribe-key" aria-label="Tribes">
          {tribes.map((t) => <li key={t.name}><i style={{ background: t.color }} />{t.name}</li>)}
        </ul>
      )}
      <ul className={ranked ? 'cast-strip ranked' : 'cast-strip'} aria-label="Cast">
        {cast.map((c) => <Tile key={c.person_key} person={c} onSelect={onSelect} />)}
      </ul>
    </>
  );
}
