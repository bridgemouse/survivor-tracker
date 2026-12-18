import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import ShowScreen from './ShowScreen';
import * as api from '../api';

vi.mock('../api');

const person = (key, name, extra = {}) => ({
  person_key: key, name, age: 30, image: `/img/${key}.jpg`, other_watched_seasons: [],
  tribe: { name: 'Tala', color: '#e07b39', text_color: '#fff' }, ...extra,
});
const roster = (episode, extra = {}) => ({
  episode, data: 'ready',
  tribes: [
    { name: 'Moku', color: '#4ec0ce', text_color: '#000', members: [person('c', 'Cy Gamma', { tribe: { name: 'Moku', color: '#4ec0ce', text_color: '#000' } })] },
    { name: 'Tala', color: '#e07b39', text_color: '#fff', members: [person('a', 'Ann Alpha')] },
  ],
  out: [person('b', 'Ben Beta', { left_episode: 2 })],
  ...extra,
});
const season = { number: 4, title: 'Coral Reach' };
const STORY_ENTRIES = [
  { episode: 4, items: [
    { kind: 'merge', tribe: { name: 'Rakau', color: '#c77dff', text_color: '#10242a' }, count: 6 },
    { kind: 'return', person: person('d', 'Ola Pym') },
  ] },
  { episode: 3, items: [{ kind: 'exit', person: person('e', 'Pru Quill'), how: 'voted' }] },
];
const story = (episode, entries = STORY_ENTRIES) => ({ episode, data: 'ready', entries });
const line = (key, name, extra = {}) => ({
  ...person(key, name), immunity: 1, reward: 0, votes_against: 0, right: 2, counted: 2, left_episode: null, ...extra,
});
const scores = (episode, players = [line('a', 'Ann Alpha'), line('b', 'Ben Beta', { left_episode: 2 })]) =>
  ({ episode, data: 'ready', tallied: true, players });
const facts = { age_when_aired: 30, birthdate: null, hometown: null, career: null };

beforeEach(() => {
  api.getWhosWho.mockResolvedValue(roster(5));
  api.getStory.mockResolvedValue(story(5));
  api.getScores.mockResolvedValue(scores(5));
  api.setEpisode.mockResolvedValue({ episode: 6, season_complete: false });
  api.getBio.mockResolvedValue({ facts, bio: { available: true, more_hidden: false, sections: [] } });
});
afterEach(() => { vi.resetAllMocks(); localStorage.clear(); });

const step = (key, label, extra = {}) => ({ key, label, opened: false, locked: [], read: false, done: false, known: false, result: [], excluded: [], ...extra });
const game = (extra = {}) => ({
  episode: 5, data: 'ready', me: 1, members: [{ id: 1, name: 'Ann' }], official: true, open: true,
  steps: [step('immunity', 'Immunity Challenge', { opened: true }), step('tribal', 'Tribal Council')],
  flags: { no_reward: true, nobody_home: false, extra: [] }, votes: { immunity: {}, tribal: {} },
  history: [], totals: { 1: 0 },
  tribes: [{ key: 'a', name: 'Tala', color: '#e07b39', members: [{ person_key: 'a', name: 'Ann Alpha', image: null }] }], ...extra,
});

async function open(props = {}) {
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} {...props} />);
  await screen.findByText('Ann');
}

test('groups faces by tribe with a count, and lists who is out', async () => {
  await open();
  const tribes = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
  expect(tribes).toEqual(['Moku1 left', 'Tala1 left', 'Out of the game']);
  expect(screen.getByText('Ep 2')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ben Beta, out in episode 2' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ann Alpha, Tala' })).toBeInTheDocument();
});

test('faces show first names only', async () => {
  await open();
  expect(screen.getByText('Ann')).toBeInTheDocument();
  expect(screen.queryByText('Ann Alpha')).not.toBeInTheDocument();
});

test('says nothing about being out when nobody is', async () => {
  api.getWhosWho.mockResolvedValue(roster(1, { out: [] }));
  await open();
  expect(screen.queryByText('Out of the game')).not.toBeInTheDocument();
});

