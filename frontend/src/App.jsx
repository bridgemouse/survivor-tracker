import { Fragment, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { getRoads, getSeasons } from './api';
import { applyFilters, byEra, DEFAULT_FILTERS } from './filters';
import { SeasonNav } from './nav';
import { Session } from './session';
import title from './assets/title.webp';
import AllSeasons from './components/AllSeasons';
import HouseholdScore from './components/HouseholdScore';
import ListControls from './components/ListControls';
import RecordBook from './components/RecordBook';
import RecordBookCard from './components/RecordBookCard';
import FilterPanel from './components/FilterPanel';
import BioSheet from './components/BioSheet';
import SearchBox from './components/SearchBox';
import SeasonCard from './components/SeasonCard';
import { CloseIcon, GearIcon, SearchIcon } from './components/icons';
import NowWatching from './components/NowWatching';
import ShowScreen from './components/ShowScreen';
import useRecordsRoute from './useRecordsRoute';
import useShowRoute from './useShowRoute';
import useSeasonHash from './useSeasonHash';
import holdInView from './holdInView';
import SettingsDrawer from './components/SettingsDrawer';
import SeasonTrail from './components/SeasonTrail';

export default function App() {
  const [seasons, setSeasons] = useState([]);
  const { viewer } = useContext(Session);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [expanded, setExpanded] = useSeasonHash();
  const arrived = useRef(expanded); // the card the address named when the app loaded
  const top = useRef(null); // what sits above the list and can still grow
  const [error, setError] = useState(null);
  const [settings, setSettings] = useState(false);
  const [roads, setRoads] = useState([]);
  const [filtering, setFiltering] = useState(false);
  const [searching, setSearching] = useState(false);
  const [bio, setBio] = useState(null); // a search result opened as a bio: { person, season, trigger }
  const [searchClosing, setSearchClosing] = useState(false);
  const [browsing, setBrowsing] = useState(false);
  const searchButton = useRef(null);
  const route = useShowRoute();
  const records = useRecordsRoute();
  const [stamp, setStamp] = useState(0); // bumped when a card may be out of date, so it is read again

  const load = useCallback(() => {
    getRoads().then(setRoads).catch(() => {});
    return getSeasons().then(setSeasons).catch((e) => setError(e.message));
  }, []);
  const closeFilters = useCallback(() => setFiltering(false), []);
  const closeAll = useCallback(() => setBrowsing(false), []);
  const searchClosed = useCallback(() => { setSearching(false); setSearchClosing(false); }, []);
  const searchOpen = searching && !searchClosing;
  useEffect(() => { load(); }, [load]);

  // New data can change what the Now watching cards say.
  const reload = useCallback(() => { setStamp((n) => n + 1); return load(); }, [load]);
  const closeSettings = useCallback(() => { setSettings(false); reload(); }, [reload]);

  const showing = seasons.find((s) => s.number === route.number && (s.status === 'in_progress' || s.status === 'watched') && !s.locked);
  const { number: openNumber, close: closeRoute } = route;

  // An address for a season that is not being watched (or is locked) goes back to the home screen.
  useEffect(() => {
    if (openNumber != null && seasons.length > 0 && !showing) closeRoute();
  }, [openNumber, seasons, showing, closeRoute]);

  useEffect(() => {
    if (openNumber == null) setStamp((n) => n + 1);
  }, [openNumber]);

  useEffect(() => {
    document.title = showing ? `${showing.title} | Survivor Tracker` : 'Survivor Tracker';
  }, [showing]);

  // Once the list is in: bring the card named by the address into view, or drop a number that is not a season.
  useEffect(() => {
    if (seasons.length === 0) return;
    const card = arrived.current != null && document.getElementById(`season-${arrived.current}`);
    if (card) holdInView(card, top.current);
    arrived.current = null;
    if (expanded != null && !seasons.some((s) => s.number === expanded)) setExpanded(null);
  }, [seasons, expanded, setExpanded]);

  function jump(number) {
    // Jumping from a bio inside a show: leave the show, or the list would move out of sight behind it.
    if (openNumber != null) closeRoute();
    setFilters(DEFAULT_FILTERS);
    setExpanded(number);
    searchClosed();
    setBrowsing(false);
    setTimeout(() => document.getElementById(`season-${number}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }), 50);
  }

  // A result opens its bio on the season it was found in, as if tapped in that season's cast.
  function openBio(result, trigger) {
    const others = result.watched_seasons.map((s) => s.number).filter((n) => n !== result.bio_season.number);
    setBio({
      person: { ...result, other_watched_seasons: others },
      season: result.bio_season,
      trigger,
    });
  }

  function closeSearch() {
    setSearchClosing(true);
    searchButton.current?.focus();
  }

  function toggleSearch() {
    if (searchOpen) return closeSearch();
    setSearchClosing(false);
    setSearching(true);
  }

  const visible = applyFilters(seasons, filters, roads);
  const totals = Object.fromEntries(byEra(seasons).map((era) => [era.name, era]));
  const titleOf = (number) => seasons.find((s) => s.number === number)?.title ?? null;
  const logoOf = (number) => seasons.find((s) => s.number === number)?.logo ?? null;
  return (
    <SeasonNav.Provider value={{ jump, titleOf, logoOf, opened: route.opened }}>
    <div className="app">
      <header ref={top}>
        <div className={searchOpen ? 'masthead searching' : 'masthead'}>
          <h1><img src={title} alt="Survivor Tracker" width="1080" height="122" /></h1>
          {searching && <SearchBox onJump={jump} onOpenBio={openBio} onClose={closeSearch} closing={searchClosing} onClosed={searchClosed} />}
          <button ref={searchButton} className="icon-btn search-toggle" aria-label="Search castaways" aria-expanded={searchOpen} onClick={toggleSearch}>
            {searchOpen ? <CloseIcon /> : <SearchIcon />}
          </button>
          <button className="icon-btn" aria-label="Open settings" onClick={() => setSettings(true)}><GearIcon /></button>
        </div>
        <SeasonTrail seasons={seasons} onOpen={() => setBrowsing(true)} />
        <NowWatching seasons={seasons} stamp={stamp} onOpen={route.opened} />
        <HouseholdScore stamp={stamp} />
        <RecordBookCard stamp={stamp} onOpen={records.opened} />
      </header>
      <ListControls filters={filters} roads={roads} onChange={setFilters} onOpenFilters={() => setFiltering(true)} />
      {error && <p className="error">Could not load seasons: {error}</p>}
      {!error && seasons.length === 0 && <p className="muted">{viewer && !viewer.admin ? 'No data yet. Ask whoever runs this app to refresh it.' : 'No data yet. Open settings and press Refresh data.'}</p>}
      <ul className="seasons">
        {byEra(visible).map((era) => (
          <Fragment key={era.name}>
            <li className="era-head">
              <h2>{era.name}</h2>
              <span className="muted">{totals[era.name].watched} of {totals[era.name].seasons.length} watched</span>
            </li>
            {era.seasons.map((s) => (
              <SeasonCard key={s.number} season={s} expanded={expanded === s.number}
                onToggle={() => setExpanded(expanded === s.number ? null : s.number)}
                onStatusChanged={load} />
            ))}
          </Fragment>
        ))}
      </ul>
      {seasons.length > 0 && visible.length === 0 && (
        <p className="muted">No seasons match these filters. <button className="chip" onClick={() => setFilters(DEFAULT_FILTERS)}>Clear all</button></p>
      )}
      {filtering && (
        <FilterPanel seasons={seasons} roads={roads} filters={filters} matches={visible.length} onChange={setFilters} onClose={closeFilters} />
      )}
      {showing && (
        <ShowScreen key={showing.number} season={{ number: showing.number, title: showing.title }}
          onClose={closeRoute} onChanged={load} />
      )}
      {bio && createPortal(
        <BioSheet person={bio.person} season={bio.season} returnFocusTo={bio.trigger} onClose={() => setBio(null)} />,
        document.body,
      )}
      {records.open && <RecordBook onClose={records.close} />}
      {browsing && <AllSeasons seasons={seasons} onPick={jump} onClose={closeAll} />}
      {settings && <SettingsDrawer seasons={seasons} onClose={closeSettings} onDataChanged={reload} />}
    </div>
    </SeasonNav.Provider>
  );
}
