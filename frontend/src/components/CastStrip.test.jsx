import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import CastStrip from './CastStrip';

const cast = [
  { person_key: 'k1', name: 'Alice', image: '/img/a.jpg', is_winner: true },
  { person_key: 'k2', name: 'Bob', image: null },
];

test('shows each headshot with its name and a winner badge only for the winner', () => {
  render(<CastStrip cast={cast} onSelect={() => {}} />);
  expect(screen.getByText('Alice')).toBeInTheDocument();
  expect(screen.getByText('Bob')).toBeInTheDocument();
  expect(screen.getAllByText('Winner')).toHaveLength(1);
});

test('tapping a headshot reports the person and the tapped element', async () => {
  const onSelect = vi.fn();
  render(<CastStrip cast={cast} onSelect={onSelect} />);
  const button = screen.getByRole('button', { name: 'Bob' });
  await userEvent.click(button);
  expect(onSelect).toHaveBeenCalledWith(cast[1], button);
});
