import ShowCard from './ShowCard';

export default function NowWatching({ seasons, stamp, onOpen }) {
  const current = seasons.filter((s) => s.status === 'in_progress');
  if (!current.length) return null;
  return (
    <section className="now" aria-label="Now watching">
      <h2>Now watching</h2>
      {current.map((s) => <ShowCard key={s.number} season={s} stamp={stamp} onOpen={onOpen} />)}
    </section>
  );
}
