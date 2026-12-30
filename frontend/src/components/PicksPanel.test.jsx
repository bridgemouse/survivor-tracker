import { act, cleanup, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import PicksPanel from './PicksPanel';
import * as api from '../api';

vi.mock('../api');

const player = (key, name) => ({ person_key: key, name, image: null });
const tribes = [
  { key: 'b', name: 'Moku', color: '#4ec0ce', members: [player('cy', 'Cy Gamma'), player('dee', 'Dee Delta')] },
  { key: 'a', name: 'Tala', color: '#e07b39', members: [player('ann', 'Ann Alpha'), player('ben', 'Ben Beta')] },
];
const step = (key, label, extra = {}) => ({ key, label, opened: false, locked: [], read: false, done: false, known: false, result: [], excluded: [], ...extra });
const IMMUNITY = 'Immunity Challenge';
const COUNCIL = 'Tribal Council';
const mine = (key, label) => ({ kind: 'tribe', key, label });
const them = (key, label) => ({ kind: 'person', key, label });
const game = (extra = {}) => ({
  episode: 8, data: 'ready', me: 1, members: [{ id: 1, name: 'Ann' }, { id: 2, name: 'Sam' }], tribes, open: true,
  steps: [step('immunity', IMMUNITY, { opened: true }), step('tribal', COUNCIL)],
  flags: { no_reward: true, nobody_home: false, extra: [] },
  votes: { immunity: {}, tribal: {} }, official: true, history: [], totals: { 1: 0, 2: 0 }, ...extra,
});
// Immunity locked by me, the other still sealed
const waiting = () => game({
  steps: [step('immunity', IMMUNITY, { opened: true, locked: [1] }), step('tribal', COUNCIL)],
  votes: { immunity: { 1: mine('b', 'Moku') }, tribal: {} },
});
// Immunity read by both, the Tribal Council not opened yet
const read = (extra = {}) => game({
  steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true }), step('tribal', COUNCIL)],
  votes: { immunity: { 1: mine('b', 'Moku'), 2: mine('a', 'Tala') }, tribal: {} }, ...extra,
});
const council = () => game({
  steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, done: true, result: ['Tala'] }), step('tribal', COUNCIL, { opened: true })],
  votes: { immunity: { 1: mine('b', 'Moku'), 2: mine('a', 'Tala') }, tribal: {} },
});

const show = (props = {}) => {
  const onMoved = vi.fn();
  const view = render(<PicksPanel season={4} episode={8} finish={<button className="finish">Finished episode 8</button>} onMoved={onMoved} {...props} />);
  return { ...view, onMoved };
};
const press = (name) => userEvent.click(screen.getByRole('button', { name }));
const region = (name) => screen.getByRole('region', { name });

beforeEach(() => { api.getGame.mockResolvedValue(game()); });
afterEach(() => { vi.resetAllMocks(); vi.useRealTimers(); });

test('only the Immunity Challenge is open at first, and the Tribal Council waits', async () => {
  show();
  expect(await screen.findByRole('heading', { name: 'Who wins immunity?' })).toBeInTheDocument();
  const steps = screen.getByRole('list', { name: 'Steps' });
  expect(within(steps).getByText(IMMUNITY)).toBeInTheDocument();
  expect(within(steps).getByText(COUNCIL)).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Who goes home?' })).not.toBeInTheDocument();
});

test('a tribe is chosen for immunity and the vote is locked in on its own', async () => {
  api.putVote.mockResolvedValue(waiting());
  show();
  const lock = await screen.findByRole('button', { name: 'Lock in my vote' });
  expect(lock).toBeDisabled();
  await press('Moku');
  expect(within(screen.getByRole('group', { name: 'Your vote' })).getByText('Moku')).toBeInTheDocument();
  await userEvent.click(lock);
  expect(api.putVote).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity', choice: { tribe: 'b' } });
  expect(await screen.findByText('In the urn until Sam locks.')).toBeInTheDocument();
});

test('one player can have won immunity instead of a tribe', async () => {
  api.putVote.mockResolvedValue(waiting());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('One player won instead');
  await userEvent.click(within(region('Who wins immunity?')).getByRole('button', { name: 'Ann Alpha, Tala' }));
  await press('Lock in my vote');
  expect(api.putVote).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity', choice: { person: 'ann' } });
});

test('with one tribe left, immunity is a player with no switch to make', async () => {
  api.getGame.mockResolvedValue(game({ tribes: [tribes[0]] }));
  show();
  const immunity = await screen.findByRole('region', { name: 'Who wins immunity?' });
  expect(within(immunity).getByRole('button', { name: 'Cy Gamma, Moku' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /won instead/ })).not.toBeInTheDocument();
});

test('a locked step waits for the other vote, and can still be changed', async () => {
  api.getGame.mockResolvedValue(waiting());
  show();
  expect(await screen.findByRole('status')).toHaveTextContent('Your vote is locked in.');
  await userEvent.click(screen.getByRole('button', { name: 'Change my vote' }));
  expect(screen.getByRole('button', { name: 'Moku' })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: 'Lock in my vote' })).toBeEnabled();
});

