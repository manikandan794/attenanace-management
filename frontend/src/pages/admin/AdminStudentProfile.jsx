import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { getStudentProfile, resetStudentPassword, updateStudent, uploadStudentPhoto } from '../../api/students';
import { registerFaceForStudent, deleteFaceRegistration } from '../../api/attendance';
import { useCamera } from '../../hooks/useCamera';
import Badge from '../../components/Badge';
import Modal from '../../components/Modal';
import StudentAvatar from '../../components/StudentAvatar';
import DeleteStudentModal from '../../components/DeleteStudentModal';
import EditStudentModal from '../../components/EditStudentModal';
import { useToast } from '../../context/ToastContext';

export default function AdminStudentProfile() {
  const { hostel, studentPk } = useParams();
  const navigate = useNavigate();
  const { data: student, loading, error, reload } = useApi(() => getStudentProfile(studentPk), [studentPk]);
  const [resetResult, setResetResult] = useState(null);
  const [showEdit, setShowEdit] = useState(false);
  const [showDelete, setShowDelete] = useState(false);
  const [showFaceModal, setShowFaceModal] = useState(false);
  const [resettingFace, setResettingFace] = useState(false);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const fileInputRef = useRef(null);
  const toast = useToast();

  const doResetFace = async () => {
    if (!window.confirm(`Are you sure you want to delete face registration samples for ${student.name}?`)) {
      return;
    }
    setResettingFace(true);
    try {
      await deleteFaceRegistration(studentPk);
      toast.success('Face registration samples cleared.');
      reload();
    } catch (err) {
      toast.error(err.message || 'Failed to delete face registration.');
    } finally {
      setResettingFace(false);
    }
  };

  const doReset = async () => {
    try {
      const result = await resetStudentPassword(studentPk);
      setResetResult(result.temporary_password);
    } catch (err) {
      toast.error(err.message);

    }
  };

  const toggleActive = async () => {
    try {
      await updateStudent(studentPk, { active: !student.active });
      toast.success(student.active ? 'Student account deactivated.' : 'Student account activated.');
      reload();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handlePhotoUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingPhoto(true);
    try {
      await uploadStudentPhoto(studentPk, file);
      toast.success('Student photo uploaded successfully.');
      reload();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setUploadingPhoto(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  if (loading) return <AppLayout><LoadingBox /></AppLayout>;
  if (error) return <AppLayout><ErrorBox error={error} onRetry={reload} /></AppLayout>;

  return (
    <AppLayout>
      <Link to={`/admin/${hostel}/students`} className="text-sm text-secondary">&larr; All students</Link>

      <div className="flex-between flex-wrap gap-16 mt-8 mb-16">
        <div className="flex gap-16" style={{ alignItems: 'center' }}>
          <StudentAvatar
            studentPk={studentPk}
            photoPath={student.photo_path}
            name={student.name}
            size="xl"
            shape="rounded"
          />
          <div>
            <h1 className="section-title">{student.name}</h1>
            <p className="section-sub">
              Register Number: <strong>{student.register_number}</strong>
              {' '}&middot; {student.department || 'No department'} &middot; {student.year || 'No year'}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-8" style={{ alignItems: 'center' }}>
          <Badge status={student.active ? 'APPROVED' : 'CANCELLED'}>{student.active ? 'Active' : 'Inactive'}</Badge>
          <button className="btn btn-secondary btn-sm" onClick={() => setShowEdit(true)}>Edit Details</button>
          <input
            type="file"
            ref={fileInputRef}
            style={{ display: 'none' }}
            accept="image/jpeg,image/png,image/webp"
            onChange={handlePhotoUpload}
          />
          <button
            className="btn btn-secondary btn-sm"
            disabled={uploadingPhoto}
            onClick={() => fileInputRef.current?.click()}
          >
            {uploadingPhoto ? 'Uploading...' : 'Upload Photo'}
          </button>
          <button className="btn btn-primary btn-sm" onClick={() => setShowFaceModal(true)}>
            Enroll Face
          </button>
          {(student.face_registered || student.face_sample_count > 0) && (
            <button
              className="btn btn-secondary btn-sm"
              disabled={resettingFace}
              onClick={doResetFace}
            >
              {resettingFace ? 'Resetting Face...' : 'Reset Face'}
            </button>
          )}
          <button className="btn btn-secondary btn-sm" onClick={toggleActive}>
            {student.active ? 'Deactivate' : 'Activate'}
          </button>
          <button className="btn btn-secondary btn-sm" onClick={doReset}>Reset Password</button>
          <button
            className="btn btn-secondary btn-sm"
            style={{ color: 'var(--danger, #ef4444)', borderColor: 'rgba(239, 68, 68, 0.3)' }}
            onClick={() => setShowDelete(true)}
          >
            Remove Student
          </button>
        </div>
      </div>


      <div className="stat-grid mb-24">
        <div className="stat-card"><div className="stat-value">{student.room || '-'}</div><div className="stat-label">Room</div></div>
        <div className="stat-card">
          <div className="stat-value">{student.attendance_this_month ? `${student.attendance_this_month.percentage}%` : '-'}</div>
          <div className="stat-label">Attendance This Month</div>
        </div>
        <div className="stat-card"><div className="stat-value">{student.face_sample_count}</div><div className="stat-label">Face Samples</div></div>
        <div className="stat-card"><div className="stat-value">{student.mess_transaction_count}</div><div className="stat-label">Mess Transactions</div></div>
      </div>

      <div className="card mb-24">
        <div className="card-title">Contact &amp; Guardian Details</div>
        <div className="form-grid">
          <Field label="Student Mobile" value={student.student_mobile} />
          <Field label="Email" value={student.email} />
          <Field label="Parent/Guardian Name" value={student.parent_name} />
          <Field label="Parent/Guardian Mobile" value={student.parent_mobile} />
        </div>
      </div>

      <div className="card">
        <div className="card-title">Account</div>
        <div className="form-grid">
          <Field label="Face Registration" value={student.face_registered ? 'Complete' : 'Not registered'} />
          <Field label="Must Change Password" value={student.must_change_password ? 'Yes' : 'No'} />
        </div>
      </div>

      {resetResult && (
        <Modal title="Password Reset" onClose={() => setResetResult(null)}>
          <p className="text-sm text-secondary">Share this new temporary password with the student - it will not be shown again.</p>
          <div className="card">
            <div style={{ fontFamily: 'monospace', fontSize: 18, fontWeight: 700 }}>{resetResult}</div>
          </div>
          <button className="btn btn-primary btn-block mt-16" onClick={() => setResetResult(null)}>Done</button>
        </Modal>
      )}

      {showEdit && (
        <EditStudentModal
          student={student}
          studentPk={studentPk}
          onClose={() => setShowEdit(false)}
          onUpdated={() => {
            setShowEdit(false);
            reload();
          }}
        />
      )}

      {showDelete && (
        <DeleteStudentModal
          student={student}
          hostel={hostel}
          onClose={() => setShowDelete(false)}
          onDeleted={(result) => {
            setShowDelete(false);
            if (result.action === 'deleted') {
              navigate(`/admin/${hostel}/students`);
            } else {
              reload();
            }
          }}
        />
      )}

      {showFaceModal && (
        <AdminFaceRegisterModal
          student={student}
          studentPk={studentPk}
          onClose={() => setShowFaceModal(false)}
          onDone={() => {
            setShowFaceModal(false);
            reload();
          }}
        />
      )}
    </AppLayout>
  );
}

function Field({ label, value }) {
  return (
    <div className="field">
      <label>{label}</label>
      <div className="text-sm">{value || <span className="text-muted">Not set</span>}</div>
    </div>
  );
}

function AdminFaceRegisterModal({ student, studentPk, onClose, onDone }) {
  const { videoRef, ready, loading: cameraLoading, error: cameraError, captureFrame, retry } = useCamera();
  const [submitting, setSubmitting] = useState(false);
  const [sampleCount, setSampleCount] = useState(student.face_sample_count || 0);
  const [isReady, setIsReady] = useState(student.face_registered || false);
  const toast = useToast();

  const handleCapture = async () => {
    if (!ready || submitting) return;
    const frame = captureFrame();
    if (!frame) {
      toast.error('Unable to capture camera frame.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await registerFaceForStudent(studentPk, frame);
      if (res.status === 'ACCEPTED') {
        setSampleCount(res.sample_count);
        setIsReady(res.ready);
        toast.success(`Face sample ${res.sample_count} registered.`);
      } else {
        toast.error(`Sample rejected: ${res.reason || 'Please reposition face'}`);
      }
    } catch (err) {
      toast.error(err.message || 'Face enrollment error');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal title={`Enroll Face: ${student.name}`} onClose={onClose}>
      <p className="text-sm text-secondary mb-16">
        Capture face samples for student <strong>{student.register_number}</strong>.
      </p>

      {cameraLoading ? (
        <div style={{ textAlign: 'center', padding: '32px 16px' }}>
          <div className="spinner" style={{ margin: '0 auto 12px' }} />
          <p className="text-secondary text-sm">Initializing camera...</p>
        </div>
      ) : cameraError ? (
        <div style={{ textAlign: 'center', padding: '24px 16px' }}>
          <div className="error-banner mb-12">{cameraError}</div>
          <button type="button" className="btn btn-primary btn-sm" onClick={retry}>
            &#8635; Retry Camera
          </button>
        </div>
      ) : (
        <>
          <div className="camera-frame" style={{ position: 'relative', borderRadius: 8, overflow: 'hidden' }}>
            <video ref={videoRef} muted playsInline style={{ width: '100%', display: 'block' }} />
            <div
              style={{
                position: 'absolute',
                top: '12%',
                left: '25%',
                width: '50%',
                height: '76%',
                border: submitting ? '2px solid #3b82f6' : '2px dashed rgba(255,255,255,0.7)',
                borderRadius: '50%',
                boxShadow: '0 0 0 9999px rgba(0,0,0,0.35)',
                pointerEvents: 'none',
              }}
            />
          </div>

          <div className="mt-12">
            <div className="flex-between text-xs text-secondary mb-4">
              <span>Samples: <strong>{sampleCount}</strong></span>
              <span>{isReady ? 'Biometric Profile Complete' : 'Minimum 3 needed'}</span>
            </div>
            <div className="progress-bar">
              <div
                className="progress-bar-fill"
                style={{
                  width: `${Math.min((sampleCount / 3) * 100, 100)}%`,
                  backgroundColor: isReady ? '#10b981' : undefined,
                }}
              />
            </div>
          </div>

          <div className="flex gap-12 mt-16">
            <button
              type="button"
              className="btn btn-primary btn-block"
              disabled={!ready || submitting}
              onClick={handleCapture}
            >
              {submitting ? 'Analyzing...' : 'Capture Sample'}
            </button>
            <button type="button" className="btn btn-secondary" onClick={onDone}>
              Done
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}

