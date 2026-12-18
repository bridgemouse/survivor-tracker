// Which steps people were right about: "3/4" is three right out of four called, once their results were in.
const ORDER = ['reward', 'immunity', 'tribal', 'choice', 'fire', 'final'];
const LABEL = { reward: 'Reward', immunity: 'Immunity', tribal: 'Council', choice: 'Pick', fire: 'Fire', final: 'Winner' };

export default function StepTable({ members, kinds, me, caption = 'Right by step' }) {
  const present = ORDER.filter((k) => members.some((m) => kinds?.[m.id]?.[k]?.cast > 0));
  if (present.length === 0) return null;
  return (
    <table className="step-table">
      <caption>{caption}</caption>
      <thead>
        <tr><td />{present.map((k) => <th key={k} scope="col">{LABEL[k]}</th>)}</tr>
      </thead>
      <tbody>
        {members.map((m) => (
          <tr key={m.id}>
            <th scope="row">{m.id === me ? 'You' : m.name}</th>
            {present.map((k) => {
              const got = kinds?.[m.id]?.[k];
              return <td key={k}>{got ? `${got.right}/${got.cast}` : '—'}</td>;
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