test('once both have locked, the step is read out and can be finished', async () => {
  api.getGame.mockResolvedValue(read());
  show();
  const section = (await screen.findByRole('heading', { name: IMMUNITY, level: 3 })).closest('section');
  expect(within(section).getByText('Tala')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finish Immunity Challenge' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Next:/ })).not.toBeInTheDocument();
});

test('a step whose result is in the data is finished with one more question, and the next step opens', async () => {
  api.getGame.mockResolvedValue(read({ steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, known: true }), step('tribal', COUNCIL)] }));
  api.putFinishStep.mockResolvedValue(council());
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
  expect(await screen.findByRole('heading', { name: 'Finish Immunity Challenge?' })).toBeInTheDocument();
  expect(screen.getByText(/The result comes from the data/)).toBeInTheDocument();
  expect(api.putFinishStep).not.toHaveBeenCalled();  // nothing is saved until it is confirmed
  await press('Yes, finish Immunity Challenge');
  expect(api.putFinishStep).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity' });
  expect(await screen.findByRole('heading', { name: 'Who goes home?' })).toBeInTheDocument();
});

test('a step with no result in the data asks what happened, then confirms it', async () => {
  api.getGame.mockResolvedValue(read());
  api.putFinishStep.mockResolvedValue(council());
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
  expect(await screen.findByRole('heading', { name: 'Who won immunity?' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
  await userEvent.click(screen.getByRole('button', { name: 'Tala' }));
  await press('Continue');
  expect(screen.getByText(/Immunity: Tala/)).toBeInTheDocument();
  expect(api.putFinishStep).not.toHaveBeenCalled();
  await press('Yes, finish Immunity Challenge');
  expect(api.putFinishStep).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity', tribes: ['a'], people: [] });
});

test('going back from finishing a step leaves it unfinished', async () => {
  api.getGame.mockResolvedValue(read());
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
  await press('Go back');
  expect(screen.getByRole('button', { name: 'Finish Immunity Challenge' })).toBeInTheDocument();
  expect(api.putFinishStep).not.toHaveBeenCalled();
});

test('who went home is asked among the players still in, and may be several', async () => {
  const at = game({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, done: true, result: ['Tala'] }),
      step('tribal', COUNCIL, { opened: true, locked: [1, 2], read: true })],
    votes: { immunity: { 1: mine('b', 'Moku'), 2: mine('a', 'Tala') }, tribal: { 1: them('cy', 'Cy Gamma'), 2: them('cy', 'Cy Gamma') } },
  });
  api.getGame.mockResolvedValue(at);
  api.putFinishStep.mockResolvedValue(at);
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Finish Tribal Council' }));
  await press('Cy Gamma, Moku');
  await press('Continue');
  await press('Yes, finish Tribal Council');
  expect(api.putFinishStep).toHaveBeenCalledWith(4, { episode: 8, step: 'tribal', tribes: [], people: ['cy'] });
});

test('so far this episode lists what each finished step settled', async () => {
  api.getGame.mockResolvedValue(council());
  show();
  const recap = await screen.findByRole('region', { name: 'So far this episode' });
  expect(within(recap).getByText(/Tala won immunity\./)).toBeInTheDocument();
  expect(within(recap).getByText('You: Moku, Sam: Tala')).toBeInTheDocument();
});

test('players who are gone, immune or saved are not offered at the next step', async () => {
  const next = game({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, done: true, result: ['Ann Alpha'] }),
      step('tribal', COUNCIL, { opened: true, excluded: ['ann', 'cy'] })],
    votes: { immunity: { 1: them('ann', 'Ann Alpha'), 2: them('ann', 'Ann Alpha') }, tribal: {} },
  });
  api.getGame.mockResolvedValue(next);
  show();
  await screen.findByRole('heading', { name: 'Who goes home?' });
  expect(screen.queryByRole('button', { name: /Ann Alpha/ })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Cy Gamma/ })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: /Ben Beta/ })).toBeInTheDocument();
});

test('the Tribal Council is a vote for a player', async () => {
  api.getGame.mockResolvedValue(council());
  api.putVote.mockResolvedValue(council());
  show();
  await screen.findByRole('heading', { name: 'Who goes home?' });
  expect(screen.queryByRole('button', { name: /won instead/ })).not.toBeInTheDocument();
  await press('Ben Beta, Tala');
  await press('Lock in my vote');
  expect(api.putVote).toHaveBeenCalledWith(4, { episode: 8, step: 'tribal', choice: { person: 'ben' } });
});

test('when every step is finished the episode can be finished', async () => {
  const all = game({
    steps: [step('immunity', IMMUNITY, { opened: true, read: true, done: true, locked: [1, 2] }), step('tribal', COUNCIL, { opened: true, read: true, done: true, locked: [1, 2], result: ['Cy Gamma'] })],
    votes: { immunity: { 1: mine('b', 'Moku'), 2: mine('a', 'Tala') }, tribal: { 1: them('ben', 'Ben Beta'), 2: them('cy', 'Cy Gamma') } },
  });
  api.getGame.mockResolvedValue(all);
  show();
  expect(await screen.findByRole('button', { name: 'Finished episode 8' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /^Next:/ })).not.toBeInTheDocument();
  expect(screen.getByText(/Cy Gamma went home\./)).toBeInTheDocument();
});

