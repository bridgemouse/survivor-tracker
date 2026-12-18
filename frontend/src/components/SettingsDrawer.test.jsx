import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import SettingsDrawer from './SettingsDrawer';
import { Session } from '../session';
import * as api from '../api';

vi.mock('../api');

const households = [
  { id: 1, viewers: [{ id: 1, name: 'Ann', owner: true }, { id: 2, name: 'Ben' }] },
  { id: 2, viewers: [{ id: 3, name: 'Robin' }] },
];
const as = (id, name, household) => ({ id, name, household_id: household, admin: household === 1 });
function open(viewer, extra = {}) {
  const session = { viewer, households, switchPerson: vi.fn().mockResolvedValue(), reload: vi.fn(), ...extra };
  render(<Session.Provider value={session}><SettingsDrawer seasons={[]} onClose={() => {}} onDataChanged={() => {}} /></Session.Provider>);
  return session;
}

beforeEach(() => api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null }));
afterEach(() => vi.resetAllMocks());

test('says who you are and who you watch with, and can switch', async () => {
  const session = open(as(1, 'Ann', 1));
  expect(screen.getByText('You are Ann, watching with Ben.')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Switch person' }));
  expect(session.switchPerson).toHaveBeenCalled();
});

test('another household gets no data buttons and no list of people', () => {
  open(as(3, 'Robin', 2));
  expect(screen.getByText('You are Robin, with a list of your own.')).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Season data' })).not.toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'People' })).not.toBeInTheDocument();
  expect(api.getRefreshStatus).not.toHaveBeenCalled();
});

test('the first household can remove others, but not itself, after confirming', async () => {
  api.removeViewer.mockResolvedValue({});
  const session = open(as(1, 'Ann', 1));
  expect(screen.queryByRole('button', { name: 'Remove Ann' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Remove Ben' }));
  expect(api.removeViewer).not.toHaveBeenCalled();
  expect(screen.queryByText(/watched list is deleted/)).not.toBeInTheDocument();  // Ann stays in that household
  await userEvent.click(screen.getByRole('button', { name: 'Yes, remove Ben' }));
  expect(api.removeViewer).toHaveBeenCalledWith(2);
  expect(session.reload).toHaveBeenCalled();
});

test('removing the last person of a household warns that its list goes too', async () => {
  open(as(1, 'Ann', 1));
  await userEvent.click(screen.getByRole('button', { name: 'Remove Robin' }));
  expect(screen.getByText('Their watched list is deleted too.')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Keep' }));
  expect(screen.getByRole('button', { name: 'Remove Robin' })).toHaveFocus();
  expect(api.removeViewer).not.toHaveBeenCalled();
});

test('a removal that fails says so', async () => {
  api.removeViewer.mockRejectedValue(new Error('500'));
  open(as(1, 'Ann', 1));
  const people = screen.getByRole('region', { name: 'People' });
  await userEvent.click(within(people).getByRole('button', { name: 'Remove Robin' }));
  await userEvent.click(within(people).getByRole('button', { name: 'Yes, remove Robin' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not remove Robin. Try again.');
});

test('opening settings reads the people again, so the list and its warnings are current', () => {
  const session = open(as(1, 'Ann', 1));
  expect(session.reload).toHaveBeenCalled();
});

test('a removal that fails reads the people again', async () => {
  api.removeViewer.mockRejectedValue(new Error('404'));
  const session = open(as(1, 'Ann', 1));
  session.reload.mockClear();
  await userEvent.click(screen.getByRole('button', { name: 'Remove Robin' }));
  await userEvent.click(screen.getByRole('button', { name: 'Yes, remove Robin' }));
  await screen.findByRole('alert');
  expect(session.reload).toHaveBeenCalled();
});

test('switching person that fails says so', async () => {
  open(as(1, 'Ann', 1), { switchPerson: vi.fn().mockRejectedValue(new Error('offline')) });
  await userEvent.click(screen.getByRole('button', { name: 'Switch person' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not switch. Try again.');
});

test('nobody is offered a way to remove the owner', () => {
  open(as(2, 'Ben', 1));
  const people = screen.getByRole('region', { name: 'People' });
  expect(within(people).queryByRole('button', { name: 'Remove Ann' })).not.toBeInTheDocument();
  expect(within(people).getByText('Owner')).toBeInTheDocument();
  expect(within(people).getByRole('button', { name: 'Remove Robin' })).toBeInTheDocument();
});
