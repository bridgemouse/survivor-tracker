import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import EpisodeBar from './EpisodeBar';

function setup(props = {}) {
  const onGo = vi.fn();
  render(<EpisodeBar episode={5} busy={false} onGo={onGo} {...props} />);
  return onGo;
}

test('shows the episode and what it covers', () => {
  setup();
  expect(screen.getByText('Episode 5')).toBeInTheDocument();
  expect(screen.getByText('Shows everything through episode 4')).toBeInTheDocument();
});

test('episode one says nothing has happened yet', () => {
  setup({ episode: 1 });
  expect(screen.getByText('Shows the cast before the first episode')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Previous episode' })).toBeDisabled();
});

test('the arrows step one episode at a time', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: 'Previous episode' }));
  await userEvent.click(screen.getByRole('button', { name: 'Next episode' }));
  expect(onGo.mock.calls).toEqual([[4], [6]]);
});

test('both arrows are disabled while saving', () => {
  setup({ busy: true });
  expect(screen.getByRole('button', { name: 'Previous episode' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Next episode' })).toBeDisabled();
});

test('the list goes back to any earlier episode', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Episode 2' }));
  expect(onGo).toHaveBeenCalledWith(2);
});

test('skipping ahead asks before it goes', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).not.toHaveBeenCalled();
  expect(screen.getByRole('alert')).toHaveTextContent('Skip ahead to episode 9?');
  await userEvent.click(screen.getByRole('button', { name: 'Show episode 9' }));
  expect(onGo).toHaveBeenCalledWith(9, true);
});

test('declining the skip stays put', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.click(screen.getByRole('button', { name: 'Stay on episode 5' }));
  expect(onGo).not.toHaveBeenCalled();
  expect(screen.queryByRole('alert')).not.toBeInTheDocument();
});

test('the next episode in the box needs no confirmation', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '6');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).toHaveBeenCalledWith(6);
});

test('nothing happens for a blank or current number', async () => {
  const onGo = setup();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '5');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  expect(onGo).not.toHaveBeenCalled();
});

test('a watched season is read back: every episode is reachable, the last is the end, nothing to skip ahead to', async () => {
  const onGo = vi.fn();
  render(<EpisodeBar episode={7} busy={false} onGo={onGo} end={7} />);
  expect(screen.getByRole('button', { name: 'Next episode' })).toBeDisabled();
  await userEvent.click(screen.getByRole('button', { name: /Episode 7/ }));
  expect(screen.getByText('Go to')).toBeInTheDocument();
  expect(screen.queryByLabelText('Skip ahead to episode')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Episode 3' }));
  expect(onGo).toHaveBeenCalledWith(3);
});