test('a refused vote says why and reads the game again', async () => {
  api.putVote.mockRejectedValue(Object.assign(new Error('409'), { code: 'frozen' }));
  api.getGame.mockResolvedValueOnce(game());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Moku');
  await press('Lock in my vote');
  expect(await screen.findByRole('alert')).toHaveTextContent('Both votes are in, so yours can’t change.');
  expect(api.getGame).toHaveBeenCalledTimes(2);
});

const rewardFirst = () => game({
  steps: [step('reward', 'Reward Challenge', { opened: true }), step('immunity', IMMUNITY), step('tribal', COUNCIL)],
  flags: { no_reward: false, nobody_home: false, extra: [] }, votes: { reward: {}, immunity: {}, tribal: {} },
});

test('the Reward Challenge is the first step, and is voted on like the others', async () => {
  api.getGame.mockResolvedValue(rewardFirst());
  api.putVote.mockResolvedValue(rewardFirst());
  show();
  expect(await screen.findByRole('heading', { name: 'Who wins the reward?' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Who wins immunity?' })).not.toBeInTheDocument();
  expect(within(screen.getByRole('list', { name: 'Steps' })).getAllByRole('listitem')[0]).toHaveTextContent('Reward Challenge');
  await press('Moku');
  await press('Lock in my vote');
  expect(api.putVote).toHaveBeenCalledWith(4, { episode: 8, step: 'reward', choice: { tribe: 'b' } });
});

test('there being no reward challenge skips to the Immunity Challenge, and can be undone', async () => {
  api.getGame.mockResolvedValue(rewardFirst());
  api.putSteps.mockResolvedValueOnce(game({ flags: { no_reward: true, nobody_home: false, extra: [] } }))
    .mockResolvedValueOnce(rewardFirst());
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'There was no reward challenge' }));
  expect(api.putSteps).toHaveBeenLastCalledWith(4, { episode: 8, no_reward: true });
  expect(await screen.findByRole('heading', { name: 'Who wins immunity?' })).toBeInTheDocument();
  await press('There was a reward challenge');
  expect(api.putSteps).toHaveBeenLastCalledWith(4, { episode: 8, no_reward: false });
  expect(await screen.findByRole('heading', { name: 'Who wins the reward?' })).toBeInTheDocument();
});

test('the curveball sheet has no reward switch of its own', async () => {
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  const sheet = screen.getByRole('dialog', { name: 'Change the steps' });
  expect(within(sheet).queryByRole('button', { name: /reward/ })).not.toBeInTheDocument();
  for (const name of ['Add an Immunity Challenge', 'Add a Tribal Council', 'Add Fire-making', 'Add Final Tribal Council']) {
    expect(within(sheet).getByRole('button', { name })).toBeInTheDocument();
  }
  expect(within(sheet).queryByRole('button', { name: 'Remove the last step' })).not.toBeInTheDocument();
});

test('the other curveballs are switches too, and Escape closes only the sheet', async () => {
  api.putSteps.mockResolvedValue(game());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  await press('Nobody went home');
  expect(api.putSteps).toHaveBeenLastCalledWith(4, { episode: 8, nobody_home: true });
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('dialog', { name: 'Change the steps' })).not.toBeInTheDocument();
});

test('the sheet can switch immunity to one player', async () => {
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  await press('One player won immunity, not a tribe');
  expect(screen.queryByRole('dialog', { name: 'Change the steps' })).not.toBeInTheDocument();
  expect(within(region('Who wins immunity?')).getByRole('button', { name: 'Ann Alpha, Tala' })).toBeInTheDocument();
});

const called = (label, right) => ({ label, right });
const scored = game({
  episode: 9, totals: { 1: 4, 2: 3 },
  history: [
    { episode: 8, source: 'tapped', can_tap: true, tribes, steps: ['reward', 'immunity', 'tribal'], reward: ['Moku'], immunity: ['Moku'],
      exits: [], points: { 1: 2, 2: 1 },
      votes: { 1: { reward: called('Moku', true), immunity: called('Moku', true), tribal: called('Ben Beta', false) },
        2: { reward: called('Tala', false), immunity: called('Moku', true), tribal: called('Cy Gamma', false) } } },
    { episode: 7, source: 'official', can_tap: false, steps: ['immunity', 'tribal'], reward: [], immunity: ['Tala'], exits: ['Eli Eps'],
      points: { 2: 2 }, votes: { 2: { immunity: called('Tala', true), tribal: called('Eli Eps', true) } } },
    { episode: 6, source: null, can_tap: true, tribes, steps: ['immunity', 'tribal'], reward: [], immunity: [], exits: [], points: {},
      votes: { 1: { immunity: called('Moku', null), tribal: called('Ben Beta', null) } } },
  ],
});

