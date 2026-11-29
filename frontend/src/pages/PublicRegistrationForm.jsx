import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { LoadingBox, ErrorBox } from '../components/StateBox';
import { useApi } from '../hooks/useApi';
import { getPublicFormInfo, submitRegistration } from '../api/registration';
import { formatDateTime } from '../utils/dateTime';

const MAX_PHOTO_BYTES = 5 * 1024 * 1024;

export default function PublicRegistrationForm() {
  const { token } = useParams();
  const { data: linkInfo, loading, error } = useApi(() => getPublicFormInfo(token), [token]);

  const [form, setForm] = useState({
    register_number: '',
    name: '',
    student_mobile: '',
    email: '',
    parent_name: '',
    parent_mobile: '',
    year_id: '',
    department_id: '',
  });
  const [photo, setPhoto] = useState(null);
  const [photoPreview, setPhotoPreview] = useState(null);
  const [photoError, setPhotoError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [submitError, setSubmitError] = useState(null);

  useEffect(() => {
    return () => {
      if (photoPreview) URL.revokeObjectURL(photoPreview);
    };
  }, [photoPreview]);

  if (loading) {
    return (
      <div className="reg-public-shell">
        <LoadingBox />
      </div>
    );
  }

  if (error) {
    return (
      <div className="reg-public-shell" style={{ justifyContent: 'center' }}>
        <div className="card reg-public-card" style={{ maxWidth: 440 }}>
          <div className="landing-eyebrow">Registration Unavailable</div>
          <ErrorBox error={error} />
          <p className="text-sm text-secondary mt-12">
            Please contact your hostel administrator for an updated registration link.
          </p>
          <div className="mt-16">
            <Link to="/" className="btn btn-secondary btn-block">
              &larr; Back to Main Page
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const handlePhoto = (e) => {
    const file = e.target.files?.[0];
    setPhotoError(null);
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setPhotoError('Please choose a JPEG, PNG, or WEBP image.');
      return;
    }
    if (file.size > MAX_PHOTO_BYTES) {
      setPhotoError('Photo must be under 5 MB.');
      return;
    }
    if (photoPreview) URL.revokeObjectURL(photoPreview);
    setPhoto(file);
    setPhotoPreview(URL.createObjectURL(file));
  };

  const submit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setSubmitError(null);

    const regNo = form.register_number.trim();
    const fullName = form.name.trim();
    if (!regNo || !fullName) {
      setSubmitError('Register number and full name are required.');
      return;
    }
    if (photoError) {
      setSubmitError('Please fix the profile photo error before submitting.');
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        ...form,
        register_number: regNo,
        name: fullName,
        student_mobile: form.student_mobile.trim(),
        email: form.email.trim(),
        parent_name: form.parent_name.trim(),
        parent_mobile: form.parent_mobile.trim(),
        year_id: linkInfo.restrict_year_id || form.year_id || undefined,
        department_id: linkInfo.restrict_department_id || form.department_id || undefined,
      };
      const response = await submitRegistration(token, payload, photo);
      setResult(response);
    } catch (err) {
      setSubmitError(err?.message || 'Unable to submit registration. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  if (result) {
    const hostelPath = linkInfo?.hostel_code ? `/auth/${linkInfo.hostel_code.toLowerCase()}` : '/';
    return (
      <div className="reg-public-shell" style={{ justifyContent: 'center' }}>
        <div className="card reg-public-card" style={{ maxWidth: 460, textAlign: 'center' }}>
          <div className="landing-eyebrow">{result.hostel_name || linkInfo?.hostel_name || 'RRASE Hostel'}</div>
          <h2 style={{ margin: '8px 0' }}>Registration Submitted!</h2>
          <div className="badge badge-success mb-16">Pending Admin Review</div>
          <p className="text-secondary text-sm" style={{ lineHeight: 1.6 }}>
            Your admission application (ID #{result.submission_id}) has been saved securely for review by{' '}
            <strong>{result.hostel_name || linkInfo?.hostel_name}</strong> administration.
            Once approved, you will receive your login credentials.
          </p>
          <div className="flex flex-wrap gap-12 mt-24">
            <Link to={hostelPath} className="btn btn-primary flex-1">
              Go to Student Login
            </Link>
            <Link to="/" className="btn btn-secondary flex-1">
              Main Page
            </Link>
          </div>
        </div>
      </div>
    );
  }

  const effectiveYearId = linkInfo.restrict_year_id ? String(linkInfo.restrict_year_id) : form.year_id;
  const effectiveDeptId = linkInfo.restrict_department_id ? String(linkInfo.restrict_department_id) : form.department_id;
  const remainingSlots =
    linkInfo.max_submissions != null ? Math.max(0, linkInfo.max_submissions - (linkInfo.submission_count || 0)) : null;

  return (
    <div className="reg-public-shell">
      <div style={{ maxWidth: 520, width: '100%', marginBottom: 12 }}>
        <Link to="/" className="text-sm text-secondary" style={{ textDecoration: 'none' }}>
          &larr; Back to Main Page
        </Link>
      </div>

      <div style={{ maxWidth: 520, width: '100%', textAlign: 'center', marginBottom: 18 }}>
        <div className="landing-eyebrow">{linkInfo.hostel_name}</div>
        <h1 className="landing-title" style={{ fontSize: 26, margin: '6px 0 8px' }}>
          Student Hostel Registration
        </h1>
        <p className="landing-subtitle" style={{ marginBottom: 8 }}>
          {linkInfo.label || 'Fill in your admission details accurately for warden review.'}
        </p>
        <div className="flex flex-wrap gap-8" style={{ justifyContent: 'center' }}>
          {remainingSlots !== null && (
            <span className="badge badge-info">
              {remainingSlots} slot{remainingSlots === 1 ? '' : 's'} remaining
            </span>
          )}
          {linkInfo.expires_at && (
            <span className="badge badge-warning">Expires {formatDateTime(linkInfo.expires_at)}</span>
          )}
        </div>
      </div>

      <div className="card reg-public-card">
        {submitError && <div className="error-banner">{submitError}</div>}
        <form onSubmit={submit}>
          <div className="field">
            <label>Student Passport Photo (JPEG, PNG, or WEBP, max 5 MB)</label>
            {photoPreview && (
              <div style={{ marginBottom: 10 }}>
                <img
                  src={photoPreview}
                  alt="Selected student preview"
                  style={{ width: 88, height: 88, borderRadius: 10, objectFit: 'cover', border: '1px solid var(--border-strong)' }}
                />
              </div>
            )}
            <input
              className="input"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={handlePhoto}
            />
            {photoError && (
              <p className="text-sm mt-6" style={{ color: 'var(--danger)' }}>
                {photoError}
              </p>
            )}
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Register Number *</label>
              <input
                className="input"
                required
                value={form.register_number}
                onChange={(e) => setForm({ ...form, register_number: e.target.value })}
                placeholder="e.g. 411824106001"
              />
            </div>

            <div className="field">
              <label>Full Name *</label>
              <input
                className="input"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Student full name"
              />
            </div>
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Student Mobile</label>
              <input
                className="input"
                type="tel"
                inputMode="tel"
                value={form.student_mobile}
                onChange={(e) => setForm({ ...form, student_mobile: e.target.value })}
                placeholder="10-digit mobile number"
              />
            </div>

            <div className="field">
              <label>Email Address</label>
              <input
                className="input"
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="student@example.com"
              />
            </div>
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Academic Year</label>
              <select
                className="input"
                value={effectiveYearId}
                disabled={Boolean(linkInfo.restrict_year_id)}
                onChange={(e) => setForm({ ...form, year_id: e.target.value })}
              >
                <option value="">Select Year...</option>
                {(linkInfo.years || []).map((y) => (
                  <option key={y.id} value={String(y.id)}>
                    {y.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label>Department</label>
              <select
                className="input"
                value={effectiveDeptId}
                disabled={Boolean(linkInfo.restrict_department_id)}
                onChange={(e) => setForm({ ...form, department_id: e.target.value })}
              >
                <option value="">Select Department...</option>
                {(linkInfo.departments || []).map((d) => (
                  <option key={d.id} value={String(d.id)}>
                    {d.name} ({d.code})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-grid">
            <div className="field">
              <label>Parent / Guardian Name</label>
              <input
                className="input"
                value={form.parent_name}
                onChange={(e) => setForm({ ...form, parent_name: e.target.value })}
                placeholder="Parent or guardian name"
              />
            </div>

            <div className="field">
              <label>Parent / Guardian Mobile</label>
              <input
                className="input"
                type="tel"
                inputMode="tel"
                value={form.parent_mobile}
                onChange={(e) => setForm({ ...form, parent_mobile: e.target.value })}
                placeholder="Parent contact number"
              />
            </div>
          </div>

          <button className="btn btn-primary btn-block mt-8" disabled={submitting}>
            {submitting ? 'Submitting Application...' : 'Submit Application for Review'}
          </button>
        </form>
      </div>
    </div>
  );
}
