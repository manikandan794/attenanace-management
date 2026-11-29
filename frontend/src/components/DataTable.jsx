import { EmptyBox } from './StateBox';

/**
 * columns: [{ key, label, render?(row) }]
 * Renders a horizontally-scrollable table on small screens instead of
 * letting content overflow the viewport (section 29).
 */
export default function DataTable({ columns, rows, emptyLabel, rowKey = 'id' }) {
  if (!rows || rows.length === 0) return <EmptyBox label={emptyLabel} />;
  return (
    <div className="table-wrap">
      <table className="data-table">
        <thead>
          <tr>{columns.map((c) => <th key={c.key}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row[rowKey] ?? JSON.stringify(row)}>
              {columns.map((c) => (
                <td key={c.key}>{c.render ? c.render(row) : (row[c.key] ?? '-')}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