test('the score lights a torch per episode and lists each vote', async () => {
  api.getGame.mockResolvedValue(scored);
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  const tally = screen.getByRole('table', { name: 'Season score' });
  const rows = within(tally).getAllByRole('row').slice(0, 2);
  expect(rows[0]).toHaveTextContent('You');  // the leader first
  expect(within(rows[0]).getByRole('img', { name: 'Episode 8: 2 right' })).toBeInTheDocument();
  expect(within(rows[0]).getByRole('img', { name: 'Episode 7: no vote' })).toBeInTheDocument();
  expect(within(rows[1]).getByRole('img', { name: 'Episode 7: 2 right' })).toBeInTheDocument();
  expect(screen.getByText('Moku won the reward. Moku won immunity. Nobody went home.')).toBeInTheDocument();
  expect(screen.getByText('Tapped in by your household')).toBeInTheDocument();
  expect(screen.getByText('Tala won immunity. Eli Eps went home.')).toBeInTheDocument();
  expect(screen.getByText('Waiting for results.')).toBeInTheDocument();
  expect(screen.getAllByRole('columnheader', { name: 'Reward' })).toHaveLength(1);
});

test('an earlier episode without results can be typed in from the score', async () => {
  api.getGame.mockResolvedValue(scored);
  api.putResult.mockResolvedValue(scored);
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  await press('Tap in episode 6');
  await userEvent.click(within(region('Who won immunity?')).getByRole('button', { name: 'Tala' }));
  await press('Nobody went home');
  await press('Save episode 6');
  expect(api.putResult).toHaveBeenCalledWith(4, {
    episode: 6, tribes: ['a'], people: [], exits: [], reward_tribes: [], reward_people: [],
  });
});

test('the last episode’s points are pointed out before the next vote', async () => {
  api.getGame.mockResolvedValue({ ...scored, open: true });
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Episode 8: you got 2 right. See the score' }));
  expect(screen.getByRole('table', { name: 'Season score' })).toBeInTheDocument();
});

test('typing in an earlier episode is dropped if the official results arrive meanwhile', async () => {
  api.getGame.mockResolvedValue(scored);
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  await press('Tap in episode 6');
  expect(screen.getByRole('button', { name: 'Save episode 6' })).toBeInTheDocument();
  const official = { ...scored, history: scored.history.map((e) => (e.episode === 6 ? { ...e, source: 'official', can_tap: false, tribes: undefined } : e)) };
  api.getGame.mockResolvedValue(official);
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  expect(screen.queryByRole('button', { name: 'Save episode 6' })).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
});

test('a choice that is no longer offered is dropped from the form', async () => {
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('One player won instead');
  await userEvent.click(within(region('Who wins immunity?')).getByRole('button', { name: 'Ben Beta, Tala' }));
  expect(within(screen.getByRole('group', { name: 'Your vote' })).getByText('Ben')).toBeInTheDocument();
  api.getGame.mockResolvedValue(game({ tribes: [tribes[0], { ...tribes[1], members: [tribes[1].members[0]] }] }));
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  expect(within(screen.getByRole('group', { name: 'Your vote' })).queryByText('Ben')).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Lock in my vote' })).toBeDisabled();
});

test('the other vote is looked for while playing', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  api.getGame.mockResolvedValue(waiting());
  show();
  await screen.findByText('In the urn until Sam locks.');
  api.getGame.mockResolvedValue(read());
  await act(async () => { await vi.advanceTimersByTimeAsync(5100); });
  expect(screen.getByRole('button', { name: 'Finish Immunity Challenge' })).toBeInTheDocument();
});

test('a hidden tab does not keep asking', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  api.getGame.mockResolvedValue(waiting());
  show();
  await screen.findByText('In the urn until Sam locks.');
  const asked = api.getGame.mock.calls.length;
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden');
  await act(async () => { await vi.advanceTimersByTimeAsync(12000); });
  expect(api.getGame).toHaveBeenCalledTimes(asked);
  vi.restoreAllMocks();
});

test('it is read again when the episode moves on', async () => {
  const { rerender } = show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  rerender(<PicksPanel season={4} episode={9} finish={null} onMoved={() => {}} />);
  expect(api.getGame).toHaveBeenCalledTimes(2);
});

test('a game that cannot load offers another try', async () => {
  api.getGame.mockRejectedValueOnce(new Error('500'));
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Try again' }));
  expect(await screen.findByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
});

test('a closed episode shows only what has been read', async () => {
  api.getGame.mockResolvedValue(game({ open: false }));
  show();
  expect(await screen.findByText('Voting is closed for this episode.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Lock in my vote' })).not.toBeInTheDocument();
});

test('changing a vote for one player starts with the players, so it can be locked again', async () => {
  const person = game({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1] }), step('tribal', COUNCIL)],
    votes: { immunity: { 1: them('ann', 'Ann Alpha') }, tribal: {} },
  });
  api.getGame.mockResolvedValue(person);
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Change my vote' }));
  expect(screen.getByRole('button', { name: 'Ann Alpha, Tala' })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: 'Lock in my vote' })).toBeEnabled();
});

