import { useEffect, useState } from 'react';
import { listStudents } from '../api/students';

/**
 * Debounced register-number/name search dropdown. Selecting a result
 * calls onSelect with the full student summary object (student_pk,
 * register_number, name, ...) - callers use student.student_pk, never
 * ask the admin to retype a register number.
 */
export default function StudentPicker({ onSelect, placeholder = 'Search by register number or name...' }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!query || query.length < 2 || selected) {
      setResults([]);
      return undefined;
    }
    setLoading(true);
    const handle = setTimeout(() => {
      listStudents({ search: query, page_size: 8 })
        .then((data) => setResults(data.students))
        .finally(() => setLoading(false));
    }, 300);
    return () => clearTimeout(handle);
  }, [query, selected]);

  const pick = (student) => {
    setSelected(student);
    setQuery(`${student.register_number} - ${student.name}`);
    setResults([]);
    onSelect(student);
  };

  const clear = () => {
    setSelected(null);
    setQuery('');
    onSelect(null);
  };

  return (
    <div style={{ position: 'relative' }}>
      <input
        className="input"
        placeholder={placeholder}
        value={query}
        onChange={(e) => { setQuery(e.target.value); if (selected) clear(); }}
      />
      {selected && (
        <button type="button" className="btn btn-ghost btn-sm" style={{ position: 'absolute', right: 4, top: 4 }}
          onClick={clear}>
          Change
        </button>
      )}
      {!selected && (loading || results.length > 0) && (
        <div className="card" style={{ position: 'absolute', zIndex: 10, width: '100%', marginTop: 4, padding: 8 }}>
          {loading && <div className="text-sm text-secondary">Searching...</div>}
          {!loading && results.map((s) => (
            <div key={s.student_pk} onClick={() => pick(s)}
              style={{ padding: '8px 10px', cursor: 'pointer', borderRadius: 6 }}
              onMouseEnter={(e) => e.currentTarget.style.background = 'var(--bg-elevated)'}
              onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}>
              <div style={{ fontWeight: 600, fontSize: 13 }}>{s.register_number} - {s.name}</div>
              <div className="text-sm text-secondary">
                {[s.department, s.year, s.room ? `Room ${s.room}` : null].filter(Boolean).join(' \u00b7 ')}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
