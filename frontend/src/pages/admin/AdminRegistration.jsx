import { useState } from 'react';
import { useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { useAuth } from '../../context/AuthContext';
import {
  listRegistrationLinks,
  createRegistrationLink,
  deactivateRegistrationLink,
  activateRegistrationLink,
  deleteRegistrationLink,
  listPendingRegistrations,
  approvePendingRegistration,
  rejectPendingRegistration,
  resolveRegistrationUrl,
} from '../../api/registration';
import { getStudentOptions } from '../../api/students';
import DataTable from '../../components/DataTable';
import StudentAvatar from '../../components/StudentAvatar';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import { useToast } from '../../context/ToastContext';
import { formatDateTime, formatDate } from '../../utils/dateTime';

async function writeClipboardText(text) {
  if (navigator?.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Fallback below for restricted / non-HTTPS contexts
    }
  }
  const el = document.createElement('textarea');
  el.value = text;
  el.setAttribute('readonly', '');
  el.style.position = 'fixed';
  el.style.opacity = '0';
  document.body.appendChild(el);
  el.select();
  let ok = false;
  try {
    ok = document.execCommand('copy');
  } finally {
    document.body.removeChild(el);
  }
  return ok;
}

export default function AdminRegistration() {
  const { hostel } = useParams();
  const { session } = useAuth();
  const hostelLabel = session?.hostelCode === 'GIRLS' || hostel === 'girls' ? 'Girls Hostel' : 'Boys Hostel';

  const [tab, setTab] = useState('pending');
  const [statusFilter, setStatusFilter] = useState('PENDING');
  const links = useApi(listRegistrationLinks, [hostel, tab]);
  const pending = useApi(() => listPendingRegistrations(statusFilter), [hostel, tab, statusFilter]);

  const [showNewLink, setShowNewLink] = useState(false);
  const [reviewTarget, setReviewTarget] = useState(null);
  const [tempPasswordResult, setTempPasswordResult] = useState(null);
  const [copiedId, setCopiedId] = useState(null);
  const toast = useToast();

  const handleApprove = async (id, studentName, regNo) => {
    try {
      const result = await approvePendingRegistration(id);
      toast.success(`Registration approved for ${studentName || regNo}!`);
      setTempPasswordResult({
        name: studentName,
        registerNumber: regNo,
        temporaryPassword: result.temporary_password,
        usesStudentPassword: Boolean(result.uses_student_password || !result.temporary_password),
      });
      setReviewTarget(null);
      pending.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to approve registration.');
    }
  };

  const handleReject = async (id, note) => {
    try {
      await rejectPendingRegistration(id, note);
      toast.success('Registration rejected.');
      setReviewTarget(null);
      pending.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to reject registration.');
    }
  };

  const handleDeactivate = async (id) => {
    try {
      await deactivateRegistrationLink(id);
      toast.success('Link deactivated.');
      links.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to deactivate link.');
    }
  };

  const handleActivate = async (id) => {
    try {
      await activateRegistrationLink(id);
      toast.success('Link activated.');
      links.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to activate link.');
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Are you sure you want to remove or archive this registration link?')) return;
    try {
      const res = await deleteRegistrationLink(id);
      toast.success(res.message || 'Link removed.');
      links.reload();
    } catch (err) {
      toast.error(err.message || 'Failed to remove link.');
    }
  };

  const copyToClipboard = async (text, id) => {
    const ok = await writeClipboardText(text);
    if (ok) {
      setCopiedId(id);
      toast.success('Registration URL copied to clipboard!');
      setTimeout(() => setCopiedId((curr) => (curr === id ? null : curr)), 2000);
    } else {
      toast.error('Unable to copy automatically — please select and copy the URL.');
    }
  };

  return (
    <AppLayout>
      <div className="flex-between flex-wrap gap-16 mb-16">
        <div>
          <div className="flex gap-8" style={{ alignItems: 'center', marginBottom: 4 }}>
            <span className="badge badge-info">{hostelLabel}</span>
            <span className="badge badge-neutral">Admissions</span>
          </div>
          <h1 className="section-title">Student Registration &amp; Admissions</h1>
          <p className="section-sub">
            Generate shareable registration links and review student admission applications.
          </p>
        </div>

        <button type="button" className="btn btn-primary" onClick={() => setShowNewLink(true)}>
          + Generate Registration Link
        </button>
      </div>

      <div className="flex-between flex-wrap gap-12 mb-16">
        <div className="auth-tabs" style={{ maxWidth: 380, margin: 0 }}>
          <div
            className={`auth-tab ${tab === 'pending' ? 'active' : ''}`}
            onClick={() => setTab('pending')}
          >
            Pending Review ({pending.data?.length || 0})
          </div>
          <div
            className={`auth-tab ${tab === 'links' ? 'active' : ''}`}
            onClick={() => setTab('links')}
          >
            Registration Links ({links.data?.length || 0})
          </div>
        </div>

        {tab === 'pending' && (
          <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
            {['PENDING', 'APPROVED', 'REJECTED'].map((st) => (
              <button
                key={st}
                type="button"
                className={`btn btn-sm ${statusFilter === st ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setStatusFilter(st)}
              >
                {st.charAt(0) + st.slice(1).toLowerCase()}
              </button>
            ))}
          </div>
        )}
      </div>

      {tab === 'pending' && (
        <>
          {pending.loading && <LoadingBox />}
          {pending.error && <ErrorBox error={pending.error} onRetry={pending.reload} />}
          {pending.data && (
            <div className="card">
              <DataTable
                emptyLabel={`No ${statusFilter.toLowerCase()} registration applications found.`}
                columns={[
                  {
                    key: 'photo',
                    label: 'Photo',
                    render: (r) => (
                      <StudentAvatar
                        pendingId={r.id}
                        photoPath={r.photo_path}
                        name={r.name}
                        size="md"
                      />
                    ),
                  },
                  {
                    key: 'register_number',
                    label: 'Register No',
                    render: (r) => (
                      <span style={{ fontFamily: 'monospace', fontWeight: 600 }}>
                        {r.register_number}
                      </span>
                    ),
                  },
                  {
                    key: 'name',
                    label: 'Student',
                    render: (r) => (
                      <div>
                        <div style={{ fontWeight: 600 }}>{r.name}</div>
                        <div className="text-xs text-secondary">{r.email || '-'}</div>
                      </div>
                    ),
                  },
                  { key: 'department', label: 'Department', render: (r) => r.department || '-' },
                  { key: 'year', label: 'Year', render: (r) => r.year || '-' },
                  { key: 'student_mobile', label: 'Mobile', render: (r) => r.student_mobile || '-' },
                  {
                    key: 'status',
                    label: 'Status',
                    render: (r) => <Badge status={r.status}>{r.status}</Badge>,
                  },
                  {
                    key: 'created_at',
                    label: 'Submitted',
                    render: (r) => (
                      <span className="text-xs text-secondary" style={{ whiteSpace: 'nowrap' }}>
                        {formatDateTime(r.created_at)}
                      </span>
                    ),
                  },
                  {
                    key: 'actions',
                    label: 'Action',
                    render: (r) => (
                      <button
                        type="button"
                        className={`btn btn-sm ${r.status === 'PENDING' ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setReviewTarget(r)}
                      >
                        {r.status === 'PENDING' ? 'Review & Approve' : 'View Details'}
                      </button>
                    ),
                  },
                ]}
                rows={pending.data}
              />
            </div>
          )}
        </>
      )}

      {tab === 'links' && (
        <>
          {links.loading && <LoadingBox />}
          {links.error && <ErrorBox error={links.error} onRetry={links.reload} />}
          {links.data && (
            <div className="card">
              <DataTable
                emptyLabel="No registration links generated yet."
                columns={[
                  {
                    key: 'label',
                    label: 'Campaign / Token',
                    render: (r) => (
                      <div>
                        <div style={{ fontWeight: 600 }}>{r.label || 'Untitled Link'}</div>
                        <div className="text-xs text-secondary" style={{ fontFamily: 'monospace' }}>
                          {r.token.slice(0, 12)}...
                        </div>
                      </div>
                    ),
                  },
                  {
                    key: 'url',
                    label: 'Public Registration URL',
                    render: (r) => {
                      const fullUrl = resolveRegistrationUrl(r);
                      return (
                        <div className="reg-url-cell">
                          <code className="reg-url-code" title={fullUrl}>
                            {fullUrl}
                          </code>
                          <button
                            type="button"
                            className={`btn btn-xs ${copiedId === r.id ? 'btn-success' : 'btn-primary'}`}
                            style={{ flexShrink: 0 }}
                            onClick={() => copyToClipboard(fullUrl, r.id)}
                          >
                            {copiedId === r.id ? 'Copied!' : 'Copy'}
                          </button>
                          <a
                            href={r.form_path}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-secondary btn-xs"
                            style={{ flexShrink: 0, textDecoration: 'none' }}
                            title="Open registration form"
                          >
                            Open
                          </a>
                        </div>
                      );
                    },
                  },
                  {
                    key: 'submission_count',
                    label: 'Submissions',
                    render: (r) => (
                      <span style={{ fontWeight: 600, whiteSpace: 'nowrap' }}>
                        {r.submission_count}
                        {r.max_submissions ? ` / ${r.max_submissions}` : ' (Unlimited)'}
                      </span>
                    ),
                  },
                  {
                    key: 'status',
                    label: 'Status',
                    render: (r) => (
                      <Badge
                        status={
                          r.status === 'ACTIVE'
                            ? 'APPROVED'
                            : r.status === 'EXPIRED' || r.status === 'EXHAUSTED'
                            ? 'CANCELLED'
                            : 'DISABLED'
                        }
                      >
                        {r.status}
                      </Badge>
                    ),
                  },
                  {
                    key: 'created_at',
                    label: 'Created / Expires',
                    render: (r) => (
                      <div className="text-xs text-secondary" style={{ whiteSpace: 'nowrap' }}>
                        <div>{formatDate(r.created_at)}</div>
                        {r.expires_at && (
                          <div style={{ color: '#fbbf24' }}>Exp: {formatDateTime(r.expires_at)}</div>
                        )}
                      </div>
                    ),
                  },
                  {
                    key: 'actions',
                    label: 'Action',
                    render: (r) => (
                      <div className="flex gap-8">
                        {r.active ? (
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() => handleDeactivate(r.id)}
                          >
                            Deactivate
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() => handleActivate(r.id)}
                          >
                            Activate
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          style={{ color: '#f87171' }}
                          onClick={() => handleDelete(r.id)}
                          title="Delete or Archive Link"
                        >
                          Remove
                        </button>
                      </div>
                    ),
                  },
                ]}
                rows={links.data}
              />
            </div>
          )}
        </>
      )}

      {reviewTarget && (
        <ReviewPendingModal
          student={reviewTarget}
          onClose={() => setReviewTarget(null)}
          onApprove={(id, name, reg) => handleApprove(id, name, reg)}
          onReject={(id, note) => handleReject(id, note)}
        />
      )}

      {tempPasswordResult && (
        <TempPasswordModal
          result={tempPasswordResult}
          onClose={() => setTempPasswordResult(null)}
        />
      )}

      {showNewLink && (
        <NewLinkModal
          hostelLabel={hostelLabel}
          onClose={() => setShowNewLink(false)}
          onCreated={() => {
            setShowNewLink(false);
            setTab('links');
            links.reload();
          }}
        />
      )}
    </AppLayout>
  );
}

