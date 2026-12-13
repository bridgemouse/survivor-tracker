export default function CastStrip({ cast, onSelect }) {
  return (
    <ul className="cast-strip" aria-label="Cast">
      {cast.map((c) => (
        <li key={c.person_key} className={c.is_winner ? 'tile winner' : 'tile'}>
          <button className="tile-btn" aria-label={c.name} onClick={(e) => onSelect(c, e.currentTarget)}>
            {c.image ? <img src={c.image} alt="" loading="lazy" /> : <div className="silhouette" />}
            {c.tribe && <span className="buff" style={{ background: c.tribe.color, color: c.tribe.text_color }}>{c.tribe.name}</span>}
            <span className="name">{c.name}</span>
          </button>
          {c.is_winner && <span className="winner-tag">Winner</span>}
        </li>
      ))}
    </ul>
  );
}
