import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import RecordBook from './RecordBook';
import RecordBookCard from './RecordBookCard';
import * as api from '../api';

vi.mock('../api');
afterEach(() => vi.resetAllMocks());

const entry = (rank, name, value, extra = {}) => ({
  rank, person_key: name.toLowerCase(), name, image: null, value, label: String(value), season: null, episode: null,
  detail: '2 seasons', bio_season: { number: 3, title: 'Three' }, ...extra,
});
const watchedOnly = {
  revealed: false, seasons: 2, total_seasons: 5,
  records: [
    { id: 'immunity-career', tab: 'players', title: 'Most individual immunity wins', blurb: 'Over every season counted.',
      entries: [1, 2, 3, 4, 5, 6, 7].map((n) => entry(n, `Player ${n}`, 10 - n)) },
    { id: 'seasons-most', tab: 'players', title: 'Most seasons played', blurb: '', entries: [] },
    { id: 'votes-episode', tab: 'votes', title: 'Most votes against in one episode', blurb: '',
      entries: [entry(1, 'Vee', 5, { season: 2, episode: 4, detail: 'S2 Two, episode 4, stayed' })] },
    { id: 'cast-largest', tab: 'seasons', title: 'Largest cast', blurb: '',
      entries: [{ rank: 1, person_key: null, name: 'Coral Reach', image: null, value: 21, label: '21', season: 4, episode: null, detail: 'Season 4', bio_season: null }] },
    { id: 'idols-found', tab: 'advantages', title: 'Most idols found', blurb: 'Over every season counted.',
      entries: [entry(1, 'Finder', 4, { detail: '3 seasons' })] },
    { id: 'jury-margin', tab: 'finales', title: 'Biggest win at the final tribal council', blurb: 'Votes for the winner, minus the next finalist.',
      entries: [entry(1, 'Win', 7, { season: 2, detail: 'S2 Two, 7 to 0' })] },
  ],
};
const everything = { ...watchedOnly, revealed: true, seasons: 5 };

beforeEach(() => {
  api.getRecords.mockImplementation((mode) => Promise.resolve(mode === 'off' ? everything : watchedOnly));
  api.getBio.mockResolvedValue({ facts: { age_when_aired: 30, birthdate: null, hometown: null, career: null }, bio: { available: true, more_hidden: false, sections: [] } });
});

const open = () => render(<RecordBook onClose={() => {}} />);

test('it opens with spoiler protection on, asking only for the watched seasons', async () => {
  open();
  expect(await screen.findByText('Counts the 2 of 5 seasons you have watched.')).toBeInTheDocument();
  expect(api.getRecords).toHaveBeenCalledWith('on');
  expect(screen.getByRole('switch', { name: 'Spoiler protection on' })).toHaveAttribute('aria-checked', 'true');
});

test('a record lists its top five, and the rest on request', async () => {
  open();
  const record = (await screen.findByRole('region', { name: 'Most individual immunity wins' }));
  expect(within(record).getAllByRole('listitem')).toHaveLength(5);
  await userEvent.click(within(record).getByRole('button', { name: 'See all 7' }));
  expect(within(record).getAllByRole('listitem')).toHaveLength(7);
  await userEvent.click(within(record).getByRole('button', { name: 'Show fewer' }));
  expect(within(record).getAllByRole('listitem')).toHaveLength(5);
});

test('a record with nothing in it says it fills in as seasons are watched', async () => {
  open();
  const record = await screen.findByRole('region', { name: 'Most seasons played' });
  expect(within(record).getByText(/It fills in as you watch more seasons/)).toBeInTheDocument();
});

test('turning spoilers off asks first, and does nothing if you keep them hidden', async () => {
  open();
  await userEvent.click(await screen.findByRole('switch'));
  const ask = screen.getByRole('alertdialog', { name: 'Show spoilers?' });
  expect(within(ask).getByText(/including the ones you haven’t watched/)).toBeInTheDocument();
  expect(api.getRecords).toHaveBeenCalledTimes(1);  // nothing asked for yet
  await userEvent.click(within(ask).getByRole('button', { name: 'Keep spoilers hidden' }));
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(screen.getByRole('switch')).toHaveAttribute('aria-checked', 'true');
  expect(api.getRecords).toHaveBeenCalledTimes(1);
});

