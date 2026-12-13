import { orderCast } from './cast';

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