test('the episode can be finished while waiting for the other vote, or before voting', async () => {
  api.getGame.mockResolvedValue(waiting());
  show();
  expect(await screen.findByRole('button', { name: 'Finished episode 8' })).toBeInTheDocument();
  api.getGame.mockResolvedValue(game());
  await act(async () => { window.dispatchEvent(new Event('focus')); });
  expect(await screen.findByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 8' })).toBeInTheDocument();
});

test('a refused repeat of the same player at the second council says so', async () => {
  api.getGame.mockResolvedValue(council());
  api.putVote.mockRejectedValue(Object.assign(new Error('409'), { code: 'same_person' }));
  show();
  await screen.findByRole('heading', { name: 'Who goes home?' });
  await press('Ben Beta, Tala');
  await press('Lock in my vote');
  expect(await screen.findByRole('alert')).toHaveTextContent('You already chose them at the other council.');
});

test('Tab stays inside the curveball sheet', async () => {
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  const sheet = screen.getByRole('dialog', { name: 'Change the steps' });
  const buttons = within(sheet).getAllByRole('button');
  buttons[buttons.length - 1].focus();
  await userEvent.tab();
  expect(buttons[0]).toHaveFocus();
  await userEvent.tab({ shift: true });
  expect(buttons[buttons.length - 1]).toHaveFocus();
});

test('a finish pressed by mistake can be undone, and the whole screen is read again', async () => {
  api.getGame.mockResolvedValue(game({ episode: 9, undo: { kind: 'undo', episode: 8 } }));
  api.putUndo.mockResolvedValue(game());
  const { onMoved } = show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Undo finishing episode 8' }));
  expect(api.putUndo).toHaveBeenCalledWith(4);
  expect(onMoved).toHaveBeenCalled();
  expect(screen.queryByRole('button', { name: /Undo finishing/ })).not.toBeInTheDocument();
});

test('there is no undo when there is nothing to take back', async () => {
  api.getGame.mockResolvedValue(game({ undo: null }));
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  expect(screen.queryByRole('button', { name: /Undo finishing/ })).not.toBeInTheDocument();
});

test('the undo is offered on a closed episode too, which is where a mistake leaves you', async () => {
  api.getGame.mockResolvedValue(game({ open: false, undo: { kind: 'undo', episode: 7 } }));
  show();
  expect(await screen.findByRole('button', { name: 'Undo finishing episode 7' })).toBeInTheDocument();
});

test('after stepping back to a finished episode, voting can be reopened and it says why', async () => {
  api.getGame.mockResolvedValue(game({ open: false, undo: { kind: 'reopen', episode: 8 } }));
  api.putUndo.mockResolvedValue(game());
  const { onMoved } = show();
  expect(await screen.findByText('Voting closed because episode 8 was already finished.')).toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Reopen voting for episode 8' }));
  expect(api.putUndo).toHaveBeenCalledWith(4);
  expect(onMoved).toHaveBeenCalled();
  expect(await screen.findByRole('button', { name: 'Lock in my vote' })).toBeInTheDocument();
});


const finale = () => game({
  steps: [step('immunity', IMMUNITY, { opened: true }), step('tribal', COUNCIL), step('final', 'Final Tribal Council')],
  flags: { no_reward: true, nobody_home: false, extra: ['final'] },
  votes: { immunity: {}, tribal: {}, final: {} },
});

test('a step is added at the end from the sheet, which then closes', async () => {
  api.putSteps.mockResolvedValue(finale());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  await press('Add Final Tribal Council');
  expect(api.putSteps).toHaveBeenLastCalledWith(4, { episode: 8, add: 'final' });
  expect(screen.queryByRole('dialog', { name: 'Change the steps' })).not.toBeInTheDocument();
  expect(within(screen.getByRole('list', { name: 'Steps' })).getByText('Final Tribal Council')).toBeInTheDocument();
});

test('fire-making and the final come once, and the last step added can be removed', async () => {
  api.getGame.mockResolvedValue(finale());
  api.putSteps.mockResolvedValue(game());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  await press('Change the steps');
  const sheet = screen.getByRole('dialog', { name: 'Change the steps' });
  expect(within(sheet).getByRole('button', { name: 'Add Final Tribal Council' })).toBeDisabled();
  expect(within(sheet).getByRole('button', { name: 'Add Fire-making' })).toBeEnabled();
  await press('Remove the last step');
  expect(api.putSteps).toHaveBeenLastCalledWith(4, { episode: 8, remove_last: true });
});

test('the final step asks who wins Sole Survivor, and only players are offered', async () => {
  api.getGame.mockResolvedValue(game({
    steps: [step('final', 'Final Tribal Council', { opened: true })],
    flags: { no_reward: true, nobody_home: false, extra: ['final'] }, votes: { final: {} },
  }));
  show();
  expect(await screen.findByRole('heading', { name: 'Who wins Sole Survivor?' })).toBeInTheDocument();
  expect(screen.queryByRole('group', { name: 'Tribes' })).not.toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'One player won instead' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: /Cy/ }));
  await press('Lock in my vote');
  expect(api.putVote).toHaveBeenLastCalledWith(4, { episode: 8, step: 'final', choice: { person: 'cy' } });
});

test('the second immunity challenge is asked as immunity, and by player when switched', async () => {
  api.getGame.mockResolvedValue(game({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, done: true }), step('immunity2', 'Second Immunity Challenge', { opened: true })],
    flags: { no_reward: true, nobody_home: false, extra: ['immunity2'] }, votes: { immunity: { 1: mine('b', 'Moku'), 2: mine('a', 'Tala') }, immunity2: {} },
  }));
  show();
  expect(await screen.findByRole('heading', { name: 'Who wins immunity?' })).toBeInTheDocument();
  await press('Change the steps');
  await press('One player won immunity, not a tribe');
  expect(await screen.findByRole('button', { name: /Cy/ })).toBeInTheDocument();
});

