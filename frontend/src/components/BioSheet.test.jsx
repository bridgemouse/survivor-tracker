import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import BioSheet from './BioSheet';
import { SeasonNav } from '../nav';
import * as api from '../api';

vi.mock('../api');

const person = { person_key: 'k1', name: 'Alice', image: '/img/a.jpg', other_watched_seasons: [31] };
const season = { number: 1, title: 'One' };
const facts = { age_when_aired: 27, birthdate: '1990-05-17', hometown: 'Town, ST', career: 'Chef' };
const profile = { title: 'Profile: One', paragraphs: ['Visible profile text.'], items: [] };
const gated = { facts, bio: { available: true, more_hidden: true, sections: [profile] }, revealed: false };
const full = {
  facts,
  bio: { available: true, more_hidden: false, sections: [profile, { title: 'Trivia', paragraphs: [], items: ['Secret trivia item.'] }] },
  revealed: true,
};

function open(props = {}) {
  return render(<BioSheet person={person} season={season} returnFocusTo={null} onClose={() => {}} {...props} />);
}

afterEach(() => vi.resetAllMocks());

test('facts load with the visible sections, and the person header shows season and other seasons', async () => {
  api.getBio.mockResolvedValue({ ...gated, bio: { ...gated.bio, more_hidden: false } });
  open();
  expect(await screen.findByText('Age when aired')).toBeInTheDocument();
  expect(screen.getByText('27')).toBeInTheDocument();
  expect(screen.getByText('May 17, 1990')).toBeInTheDocument();
  expect(screen.getByText('Town, ST')).toBeInTheDocument();
  expect(screen.getByText('Chef')).toBeInTheDocument();
  expect(screen.getByText('Visible profile text.')).toBeInTheDocument();
  expect(screen.getByText(/season 1, one/i)).toBeInTheDocument();
  expect(screen.getByText(/also on s31/i)).toBeInTheDocument();
  expect(screen.queryByText(/spoiler warning/i)).not.toBeInTheDocument();
  expect(api.getBio).toHaveBeenCalledWith('k1', 1, false);
});

test('a gated bio shows the warning above the visible sections and reveals only on request', async () => {
  api.getBio.mockResolvedValueOnce(gated).mockResolvedValueOnce(full);
  open();
  expect(await screen.findByText(/spoiler warning/i)).toBeInTheDocument();
  expect(screen.getByText('Visible profile text.')).toBeInTheDocument();
  expect(screen.queryByText('Secret trivia item.')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Show full bio anyway' }));
  expect(await screen.findByText('Secret trivia item.')).toBeInTheDocument();
  expect(screen.queryByText(/spoiler warning/i)).not.toBeInTheDocument();
  expect(api.getBio).toHaveBeenNthCalledWith(2, 'k1', 1, true);
});

test('a failed reveal keeps the warning and shows an error', async () => {
  api.getBio.mockResolvedValueOnce(gated).mockRejectedValueOnce(new Error('500'));
  open();
  await userEvent.click(await screen.findByRole('button', { name: 'Show full bio anyway' }));
  expect(await screen.findByText(/could not load the full bio/i)).toBeInTheDocument();
  expect(screen.getByText(/spoiler warning/i)).toBeInTheDocument();
});

test('reopening starts gated again, never remembering a reveal', async () => {
  api.getBio.mockResolvedValue(gated);
  const first = open();
  await screen.findByText(/spoiler warning/i);
  first.unmount();
  open();
  await screen.findByText(/spoiler warning/i);
  expect(api.getBio).toHaveBeenNthCalledWith(1, 'k1', 1, false);
  expect(api.getBio).toHaveBeenNthCalledWith(2, 'k1', 1, false);
});

test('an error offers retry', async () => {
  api.getBio.mockRejectedValueOnce(new Error('500')).mockResolvedValueOnce(gated);
  open();
  expect(await screen.findByText(/could not load this bio/i)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
  expect(await screen.findByText('Age when aired')).toBeInTheDocument();
});

test('an unavailable bio still shows the facts', async () => {
  api.getBio.mockResolvedValue({ facts, bio: { available: false, more_hidden: false, sections: [] }, revealed: false });
  open();
  expect(await screen.findByText('Age when aired')).toBeInTheDocument();
  expect(screen.getByText(/bio unavailable/i)).toBeInTheDocument();
});

test('missing facts show a dash', async () => {
  api.getBio.mockResolvedValue({
    facts: { age_when_aired: null, birthdate: null, hometown: null, career: null },
    bio: { available: true, more_hidden: false, sections: [] }, revealed: false,
  });
  open();
  await screen.findByText('Birthdate');
  expect(screen.getAllByText('—')).toHaveLength(4);
});

test('Escape, backdrop tap, close button and swipe down all close; taps inside do not', async () => {
  api.getBio.mockResolvedValue(gated);
  const onClose = vi.fn();
  open({ onClose });
  await screen.findByText('Age when aired');

  await userEvent.click(screen.getByRole('dialog'));
  expect(onClose).not.toHaveBeenCalled();

  fireEvent.keyDown(document, { key: 'Escape' });
  expect(onClose).toHaveBeenCalledTimes(1);

  await userEvent.click(screen.getByTestId('sheet-backdrop'));
  expect(onClose).toHaveBeenCalledTimes(2);

  await userEvent.click(screen.getByRole('button', { name: 'Close' }));
  expect(onClose).toHaveBeenCalledTimes(3);

  const top = screen.getByTestId('sheet-top');
  fireEvent(top, new MouseEvent('pointerdown', { bubbles: true, clientY: 100 }));
  fireEvent(top, new MouseEvent('pointerup', { bubbles: true, clientY: 220 }));
  expect(onClose).toHaveBeenCalledTimes(4);

  fireEvent(top, new MouseEvent('pointerdown', { bubbles: true, clientY: 100 }));
  fireEvent(top, new MouseEvent('pointerup', { bubbles: true, clientY: 130 }));
  expect(onClose).toHaveBeenCalledTimes(4);
});

test('locks page scroll while open and returns focus to the tapped headshot on close', async () => {
  api.getBio.mockResolvedValue(gated);
  const trigger = document.createElement('button');
  document.body.appendChild(trigger);
  const view = open({ returnFocusTo: trigger });
  await screen.findByText('Age when aired');
  expect(document.body.style.overflow).toBe('hidden');
  view.unmount();
  expect(document.body.style.overflow).toBe('');
  expect(document.activeElement).toBe(trigger);
  trigger.remove();
});

test('with season navigation, other seasons are buttons that jump there', async () => {
  api.getBio.mockResolvedValue(gated);
  const jump = vi.fn();
  const onClose = vi.fn();
  render(
    <SeasonNav.Provider value={{ jump, titleOf: (n) => (n === 31 ? 'Cambodia' : null) }}>
      <BioSheet person={{ ...person, finish_position: 3 }} season={season} returnFocusTo={null} onClose={onClose} />
    </SeasonNav.Provider>,
  );
  expect(screen.getByText('Season 1, One. 3rd place.')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Also in Cambodia' }));
  expect(onClose).toHaveBeenCalled();
  expect(jump).toHaveBeenCalledWith(31);
});
