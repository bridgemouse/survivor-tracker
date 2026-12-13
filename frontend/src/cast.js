/** Watched seasons keep finish order; otherwise the cast is grouped by starting tribe (stable, so names stay alphabetical). */
export function orderCast(season) {
  if (season.status === 'watched') return season.cast;
  return [...season.cast].sort((a, b) => (a.tribe?.name ?? '').localeCompare(b.tribe?.name ?? ''));
}