test('the score names every step of a finale and who won Sole Survivor', async () => {
  api.getGame.mockResolvedValue(game({
    episode: 14, totals: { 1: 5, 2: 3 },
    history: [{
      episode: 13, source: 'official', can_tap: false, winner: 'Ann Alpha',
      steps: ['immunity', 'tribal', 'immunity2', 'fire', 'final'], reward: [], immunity: ['Ann Alpha'], exits: ['Cy Gamma'], points: { 1: 5, 2: 3 },
      votes: { 1: { immunity: called('Ann Alpha', true), tribal: called('Cy Gamma', true), immunity2: called('Ann Alpha', true),
        fire: called('Ben Beta', true), final: called('Ann Alpha', true) }, 2: {} },
    }],
  }));
  show({ episode: 14 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  for (const name of ['Immunity', 'Home', 'Immunity 2', 'Fire', 'Winner']) {
    expect(screen.getByRole('columnheader', { name })).toBeInTheDocument();
  }
  expect(screen.getByText(/Ann Alpha won Sole Survivor\./)).toBeInTheDocument();
  expect(within(screen.getByRole('table', { name: 'Season score' })).getByRole('img', { name: 'Episode 13: 5 right' })).toBeInTheDocument();
});

test('the season score adds how right each person was at each kind of step', async () => {
  api.getGame.mockResolvedValue({ ...scored, kinds: { 1: { reward: { right: 1, cast: 1 }, tribal: { right: 0, cast: 1 } }, 2: { reward: { right: 0, cast: 1 } } } });
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  const table = screen.getByRole('table', { name: 'Right by step' });
  expect(within(table).getByRole('row', { name: /You 1\/1 0\/1/ })).toBeInTheDocument();
  expect(within(table).getByRole('row', { name: /Sam 0\/1 —/ })).toBeInTheDocument();
});

test('the score counts the steps already finished in the episode being played', async () => {
  api.getGame.mockResolvedValue({
    ...scored, totals: { 1: 5, 2: 4 },
    history: [{ episode: 9, source: 'live', live: true, can_tap: false, steps: ['immunity'], reward: [], immunity: ['Tala'], exits: [], winner: null,
      points: { 1: 1, 2: 0 }, votes: { 1: { immunity: called('Tala', true) }, 2: { immunity: called('Moku', false) } } }, ...scored.history],
  });
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  const section = screen.getByRole('heading', { name: 'Episode 9, so far' }).closest('section');
  expect(within(section).getByText('Tala won immunity.')).toBeInTheDocument();
  expect(within(section).queryByText(/Nobody went home/)).not.toBeInTheDocument();
  expect(within(section).queryByRole('button', { name: /Tap in episode 9/ })).not.toBeInTheDocument();
});

test('fire-making is asked as who wins it after a pick step, and as who goes home without one', async () => {
  const fire = (steps) => game({ steps, flags: { no_reward: true, nobody_home: false, extra: steps.map((s) => s.key) }, votes: {} });
  api.getGame.mockResolvedValue(fire([step('choice', 'Fire-making Pick', { opened: true, locked: [1, 2], read: true, done: true }), step('fire', 'Fire-making Challenge', { opened: true })]));
  show();
  expect(await screen.findByRole('heading', { name: 'Who wins fire-making?' })).toBeInTheDocument();
  cleanup();
  api.getGame.mockResolvedValue(fire([step('fire', 'Fire-making Challenge', { opened: true })]));
  show();
  expect(await screen.findByRole('heading', { name: 'Who goes home?' })).toBeInTheDocument();
});

// Two players won immunity: each person picks two.
const twoGame = (extra = {}) => game({
  steps: [step('immunity', IMMUNITY, { opened: true, two: true }), step('tribal', COUNCIL)], ...extra,
});

test('two players can have won immunity, and the switch is saved for the step', async () => {
  api.putSteps.mockResolvedValue(twoGame());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  expect(screen.queryByRole('button', { name: 'Two players won' })).not.toBeInTheDocument();
  await press('One player won instead');
  await press('Two players won');
  expect(api.putSteps).toHaveBeenCalledWith(4, { episode: 8, two_winners: ['immunity'] });
  expect(await screen.findByRole('heading', { name: 'Who wins immunity? Pick two.' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'A tribe won instead' })).not.toBeInTheDocument();
});

test('a vote for two players needs both before it can be locked, and sends them together', async () => {
  api.getGame.mockResolvedValue(twoGame());
  api.putVote.mockResolvedValue(waiting());
  show();
  const lock = await screen.findByRole('button', { name: 'Lock in my vote' });
  const faces = within(region('Who wins immunity? Pick two.'));
  await userEvent.click(faces.getByRole('button', { name: 'Ann Alpha, Tala' }));
  expect(lock).toBeDisabled();
  await userEvent.click(faces.getByRole('button', { name: 'Cy Gamma, Moku' }));
  expect(within(screen.getByRole('group', { name: 'Your vote' })).getByText('Ann and Cy')).toBeInTheDocument();
  await userEvent.click(lock);
  expect(api.putVote).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity', choice: { people: ['ann', 'cy'] } });
});

test('picking a third player takes the first one off, so there are always two', async () => {
  api.getGame.mockResolvedValue(twoGame());
  show();
  await screen.findByRole('button', { name: 'Lock in my vote' });
  const faces = within(region('Who wins immunity? Pick two.'));
  for (const who of ['Ann Alpha, Tala', 'Cy Gamma, Moku', 'Dee Delta, Moku']) await userEvent.click(faces.getByRole('button', { name: who }));
  expect(faces.getByRole('button', { name: 'Ann Alpha, Tala' })).toHaveAttribute('aria-pressed', 'false');
  expect(faces.getByRole('button', { name: 'Cy Gamma, Moku' })).toHaveAttribute('aria-pressed', 'true');
  expect(faces.getByRole('button', { name: 'Dee Delta, Moku' })).toHaveAttribute('aria-pressed', 'true');
});

test('the result of a step two players won asks for two players', async () => {
  const done = twoGame({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, two: true }), step('tribal', COUNCIL)],
    votes: { immunity: { 1: { kind: 'people', key: 'ann', keys: ['ann', 'cy'], label: 'Ann Alpha and Cy Gamma' },
                         2: { kind: 'people', key: 'dee', keys: ['dee', 'ben'], label: 'Dee Delta and Ben Beta' } }, tribal: {} },
  });
  api.getGame.mockResolvedValue(done);
  api.putFinishStep.mockResolvedValue(council());
  show();
  expect(await screen.findByText('Ann Alpha and Cy Gamma')).toBeInTheDocument();
  await press('Finish Immunity Challenge');
  expect(await screen.findByRole('heading', { name: 'Who won immunity? Pick two.' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'A tribe won instead' })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Ann Alpha, Tala' }));
  expect(screen.getByRole('button', { name: 'Continue' })).toBeDisabled();
  await userEvent.click(screen.getByRole('button', { name: 'Ben Beta, Tala' }));
  await press('Continue');
  expect(screen.getByText(/Immunity: Ann and Ben/)).toBeInTheDocument();
  await press('Yes, finish Immunity Challenge');
  expect(api.putFinishStep).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity', tribes: [], people: ['ann', 'ben'] });
});