test('after the warning spoilers are shown, and turning them back on needs no warning', async () => {
  open();
  await userEvent.click(await screen.findByRole('switch'));
  await userEvent.click(screen.getByRole('button', { name: 'Show spoilers' }));
  expect(await screen.findByText('Spoilers are showing. Counts all 5 seasons, watched or not.')).toBeInTheDocument();
  expect(api.getRecords).toHaveBeenLastCalledWith('off');
  expect(screen.getByRole('switch', { name: 'Spoiler protection off' })).toHaveAttribute('aria-checked', 'false');
  await userEvent.click(screen.getByRole('switch'));
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(await screen.findByText('Counts the 2 of 5 seasons you have watched.')).toBeInTheDocument();
  expect(api.getRecords).toHaveBeenLastCalledWith('on');
});

test('the tabs split players from votes', async () => {
  open();
  await screen.findByRole('region', { name: 'Most individual immunity wins' });
  await userEvent.click(screen.getByRole('tab', { name: 'Votes' }));
  expect(screen.getByRole('region', { name: 'Most votes against in one episode' })).toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Most individual immunity wins' })).not.toBeInTheDocument();
});

test('tapping a name opens their bio on the season of the record', async () => {
  open();
  const record = await screen.findByRole('region', { name: 'Most individual immunity wins' });
  await userEvent.click(within(record).getByRole('button', { name: /Player 1/ }));
  expect(await screen.findByRole('dialog', { name: 'Player 1 bio' })).toBeInTheDocument();
  expect(api.getBio).toHaveBeenCalledWith('player 1', 3, false);
});

test('Escape closes only the warning, not the record book behind it', async () => {
  const onClose = vi.fn();
  render(<RecordBook onClose={onClose} />);
  await userEvent.click(await screen.findByRole('switch'));
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('a book that cannot load offers another try', async () => {
  api.getRecords.mockRejectedValueOnce(new Error('500'));
  open();
  await userEvent.click(await screen.findByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Counts the 2 of 5 seasons you have watched.')).toBeInTheDocument();
});

test('the home card says how many seasons count, and is a link to the book', async () => {
  render(<RecordBookCard stamp={0} onOpen={() => {}} />);
  const link = await screen.findByRole('link', { name: /Record book/ });
  expect(link).toHaveAttribute('href', '#records');
  expect(link).toHaveTextContent('Counts 2 of 5 seasons');
});

test('the home card stays away when there are no seasons yet', async () => {
  api.getRecords.mockResolvedValue({ revealed: false, seasons: 0, total_seasons: 0, records: [] });
  const { container } = render(<RecordBookCard stamp={0} onOpen={() => {}} />);
  await vi.waitFor(() => expect(api.getRecords).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});


test('the finales tab holds the final tribal council records', async () => {
  open();
  await screen.findByRole('region', { name: 'Most individual immunity wins' });
  await userEvent.click(screen.getByRole('tab', { name: 'Finales' }));
  const record = screen.getByRole('region', { name: 'Biggest win at the final tribal council' });
  expect(within(record).getByText('S2 Two, 7 to 0')).toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Most votes against in one episode' })).not.toBeInTheDocument();
});


test('the seasons tab ranks seasons, which are plain rows with a season badge and nothing to open', async () => {
  open();
  await screen.findByRole('region', { name: 'Most individual immunity wins' });
  await userEvent.click(screen.getByRole('tab', { name: 'Seasons' }));
  const record = screen.getByRole('region', { name: 'Largest cast' });
  expect(within(record).getByText('Coral Reach')).toBeInTheDocument();
  expect(within(record).getByText('S4')).toBeInTheDocument();
  expect(within(record).getByText('21')).toBeInTheDocument();
  expect(within(record).queryByRole('button')).not.toBeInTheDocument();
});


test('the advantages tab holds the idol and advantage records', async () => {
  open();
  await screen.findByRole('region', { name: 'Most individual immunity wins' });
  await userEvent.click(screen.getByRole('tab', { name: 'Advantages' }));
  const record = screen.getByRole('region', { name: 'Most idols found' });
  expect(within(record).getByText('Finder')).toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Most seasons played' })).not.toBeInTheDocument();
});
