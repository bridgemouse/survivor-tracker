/** Watched seasons keep finish order; otherwise the cast is grouped by starting tribe (stable, so names stay alphabetical). */
export function orderCast(season) {
  if (season.status === 'watched') return season.cast;
  return [...season.cast].sort((a, b) => (a.tribe?.name ?? '').localeCompare(b.tribe?.name ?? ''));
}

/** Each tribe once, in the order the cast reaches it, for the key above a strip. */
export function tribesIn(cast) {
  return [...new Map(cast.filter((c) => c.tribe).map((c) => [c.tribe.name, c.tribe])).values()];
}

export function ordinal(n) {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  return `${n}${teen ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`;
}
