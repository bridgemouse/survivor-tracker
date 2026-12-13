import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import ListControls from './ListControls';
import FilterPanel from './FilterPanel';
import { DEFAULT_FILTERS } from '../filters';

const seasons = [{ number: 14, status: 'watched', themes: [], location: 'Vanua Levu, Fiji' }];
const roads = [{ season: { number: 40, title: 'Winners at War' }, kind: 'winners', seasons: [{ number: 14 }, { number: 19 }], watched: 1, total: 2 }];

test('picking a road, a location and clearing report the new filters', async () => {
  const onChange = vi.fn();
  render(<FilterPanel seasons={seasons} roads={roads} filters={DEFAULT_FILTERS} matches={1} onChange={onChange} onClose={() => {}} />);
  expect(screen.getByText('1 of 2 watched')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /Winners at War/ }));
  expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, road: 40 });
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Location' }), 'Fiji');
  expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, country: 'Fiji' });
  await userEvent.click(screen.getByRole('button', { name: /New Era/ }));
  expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, from: '41', to: '50' });
  await userEvent.click(screen.getByRole('button', { name: 'Clear all' }));
  expect(onChange).toHaveBeenLastCalledWith(DEFAULT_FILTERS);
  expect(screen.getByRole('button', { name: 'Show 1 season' })).toBeInTheDocument();
});

test('the view row changes what is shown; panel filters show as chips with a road banner', async () => {
  const onChange = vi.fn();
  const filters = { ...DEFAULT_FILTERS, road: 40 };
  render(<ListControls filters={filters} roads={roads} onChange={onChange} />);
  await userEvent.click(screen.getByRole('button', { name: 'Not seen' }));
  expect(onChange).toHaveBeenLastCalledWith({ ...filters, statuses: ['unwatched'] });
  expect(screen.getByText(/1 of 2 watched\. These are the seasons its players won\./)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Remove filter: Winners at War' }));
  expect(onChange).toHaveBeenLastCalledWith(DEFAULT_FILTERS);
});
