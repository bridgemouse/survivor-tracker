import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import StoryList from './StoryList';

const person = (key, name) => ({ person_key: key, name, image: `/img/${key}.jpg`, other_watched_seasons: [] });
const tribe = (name, color = '#4ec0ce') => ({ name, color, text_color: '#000' });

const entries = [
  { episode: 4, items: [
    { kind: 'merge', tribe: tribe('Rakau', '#c77dff'), count: 6 },
    { kind: 'return', person: person('o', 'Ola Pym') },
  ] },
  { episode: 3, items: [
    { kind: 'swap', tribes: [
      { ...tribe('Moku'), members: [person('g', 'Gia Hart')] },
      { ...tribe('Tala', '#e07b39'), members: [person('k', 'Kit Lowe')] },
    ] },
    { kind: 'exit', person: person('p', 'Pru Quill'), how: 'voted' },
  ] },
  { episode: 2, items: [
    { kind: 'exit', person: person('m', 'Mae Nox'), how: 'medical' },
    { kind: 'exit', person: person('x', 'Xan Yew'), how: null },
    { kind: 'move', person: person('h', 'Hal Iver'), tribe: tribe('Tala', '#e07b39') },
  ] },
  { episode: 1, items: [{ kind: 'exit', person: person('i', 'Ina Joss'), how: 'quit' }] },
];

test('one heading per episode, newest first', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent))
    .toEqual(['Episode 4', 'Episode 3', 'Episode 2', 'Episode 1']);
});

test('each kind of item reads in plain words', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getByText('The merge: Rakau, 6 players')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ola Pym returned' })).toBeInTheDocument();
  expect(screen.getByText('Tribes swapped')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pru Quill voted out' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Mae Nox left the game (medical)' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ina Joss quit' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Hal Iver joined Tala' })).toBeInTheDocument();
});

test('an exit with no known reason just says left', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  expect(screen.getByRole('button', { name: 'Xan Yew left' })).toBeInTheDocument();
});

test('a swap lists the players under their new tribe', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  const swap = screen.getByText('Tribes swapped').closest('li');
  expect(within(swap).getByText('Moku')).toBeInTheDocument();
  expect(within(swap).getByRole('button', { name: 'Gia Hart' })).toBeInTheDocument();
  expect(within(swap).getByRole('button', { name: 'Kit Lowe' })).toBeInTheDocument();
});

test('a merge of one player is not pluralised', () => {
  render(<StoryList entries={[{ episode: 4, items: [{ kind: 'merge', tribe: tribe('Rakau'), count: 1 }] }]}
    episode={5} onSelect={() => {}} />);
  expect(screen.getByText('The merge: Rakau, 1 player')).toBeInTheDocument();
});

test('tapping a person reports them and the button that was tapped', async () => {
  const onSelect = vi.fn();
  render(<StoryList entries={entries} episode={5} onSelect={onSelect} />);
  const button = screen.getByRole('button', { name: 'Pru Quill voted out' });
  await userEvent.click(button);
  expect(onSelect).toHaveBeenCalledWith(entries[1].items[1].person, button);
});

test('every face image has a size', () => {
  render(<StoryList entries={entries} episode={5} onSelect={() => {}} />);
  for (const img of document.querySelectorAll('.story-person img')) {
    expect(img).toHaveAttribute('width');
    expect(img).toHaveAttribute('height');
  }
});

test('episode one says nothing has happened yet', () => {
  render(<StoryList entries={[]} episode={1} onSelect={() => {}} />);
  expect(screen.getByText('Nothing yet. Finish episode 1 to see what happened.')).toBeInTheDocument();
});

test('later episodes with no recorded events say so', () => {
  render(<StoryList entries={[]} episode={4} onSelect={() => {}} />);
  expect(screen.getByText('No challenge winners, exits or tribe changes are recorded through episode 3.')).toBeInTheDocument();
});

const win = (prize, tribes = [], people = []) => ({ kind: 'challenge', prize, tribes, people });
const one = (...items) => <StoryList entries={[{ episode: 2, items }]} episode={3} onSelect={() => {}} />;

test('a tribe win names the tribe', () => {
  render(one(win('reward', [tribe('Moku')]), win('immunity', [tribe('Moku'), tribe('Tala')])));
  expect(screen.getByText('Moku won reward')).toBeInTheDocument();
  expect(screen.getByText('Moku and Tala won immunity')).toBeInTheDocument();
});

test('one win for both prizes is one line', () => {
  render(one(win('both', [tribe('Tala')])));
  expect(screen.getByText('Tala won reward and immunity')).toBeInTheDocument();
});

test('a single player win reads as a sentence with their face', () => {
  render(one(win('immunity', [], [person('g', 'Gia Hart')])));
  expect(screen.getByRole('button', { name: 'Gia Hart won immunity' })).toBeInTheDocument();
});

test('a team win lists the players under the prize', () => {
  render(one(win('reward', [], [person('h', 'Hal Iver'), person('k', 'Kit Lowe')])));
  const group = screen.getByText('Reward won by').closest('li');
  expect(within(group).getByRole('button', { name: 'Hal Iver' })).toBeInTheDocument();
  expect(within(group).getByRole('button', { name: 'Kit Lowe' })).toBeInTheDocument();
});

test('the end of a watched season’s story says who won, and the name opens their bio', async () => {
  const onSelect = vi.fn();
  render(<StoryList entries={[{ episode: 13, items: [{ kind: 'winner', person: person('w', 'Win Ner') }] }]} episode={14} onSelect={onSelect} />);
  await userEvent.click(screen.getByRole('button', { name: 'Win Ner won Sole Survivor' }));
  expect(onSelect).toHaveBeenCalled();
});
