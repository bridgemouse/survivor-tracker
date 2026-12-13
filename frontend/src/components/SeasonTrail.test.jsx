import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import SeasonTrail from './SeasonTrail';

const seasons = [{ number: 1, status: 'watched' }, { number: 2, status: 'unwatched' }, { number: 3, status: 'in_progress' }];

test('one torch per season, lit by status, and tapping the row opens all seasons', async () => {
  const onOpen = vi.fn();
  const { container } = render(<SeasonTrail seasons={seasons} onOpen={onOpen} />);
  expect([...container.querySelectorAll('.torches i')].map((i) => i.className)).toEqual(['watched', 'unwatched', 'in_progress']);
  await userEvent.click(screen.getByRole('button', { name: '1 of 3 seasons watched. All seasons' }));
  expect(onOpen).toHaveBeenCalled();
});
