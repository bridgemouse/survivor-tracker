import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import CastStrip from './CastStrip';

const cast = [
  { person_key: 'k1', name: 'Alice', image: '/img/a.jpg', is_winner: true },
  { person_key: 'k2', name: 'Bob', image: null },
];

test('shows each headshot with its name and a Sole Survivor label only for the winner', () => {
  render(<CastStrip cast={cast} onSelect={() => {}} />);
  expect(screen.getByText('Alice')).toBeInTheDocument();
  expect(screen.getByText('Bob')).toBeInTheDocument();
  expect(screen.getAllByText('Sole Survivor')).toHaveLength(1);
});

test('tapping a headshot reports the person and the tapped element', async () => {
  const onSelect = vi.fn();
  render(<CastStrip cast={cast} onSelect={onSelect} />);
  const button = screen.getByRole('button', { name: 'Bob' });
  await userEvent.click(button);
  expect(onSelect).toHaveBeenCalledWith(cast[1], button);
});

const tribe = (name) => ({ name, color: '#123456', text_color: 'white' });
const mixed = [
  { person_key: 'a', name: 'Ann', tribe: tribe('Drake'), finish_position: 1, is_winner: true },
  { person_key: 'b', name: 'Bo', tribe: tribe('Morgan'), finish_position: 2 },
  { person_key: 'c', name: 'Cy', tribe: tribe('Drake'), finish_position: null },
];

test('names each tribe once, in a key above the strip', () => {
  render(<CastStrip cast={mixed} onSelect={() => {}} />);
  const key = screen.getByRole('list', { name: 'Tribes' });
  expect(within(key).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Drake', 'Morgan']);
});

test('every tile carries a band in its tribe colour and tells screen readers the tribe', () => {
  render(<CastStrip cast={mixed} onSelect={() => {}} />);
  const bo = screen.getByRole('button', { name: 'Bo' });
  expect(bo.querySelector('.band')).toHaveStyle({ background: '#123456' });
  expect(bo).toHaveAccessibleDescription('2nd Morgan tribe');
});

test('a cast with no known tribes has no key and no bands', () => {
  const { container } = render(<CastStrip cast={cast} onSelect={() => {}} />);
  expect(screen.queryByRole('list', { name: 'Tribes' })).not.toBeInTheDocument();
  expect(container.querySelector('.band')).toBeNull();
});

test('a finish-order cast labels places', () => {
  render(<CastStrip cast={mixed} onSelect={() => {}} />);
  expect(screen.getByRole('button', { name: 'Ann' })).toHaveAccessibleDescription('Sole Survivor Drake tribe');
  expect(screen.getByRole('button', { name: 'Cy' })).toHaveAccessibleDescription('Drake tribe');
});

test('headshots declare their size', () => {
  const { container } = render(<CastStrip cast={cast} onSelect={() => {}} />);
  const image = container.querySelector('img');
  expect(image).toHaveAttribute('width', '92');
  expect(image).toHaveAttribute('height', '112');
});
