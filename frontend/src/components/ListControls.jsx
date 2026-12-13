import { activeFilters, VIEWS } from '../filters';
import { CloseIcon, FilterIcon } from './icons';

export default function ListControls({ filters, roads, onChange, onOpenFilters }) {
  const view = filters.statuses[0] ?? 'all';
  const chips = activeFilters(filters, roads);
  const road = roads.find((r) => r.season.number === filters.road);
  return (
    <>
      {/* A sibling of the list, so it can stay stuck to the top while the list scrolls. */}
      <div className="view-bar">
        <div className="segmented" role="group" aria-label="Show">
          {VIEWS.map(([key, label, statuses]) => (
            <button key={key} className={view === key ? 'active' : ''} aria-pressed={view === key} onClick={() => onChange({ ...filters, statuses })}>{label}</button>
          ))}
        </div>
        <button className="filter-open" aria-label="Filters" onClick={onOpenFilters}>
          <FilterIcon />
          {chips.length > 0 && <span className="filter-count" aria-hidden="true">{chips.length}</span>}
        </button>
      </div>
      {chips.length > 0 && (
        <div className="filter-chips">
          {chips.map((c) => (
            <button key={c.key} className="chip on removable" aria-label={`Remove filter: ${c.label}`} onClick={() => onChange({ ...filters, ...c.clear })}>
              {c.label}<CloseIcon />
            </button>
          ))}
        </div>
      )}
      {road && (
        <p className="road-banner">
          {road.watched === road.total
            ? `You've seen every season on this list. ${road.season.title} is ready to watch.`
            : `${road.watched} of ${road.total} watched. ${road.kind === 'winners' ? 'These are the seasons its players won.' : 'These are the earlier seasons its players were on.'}`}
        </p>
      )}
    </>
  );
}
