export default function SeasonTrail({ seasons }) {
  if (!seasons.length) return null;
  const watched = seasons.filter((s) => s.status === 'watched').length;
  const label = `${watched} of ${seasons.length} seasons watched`;
  return (
    <div className="trail-wrap">
      <div className="trail" role="img" aria-label={label}>
        {seasons.map((s) => <i key={s.number} className={s.status} />)}
      </div>
      <p className="trail-count">{label}</p>
    </div>
  );
}
