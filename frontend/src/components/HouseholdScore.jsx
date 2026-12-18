import { useContext, useEffect, useState } from 'react';
import { getOverallScore } from '../api';
import { Session } from '../session';
import StepTable from './StepTable';

/**
 * The household's score across every season played along with. A card on the home screen: each person's total, and
 * on tap the total season by season and how right each person was at each kind of step. Nothing shows until
 * a season has results.
 */
export default function HouseholdScore({ stamp }) {
  const { viewer } = useContext(Session);
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let live = true;
    getOverallScore().then((result) => live && setData(result)).catch(() => {});
    return () => { live = false; };
  }, [stamp]);

  if (!data || data.seasons.length === 0) return null;
  const me = viewer?.id;
  const ranked = [...data.members].sort((a, b) => data.totals[b.id] - data.totals[a.id] || a.id - b.id);
  const name = (m) => (m.id === me ? 'You' : m.name);

  return (
    <section className="household-score" aria-label="Household score">
      <button className="hs-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <h2>Household score</h2>
        <span className="hs-totals">
          {ranked.map((m) => (
            <span key={m.id} className="hs-person"><b>{data.totals[m.id]}</b><small>{name(m)}</small></span>
          ))}
        </span>
      </button>
      {open && (
        <div className="hs-body">
          <table className="step-table">
            <caption>By season</caption>
            <thead>
              <tr><td />{ranked.map((m) => <th key={m.id} scope="col">{name(m)}</th>)}</tr>
            </thead>
            <tbody>
              {data.seasons.map((s) => (
                <tr key={s.number}>
                  <th scope="row">S{s.number} {s.title}{s.status === 'in_progress' ? ' (watching)' : ''}</th>
                  {ranked.map((m) => <td key={m.id}>{s.totals[m.id] ?? 0}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <StepTable members={ranked} kinds={data.kinds} me={me} caption="Right by step, every season" />
        </div>
      )}
    </section>
  );
}
