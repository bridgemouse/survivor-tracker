import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import WhosWho from './WhosWho';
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
const facts = { age_when_aired: 30, birthdate: null, hometown: null, career: null };

beforeEach(() => {
  api.getWhosWho.mockResolvedValue(roster(5));
  api.setEpisode.mockResolvedValue({ episode: 6, season_complete: false });
  api.getBio.mockResolvedValue({ facts, bio: { available: true, more_hidden: false, sections: [] } });
});
afterEach(() => vi.resetAllMocks());

async function open(props = {}) {
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} {...props} />);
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

test('Finished episode N saves, then shows the next roster', async () => {
  await open();
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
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
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Could not save the episode. Check your connection and try again.');
  expect(screen.getByText('Episode 5')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeEnabled();
});

test('finishing the last episode offers to mark the season watched', async () => {
  await open();
  api.setEpisode.mockResolvedValue({ episode: 5, season_complete: true });
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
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
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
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
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('missing episode data shows a notice and disables the button', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'missing', tribes: [], out: [] });
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/Episode data isn.t available for this season yet/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 1' })).toBeDisabled();
});

test('incomplete episode data says so', async () => {
  api.getWhosWho.mockResolvedValue({ episode: 1, data: 'incomplete', tribes: [], out: [] });
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
  expect(await screen.findByText(/some players could not be matched/i)).toBeInTheDocument();
});

test('a load failure offers a retry', async () => {
  api.getWhosWho.mockRejectedValueOnce(new Error('500'));
  render(<WhosWho season={season} onClose={() => {}} onChanged={() => {}} />);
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
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Mark season watched' }));
  await userEvent.click(document.querySelector('.council-backdrop'));
  expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
});

test('tapping the dimmed area behind the dialog closes it', async () => {
  const onClose = vi.fn();
  await open({ onClose });
  await userEvent.click(document.querySelector('.panel-backdrop'));
  expect(onClose).toHaveBeenCalled();
});

test('announces the roster politely when the episode changes', async () => {
  await open();
  const status = screen.getByRole('status');
  expect(status).toHaveTextContent('Showing episode 5. 2 players left, 1 out.');
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  await screen.findByText('Episode 6');
  expect(screen.getByRole('status')).toHaveTextContent('Showing episode 6. 2 players left, 0 out.');
});

test('a roster reload that fails after a save does not claim the save failed', async () => {
  await open();
  api.getWhosWho.mockRejectedValueOnce(new Error('500'));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByText(/Could not load/)).toBeInTheDocument();
  expect(screen.queryByText(/Could not save/)).not.toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Finished episode 5' })).toBeDisabled();
  api.getWhosWho.mockResolvedValue(roster(6, { out: [] }));
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
  expect(await screen.findByText('Episode 6')).toBeInTheDocument();
  expect(api.setEpisode).toHaveBeenCalledTimes(1);
});

test('an episode that does not exist is named as such', async () => {
  await open();
  api.setEpisode.mockRejectedValue(new Error('422 Unprocessable Entity'));
  await userEvent.click(screen.getByRole('button', { name: 'Finished episode 5' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('That episode doesn’t exist.');
});
