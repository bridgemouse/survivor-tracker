import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { getRoads, getSeasons } from './api';
import { applyFilters, byEra, DEFAULT_FILTERS } from './filters';
import { SeasonNav } from './nav';
import title from './assets/title.webp';
import AllSeasons from './components/AllSeasons';
import ListControls from './components/ListControls';
import FilterPanel from './components/FilterPanel';
import SearchBox from './components/SearchBox';
import SeasonCard from './components/SeasonCard';
import { CloseIcon, GearIcon, SearchIcon } from './components/icons';
import NowWatching from './components/NowWatching';
import SettingsDrawer from './components/SettingsDrawer';
import SeasonTrail from './components/SeasonTrail';

export default function App() {
  const [seasons, setSeasons] = useState([]);
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [expanded, setExpanded] = useState(null);
  const [error, setError] = useState(null);
  const [settings, setSettings] = useState(false);
  const [roads, setRoads] = useState([]);
  const [filtering, setFiltering] = useState(false);
  const [searching, setSearching] = useState(false);
  const [searchClosing, setSearchClosing] = useState(false);
  const [browsing, setBrowsing] = useState(false);
  const searchButton = useRef(null);

  const load = useCallback(() => {
    getRoads().then(setRoads).catch(() => {});
    return getSeasons().then(setSeasons).catch((e) => setError(e.message));
  }, []);
  const closeFilters = useCallback(() => setFiltering(false), []);
  const closeAll = useCallback(() => setBrowsing(false), []);
  const searchClosed = useCallback(() => { setSearching(false); setSearchClosing(false); }, []);
  const searchOpen = searching && !searchClosing;
  useEffect(() => { load(); }, [load]);

  const closeSettings = useCallback(() => { setSettings(false); load(); }, [load]);

  function jump(number) {
    setFilters(DEFAULT_FILTERS);
    setExpanded(number);
    searchClosed();
    setBrowsing(false);
    setTimeout(() => document.getElementById(`season-${number}`)?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }), 50);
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
    <SeasonNav.Provider value={{ jump, titleOf, logoOf }}>
    <div className="app">
      <header>
        <div className={searchOpen ? 'masthead searching' : 'masthead'}>
          <h1><img src={title} alt="Survivor Tracker" width="1080" height="122" /></h1>
          {searching && <SearchBox onJump={jump} onClose={closeSearch} closing={searchClosing} onClosed={searchClosed} />}
          <button ref={searchButton} className="icon-btn search-toggle" aria-label="Search castaways" aria-expanded={searchOpen} onClick={toggleSearch}>
            {searchOpen ? <CloseIcon /> : <SearchIcon />}
          </button>
          <button className="icon-btn" aria-label="Open settings" onClick={() => setSettings(true)}><GearIcon /></button>
        </div>
        <SeasonTrail seasons={seasons} onOpen={() => setBrowsing(true)} />
        <NowWatching seasons={seasons} onChanged={load} />
      </header>
      <ListControls filters={filters} roads={roads} onChange={setFilters} onOpenFilters={() => setFiltering(true)} />
      {error && <p className="error">Could not load seasons: {error}</p>}
      {!error && seasons.length === 0 && <p className="muted">No data yet. Open settings and press Refresh data.</p>}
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
      {browsing && <AllSeasons seasons={seasons} onPick={jump} onClose={closeAll} />}
      {settings && <SettingsDrawer seasons={seasons} onClose={closeSettings} onDataChanged={load} />}
    </div>
    </SeasonNav.Provider>
  );
}
