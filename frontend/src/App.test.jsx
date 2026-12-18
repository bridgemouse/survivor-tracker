import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import App from './App';
import * as api from './api';
import { Session } from './session';

vi.mock('./api');

const season = (number, title, status) => ({ number, title, status, year: 2000, location: '', themes: [] });

beforeEach(() => {
  api.getSeasons.mockResolvedValue([season(1, 'Borneo', 'unwatched'), season(41, 'Season 41', 'unwatched')]);
  api.getRoads.mockResolvedValue([]);
  api.search.mockResolvedValue([]);
  api.getOverallScore.mockResolvedValue({ members: [], seasons: [], totals: {}, kinds: {} });
  api.getRecords.mockResolvedValue({ revealed: false, seasons: 0, total_seasons: 0, records: [] });
});
afterEach(() => vi.resetAllMocks());

test('the list is headed by era', async () => {
  render(<App />);
  expect(await screen.findByRole('heading', { name: 'Old Era' })).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'New Era' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Open Era' })).not.toBeInTheDocument();
});

test('search opens from its button and closes again', async () => {
  render(<App />);
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  expect(screen.getByPlaceholderText('Search castaways…')).toHaveFocus();
  await userEvent.keyboard('{Escape}');
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
});

const openSearch = async () => {
  render(<App />);
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  return screen.getByPlaceholderText('Search castaways…');
};

test('search opens in the title bar and leaves settings in reach', async () => {
  const input = await openSearch();
  expect(input.closest('.masthead')).toHaveClass('searching');
  expect(screen.getByRole('button', { name: 'Open settings' })).toBeInTheDocument();
});

test('the search button closes it again', async () => {
  await openSearch();
  await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
  expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
});

test('search stays on screen until its closing animation ends', async () => {
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  Element.prototype.getAnimations = () => [{ finished }];
  try {
    const input = await openSearch();
    await userEvent.keyboard('{Escape}');
    expect(input).toBeInTheDocument();
    expect(input.closest('.search')).toHaveClass('closing');
    await act(async () => { finish(); });
    expect(screen.queryByPlaceholderText('Search castaways…')).not.toBeInTheDocument();
  } finally {
    delete Element.prototype.getAnimations;
  }
});

test('opening search again while it is closing keeps it', async () => {
  let finish;
  const finished = new Promise((resolve) => { finish = resolve; });
  Element.prototype.getAnimations = () => [{ finished }];
  try {
    await openSearch();
    await userEvent.keyboard('{Escape}');
    await userEvent.click(screen.getByRole('button', { name: 'Search castaways' }));
    await act(async () => { finish(); });
    expect(screen.getByPlaceholderText('Search castaways…').closest('.search')).not.toHaveClass('closing');
    expect(screen.getByPlaceholderText('Search castaways…')).toHaveFocus();
  } finally {
    delete Element.prototype.getAnimations;
  }
});

test('search results are announced and their photos are sized', async () => {
  api.search.mockResolvedValue([{ person_key: 'a', name: 'Ann Alpha', image: '/img/a.jpg', watched_seasons: [] }]);
  const input = await openSearch();
  expect(input).toHaveAttribute('name', 'q');
  await userEvent.type(input, 'ann');
  expect(await screen.findByText('Ann Alpha')).toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('1 castaway found');
  const photo = document.querySelector('.results img');
  expect(photo).toHaveAttribute('width', '44');
  expect(photo).toHaveAttribute('height', '44');
});

test('settings explain the two ways to update', async () => {
  api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null });
  render(<App />);
  await userEvent.click(screen.getByRole('button', { name: 'Open settings' }));
  expect(screen.getByText(/Update current season only checks the one that is airing/)).toBeInTheDocument();
});

const member = (name) => ({ person_key: name, name, image: `/img/${name}.jpg`, other_watched_seasons: [] });
const roster = {
  episode: 8, data: 'ready', waiting: null, finished: false,
  tribes: [{ name: 'Tala', color: '#e07b39', text_color: '#fff', members: [member('Ann Alpha')] }], out: [],
};

function watching() {
  api.getSeasons.mockResolvedValue([season(1, 'Borneo', 'unwatched'), season(4, 'Coral Reach', 'in_progress')]);
  api.getWhosWho.mockResolvedValue(roster);
  api.getStory.mockResolvedValue({ episode: 8, data: 'ready', entries: [] });
  api.getScores.mockResolvedValue({ episode: 8, data: 'ready', tallied: true, players: [] });
}

const show = () => screen.queryByRole('dialog', { name: 'Coral Reach' });
const openShow = async () => {
  watching();
  render(<App />);
  await userEvent.click(await screen.findByRole('link', { name: 'Episode 8' }));
  await screen.findByRole('dialog', { name: 'Coral Reach' });
};

