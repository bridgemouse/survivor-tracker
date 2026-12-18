import { fireEvent, render, screen, within } from '@testing-library/react';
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
  expect(await screen.findByText('Age at filming')).toBeInTheDocument();
  expect(screen.getByText('27')).toBeInTheDocument();
  expect(screen.getByText('May 17, 1990')).toBeInTheDocument();
  expect(screen.getByText('Town, ST')).toBeInTheDocument();
  expect(screen.getByText('Chef')).toBeInTheDocument();
  expect(screen.getByText('Visible profile text.')).toBeInTheDocument();
  expect(screen.getByText('One')).toBeInTheDocument();
  expect(screen.getByText('Season 1')).toBeInTheDocument();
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
  expect(await screen.findByText('Age at filming')).toBeInTheDocument();
});

test('an unavailable bio still shows the facts, and offers another try', async () => {
  api.getBio.mockResolvedValueOnce({ facts, bio: { available: false, more_hidden: false, sections: [] }, revealed: false })
    .mockResolvedValueOnce(gated);
  open();
  expect(await screen.findByText('Age at filming')).toBeInTheDocument();
  expect(screen.getByText('Could not load the bio text from the Survivor Wiki.')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
  expect(await screen.findByText('Visible profile text.')).toBeInTheDocument();
  expect(screen.queryByText(/could not load the bio text/i)).not.toBeInTheDocument();
});

test('missing facts show a dash', async () => {
  api.getBio.mockResolvedValue({
    facts: { age_when_aired: null, birthdate: null, hometown: null, career: null },
    bio: { available: true, more_hidden: false, sections: [] }, revealed: false,
  });
  open();
  await screen.findByText('Born');
  expect(screen.getAllByText('—')).toHaveLength(4);
});

test('Escape, backdrop tap, close button and swipe down all close; taps inside do not', async () => {
  api.getBio.mockResolvedValue(gated);
  const onClose = vi.fn();
  open({ onClose });
  await screen.findByText('Age at filming');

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
  await screen.findByText('Age at filming');
  expect(document.body.style.overflow).toBe('hidden');
  view.unmount();
  expect(document.body.style.overflow).toBe('');
  expect(document.activeElement).toBe(trigger);
  trigger.remove();
});

const nav = {
  jump: vi.fn(),
  titleOf: (n) => ({ 31: 'Cambodia', 34: 'Game Changers' })[n] ?? null,
  logoOf: (n) => (n === 31 ? '/img/logos/31.png' : null),
};
const inSeasonList = (who, onClose = () => {}) => (
  <SeasonNav.Provider value={nav}>
    <BioSheet person={who} season={season} returnFocusTo={null} onClose={onClose} />
  </SeasonNav.Provider>
);

test('the finish is a badge of its own, apart from the season', () => {
  api.getBio.mockResolvedValue(gated);
  const view = render(inSeasonList({ ...person, finish_position: 3 }));
  expect(screen.getByText('3rd place')).toHaveClass('badge');
  view.rerender(inSeasonList({ ...person, finish_position: 1, is_winner: true }));
  expect(screen.getByText('Sole Survivor')).toHaveClass('badge', 'winner');
  view.rerender(inSeasonList(person));
  expect(view.container.querySelector('.badge')).toBeNull();
});

test('other seasons are listed under the facts, with logos, and jump there', async () => {
  api.getBio.mockResolvedValue(gated);
  nav.jump = vi.fn();
  const onClose = vi.fn();
  render(inSeasonList({ ...person, other_watched_seasons: [31, 34] }, onClose));
  const facts = (await screen.findByText('Hometown')).closest('dl');
  const played = screen.getByRole('region', { name: 'Also played' });
  expect(facts.compareDocumentPosition(played) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  const rows = within(played).getAllByRole('button');
  expect(rows.map((r) => r.textContent)).toEqual(['CambodiaSeason 31', 'Game ChangersSeason 34']);
  expect(rows[0].querySelector('img')).toHaveAttribute('src', '/img/logos/31.png');
  expect(rows[1].querySelector('img')).toBeNull();

  await userEvent.click(rows[0]);
  expect(onClose).toHaveBeenCalled();
  expect(nav.jump).toHaveBeenCalledWith(31);
});

test('someone with no other watched season has no Also played list', async () => {
  api.getBio.mockResolvedValue(gated);
  render(inSeasonList({ ...person, other_watched_seasons: [] }));
  await screen.findByText('Hometown');
  expect(screen.queryByRole('region', { name: 'Also played' })).not.toBeInTheDocument();
});

const sized = (img, width, height) => {
  expect(img).toHaveAttribute('width', width);
  expect(img).toHaveAttribute('height', height);
};

test('the photo and the other season logos declare their size', async () => {
  api.getBio.mockResolvedValue(gated);
  render(
    <SeasonNav.Provider value={{ jump: () => {}, titleOf: () => 'Gabon', logoOf: () => '/img/logos/31.png' }}>
      <BioSheet person={person} season={season} returnFocusTo={null} onClose={() => {}} />
    </SeasonNav.Provider>,
  );
  await screen.findByText('Also played');
  sized(document.querySelector('.snapshot img'), '102', '134');
  sized(document.querySelector('.also-logo img'), '58', '38');
});

const shots = [
  { season: 1, title: 'One', image: '/img/a1.jpg' },
  { season: 5, title: null, image: '/img/a5.jpg' },
  { season: 31, title: 'Thirty-one', image: '/img/a31.jpg' },
];
const withPhotos = { ...gated, photos: shots, bio: { ...gated.bio, more_hidden: false } };

test('someone with several headshots gets a strip to scroll through, opening on the season being looked at', async () => {
  api.getBio.mockResolvedValue(withPhotos);
  open({ season: { number: 5, title: 'Five' } });
  const strip = await screen.findByRole('group', { name: 'Alice, 3 photos' });
  expect(within(strip).getAllByRole('button')).toHaveLength(3);
  expect(within(strip).getByRole('button', { name: 'View full photo of Alice, Season 5' })).toBeInTheDocument();
  expect(screen.getByRole('group', { name: 'Photos' })).toBeInTheDocument();
  expect(screen.getAllByRole('button', { name: /Show the photo from Season/ })).toHaveLength(3);
  expect(document.querySelector('.snap-label')).toHaveTextContent('Season 5');  // the caption names the season opened on
});

test('someone with one headshot keeps the single photo', async () => {
  api.getBio.mockResolvedValue({ ...withPhotos, photos: [shots[0]] });
  open();
  await screen.findByText('Age at filming');
  expect(screen.getByRole('button', { name: 'View full photo of Alice' })).toBeInTheDocument();
  expect(screen.queryByRole('group', { name: /photos$/ })).not.toBeInTheDocument();
});

test('a photo opens full screen on its own season, and the arrows go through the rest', async () => {
  api.getBio.mockResolvedValue(withPhotos);
  open();
  await userEvent.click(await screen.findByRole('button', { name: 'View full photo of Alice, Season 5' }));
  const box = screen.getByRole('dialog', { name: 'Photo of Alice, Season 5, photo 2 of 3' });
  expect(within(box).getByText(/Season 5, 2 of 3\./)).toBeInTheDocument();
  await userEvent.click(within(box).getByRole('button', { name: 'Next photo' }));
  expect(screen.getByRole('dialog', { name: 'Photo of Alice, Season 31, photo 3 of 3' })).toBeInTheDocument();
  expect(within(box).getByRole('button', { name: 'Next photo' })).toBeDisabled();
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}');
  expect(screen.getByRole('dialog', { name: 'Photo of Alice, Season 1, photo 1 of 3' })).toBeInTheDocument();
  expect(within(box).getByRole('button', { name: 'Previous photo' })).toBeDisabled();
});

test('the arrow keys move through the photos, not to another castaway, while one is open', async () => {
  const onNext = vi.fn();
  api.getBio.mockResolvedValue(withPhotos);
  open({ onNext, nextName: 'Bob' });
  await userEvent.click(await screen.findByRole('button', { name: 'View full photo of Alice, Season 1' }));
  await userEvent.keyboard('{ArrowRight}');
  expect(onNext).not.toHaveBeenCalled();
  expect(screen.getByRole('dialog', { name: /photo 2 of 3/ })).toBeInTheDocument();
});

test('Escape closes the photo first, and then the bio', async () => {
  const onClose = vi.fn();
  api.getBio.mockResolvedValue(withPhotos);
  open({ onClose });
  await userEvent.click(await screen.findByRole('button', { name: 'View full photo of Alice, Season 1' }));
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('dialog', { name: /^Photo of/ })).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
  await userEvent.keyboard('{Escape}');
  expect(onClose).toHaveBeenCalled();
});
