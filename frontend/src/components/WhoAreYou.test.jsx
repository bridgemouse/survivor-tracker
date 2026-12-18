import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import WhoAreYou from './WhoAreYou';
import * as api from '../api';

vi.mock('../api');

const households = [
  { id: 1, viewers: [{ id: 1, name: 'Ann' }, { id: 2, name: 'Ben' }] },
  { id: 2, viewers: [{ id: 3, name: 'Robin' }] },
];
const refused = (code) => Object.assign(new Error(code), { code });
const show = (list = households, onDone = vi.fn()) => { render(<WhoAreYou households={list} onDone={onDone} />); return onDone; };
const type = async (name) => userEvent.type(screen.getByRole('textbox', { name: 'Your name' }), name);
const go = () => userEvent.click(screen.getByRole('button', { name: 'Continue' }));

beforeEach(() => { api.addViewer.mockResolvedValue({}); api.pickViewer.mockResolvedValue({}); });
afterEach(() => vi.resetAllMocks());

test('the first person is only asked for a name', async () => {
  const done = show([]);
  expect(screen.getByRole('heading', { name: 'Who are you?' })).toBeInTheDocument();
  expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  await type('Ann');
  await go();
  expect(api.addViewer).toHaveBeenCalledWith('Ann', null);
  expect(done).toHaveBeenCalled();
});

test('a name already there can be tapped, grouped by who watches together', async () => {
  const done = show();
  expect(screen.getByRole('list', { name: 'Ann and Ben' })).toBeInTheDocument();
  expect(screen.getByRole('list', { name: 'Robin' })).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Ben' }));
  expect(api.pickViewer).toHaveBeenCalledWith(2);
  expect(done).toHaveBeenCalled();
});

test('a new person starts their own list unless they choose to watch with someone', async () => {
  show();
  expect(screen.getByRole('radio', { name: 'Start my own list' })).toBeChecked();
  await type('Sam');
  await go();
  expect(api.addViewer).toHaveBeenLastCalledWith('Sam', null);
  await userEvent.click(screen.getByRole('radio', { name: 'Watch with Robin' }));
  await go();
  expect(api.addViewer).toHaveBeenLastCalledWith('Sam', 2);
});

test('an empty name is not sent', async () => {
  show([]);
  await go();
  expect(api.addViewer).not.toHaveBeenCalled();
  expect(screen.getByRole('alert')).toHaveTextContent('Enter a name of up to 24 characters.');
  expect(screen.getByRole('textbox', { name: 'Your name' })).toHaveFocus();
});

test.each([
  ['name_taken', 'That name is taken. If it’s you, tap it above.'],
  ['no_such_household', 'That group is gone. Choose again.'],
  [undefined, 'Could not save. Try again.'],
])('a refusal says what to do: %s', async (code, message) => {
  api.addViewer.mockRejectedValue(refused(code));
  const done = show();
  await type('Sam');
  await go();
  expect(await screen.findByRole('alert')).toHaveTextContent(message);
  // A group that has gone means the names on screen are out of date
  expect(done).toHaveBeenCalledTimes(code === 'no_such_household' ? 1 : 0);
});

test('a name that cannot be picked says so', async () => {
  api.pickViewer.mockRejectedValue(refused('no_such_viewer'));
  const done = show();
  await userEvent.click(screen.getByRole('button', { name: 'Ann' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not sign you in. Try again.');
  expect(done).toHaveBeenCalled();
});

test('when the chosen group disappears, what will happen is shown before it happens', async () => {
  const view = render(<WhoAreYou households={households} onDone={() => {}} />);
  await userEvent.click(screen.getByRole('radio', { name: 'Watch with Robin' }));
  view.rerender(<WhoAreYou households={households.slice(0, 1)} onDone={() => {}} />);
  expect(screen.getByRole('radio', { name: 'Start my own list' })).toBeChecked();
});
