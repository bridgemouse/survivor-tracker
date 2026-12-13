import { tribesIn, orderCast, ordinal } from './cast';

const cast = [
  { name: 'Ann', tribe: { name: 'Zed' } },
  { name: 'Bo', tribe: { name: 'Aye' } },
  { name: 'Cy', tribe: { name: 'Zed' } },
  { name: 'Di', tribe: { name: 'Aye' } },
];

test('unwatched casts are grouped by starting tribe, alphabetical inside each', () => {
  expect(orderCast({ status: 'unwatched', cast }).map((c) => c.name)).toEqual(['Bo', 'Di', 'Ann', 'Cy']);
});

test('watched casts keep the finish order the server sent', () => {
  expect(orderCast({ status: 'watched', cast }).map((c) => c.name)).toEqual(['Ann', 'Bo', 'Cy', 'Di']);
});

test('tribesIn lists each tribe once, in the order the cast reaches it, skipping the unknown', () => {
  const mixed = [...cast, { name: 'Eve', tribe: null }];
  expect(tribesIn(mixed).map((t) => t.name)).toEqual(['Zed', 'Aye']);
});

test('places read as ordinals, including the teens', () => {
  expect([1, 2, 3, 4, 11, 12, 13, 21, 22].map(ordinal)).toEqual(
    ['1st', '2nd', '3rd', '4th', '11th', '12th', '13th', '21st', '22nd'],
  );
});
