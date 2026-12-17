import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import ScoreTable from './ScoreTable';

const player = (name, immunity, reward, against, right, counted, left = null) => ({
  person_key: name, name, image: `/img/${name[0]}.jpg`, other_watched_seasons: [],
  immunity, reward, votes_against: against, right, counted, left_episode: left,
});
const players = [
  player('Ann', 0, 2, 1, 3, 4),
  player('Ben', 1, 0, 5, 0, 1, 2),
  player('Cy', 2, 0, 0, 1, 1),
  player('Dee', 0, 0, 3, 0, 0),
  player('Eli', 0, 1, 0, 3, 3),
  player('Fay', 3, 0, 0, 1, 2, 3),
];
const show = (props = {}) => render(
  <ScoreTable players={players} episode={4} tallied onSelect={() => {}} {...props} />);
const order = () => [...document.querySelectorAll('.score-name')].map((e) => e.textContent);
const sortBy = (name) => userEvent.click(screen.getByRole('button', { name: new RegExp(`^${name}`) }));

test('starts by immunity, then reward, then name, with the players who are out below', () => {
  show();
  expect(order()).toEqual(['Cy', 'Ann', 'Eli', 'Dee', 'Fay', 'Ben']);
});

test('each heading sorts, and players who are out stay in their own group', async () => {
  show();
  await sortBy('Reward');
  expect(order()).toEqual(['Ann', 'Eli', 'Cy', 'Dee', 'Ben', 'Fay']);
  await sortBy('Votes');
  expect(order()).toEqual(['Dee', 'Ann', 'Cy', 'Eli', 'Ben', 'Fay']);
  await sortBy('Player');
  expect(order()).toEqual(['Ann', 'Cy', 'Dee', 'Eli', 'Ben', 'Fay']);
  await sortBy('Immunity');
  expect(order()).toEqual(['Cy', 'Ann', 'Eli', 'Dee', 'Fay', 'Ben']);
});

test('right votes sort by share, then by number, with no counted tribal last', async () => {
  show();
  await sortBy('Right');
  expect(order()).toEqual(['Eli', 'Cy', 'Ann', 'Dee', 'Fay', 'Ben']);
});

test('only the sorted column says how it is sorted', async () => {
  show();
  const header = (name) => screen.getByRole('columnheader', { name: new RegExp(`^${name}`) });
  expect(header('Immunity')).toHaveAttribute('aria-sort', 'descending');
  expect(header('Reward')).not.toHaveAttribute('aria-sort');
  await sortBy('Player');
  expect(header('Player')).toHaveAttribute('aria-sort', 'ascending');
  expect(header('Immunity')).not.toHaveAttribute('aria-sort');
});

test('a row shows the four numbers, right votes as a fraction', () => {
  show();
  const row = screen.getByRole('button', { name: 'Ann' }).closest('tr');
  expect(within(row).getAllByRole('cell').map((c) => c.textContent)).toEqual(['0', '2', '1', '3/4']);
});

test('players who are out say when they left', () => {
  show();
  expect(screen.getByText('Out of the game')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ben out in Ep 2' }).closest('tr')).toHaveClass('out');
});

test('tapping a player reports them and the button', async () => {
  const onSelect = vi.fn();
  show({ onSelect });
  const button = screen.getByRole('button', { name: 'Cy' });
  await userEvent.click(button);
  expect(onSelect).toHaveBeenCalledWith(players[2], button);
});

test('every face image has a size', () => {
  show();
  for (const img of document.querySelectorAll('.score-player img')) {
    expect(img).toHaveAttribute('width');
    expect(img).toHaveAttribute('height');
  }
});

const infoButton = () => screen.getByRole('button', { name: 'What the columns mean' });

test('an info pop-up explains the columns, and why wins can all be zero', async () => {
  show();
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
  expect(infoButton()).toHaveAttribute('aria-expanded', 'false');
  await userEvent.click(infoButton());
  expect(infoButton()).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByText(/written against them/)).toBeInTheDocument();
  expect(screen.getByText('How often they voted for the person who went home: 3/4 is three right out of four. Fire challenges, rock draws and quits don’t count.')).toBeInTheDocument();
  expect(screen.getByText(/Tribe wins are on the Story tab/)).toBeInTheDocument();
  await userEvent.click(infoButton());
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
});

