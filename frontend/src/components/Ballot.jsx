/** A parchment slip: the calls made so far, written in marker. Children sit under them, on the same parchment. */
export default function Ballot({ rows, label, children }) {
  return (
    <div className="ballot" role="group" aria-label={label}>
      <dl>
        {rows.map(([name, value]) => (
          <div key={name}><dt>{name}</dt><dd>{value || ' '}</dd></div>
        ))}
      </dl>
      {children}
    </div>
  );
}