// Finishing an episode asks once more before it goes ahead.
async function finishEpisode(n) {
  await userEvent.click(await screen.findByRole('button', { name: `Finished episode ${n}` }));
  const ask = await screen.findByRole('alertdialog', { name: `Finish episode ${n}?` });
  await userEvent.click(within(ask).getByRole('button', { name: `Finish episode ${n}` }));
}

test('Finished episode N saves, then shows the next roster', async () => {
  await open();
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await finishEpisode(5);
  expect(api.setEpisode).toHaveBeenCalledWith(4, 6, false);
  expect(await screen.findByText('Episode 6')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 6' })).toBeInTheDocument();
});

test('the back arrow goes to the previous episode', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: 'Previous episode' }));
  expect(api.setEpisode).toHaveBeenCalledWith(4, 4, false);
});

test('a confirmed skip is sent with confirm', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: /Episode 5/ }));
  await userEvent.type(screen.getByLabelText('Skip ahead to episode'), '9');
  await userEvent.click(screen.getByRole('button', { name: 'Go' }));
  await userEvent.click(screen.getByRole('button', { name: 'Show episode 9' }));
  expect(api.setEpisode).toHaveBeenCalledWith(4, 9, true);
});

test('a failed save keeps the screen and says what to do', async () => {
  await open();
  api.setEpisode.mockRejectedValue(new Error('500'));
  await finishEpisode(5);
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the episode. Check your connection and try again.');
  expect(screen.getByText('Episode 5')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeEnabled();
});

test('finishing the last episode offers to mark the season watched', async () => {
  await open();
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  await finishEpisode(5);
  expect(await screen.findByText('That was the last episode.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Finished episode/ })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Mark season watched' }));
  expect(screen.getByRole('alertdialog', { name: 'Read the votes?' })).toBeInTheDocument();
});

test('confirming marks the season watched and closes', async () => {
  const onClose = vi.fn();
  const onChanged = vi.fn();
  await open({ onClose, onChanged });
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  api.setStatus.mockResolvedValue({ number: 4, status: 'watched' });
  await finishEpisode(5);
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.click(screen.getByRole('button', { name: 'Read the votes' }));
  expect(api.setStatus).toHaveBeenCalledWith(4, 'watched');
  await vi.waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(onChanged).toHaveBeenCalled();
});

test('Escape on the votes prompt cancels only the prompt', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  await finishEpisode(5);
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('missing episode data shows a notice and disables the button', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/Episode data isn.t available for this season yet/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 1' })).toBeDisabled();
});

test('incomplete episode data says so', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'incomplete', tribes: [], out: [] });
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/some players could not be matched/i)).toBeInTheDocument();
  expect(screen.getByText(/season list on the home screen/)).toBeInTheDocument();
});

test('a load failure offers a retry', async () => {
  api.getWhosWho.mockRejectedValueOnce(new Error('500'));
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/Could not load/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Ann')).toBeInTheDocument();
});