test('the info button is just an icon, beside the Player heading', () => {
  show();
  expect(infoButton().closest('th')).toBe(document.querySelector('thead th'));
  expect(infoButton()).toHaveTextContent('');
  expect(infoButton().querySelector('svg')).not.toBeNull();
  expect(screen.getByRole('columnheader', { name: 'Player' })).toBeInTheDocument();
});

test('Escape closes the pop-up and goes no further', async () => {
  const heard = vi.fn();
  document.addEventListener('keydown', heard);
  show();
  await userEvent.click(infoButton());
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
  expect(heard).not.toHaveBeenCalled();
  await userEvent.keyboard('{Escape}');
  expect(heard).toHaveBeenCalled();
  document.removeEventListener('keydown', heard);
});

test('Escape closes only the pop-up even after focus has left it', async () => {
  const heard = vi.fn();
  document.addEventListener('keydown', heard);
  show();
  await userEvent.click(infoButton());
  document.activeElement.blur();  // Safari never focuses a clicked button; tapping the text moves focus away too
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
  expect(heard).not.toHaveBeenCalled();
  document.removeEventListener('keydown', heard);
});

test('tapping somewhere else closes the pop-up', async () => {
  show();
  await userEvent.click(infoButton());
  await userEvent.click(screen.getByRole('table'));
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
});

test('names sit on two lines, first name then the rest', () => {
  show({ players: [player('Mary Ann Lee', 0, 0, 0, 0, 0)] });
  const button = screen.getByRole('button', { name: 'Mary Ann Lee' });
  expect(button.querySelector('.score-first').textContent).toBe('Mary');
  expect(button.querySelector('.score-rest').textContent).toBe('Ann Lee');
  expect(button.querySelector('.score-name').textContent).toBe('Mary Ann Lee');
});

test('episode one has no board yet', () => {
  show({ episode: 1, tallied: false });
  expect(screen.getByText('No scores yet. Finish episode 1 to start the board.')).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});

test('a database from before this build asks for a refresh', () => {
  show({ tallied: false });
  expect(screen.getByText(/Scores aren.t available yet\. Open settings and press Refresh data\./)).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});

test('the table is named, and the headings say they sort', () => {
  show();
  expect(screen.getByRole('table', { name: 'Scores by player' })).toBeInTheDocument();
  const headers = document.querySelectorAll('thead th');
  expect(headers).toHaveLength(5);
  for (const header of headers) {
    const button = header.querySelector('button');
    expect(button).toHaveAttribute('type', 'button');
    expect(button).toHaveAttribute('aria-description', 'Sortable');
  }
});

test('sorting is announced once', async () => {
  show();
  const announcer = document.querySelector('[aria-live="polite"]');
  expect(announcer).toHaveTextContent('');
  await sortBy('Reward');
  expect(announcer).toHaveTextContent('Sorted by Reward, 6 players.');
});

test('zeros are dimmed so the numbers that matter stand out', () => {
  show();
  const cells = (name) => within(screen.getByRole('button', { name }).closest('tr')).getAllByRole('cell');
  expect(cells('Ann').map((c) => c.classList.contains('zero'))).toEqual([true, false, false, false]);
  expect(cells('Dee').map((c) => c.classList.contains('zero'))).toEqual([true, true, false, true]);
});

test('opening a player from the keyboard closes the pop-up, so the next Escape is theirs', async () => {
  const heard = vi.fn();
  document.addEventListener('keydown', heard);
  show();
  await userEvent.click(infoButton());
  screen.getByRole('button', { name: 'Cy' }).focus();
  await userEvent.keyboard('{Enter}');
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
  heard.mockClear();
  await userEvent.keyboard('{Escape}');
  expect(heard).toHaveBeenCalled();
  document.removeEventListener('keydown', heard);
});
