import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { listStudents, createStudent, getStudentOptions } from '../../api/students';
import { listRooms } from '../../api/rooms';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import StudentAvatar from '../../components/StudentAvatar';
import DeleteStudentModal from '../../components/DeleteStudentModal';
import EditStudentModal from '../../components/EditStudentModal';
import { useToast } from '../../context/ToastContext';

export default function AdminStudents() {
  const { hostel } = useParams();
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [filterYear, setFilterYear] = useState('');
  const [filterDept, setFilterDept] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [options, setOptions] = useState({ years: [], departments: [] });
  const [page, setPage] = useState(1);
  const [showCreate, setShowCreate] = useState(false);
  const [studentToDelete, setStudentToDelete] = useState(null);
  const [studentToEdit, setStudentToEdit] = useState(null);
  const pageSize = 20;

  useEffect(() => {
    getStudentOptions().then(setOptions).catch(() => {});
  }, [hostel]);

  const { data, loading, error, reload } = useApi(
    () => listStudents({
      search: search || undefined,
      year_id: filterYear ? Number(filterYear) : undefined,
      department_id: filterDept ? Number(filterDept) : undefined,
      active: filterStatus === '' ? undefined : filterStatus === 'true',
      page,
      page_size: pageSize,
    }),
    [hostel, search, filterYear, filterDept, filterStatus, page],
  );

  const totalPages = data ? Math.max(Math.ceil(data.total / pageSize), 1) : 1;

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <h1 className="section-title">Student Profiles</h1>
          <p className="section-sub">{data ? `${data.total} students` : 'Loading...'}</p>
        </div>
        <div className="filter-toolbar">
          <input className="input" placeholder="Search register number or name..." value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }} style={{ width: 220 }} />
          <select className="input" style={{ width: 130 }} value={filterYear}
            onChange={(e) => { setFilterYear(e.target.value); setPage(1); }}>
            <option value="">All Years</option>
            {(options.years || []).map((y) => (
              <option key={y.id} value={y.id}>{y.label}</option>
            ))}
          </select>
          <select className="input" style={{ width: 140 }} value={filterDept}
            onChange={(e) => { setFilterDept(e.target.value); setPage(1); }}>
            <option value="">All Depts</option>
            {(options.departments || []).map((d) => (
              <option key={d.id} value={d.id}>{d.code}</option>
            ))}
          </select>
          <select className="input" style={{ width: 120 }} value={filterStatus}
            onChange={(e) => { setFilterStatus(e.target.value); setPage(1); }}>
            <option value="">All Status</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </select>
          <button className="btn btn-primary" onClick={() => setShowCreate(true)}>+ Register Student</button>
        </div>
      </div>

      {loading && <LoadingBox />}
      {error && <ErrorBox error={error} onRetry={reload} />}
      {data && (
        <>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 54 }}>Photo</th>
                  <th>Register Number</th><th>Name</th><th>Year</th><th>Department</th>
                  <th>Room</th><th>Face</th><th>Status</th>
                  <th style={{ width: 160, textAlign: 'right' }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {data.students.map((s) => (
                  <tr key={s.student_pk} style={{ cursor: 'pointer' }}
                      onClick={() => navigate(`/admin/${hostel}/students/${s.student_pk}`)}>
                    <td>
                      <StudentAvatar
                        studentPk={s.student_pk}
                        photoPath={s.photo_path}
                        name={s.name}
                        size="md"
                      />
                    </td>
                    <td className="font-mono font-medium">{s.register_number}</td>
                    <td className="font-medium">{s.name}</td>
                    <td>{s.year || '-'}</td>
                    <td>{s.department || '-'}</td>
                    <td>{s.room || '-'}</td>
                    <td><Badge status={s.face_registered ? 'APPROVED' : 'PENDING'}>{s.face_registered ? 'Registered' : 'Pending'}</Badge></td>
                    <td><Badge status={s.active ? 'APPROVED' : 'CANCELLED'}>{s.active ? 'Active' : 'Inactive'}</Badge></td>
                    <td onClick={(e) => e.stopPropagation()} style={{ textAlign: 'right' }}>
                      <div className="flex gap-4" style={{ justifyContent: 'flex-end' }}>
                        <button
                          className="btn btn-ghost btn-sm"
                          style={{ padding: '4px 8px' }}
                          title="View student profile"
                          onClick={() => navigate(`/admin/${hostel}/students/${s.student_pk}`)}
                        >
                          View
                        </button>
                        <button
                          className="btn btn-ghost btn-sm"
                          style={{ padding: '4px 8px' }}
                          title="Edit student details"
                          onClick={() => setStudentToEdit(s)}
                        >
                          Edit
                        </button>
                        <button
                          className="btn btn-ghost btn-sm"
                          style={{ padding: '4px 8px', color: 'var(--danger, #ef4444)' }}
                          title="Remove or archive student"
                          onClick={() => setStudentToDelete(s)}
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {data.students.length === 0 && (
                  <tr><td colSpan={9} className="text-sm text-secondary" style={{ textAlign: 'center', padding: 24 }}>No students found.</td></tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="flex gap-8 mt-16" style={{ justifyContent: 'center', alignItems: 'center' }}>
            <button className="btn btn-secondary btn-sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span className="text-sm text-secondary">Page {page} of {totalPages}</span>
            <button className="btn btn-secondary btn-sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </>
      )}

      {showCreate && (
        <CreateStudentModal onClose={() => setShowCreate(false)} onCreated={() => { setShowCreate(false); reload(); }} />
      )}

      {studentToEdit && (
        <EditStudentModal
          student={studentToEdit}
          studentPk={studentToEdit.student_pk}
          onClose={() => setStudentToEdit(null)}
          onUpdated={() => {
            setStudentToEdit(null);
            reload();
          }}
        />
      )}

      {studentToDelete && (
        <DeleteStudentModal
          student={studentToDelete}
          hostel={hostel}
          onClose={() => setStudentToDelete(null)}
          onDeleted={() => {
            setStudentToDelete(null);
            reload();
          }}
        />
      )}
    </AppLayout>
  );
}

function CreateStudentModal({ onClose, onCreated }) {
  const toast = useToast();
  const [form, setForm] = useState({
    register_number: '', name: '', student_mobile: '', email: '',
    parent_name: '', parent_mobile: '', year_id: '', department_id: '', room_id: '',
  });
  const [options, setOptions] = useState({ years: [], departments: [] });
  const [rooms, setRooms] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [createdResult, setCreatedResult] = useState(null);

  useEffect(() => {
    getStudentOptions().then(setOptions).catch(() => {});
    listRooms(true).then((data) => {
      setRooms((data || []).filter((r) => r.allocation_enabled && !r.staff_room && r.available_count > 0));
    }).catch(() => {});
  }, []);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const payload = {
        ...form,
        year_id: form.year_id ? Number(form.year_id) : undefined,
        department_id: form.department_id ? Number(form.department_id) : undefined,
        room_id: form.room_id ? Number(form.room_id) : undefined,
      };
      const result = await createStudent(payload);
      setCreatedResult(result);
    } catch (err) {
      toast.error(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  if (createdResult) {
    return (
      <Modal title="Student Registered" onClose={onCreated}>
        <div className="error-banner" style={{ background: 'var(--success-bg)', color: 'var(--success)', borderColor: 'rgba(34,197,94,0.35)' }}>
          Save this temporary password now - it will not be shown again.
        </div>
        <div className="card" style={{ marginBottom: 16 }}>
          <div className="text-sm text-secondary">Register Number</div>
          <div style={{ fontWeight: 700, fontSize: 16 }}>{createdResult.register_number}</div>
          <div className="text-sm text-secondary mt-16">Temporary Password</div>
          <div style={{ fontWeight: 700, fontSize: 16, fontFamily: 'monospace' }}>{createdResult.temporary_password}</div>
        </div>
        <button className="btn btn-primary btn-block" onClick={onCreated}>Done</button>
      </Modal>
    );
  }

  return (
    <Modal title="Register Student" onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field"><label>Register Number *</label>
          <input className="input" required value={form.register_number}
            onChange={(e) => setForm({ ...form, register_number: e.target.value })} />
        </div>
        <div className="field"><label>Name *</label>
          <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </div>
        <div className="form-grid">
          <div className="field">
            <label>Year</label>
            <select className="input" value={form.year_id} onChange={(e) => setForm({ ...form, year_id: e.target.value })}>
              <option value="">Select Year...</option>
              {(options.years || []).map((y) => (
                <option key={y.id} value={y.id}>{y.label}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Department</label>
            <select className="input" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
              <option value="">Select Department...</option>
              {(options.departments || []).map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
              ))}
            </select>
          </div>
        </div>
        <div className="field">
          <label>Assign Initial Room (optional)</label>
          <select className="input" value={form.room_id} onChange={(e) => setForm({ ...form, room_id: e.target.value })}>
            <option value="">No initial room (assign later)</option>
            {rooms.map((r) => (
              <option key={r.room_id} value={r.room_id}>
                Room {r.room_number} ({r.available_count} beds free)
              </option>
            ))}
          </select>
        </div>
        <div className="form-grid">
          <div className="field"><label>Student Mobile</label>
            <input className="input" value={form.student_mobile} onChange={(e) => setForm({ ...form, student_mobile: e.target.value })} />
          </div>
          <div className="field"><label>Email</label>
            <input className="input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </div>
          <div className="field"><label>Parent/Guardian Name</label>
            <input className="input" value={form.parent_name} onChange={(e) => setForm({ ...form, parent_name: e.target.value })} />
          </div>
          <div className="field"><label>Parent/Guardian Mobile</label>
            <input className="input" value={form.parent_mobile} onChange={(e) => setForm({ ...form, parent_mobile: e.target.value })} />
          </div>
        </div>
        <p className="text-sm text-secondary">
          A username and temporary password are generated automatically - the username is the register number above.
        </p>
        <button className="btn btn-primary btn-block" disabled={submitting}>{submitting ? 'Creating...' : 'Create'}</button>
      </form>
    </Modal>
  );
}
