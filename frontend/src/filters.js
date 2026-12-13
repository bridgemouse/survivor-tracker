export const DEFAULT_FILTERS = { statuses: [], returneeOnly: false, from: '', to: '', country: '', road: null };

export const VIEWS = [
  ['all', 'All', []],
  ['watched', 'Watched', ['watched']],
  ['in_progress', 'Watching', ['in_progress']],
  ['unwatched', 'Not seen', ['unwatched']],
];

/** [range, name, what it covers]. "New" and "Open" are the show's own names. */
export const ERAS = [
  ['1-40', 'Old Era', '1 to 40'],
  ['41-50', 'New Era', '41 to 50'],
  ['51-', 'Open Era', '51 on'],
];

const inEra = (number, range) => {
  const [from, to] = range.split('-');
  return number >= Number(from) && (to === '' || number <= Number(to));
};

/** Seasons under their era's name, with how many are watched. Empty eras are left out. */
export function byEra(seasons) {
  return ERAS.map(([range, name]) => {
    const inside = seasons.filter((s) => inEra(s.number, range));
    return { name, seasons: inside, watched: inside.filter((s) => s.status === 'watched').length };
  }).filter((era) => era.seasons.length > 0);
}

/** Closest to ready first. */
export const sortRoads = (roads) =>
  [...roads].sort((a, b) => (a.total - a.watched) - (b.total - b.watched) || a.season.number - b.season.number);

export const countryOf = (season) => (season.location || '').split(/[,;]/).pop().trim();

export function applyFilters(seasons, f, roads = []) {
  const road = roads.find((r) => r.season.number === f.road);
  const wanted = road && new Set(road.seasons.map((s) => s.number));
  return seasons.filter((s) => {
    if (wanted && !wanted.has(s.number)) return false;
    if (f.statuses.length && !f.statuses.includes(s.status)) return false;
    if (f.returneeOnly && !s.themes.includes('returnee')) return false;
    if (f.from !== '' && s.number < Number(f.from)) return false;
    if (f.to !== '' && s.number > Number(f.to)) return false;
    if (f.country && countryOf(s) !== f.country) return false;
    return true;
  });
}

/** The filters switched on in the panel, each with the change that removes it. */
export function activeFilters(f, roads = []) {
  const out = [];
  const road = roads.find((r) => r.season.number === f.road);
  if (road) out.push({ key: 'road', label: road.season.title, clear: { road: null } });
  if (f.from !== '' || f.to !== '') {
    const era = ERAS.find(([value]) => value === `${f.from}-${f.to}`);
    out.push({ key: 'era', label: era ? era[1] : `Seasons ${f.from} to ${f.to}`, clear: { from: '', to: '' } });
  }
  if (f.country) out.push({ key: 'country', label: f.country, clear: { country: '' } });
  if (f.returneeOnly) out.push({ key: 'returnee', label: 'Returnee seasons', clear: { returneeOnly: false } });
  return out;
}