test('tapping a face opens the bio, and Escape closes only the bio', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  await userEvent.click(screen.getByRole('button', { name: 'Ann Alpha, Tala' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  expect(sheet).toBeInTheDocument();
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('dialog', { name: /bio$/ })).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
  await userEvent.keyboard('{Escape}');
  expect(onClose).toHaveBeenCalled();
});

test('the bio steps through everyone shown, out people last', async () => {
  await open();
  await userEvent.click(screen.getByRole('button', { name: 'Cy Gamma, Moku' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  await userEvent.click(within(sheet).getByRole('button', { name: 'Next castaway' }));
  await userEvent.click(within(sheet).getByRole('button', { name: 'Next castaway' }));
  expect(api.getBio).toHaveBeenLastCalledWith('b', 4, false);
});

test('every face image has a size', async () => {
  await open();
  for (const img of document.querySelectorAll('.who-face img')) {
    expect(img).toHaveAttribute('width');
    expect(img).toHaveAttribute('height');
  }
});

test('tapping outside the bio closes only the bio', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  await userEvent.click(screen.getByRole('button', { name: 'Ann Alpha, Tala' }));
  await screen.findByRole('dialog', { name: /bio$/ });
  await userEvent.click(screen.getByTestId('sheet-backdrop'));
  expect(screen.queryByRole('dialog', { name: /bio$/ })).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('tapping outside the votes prompt cancels only the prompt', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  await finishEpisode(5);
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.click(document.querySelector('.council-backdrop'));
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});


test('announces the roster politely when the episode changes', async () => {
  await open();
  const status = screen.getByRole('status');
  expect(status).toHaveTextContent('Showing episode 5. 2 players left, 1 out.');
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await finishEpisode(5);
  await screen.findByText('Episode 6');
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 6. 2 players left, 0 out.');
});

test('a roster reload that fails after a save does not claim the save failed', async () => {
  await open();
  api.getWhosWho.mockRejectedValueOnce(new Error('500'));
  await finishEpisode(5);
  expect(await screen.findByText(/Could not load/)).toBeInTheDocument();
  expect(screen.queryByText(/Could not save/)).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeDisabled();
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Episode 6')).toBeInTheDocument();
  expect(api.setEpisode).toHaveBeenCalledTimes(1);
});

test('an episode that is not available is named as such', async () => {
  await open();
  api.setEpisode.mockRejectedValue(new Error('422 Unprocessable Entity'));
  await finishEpisode(5);
  expect(await screen.findByRole('alert')).toHaveTextContent('That episode isn’t available yet. Check the number, or update the season in settings.');
});

test('the Cast tab is open first', async () => {
  await open();
  expect(screen.getByRole('tab', { name: 'Cast' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveAttribute('aria-selected', 'false');
});

test('the Story tab lists the finished episodes instead of the cast', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('heading', { name: 'Episode 4' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pru Quill voted out' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ann Alpha, Tala' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('tab', { name: 'Cast' }));
  expect(screen.getByRole('button', { name: 'Ann Alpha, Tala' })).toBeInTheDocument();
});

test('arrow keys move between the tabs', async () => {
  await open();
  screen.getByRole('tab', { name: 'Cast' }).focus();
  await userEvent.keyboard('{ArrowRight}');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveFocus();
  await userEvent.keyboard('{ArrowLeft}');
  expect(screen.getByRole('tab', { name: 'Cast' })).toHaveFocus();
});

test('a face in the story opens the bio without previous and next', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  await userEvent.click(screen.getByRole('button', { name: 'Pru Quill voted out' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  expect(api.getBio).toHaveBeenLastCalledWith('e', 4, false);
  expect(within(sheet).queryByRole('button', { name: 'Next castaway' })).not.toBeInTheDocument();
  expect(within(sheet).queryByRole('button', { name: 'Previous castaway' })).not.toBeInTheDocument();
});

test('finishing an episode on the Story tab reloads the story', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  api.getWhosWho.mockResolvedValue(roster(6));
  api.getStory.mockResolvedValue(story(6, [
    { episode: 5, items: [{ kind: 'exit', person: person('f', 'Rex Sloan'), how: 'quit' }] }, ...STORY_ENTRIES]));
  await finishEpisode(5);
  expect(await screen.findByRole('heading', { name: 'Episode 5' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Rex Sloan quit' })).toBeInTheDocument();
});

test('a story that fails to load says so on the Story tab', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  api.getStory.mockRejectedValueOnce(new Error('500'));
  await finishEpisode(5);
  expect(await screen.findByText('Could not load the story.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeDisabled();
});

test('the live region describes the story on the Story tab', async () => {
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 5. 2 episodes in the story.');
});

test('missing episode data shows the same notice on the Story tab', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  api.getStory.mockResolvedValue({ episode: 1, data: 'missing', entries: [] });
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('tab', { name: 'Story' }));
  expect(screen.getByText(/Episode data isn.t available for this season yet/)).toBeInTheDocument();
});

test('if the cast and the story disagree on the episode, both are fetched again', async () => {
  api.getStory.mockReset();
  api.getStory.mockResolvedValueOnce(story(6)).mockResolvedValue(story(5));
  await open();
  expect(api.getWhosWho).toHaveBeenCalledTimes(2);
  expect(api.getStory).toHaveBeenCalledTimes(2);
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 5. 2 episodes in the story.');
});

const toScores = () => userEvent.click(screen.getByRole('tab', { name: 'Scores' }));

test('the Scores tab shows the board instead of the cast', async () => {
  await open();
  await toScores();
  expect(screen.getByRole('table')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Ann Alpha' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Ann Alpha, Tala' })).not.toBeInTheDocument();
});

test('arrow keys go round all the tabs, and Home and End jump', async () => {
  api.getGame.mockResolvedValue(game());
  await open();
  const tab = (name) => screen.getByRole('tab', { name });
  tab('Cast').focus();
  await userEvent.keyboard('{ArrowLeft}');
  expect(tab('Picks')).toHaveFocus();
  await userEvent.keyboard('{ArrowRight}');
  expect(tab('Cast')).toHaveFocus();
  await userEvent.keyboard('{End}');
  expect(tab('Picks')).toHaveAttribute('aria-selected', 'true');
  await userEvent.keyboard('{Home}');
  expect(tab('Cast')).toHaveAttribute('aria-selected', 'true');
});

test('a player on the board opens the bio without previous and next', async () => {
  await open();
  await toScores();
  await userEvent.click(screen.getByRole('button', { name: 'Ann Alpha' }));
  const sheet = await screen.findByRole('dialog', { name: /bio$/ });
  expect(api.getBio).toHaveBeenLastCalledWith('a', 4, false);
  expect(within(sheet).queryByRole('button', { name: 'Next castaway' })).not.toBeInTheDocument();
});

test('finishing an episode on the Scores tab reloads the board', async () => {
  await open();
  await toScores();
  api.getWhosWho.mockResolvedValue(roster(6));
  api.getStory.mockResolvedValue(story(6));
  api.getScores.mockResolvedValue(scores(6, [line('c', 'Cy Gamma')]));
  await finishEpisode(5);
  expect(await screen.findByRole('button', { name: 'Cy Gamma' })).toBeInTheDocument();
});

test('a board that fails to load says so on the Scores tab', async () => {
  await open();
  await toScores();
  api.getScores.mockRejectedValueOnce(new Error('500'));
  await finishEpisode(5);
  expect(await screen.findByText('Could not load the scores.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeDisabled();
});

test('the live region describes the board on the Scores tab', async () => {
  await open();
  await toScores();
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 5. Scores for 2 players.');
});

test('if the board is from another episode, everything is fetched again', async () => {
  api.getScores.mockReset();
  api.getScores.mockResolvedValueOnce(scores(4)).mockResolvedValue(scores(5));
  await open();
  expect(api.getWhosWho).toHaveBeenCalledTimes(2);
  expect(api.getScores).toHaveBeenCalledTimes(2);
});

test('Escape on the column pop-up does not close the dialog', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  await toScores();
  await userEvent.click(screen.getByRole('button', { name: 'What the columns mean' }));
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByText(/written against them/)).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test.each([
  [6, 4, 'Episode 5 results aren’t in yet. Showing through episode 4.'],
  [7, 4, 'Episodes 5 to 6 results aren’t in yet. Showing through episode 4.'],
])('says which results have not arrived when you are ahead of the data', async (episode, through, text) => {
  api.getWhosWho.mockResolvedValue(roster(episode, { waiting: { through }, finished: false }));
  api.getStory.mockResolvedValue({ ...story(episode), waiting: { through } });
  api.getScores.mockResolvedValue({ ...scores(episode), waiting: { through } });
  await open();
  expect(screen.getByText(text)).toBeInTheDocument();
  expect(screen.getByText(`Shows everything through episode ${through}`)).toBeInTheDocument();
  await toScores();
  expect(screen.getByText(text)).toBeInTheDocument();
});

test('a season that finished while you were ahead offers to mark it watched straight away', async () => {
  api.getWhosWho.mockResolvedValue(roster(5, { finished: true }));
  await open();
  expect(screen.getByRole('button', { name: 'Mark season watched' })).toBeInTheDocument();
});

test('an empty story ahead of the data only speaks for the results it has', async () => {
  api.getWhosWho.mockResolvedValue(roster(6, { waiting: { through: 4 } }));
  api.getStory.mockResolvedValue({ ...story(6, []), waiting: { through: 4 } });
  api.getScores.mockResolvedValue(scores(6));
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByText(/recorded through episode 4\./)).toBeInTheDocument();
});

test('the live region also says which results are missing', async () => {
  api.getWhosWho.mockResolvedValue(roster(6, { waiting: { through: 4 } }));
  api.getStory.mockResolvedValue(story(6));
  api.getScores.mockResolvedValue(scores(6));
  await open();
  expect(screen.getByRole('status')).toHaveTextContent('Episode 5 results aren’t in yet.');
});

test('it is a full screen named after the show, with a way back', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  expect(screen.getByRole('dialog', { name: 'Coral Reach' })).toHaveClass('show');
  await userEvent.click(screen.getByRole('button', { name: 'Back to home' }));
  expect(onClose).toHaveBeenCalled();
});

test('the tabs sit at the bottom, under the Finished button', async () => {
  await open();
  const tabs = screen.getByRole('tablist');
  const finished = screen.getByRole('button', { name: 'Finished episode 5' });
  expect(finished.compareDocumentPosition(tabs) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  for (const tab of screen.getAllByRole('tab')) expect(tab.querySelector('svg')).not.toBeNull();
});

test('the last tab used is where it opens next time', async () => {
  const first = render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  await screen.findByText('Ann');
  await userEvent.click(screen.getByRole('tab', { name: 'Scores' }));
  first.unmount();
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByRole('table')).toBeInTheDocument();
  expect(screen.getByRole('tab', { name: 'Scores' })).toHaveAttribute('aria-selected', 'true');
});

test('a browser that refuses to store anything still works', async () => {
  const get = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new Error('denied'); });
  const set = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('denied'); });
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Story' }));
  expect(screen.getByRole('tab', { name: 'Story' })).toHaveAttribute('aria-selected', 'true');
  get.mockRestore();
  set.mockRestore();
});

test('the Picks tab holds the voting, and the episode can still be finished from it', async () => {
  api.getGame.mockResolvedValue(game());
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Picks' }));
  expect(await screen.findByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
  expect(api.getGame).toHaveBeenCalledWith(4);
  expect(screen.getByRole('tab', { name: 'Picks' })).toHaveAttribute('aria-selected', 'true');
  expect(localStorage.getItem('survivor.tab')).toBe('picks');
});

test('finishing an episode on the Picks tab reads the votes again for the next one', async () => {
  const read = (key, label) => step(key, label, { opened: true, read: true, locked: [1] });
  api.getGame.mockResolvedValue(game({
    steps: [read('immunity', 'Immunity Challenge'), read('tribal', 'Tribal Council')],
    votes: { immunity: { 1: { kind: 'tribe', key: 'a', label: 'Tala' } }, tribal: { 1: { kind: 'person', key: 'a', label: 'Ann Alpha' } } },
  }));
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Picks' }));
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  api.getGame.mockResolvedValue(game({ episode: 6 }));
  await finishEpisode(5);
  expect(await screen.findByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
  expect(screen.getByText('Episode 6')).toBeInTheDocument();
});

test('the Picks tab says when the season has no episode data', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  render(<ShowScreen season={season} onClose={() => {}} onChanged={() => {}} />);
  await userEvent.click(await screen.findByRole('tab', { name: 'Picks' }));
  expect(screen.getByText('Episode data isn’t available for this season yet. Open settings and press Refresh data.')).toBeInTheDocument();
  expect(api.getGame).not.toHaveBeenCalled();
});

const review = (episode, extra = {}) => roster(episode, { review: true, end: 7, played: true, finished: false, ...extra });

test('a watched season opens at the end of its finale with nothing to finish', async () => {
  api.getWhosWho.mockResolvedValue(review(7));
  api.getStory.mockResolvedValue(story(7));
  api.getScores.mockResolvedValue(scores(7));
  await open();
  expect(api.getWhosWho).toHaveBeenCalledWith(4, null);
  expect(screen.queryByRole('button', { name: /Finished episode/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Mark season watched/ })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Next episode' })).toBeDisabled();
});

test('stepping through a watched season reads that episode and never moves the household', async () => {
  api.getWhosWho.mockImplementation((n, episode) => Promise.resolve(review(episode ?? 7)));
  api.getStory.mockImplementation((n, episode) => Promise.resolve(story(episode ?? 7)));
  api.getScores.mockImplementation((n, episode) => Promise.resolve(scores(episode ?? 7)));
  await open();
  await userEvent.click(screen.getByRole('button', { name: 'Previous episode' }));
  expect(await screen.findByText('Episode 6')).toBeInTheDocument();
  expect(api.getWhosWho).toHaveBeenLastCalledWith(4, 6);
  expect(api.getStory).toHaveBeenLastCalledWith(4, 6);
  expect(api.setEpisode).not.toHaveBeenCalled();
});

test('the Picks tab is there only where games were played', async () => {
  api.getWhosWho.mockResolvedValue(review(7, { played: false }));
  await open();
  expect(screen.queryByRole('tab', { name: 'Picks' })).not.toBeInTheDocument();
  expect(screen.getAllByRole('tab')).toHaveLength(3);
});

test('a saved Picks tab falls back to the cast where no games were played', async () => {
  localStorage.setItem('survivor.tab', 'picks');
  api.getWhosWho.mockResolvedValue(review(7, { played: false }));
  await open();
  expect(screen.getByRole('tab', { name: 'Cast' })).toHaveAttribute('aria-selected', 'true');
  expect(screen.getByRole('button', { name: /Ann Alpha/ })).toBeInTheDocument();
});

test('the Picks tab of a watched season shows the score and what was played, with nothing to vote on', async () => {
  api.getWhosWho.mockResolvedValue(review(7));
  api.getGame.mockResolvedValue({
    review: true, data: 'ready', me: 1, members: [{ id: 1, name: 'Ann' }], tribes: [], open: false, steps: [], flags: {}, votes: {},
    totals: { 1: 2 }, kinds: {},
    history: [{ episode: 2, source: 'official', can_tap: false, steps: ['immunity'], reward: [], immunity: ['Tala'], exits: [], winner: null,
      points: { 1: 2 }, votes: { 1: { immunity: { label: 'Tala', right: true } } } }],
  });
  await open();
  await userEvent.click(screen.getByRole('tab', { name: 'Picks' }));
  expect(await screen.findByRole('heading', { name: 'Episode 2' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Lock in my vote' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Finished episode/ })).not.toBeInTheDocument();
});

test('a finished season is read to its result, not to an episode after the last', async () => {
  api.getWhosWho.mockResolvedValue(review(14, { end: 14, over: true }));
  api.getStory.mockResolvedValue(story(14));
  api.getScores.mockResolvedValue(scores(14));
  await open();
  expect(screen.getByText('The result')).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('Showing the whole season, through the result.');
  expect(screen.queryByText('Episode 14')).not.toBeInTheDocument();
});

test('someone out, an Outcast, then out again says so on their tile', async () => {
  api.getWhosWho.mockResolvedValue(roster(9, { out: [
    person('b', 'Ben Beta', { left_episode: 7, outcast_from: 2, outcast_until: 7 }),
    person('d', 'Dee Delta', { left_episode: 13, outcast_from: 4, outcast_until: 7 }),
    person('x', 'Xan Yew', { left_episode: 5 }),
  ] }));
  await open();
  const ben = screen.getByRole('button', { name: 'Ben Beta, out in episode 7, an Outcast from episode 2 until episode 7' });
  expect(within(ben).getByText('Ep 7')).toBeInTheDocument();
  expect(within(ben).getByText('Outcast Ep 2 to 7')).toBeInTheDocument();
  const dee = screen.getByRole('button', { name: /Dee Delta, out in episode 13/ });
  expect(within(dee).getByText('Outcast Ep 4 to 7')).toBeInTheDocument();
  expect(within(screen.getByRole('button', { name: 'Xan Yew, out in episode 5' })).queryByText(/Outcast/)).not.toBeInTheDocument();
});
