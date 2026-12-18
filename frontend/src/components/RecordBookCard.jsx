import { useEffect, useState } from 'react';
import { getRecords } from '../api';

/** The home screen's way into the record book: how many of the seasons it counts, with spoilers on. */
export default function RecordBookCard({ stamp, onOpen }) {
  const [counted, setCounted] = useState(null);

  useEffect(() => {
    let live = true;
    getRecords('on').then((r) => live && setCounted({ seasons: r.seasons, total: r.total_seasons })).catch(() => {});
    return () => { live = false; };
  }, [stamp]);

  if (!counted || counted.total === 0) return null;
  return (
    <a className="record-card" href="#records" onClick={onOpen}>
      <h2>Record book</h2>
      <span>Counts {counted.seasons} of {counted.total} seasons</span>
    </a>
  );
}
