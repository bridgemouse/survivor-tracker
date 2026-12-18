import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import HouseholdScore from './HouseholdScore';
import { Session } from '../session';
import * as api from '../api';

vi.mock('../api');
afterEach(() => vi.resetAllMocks());

const members = [{ id: 1, name: 'Ann' }, { id: 2, name: 'Sam' }];
const scored = {
  members,
  seasons: [
    { number: 51, title: 'Fifty-one', status: 'in_progress', episodes: 4, totals: { 1: 6, 2: 9 } },
    { number: 50, title: 'Fifty', status: 'watched', episodes: 12, totals: { 1: 20, 2: 17 } },
  ],
  totals: { 1: 26, 2: 26 },
  kinds: { 1: { immunity: { right: 5, cast: 8 }, final: { right: 1, cast: 1 } }, 2: { immunity: { right: 4, cast: 8 } } },
};
const show = () => render(<Session.Provider value={{ viewer: { id: 1, name: 'Ann' }, households: [] }}><HouseholdScore stamp={0} /></Session.Provider>);

test('nothing shows until a season has results', async () => {
  api.getOverallScore.mockResolvedValue({ members, seasons: [], totals: { 1: 0, 2: 0 }, kinds: {} });
  const { container } = show();
  await vi.waitFor(() => expect(api.getOverallScore).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

test('the card shows each person’s total, you first by name', async () => {
  api.getOverallScore.mockResolvedValue(scored);
  show();
  const card = await screen.findByRole('region', { name: 'Household score' });
  expect(within(card).getByText('You')).toBeInTheDocument();
  expect(within(card).getByText('Sam')).toBeInTheDocument();
  expect(within(card).getAllByText('26')).toHaveLength(2);
  expect(within(card).queryByRole('table')).not.toBeInTheDocument();
});

test('opening it lists the score season by season and how right each person was at each step', async () => {
  api.getOverallScore.mockResolvedValue(scored);
  show();
  await userEvent.click(await screen.findByRole('button', { name: /Household score/ }));
  const bySeason = screen.getByRole('table', { name: 'By season' });
  expect(within(bySeason).getByRole('row', { name: /S51 Fifty-one \(watching\) 6 9/ })).toBeInTheDocument();
  expect(within(bySeason).getByRole('row', { name: /S50 Fifty 20 17/ })).toBeInTheDocument();
  const steps = screen.getByRole('table', { name: 'Right by step, every season' });
  expect(within(steps).getByRole('row', { name: /You 5\/8 1\/1/ })).toBeInTheDocument();
  expect(within(steps).getByRole('row', { name: /Sam 4\/8 —/ })).toBeInTheDocument();
});

test('a score that cannot be loaded just leaves the home screen as it was', async () => {
  api.getOverallScore.mockRejectedValue(new Error('500'));
  const { container } = show();
  await vi.waitFor(() => expect(api.getOverallScore).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});