test('changing a vote for two players starts from both of them', async () => {
  api.getGame.mockResolvedValue(twoGame({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1], two: true }), step('tribal', COUNCIL)],
    votes: { immunity: { 1: { kind: 'people', key: 'ann', keys: ['ann', 'cy'], label: 'Ann Alpha and Cy Gamma' } }, tribal: {} },
  }));
  show();
  await userEvent.click(await screen.findByRole('button', { name: 'Change my vote' }));
  const faces = within(region('Who wins immunity? Pick two.'));
  expect(faces.getByRole('button', { name: 'Ann Alpha, Tala' })).toHaveAttribute('aria-pressed', 'true');
  expect(faces.getByRole('button', { name: 'Cy Gamma, Moku' })).toHaveAttribute('aria-pressed', 'true');
  expect(screen.getByRole('button', { name: 'Lock in my vote' })).toBeEnabled();
});

test('a vote for two players shows each pick, and which of them won', async () => {
  api.getGame.mockResolvedValue({
    ...scored, totals: { 1: 5, 2: 4 },
    history: [{ episode: 9, source: 'live', live: true, can_tap: false, steps: ['immunity'], reward: [], immunity: ['Ann Alpha', 'Cy Gamma'], exits: [], winner: null,
      points: { 1: 1, 2: 1 }, votes: {
        1: { immunity: { label: 'Ann Alpha and Cy Gamma', right: true, picks: [{ label: 'Ann Alpha', right: true }, { label: 'Cy Gamma', right: true }] } },
        2: { immunity: { label: 'Ben Beta and Cy Gamma', right: true, picks: [{ label: 'Ben Beta', right: false }, { label: 'Cy Gamma', right: true }] } },
      } }, ...scored.history],
  });
  show({ episode: 9 });
  await userEvent.click(await screen.findByRole('button', { name: 'Score' }));
  const section = screen.getByRole('heading', { name: 'Episode 9, so far' }).closest('section');
  const sam = within(section).getByRole('row', { name: /Sam/ });
  expect(within(sam).getByText('Ben Beta')).toBeInTheDocument();
  expect(within(sam).queryByText('Ben Beta (won)')).not.toBeInTheDocument();
  expect(within(sam).getByText('Cy Gamma')).toBeInTheDocument();
  expect(within(sam).getAllByText('(won)')).toHaveLength(1);
  expect(within(within(section).getByRole('row', { name: /You/ })).getAllByText('(won)')).toHaveLength(2);
});

