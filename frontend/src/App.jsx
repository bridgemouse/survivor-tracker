import { useCallback, useEffect, useState } from 'react';
import { getRoads, getSeasons } from './api';
import { activeFilters, applyFilters, DEFAULT_FILTERS } from './filters';
import ListControls from './components/ListControls';
import FilterPanel from './components/FilterPanel';
import SearchBox from './components/SearchBox';
import SeasonCard from './components/SeasonCard';
import { FilterIcon, GearIcon } from './components/icons';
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

  const load = useCallback(() => {
    getRoads().then(setRoads).catch(() => {});
    return getSeasons().then(setSeasons).catch((e) => setError(e.message));
  }, []);
  const closeFilters = useCallback(() => setFiltering(false), []);
  useEffect(() => { load(); }, [load]);

  const closeSettings = useCallback(() => { setSettings(false); load(); }, [load]);

  function jump(number) {
    setFilters(DEFAULT_FILTERS);
    setExpanded(number);
    setTimeout(() => document.getElementById(`season-${number}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  }

  const visible = applyFilters(seasons, filters, roads);
  const switchedOn = activeFilters(filters, roads).length;
  return (
    <div className="app">
      <header>
        <div className="masthead">
          <h1>Survivor Tracker</h1>
          <button className="icon-btn" aria-label="Open settings" onClick={() => setSettings(true)}><GearIcon /></button>
        </div>
        <SeasonTrail seasons={seasons} />
        <div className="search-row">
          <SearchBox onJump={jump} />
          <button className="filter-open" aria-label="Filters" onClick={() => setFiltering(true)}>
            <FilterIcon />
            {switchedOn > 0 && <span className="filter-count" aria-hidden="true">{switchedOn}</span>}
          </button>
        </div>
        <NowWatching seasons={seasons} />
        <ListControls filters={filters} roads={roads} onChange={setFilters} />
      </header>
      {error && <p className="error">Could not load seasons: {error}</p>}
      {!error && seasons.length === 0 && <p className="muted">No data yet. Open settings and press Refresh data.</p>}
      <ul className="seasons">
        {visible.map((s) => (
          <SeasonCard key={s.number} season={s} expanded={expanded === s.number}
            onToggle={() => setExpanded(expanded === s.number ? null : s.number)}
            onStatusChanged={load} />
        ))}
      </ul>
      {seasons.length > 0 && visible.length === 0 && (
        <p className="muted">No seasons match these filters. <button className="chip" onClick={() => setFilters(DEFAULT_FILTERS)}>Clear all</button></p>
      )}
      {filtering && (
        <FilterPanel seasons={seasons} roads={roads} filters={filters} matches={visible.length} onChange={setFilters} onClose={closeFilters} />
      )}
      {settings && <SettingsDrawer seasons={seasons} onClose={closeSettings} onDataChanged={load} />}
    </div>
  );
}