function ReviewPendingModal({ student, onClose, onApprove, onReject }) {
  const [rejectMode, setRejectMode] = useState(false);
  const [rejectNote, setRejectNote] = useState('');
  const [processing, setProcessing] = useState(false);

  const isPending = student.status === 'PENDING';

  const confirmApprove = async () => {
    setProcessing(true);
    await onApprove(student.id, student.name, student.register_number);
    setProcessing(false);
  };

  const confirmReject = async (e) => {
    e.preventDefault();
    setProcessing(true);
    await onReject(student.id, rejectNote.trim() || undefined);
    setProcessing(false);
  };

  return (
    <Modal title={`Application Review: ${student.name}`} onClose={onClose}>
      <div className="reg-review-header">
        <StudentAvatar
          pendingId={student.id}
          photoPath={student.photo_path}
          name={student.name}
          size="xl"
          shape="rounded"
        />
        <div style={{ minWidth: 0 }}>
          <h2 style={{ fontSize: 18, fontWeight: 700, margin: 0 }}>{student.name}</h2>
          <div className="text-sm text-secondary mt-4" style={{ fontFamily: 'monospace' }}>
            Reg No: <strong>{student.register_number}</strong>
          </div>
          <div className="flex flex-wrap gap-8 mt-8">
            <Badge status={student.status}>{student.status}</Badge>
            {student.link_label && <span className="badge badge-info">{student.link_label}</span>}
          </div>
        </div>
      </div>

      <div className="reg-details-grid">
        <div className="reg-detail-box">
          <span className="reg-detail-label">Department</span>
          <span className="reg-detail-value">{student.department || 'Not specified'}</span>
        </div>
        <div className="reg-detail-box">
          <span className="reg-detail-label">Academic Year</span>
          <span className="reg-detail-value">{student.year || 'Not specified'}</span>
        </div>
        <div className="reg-detail-box">
          <span className="reg-detail-label">Student Mobile</span>
          <span className="reg-detail-value">{student.student_mobile || 'Not provided'}</span>
        </div>
        <div className="reg-detail-box">
          <span className="reg-detail-label">Student Email</span>
          <span className="reg-detail-value">{student.email || 'Not provided'}</span>
        </div>
        <div className="reg-detail-box">
          <span className="reg-detail-label">Parent / Guardian</span>
          <span className="reg-detail-value">{student.parent_name || 'Not provided'}</span>
        </div>
        <div className="reg-detail-box">
          <span className="reg-detail-label">Parent Mobile</span>
          <span className="reg-detail-value">{student.parent_mobile || 'Not provided'}</span>
        </div>
      </div>

      {student.review_note && (
        <div className="reg-detail-box mb-16">
          <span className="reg-detail-label">Review Note</span>
          <span className="reg-detail-value">{student.review_note}</span>
        </div>
      )}

      {isPending ? (
        rejectMode ? (
          <form onSubmit={confirmReject}>
            <div className="field">
              <label>Reason for Rejection (optional)</label>
              <textarea
                className="input"
                rows={2}
                value={rejectNote}
                onChange={(e) => setRejectNote(e.target.value)}
                placeholder="e.g. Invalid register number, wrong department selected..."
              />
            </div>
            <div className="flex gap-8" style={{ justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setRejectMode(false)}
                disabled={processing}
              >
                Cancel
              </button>
              <button type="submit" className="btn btn-danger btn-sm" disabled={processing}>
                {processing ? 'Rejecting...' : 'Confirm Rejection'}
              </button>
            </div>
          </form>
        ) : (
          <div className="flex gap-12">
            <button
              type="button"
              className="btn btn-danger flex-1"
              onClick={() => setRejectMode(true)}
              disabled={processing}
            >
              Reject Application
            </button>
            <button
              type="button"
              className="btn btn-primary flex-1"
              onClick={confirmApprove}
              disabled={processing}
            >
              {processing ? 'Approving...' : 'Approve & Create Student'}
            </button>
          </div>
        )
      ) : (
        <button type="button" className="btn btn-secondary btn-block" onClick={onClose}>
          Close
        </button>
      )}
    </Modal>
  );
}

function TempPasswordModal({ result, onClose }) {
  const [copied, setCopied] = useState(false);

  const copyPassword = async () => {
    const ok = await writeClipboardText(result.temporaryPassword);
    if (ok) {
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    }
  };

  return (
    <Modal title="Student Account Activated!" onClose={onClose}>
      <div style={{ textAlign: 'center' }}>
        <div className="badge badge-success mb-12">Approved</div>
        <h3 style={{ fontSize: 18, fontWeight: 700, margin: '4px 0' }}>
          {result.name || 'Student'} Approved Successfully
        </h3>
        <p className="text-sm text-secondary">
          Register Number: <strong style={{ fontFamily: 'monospace' }}>{result.registerNumber}</strong>
        </p>

        {result.usesStudentPassword || !result.temporaryPassword ? (
          <div className="reg-temp-box" style={{ padding: '14px 16px' }}>
            <span className="reg-detail-label">Student-Selected Temporary Password</span>
            <p className="text-sm text-secondary mt-8" style={{ marginBottom: 0, lineHeight: 1.5 }}>
              The student will sign in using their register number and the temporary password they created during registration, and will be required to set a new permanent password upon first login.
            </p>
          </div>
        ) : (
          <>
            <div className="reg-temp-box">
              <span className="reg-detail-label">Generated Temporary Password (One-Time View)</span>
              <div className="reg-temp-code">{result.temporaryPassword}</div>
              <button
                type="button"
                className={`btn ${copied ? 'btn-success' : 'btn-primary'} btn-block mt-12`}
                onClick={copyPassword}
              >
                {copied ? 'Password Copied!' : 'Copy Temporary Password'}
              </button>
            </div>

            <p className="text-xs text-secondary mb-16" style={{ lineHeight: 1.5 }}>
              Share this temporary password securely with the student. They must set a new password upon first login.
            </p>
          </>
        )}

        <button type="button" className="btn btn-secondary btn-block" onClick={onClose}>
          Done / Close
        </button>
      </div>
    </Modal>
  );
}

function NewLinkModal({ hostelLabel, onClose, onCreated }) {
  const toast = useToast();
  const { data: options } = useApi(getStudentOptions, []);
  const [form, setForm] = useState({
    label: '',
    max_submissions: '',
    expires_at: '',
    restrict_year_id: '',
    restrict_department_id: '',
  });
  const [submitting, setSubmitting] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    if (form.max_submissions && Number(form.max_submissions) < 1) {
      toast.error('Max submissions must be at least 1.');
      return;
    }
    setSubmitting(true);
    try {
      const payload = {
        label: form.label.trim() || undefined,
        max_submissions: form.max_submissions ? Number(form.max_submissions) : undefined,
        expires_at: form.expires_at ? new Date(form.expires_at).toISOString() : undefined,
        restrict_year_id: form.restrict_year_id ? Number(form.restrict_year_id) : undefined,
        restrict_department_id: form.restrict_department_id ? Number(form.restrict_department_id) : undefined,
      };
      await createRegistrationLink(payload);
      toast.success('Registration link generated successfully.');
      onCreated();
    } catch (err) {
      toast.error(err.message || 'Failed to generate link.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Generate Registration Link — ${hostelLabel}`} onClose={onClose}>
      <form onSubmit={submit}>
        <div className="field">
          <label>Link Label / Campaign Name *</label>
          <input
            className="input"
            required
            value={form.label}
            onChange={(e) => setForm({ ...form, label: e.target.value })}
            placeholder={`e.g. 2026 Batch Admissions - ${hostelLabel}`}
          />
        </div>

        <div className="form-grid">
          <div className="field">
            <label>Max Submissions (optional)</label>
            <input
              className="input"
              type="number"
              min="1"
              value={form.max_submissions}
              onChange={(e) => setForm({ ...form, max_submissions: e.target.value })}
              placeholder="Leave blank for unlimited"
            />
          </div>

          <div className="field">
            <label>Expiry Date &amp; Time (optional)</label>
            <input
              className="input"
              type="datetime-local"
              value={form.expires_at}
              onChange={(e) => setForm({ ...form, expires_at: e.target.value })}
            />
          </div>
        </div>

        <div className="form-grid">
          <div className="field">
            <label>Restrict Academic Year (optional)</label>
            <select
              className="input"
              value={form.restrict_year_id}
              onChange={(e) => setForm({ ...form, restrict_year_id: e.target.value })}
            >
              <option value="">Any Year Allowed</option>
              {options?.years?.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.label}
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>Restrict Department (optional)</label>
            <select
              className="input"
              value={form.restrict_department_id}
              onChange={(e) => setForm({ ...form, restrict_department_id: e.target.value })}
            >
              <option value="">Any Department Allowed</option>
              {options?.departments?.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <button className="btn btn-primary btn-block" disabled={submitting}>
          {submitting ? 'Generating Link...' : 'Generate Registration Link'}
        </button>
      </form>
    </Modal>
  );
}
