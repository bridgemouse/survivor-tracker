import { countryOf, DEFAULT_FILTERS, ERAS, sortRoads } from '../filters';
import useDialog from '../useDialog';
import { CloseIcon } from './icons';

export default function FilterPanel({ seasons, roads, filters, matches, onChange, onClose }) {
  const ref = useDialog(onClose);
  const era = filters.from === '' && filters.to === '' ? '' : `${filters.from}-${filters.to}`;
  const countries = [...new Set(seasons.map(countryOf).filter(Boolean))].sort();

  const set = (patch) => onChange({ ...filters, ...patch });

  return (
    <div className="panel-backdrop" onClick={onClose}>
      <div className="panel" role="dialog" aria-modal="true" aria-label="Filters" tabIndex={-1} ref={ref} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h2>Filters</h2>
          <button className="icon-btn" aria-label="Close filters" onClick={onClose}><CloseIcon /></button>
        </div>
        <div className="panel-body">
          <h3>Era</h3>
          <div className="eras" role="group" aria-label="Era">
            {ERAS.map(([value, name, covers]) => {
              const on = era === value;
              const [from, to] = on ? ['', ''] : value.split('-');
              return (
                <button key={value} className={on ? 'era on' : 'era'} aria-pressed={on} onClick={() => set({ from, to })}>
                  <span className="era-name">{name}</span>
                  <span className="era-covers">{covers}</span>
                </button>
              );
            })}
          </div>

          <h3>Location</h3>
          <select aria-label="Location" value={filters.country} onChange={(e) => set({ country: e.target.value })}>
            <option value="">Anywhere</option>
            {countries.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>

          <button className={filters.returneeOnly ? 'chip on toggle' : 'chip toggle'} aria-pressed={filters.returneeOnly} onClick={() => set({ returneeOnly: !filters.returneeOnly })}>
            Returnee seasons only
          </button>

          {roads.length > 0 && (
            <>
              <h3>Road to</h3>
              <p className="muted">What to watch before a returnee season. Closest first.</p>
              <ul className="road-list">
                {sortRoads(roads).map((r) => {
                  const on = filters.road === r.season.number;
                  const left = r.total - r.watched;
                  return (
                    <li key={r.season.number}>
                      <button className={on ? 'road on' : 'road'} aria-pressed={on} onClick={() => set({ road: on ? null : r.season.number })}>
                        <span className="road-title">{r.season.title}</span>
                        <span className="road-count">{left ? `${left} to go` : 'Ready to watch'}</span>
                        <span className="pips" aria-hidden="true">
                          {Array.from({ length: r.total }, (_, i) => <i key={i} className={i < r.watched ? 'lit' : ''} />)}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>
        <div className="panel-foot">
          <button className="chip" onClick={() => onChange({ ...DEFAULT_FILTERS, statuses: filters.statuses })}>Clear all</button>
          <button className="primary" onClick={onClose}>Show {matches} {matches === 1 ? 'season' : 'seasons'}</button>
        </div>
      </div>
    </div>
  );
}
