import { activeFilters, applyFilters, DEFAULT_FILTERS, ERAS } from './filters';

const seasons = [
  { number: 1, status: 'watched', themes: [] },
  { number: 8, status: 'unwatched', themes: ['returnee'] },
  { number: 20, status: 'in_progress', themes: ['returnee'] },
  { number: 40, status: 'unwatched', themes: ['returnee'] },
];

test('no filters returns everything', () => {
  expect(applyFilters(seasons, DEFAULT_FILTERS)).toHaveLength(4);
});

test('status chips combine as OR', () => {
  const f = { ...DEFAULT_FILTERS, statuses: ['watched', 'in_progress'] };
  expect(applyFilters(seasons, f).map((s) => s.number)).toEqual([1, 20]);
});

test('returnee only', () => {
  const f = { ...DEFAULT_FILTERS, returneeOnly: true };
  expect(applyFilters(seasons, f).map((s) => s.number)).toEqual([8, 20, 40]);
});

test('range is inclusive and ignores blanks', () => {
  expect(applyFilters(seasons, { ...DEFAULT_FILTERS, from: '8', to: '20' }).map((s) => s.number)).toEqual([8, 20]);
  expect(applyFilters(seasons, { ...DEFAULT_FILTERS, from: '', to: '' })).toHaveLength(4);
});

const places = [
  { number: 14, status: 'watched', themes: [], location: 'Macuata, Vanua Levu, Fiji' },
  { number: 19, status: 'unwatched', themes: [], location: 'Upolu, Samoa' },
  { number: 45, status: 'unwatched', themes: [], location: 'Mamanuca Islands, Fiji' },
];
const roads = [{ season: { number: 40, title: 'Winners at War' }, seasons: [{ number: 14 }, { number: 19 }] }];

test('country is the last part of the location', () => {
  expect(applyFilters(places, { ...DEFAULT_FILTERS, country: 'Fiji' }).map((s) => s.number)).toEqual([14, 45]);
});

test('a road keeps only its seasons and combines with other filters', () => {
  expect(applyFilters(places, { ...DEFAULT_FILTERS, road: 40 }, roads).map((s) => s.number)).toEqual([14, 19]);
  expect(applyFilters(places, { ...DEFAULT_FILTERS, road: 40, statuses: ['unwatched'] }, roads).map((s) => s.number)).toEqual([19]);
});

test('the three eras split the seasons, and the open era has no upper bound', () => {
  const all = [1, 40, 41, 50, 51, 52].map((number) => ({ number, status: 'unwatched', themes: [] }));
  const inEra = (value) => {
    const [from, to] = value.split('-');
    return applyFilters(all, { ...DEFAULT_FILTERS, from, to }).map((s) => s.number);
  };
  expect(ERAS.map(([value, name]) => [name, inEra(value)])).toEqual([
    ['Old Era', [1, 40]], ['New Era', [41, 50]], ['Open Era', [51, 52]],
  ]);
});

test('active filters name themselves and know how to clear; the view row is not a chip', () => {
  const chips = activeFilters({ ...DEFAULT_FILTERS, statuses: ['watched'], road: 40, from: '41', to: '50', country: 'Fiji' }, roads);
  expect(chips.map((c) => c.label)).toEqual(['Winners at War', 'New Era', 'Fiji']);
  expect(chips[0].clear).toEqual({ road: null });
});
