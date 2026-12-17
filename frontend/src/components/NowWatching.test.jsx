import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import NowWatching from './NowWatching';
import * as api from '../api';

vi.mock('../api');

const season = (number, title, extra = {}) => ({ number, title, status: 'in_progress', locked: false, ...extra });
const member = (name) => ({ person_key: name, name, image: `/img/${name}.jpg` });
const roster = (extra = {}) => ({
  episode: 8, data: 'ready', waiting: null, finished: false,
  tribes: [{ name: 'Tala', color: '#e07b39', members: ['Ann', 'Ben', 'Cy'].map(member) },
    { name: 'Moku', color: '#4ec0ce', members: ['Dee', 'Eli'].map(member) }],
  out: [member('Fay')], ...extra,
});
const coral = season(4, 'Coral Reach', { logo: '/img/logos/4.png' });
const show = (seasons = [coral], props = {}) => render(<NowWatching seasons={seasons} stamp={0} onOpen={() => {}} {...props} />);
const card = (title) => screen.getByRole('heading', { name: title }).closest('article');

beforeEach(() => api.getWhosWho.mockResolvedValue(roster()));
afterEach(() => vi.resetAllMocks());

test('one card for each season being watched, and no others', async () => {
  show([coral, season(5, 'Tide Harbor'), season(6, 'Salt Flats', { status: 'watched' })]);
  expect(await screen.findAllByRole('link', { name: 'Episode 8' })).toHaveLength(2);
  expect(screen.queryByRole('heading', { name: 'Salt Flats' })).not.toBeInTheDocument();
});

test('a card says who is left and where you are, and opens the show', async () => {
  show();
  const link = await screen.findByRole('link', { name: 'Episode 8' });
  expect(link).toHaveAttribute('href', '#watch/4');
  expect(link).toHaveAccessibleDescription('Coral Reach');
  // Logo, title and count share one line, so the card stays short
  const head = card('Coral Reach').querySelector('.show-card-head');
  expect([...head.children].map((el) => el.tagName)).toEqual(['IMG', 'H3', 'SPAN']);
  expect(head.lastElementChild).toHaveTextContent('5 left');
  expect(card('Coral Reach').querySelector('.show-note')).toBeNull();
  // The link names the episode, so the card says it once
  expect(card('Coral Reach').textContent.match(/episode 8/gi)).toHaveLength(1);
});

test('the card shows up to four faces still in, as decoration only', async () => {
  show();
  await screen.findByRole('link', { name: 'Episode 8' });
  const faces = card('Coral Reach').querySelector('.show-faces');
  expect(faces).toHaveAttribute('aria-hidden', 'true');
  const images = [...faces.querySelectorAll('img')];
  expect(images.map((i) => i.getAttribute('src'))).toEqual(['/img/Ann.jpg', '/img/Ben.jpg', '/img/Cy.jpg', '/img/Dee.jpg']);
  for (const image of images) expect(image).toHaveAttribute('width');
});

test('there is no way to finish an episode from the home screen', async () => {
  show();
  await screen.findByRole('link', { name: 'Episode 8' });
  expect(screen.queryByRole('button', { name: /Finished/ })).not.toBeInTheDocument();
});

test('a locked season says why, and its cast is never asked for', async () => {
  show([season(4, 'Coral Reach', { locked: true })]);
  expect(screen.getByText('Cast stays hidden until you mark it watched.')).toBeInTheDocument();
  expect(screen.queryByRole('link')).not.toBeInTheDocument();
  expect(api.getWhosWho).not.toHaveBeenCalled();
});

test.each([
  [roster({ data: 'missing', tribes: [], out: [] }), 'Episode data isn’t available yet', 'Open'],
  [roster({ waiting: { through: 6 } }), 'Results to come', 'Episode 8'],
  [roster({ finished: true }), 'Ready to mark watched', 'Episode 8'],
])('says where a season stands: %#', async (data, line, link) => {
  api.getWhosWho.mockResolvedValue(data);
  show();
  expect(await screen.findByText(line)).toHaveClass('show-note');
  expect(screen.getByRole('link', { name: link })).toBeInTheDocument();
});

test('results still to come keep the count beside the title', async () => {
  api.getWhosWho.mockResolvedValue(roster({ waiting: { through: 6 } }));
  show();
  await screen.findByText('Results to come');
  expect(card('Coral Reach').querySelector('.show-card-head')).toHaveTextContent('5 left');
});

test('a card that cannot load still opens', async () => {
  api.getWhosWho.mockRejectedValue(new Error('500'));
  show();
  expect(await screen.findByText('Could not load this season')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open' })).toBeInTheDocument();
});

test('a card reads its season again when told to', async () => {
  const view = show();
  await screen.findByRole('link', { name: 'Episode 8' });
  api.getWhosWho.mockResolvedValue(roster({ episode: 9 }));
  view.rerender(<NowWatching seasons={[coral]} stamp={1} onOpen={() => {}} />);
  expect(await screen.findByRole('link', { name: 'Episode 9' })).toBeInTheDocument();
});

test('following the link is reported', async () => {
  const onOpen = vi.fn();
  show([coral], { onOpen });
  await userEvent.click(await screen.findByRole('link', { name: 'Episode 8' }));
  expect(onOpen).toHaveBeenCalled();
});

test('nothing is shown when no season is being watched', () => {
  const { container } = show([season(4, 'Coral Reach', { status: 'watched' })]);
  expect(container).toBeEmptyDOMElement();
});

test('a strip along the bottom shows how many are left on each tribe', async () => {
  show();
  const strip = await screen.findByRole('img', { name: 'Left by tribe: Tala 3, Moku 2' });
  expect(strip).toHaveClass('show-tribes');
  const bars = [...strip.children];
  expect(bars.map((b) => b.style.flexGrow)).toEqual(['3', '2']);
  expect(bars.map((b) => b.style.background)).toEqual(['rgb(224, 123, 57)', 'rgb(78, 192, 206)']);
});

test.each([
  ['the season is ready to mark watched', roster({ finished: true })],
  ['there is no episode data', roster({ data: 'missing', tribes: [], out: [] })],
  ['nobody has a tribe', roster({ tribes: [{ name: null, color: null, members: ['Ann', 'Ben'].map(member) }] })],
])('there is no tribe strip when %s', async (_why, data) => {
  api.getWhosWho.mockResolvedValue(data);
  show();
  await screen.findByRole('link');
  await vi.waitFor(() => expect(screen.queryByText('Loading…')).not.toBeInTheDocument());
  expect(card('Coral Reach').querySelector('.show-tribes')).toBeNull();
});
