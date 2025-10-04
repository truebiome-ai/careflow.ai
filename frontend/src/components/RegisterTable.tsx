export default function RegisterTable({ rows }: { rows: Array<{ id: string; ts: string; merchant: string; amount_cents: number }> }) {
  if (!rows.length) return <p>No entries yet.</p>
  const fmt = (cents: number) => `$${(cents / 100).toFixed(2)}`
  return (
    <table width="100%" cellPadding={8} style={{ borderCollapse: 'collapse' }}>
      <thead>
        <tr>
          <th align="left">Date</th>
          <th align="left">Merchant</th>
          <th align="right">Amount</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.id} style={{ borderTop: '1px solid #ddd' }}>
            <td>{new Date(r.ts).toLocaleString()}</td>
            <td>{r.merchant}</td>
            <td align="right">{fmt(r.amount_cents)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