// One page that scrolls: the ballot, the buttons and the links come last on it, with no dock of their own.
describe('the picks page', () => {
  const scrolled = (where) => Element.prototype.scrollIntoView.mock.calls
    .map((call, i) => ({ options: call[0], node: Element.prototype.scrollIntoView.mock.contexts[i] }))
    .filter(({ node }) => (where ? node.matches(where) : true));
  beforeEach(() => { Element.prototype.scrollIntoView = vi.fn(); });

  test('the ballot comes after the faces, with the steps and finishing links under it', async () => {
    show();
    const lock = await screen.findByRole('button', { name: 'Lock in my vote' });
    const page = lock.closest('.show-body');
    expect(page).not.toBeNull();
    const ask = within(page).getByRole('region', { name: 'Who wins immunity?' });
    expect(ask.compareDocumentPosition(lock) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(ask).not.toContainElement(lock);
    const end = lock.closest('.page-end');
    expect(within(end).getByRole('group', { name: 'Your vote' })).toBeInTheDocument();
    expect(within(end).getByRole('button', { name: 'Change the steps' })).toBeInTheDocument();
    expect(within(end).getByRole('button', { name: 'Finished episode 8' })).toBeInTheDocument();
  });

  test.each([
    ['choosing', () => game()],
    ['waiting for the other person', waiting],
    ['reading the votes out', read],
    ['the next step', council],
    ['every step finished', () => game({ steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, done: true, result: ['Tala'] })] })],
    ['voting closed', () => game({ open: false })],
  ])('%s has no fixed dock under the page', async (_, state) => {
    api.getGame.mockResolvedValue(state());
    show();
    await screen.findByRole('button', { name: 'Score' });
    expect(document.querySelector('.panel-foot')).toBeNull();
    expect(screen.getByRole('button', { name: 'Finished episode 8' }).closest('.show-body')).not.toBeNull();
  });

  test('the score view and the finish-a-step view have no dock either', async () => {
    api.getGame.mockResolvedValue(read());
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
    await screen.findByRole('button', { name: 'Continue' });
    expect(document.querySelector('.panel-foot')).toBeNull();
    expect(screen.getByRole('button', { name: 'Go back' }).closest('.page-end')).not.toBeNull();
    await press('Go back');
    await press('Score');
    expect(document.querySelector('.panel-foot')).toBeNull();
  });

  test('the first step stays at the top, since nothing is above it', async () => {
    show();
    await screen.findByRole('button', { name: 'Lock in my vote' });
    expect(scrolled('.ask')).toHaveLength(0);
  });

  test('a step that follows finished ones brings its question to the top of the page', async () => {
    api.getGame.mockResolvedValue(council());
    show();
    await screen.findByRole('region', { name: 'Who goes home?' });
    const calls = scrolled('.ask');
    expect(calls.length).toBeGreaterThan(0);
    expect(calls.at(-1).options).toMatchObject({ block: 'start' });
    expect(calls.at(-1).node).toBe(screen.getByRole('region', { name: 'Who goes home?' }));
  });

  test('choosing someone brings the ballot into view, so the lock is never off the bottom', async () => {
    show();
    await screen.findByRole('button', { name: 'Lock in my vote' });
    expect(scrolled('.page-end')).toHaveLength(0);
    await press('Moku');
    const calls = scrolled('.page-end');
    expect(calls).toHaveLength(1);
    expect(calls[0].options).toMatchObject({ block: 'nearest' });
  });
});

describe('finishing a step the data already covers', () => {
  const ready = (preview) => read({
    steps: [step('immunity', IMMUNITY, { opened: true, locked: [1, 2], read: true, known: true, preview }), step('tribal', COUNCIL)],
  });
  const PREVIEW = { result: ['Tala'], calls: { 1: { label: 'Moku', right: false }, 2: { label: 'Tala', right: true } } };

  test('shows how it ended and who got a point', async () => {
    api.getGame.mockResolvedValue(ready(PREVIEW));
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
    expect(await screen.findByText('Tala won immunity.')).toBeInTheDocument();
    const rows = within(screen.getByRole('list', { name: 'Points for this step' })).getAllByRole('listitem');
    expect(rows.map((row) => row.textContent)).toEqual(['YouMokuNo point', 'SamTala1 point']);
    await press('Yes, finish Immunity Challenge');
    expect(api.putFinishStep).toHaveBeenCalledWith(4, { episode: 8, step: 'immunity' });
  });

  test('says which of two picks won', async () => {
    api.getGame.mockResolvedValue(ready({
      result: ['Ann Alpha', 'Cy Gamma'],
      calls: { 1: { label: 'Ann Alpha and Ben Beta', right: true, picks: [{ label: 'Ann Alpha', right: true }, { label: 'Ben Beta', right: false }] },
               2: { label: 'Dee Delta and Ben Beta', right: false, picks: [{ label: 'Dee Delta', right: false }, { label: 'Ben Beta', right: false }] } },
    }));
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
    expect(await screen.findByText('Ann Alpha and Cy Gamma won immunity.')).toBeInTheDocument();
    const rows = within(screen.getByRole('list', { name: 'Points for this step' })).getAllByRole('listitem');
    expect(rows.map((row) => row.textContent)).toEqual(['YouAnn Alpha and Ben Beta1 point', 'SamDee Delta and Ben BetaNo point']);
  });

  test('a step with no result in the data still asks for it and then confirms what was typed', async () => {
    api.getGame.mockResolvedValue(read());
    show();
    await userEvent.click(await screen.findByRole('button', { name: 'Finish Immunity Challenge' }));
    expect(screen.queryByRole('list', { name: 'Points for this step' })).not.toBeInTheDocument();
  });
});