describe('the show screen', () => {
  afterEach(() => { window.history.replaceState(null, '', '/'); localStorage.clear(); });

  test('opens from its card, with the show in the address and the page title', async () => {
    await openShow();
    expect(window.location.hash).toBe('#watch/4');
    expect(document.title).toBe('Coral Reach | Survivor Tracker');
  });

  test('the back button returns home and clears the address', async () => {
    await openShow();
    await userEvent.click(screen.getByRole('button', { name: 'Back to home' }));
    await waitFor(() => expect(window.location.hash).toBe(''));
    expect(show()).not.toBeInTheDocument();
    expect(document.title).toBe('Survivor Tracker');
  });

  test('the phone’s back button closes it', async () => {
    await openShow();
    act(() => window.history.back());
    await waitFor(() => expect(show()).not.toBeInTheDocument());
  });

  test('reloading on a show reopens it, and back still returns home', async () => {
    watching();
    window.history.replaceState(null, '', '#watch/4');
    render(<App />);
    expect(await screen.findByRole('dialog', { name: 'Coral Reach' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Back to home' }));
    await waitFor(() => expect(show()).not.toBeInTheDocument());
    expect(window.location.hash).toBe('');
  });

  test('an address for a season you are not watching is cleared', async () => {
    watching();
    window.history.replaceState(null, '', '#watch/1');
    render(<App />);
    await screen.findByRole('link', { name: 'Episode 8' });
    await waitFor(() => expect(window.location.hash).toBe(''));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  test('the card is read again after the show is closed', async () => {
    await openShow();
    api.getWhosWho.mockResolvedValue({ ...roster, episode: 9 });
    await userEvent.click(screen.getByRole('button', { name: 'Back to home' }));
    expect(await screen.findByRole('link', { name: 'Episode 9' })).toBeInTheDocument();
  });
});

describe('the show screen, review fixes', () => {
  afterEach(() => { window.history.replaceState(null, '', '/'); localStorage.clear(); document.body.style.overflow = ''; });

  const facts = { age_when_aired: 30, birthdate: null, hometown: null, career: null };
  const bio = { facts, bio: { available: true, more_hidden: false, sections: [] } };
  const openBio = async () => {
    api.getBio.mockResolvedValue(bio);
    await userEvent.click(await screen.findByRole('button', { name: 'Ann Alpha' }));
    return screen.findByRole('dialog', { name: /bio$/ });
  };

  test('pressing back with a bio open leaves the home screen scrollable', async () => {
    await openShow();
    await openBio();
    expect(document.body.style.overflow).toBe('hidden');
    act(() => window.history.back());
    await waitFor(() => expect(show()).not.toBeInTheDocument());
    expect(document.body.style.overflow).toBe('');
  });

  test('jumping to another season from a bio leaves the show', async () => {
    api.getSeason.mockResolvedValue({ ...season(1, 'Borneo', 'watched'), cast: [], locked: false });
    await openShow();
    api.getSeasons.mockResolvedValue([season(1, 'Borneo', 'watched'), season(4, 'Coral Reach', 'in_progress')]);
    api.getWhosWho.mockResolvedValue({ ...roster, tribes: [{ ...roster.tribes[0], members: [{ ...member('Ann Alpha'), other_watched_seasons: [1] }] }] });
    await userEvent.click(screen.getByRole('button', { name: 'Back to home' }));
    await userEvent.click(await screen.findByRole('link', { name: 'Episode 8' }));
    const sheet = await openBio();
    await userEvent.click(within(sheet).getByRole('button', { name: /Season 1|Borneo/ }));
    await waitFor(() => expect(show()).not.toBeInTheDocument());
    await waitFor(() => expect(window.location.hash).toBe('#season/1'));  // where you landed, not the show
    expect(api.getSeason).toHaveBeenCalledWith(1);  // the other season's card was opened
  });

  test('a reload does not leave a second home screen in the history', async () => {
    await openShow();
    expect(window.history.state).toEqual({ fromHome: true });
    const back = vi.spyOn(window.history, 'back');
    cleanup();  // what a reload leaves behind: the address and its history state
    render(<App />);
    await userEvent.click(await screen.findByRole('button', { name: 'Back to home' }));
    expect(back).toHaveBeenCalled();
    back.mockRestore();
  });

  test('cards are read again after settings, where the data can be refreshed', async () => {
    watching();
    api.getRefreshStatus.mockResolvedValue({ state: 'idle', last_refresh_at: null, current: null });
    render(<App />);
    await screen.findByRole('link', { name: 'Episode 8' });
    api.getWhosWho.mockResolvedValue({ ...roster, episode: 9 });
    await userEvent.click(screen.getByRole('button', { name: 'Open settings' }));
    await userEvent.click(screen.getByRole('button', { name: 'Close settings' }));
    expect(await screen.findByRole('link', { name: 'Episode 9' })).toBeInTheDocument();
  });
});

describe('the open season card in the address', () => {
  beforeEach(() => {
    api.getSeason.mockImplementation(async (n) => ({ ...season(n, n === 1 ? 'Borneo' : 'Season 41', 'unwatched'), cast: [], locked: false }));
  });
  afterEach(() => window.history.replaceState(null, '', '/'));

  const header = (name) => screen.findByRole('button', { name: new RegExp(name) });

  test('opening a card writes it to the address, closing it clears it, with no extra history', async () => {
    render(<App />);
    const borneo = await header('Borneo');
    const entries = window.history.length;
    await userEvent.click(borneo);
    expect(window.location.hash).toBe('#season/1');
    await userEvent.click(borneo);
    expect(window.location.hash).toBe('');
    expect(window.history.length).toBe(entries);
  });

  test('an address with a season opens its card', async () => {
    window.history.replaceState(null, '', '#season/41');
    render(<App />);
    expect(await header('Season 41')).toHaveAttribute('aria-expanded', 'true');
    expect(window.location.hash).toBe('#season/41');
  });

  test('the card named by the address is scrolled into view', async () => {
    const scrolled = vi.fn(function record() { return this.id; });
    Element.prototype.scrollIntoView = scrolled;
    try {
      window.history.replaceState(null, '', '#season/41');
      render(<App />);
      await waitFor(() => expect(scrolled).toHaveReturnedWith('season-41'));
      expect(scrolled).toHaveBeenCalledTimes(1);
    } finally {
      delete Element.prototype.scrollIntoView;
    }
  });

  test('an address for a season that does not exist is cleared', async () => {
    window.history.replaceState(null, '', '#season/999');
    render(<App />);
    await header('Borneo');
    await waitFor(() => expect(window.location.hash).toBe(''));
  });

  test('an address typed into the open app opens that card', async () => {
    render(<App />);
    await userEvent.click(await header('Borneo'));
    act(() => { window.location.hash = '#season/41'; });
    const typed = await header('Season 41');
    await waitFor(() => expect(typed).toHaveAttribute('aria-expanded', 'true'));
    expect(window.location.hash).toBe('#season/41');
  });

  test('the card is still open, and still in the address, after a show is closed', async () => {
    watching();
    render(<App />);
    await userEvent.click(await header('Borneo'));
    await userEvent.click(await screen.findByRole('link', { name: 'Episode 8' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Back to home' }));
    await waitFor(() => expect(window.location.hash).toBe('#season/1'));
    expect(await header('Borneo')).toHaveAttribute('aria-expanded', 'true');
  });
});

test('someone who cannot refresh the data is not told to', async () => {
  api.getSeasons.mockResolvedValue([]);
  const viewer = { id: 3, name: 'Robin', household_id: 2, admin: false };
  render(<Session.Provider value={{ viewer, households: [], switchPerson: null, reload: null }}><App /></Session.Provider>);
  expect(await screen.findByText('No data yet. Ask whoever runs this app to refresh it.')).toBeInTheDocument();
});

const found = {
  person_key: 'k1', name: 'Ann Alpha', image: '/img/a.jpg', bio_season: { number: 31, title: 'Thirty-one' },
  watched_seasons: [{ number: 31, title: 'Thirty-one' }, { number: 40, title: 'Forty' }],
  ages: [{ season: 31, age: 24 }, { season: 40, age: 33 }],
};

test('a search result opens its bio from the photo or the name, and shows the ages by season', async () => {
  api.search.mockResolvedValue([found]);
  api.getBio.mockResolvedValue({
    facts: { age_when_aired: 24, birthdate: '1990-05-17', hometown: null, career: null },
    bio: { available: true, more_hidden: false, sections: [] }, revealed: false,
  });
  const input = await openSearch();
  await userEvent.type(input, 'ann');
  expect(await screen.findByText('Age 24 in S31, 33 in S40')).toBeInTheDocument();
  await userEvent.click(screen.getByText('Ann Alpha'));
  const sheet = await screen.findByRole('dialog', { name: 'Ann Alpha bio' });
  expect(api.getBio).toHaveBeenCalledWith('k1', 31, false);
  expect(within(sheet).getByText('Thirty-one')).toBeInTheDocument();
  expect(await within(sheet).findByText('Age today')).toBeInTheDocument();
  await userEvent.click(within(sheet).getByRole('button', { name: 'Close' }));
  expect(screen.queryByRole('dialog', { name: 'Ann Alpha bio' })).not.toBeInTheDocument();
});

test('a season pill in a search result still jumps to the season instead of opening the bio', async () => {
  api.search.mockResolvedValue([found]);
  const input = await openSearch();
  await userEvent.type(input, 'ann');
  await userEvent.click(await screen.findByRole('button', { name: 'S40 Forty' }));
  expect(screen.queryByRole('dialog', { name: 'Ann Alpha bio' })).not.toBeInTheDocument();
  expect(api.getBio).not.toHaveBeenCalled();
});
