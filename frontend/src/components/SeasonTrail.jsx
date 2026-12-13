/** One torch per season: lit once watched. The whole row opens the season grid. */
export default function SeasonTrail({ seasons, onOpen }) {
  if (!seasons.length) return null;
  const watched = seasons.filter((s) => s.status === 'watched').length;
  return (
    <button className="trail" aria-label={`${watched} of ${seasons.length} seasons watched. All seasons`} onClick={onOpen}>
      <span className="torches" aria-hidden="true">
        {seasons.map((s) => <i key={s.number} className={s.status} />)}
      </span>
      <span className="trail-count">
        <span>{watched} of {seasons.length} watched</span>
        <strong>All seasons</strong>
      </span>
    </button>
  );
}
