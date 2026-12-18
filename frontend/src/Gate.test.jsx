import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useContext } from 'react';
import { vi } from 'vitest';
import Gate from './Gate';
import { Session } from './session';
import * as api from './api';

vi.mock('./api');

const signedIn = { viewer: { id: 1, name: 'Ann', household_id: 1, admin: true }, households: [{ id: 1, viewers: [{ id: 1, name: 'Ann' }] }] };
const nobody = { viewer: null, households: signedIn.households };

function Inside() {
  const { viewer, switchPerson } = useContext(Session);
  return <button onClick={switchPerson}>Signed in as {viewer.name}</button>;
}
const show = () => render(<Gate><Inside /></Gate>);
afterEach(() => { vi.resetAllMocks(); window.history.replaceState(null, '', '/'); });

test('a device that is nobody is asked who it is, and the app is not started', async () => {
  api.getSession.mockResolvedValue(nobody);
  show();
  expect(await screen.findByRole('heading', { name: 'Who are you?' })).toBeInTheDocument();
  expect(screen.queryByText(/Signed in as/)).not.toBeInTheDocument();
});

test('picking a name starts the app', async () => {
  api.getSession.mockResolvedValueOnce(nobody).mockResolvedValue(signedIn);
  api.pickViewer.mockResolvedValue({});
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Ann' }));
  expect(await screen.findByRole('button', { name: 'Signed in as Ann' })).toBeInTheDocument();
});

test('switching person forgets the device and the open page', async () => {
  api.getSession.mockResolvedValueOnce(signedIn).mockResolvedValue(nobody);
  api.leaveSession.mockResolvedValue({});
  window.history.replaceState(null, '', '#season/3');
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Signed in as Ann' }));
  expect(await screen.findByRole('heading', { name: 'Who are you?' })).toBeInTheDocument();
  expect(api.leaveSession).toHaveBeenCalled();
  expect(window.location.hash).toBe('');
});

test('being signed out while using the app asks again', async () => {
  api.getSession.mockResolvedValueOnce(signedIn).mockResolvedValue(nobody);
  show();
  await screen.findByRole('button', { name: 'Signed in as Ann' });
  act(() => { window.dispatchEvent(new Event('signed-out')); });
  expect(await screen.findByRole('heading', { name: 'Who are you?' })).toBeInTheDocument();
});

test('when the app cannot be reached it offers another try', async () => {
  api.getSession.mockRejectedValueOnce(new Error('500')).mockResolvedValue(signedIn);
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Retry' }));
  expect(await screen.findByRole('button', { name: 'Signed in as Ann' })).toBeInTheDocument();
});

test('coming back to a tab notices that another one changed who this is', async () => {
  const other = { ...signedIn, viewer: { id: 2, name: 'Robin', household_id: 2, admin: false } };
  api.getSession.mockResolvedValueOnce(signedIn).mockResolvedValue(other);
  show();
  await screen.findByRole('button', { name: 'Signed in as Ann' });
  act(() => { window.dispatchEvent(new Event('focus')); });
  expect(await screen.findByRole('button', { name: 'Signed in as Robin' })).toBeInTheDocument();
});

test('a switch that cannot load the names afterwards offers a retry', async () => {
  api.getSession.mockResolvedValueOnce(signedIn).mockRejectedValue(new Error('offline'));
  api.leaveSession.mockResolvedValue({});
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Signed in as Ann' }));
  expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument();
});
