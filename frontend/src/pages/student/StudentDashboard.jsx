import { Link, useParams } from 'react-router-dom';
import AppLayout from '../../components/AppLayout';
import { LoadingBox, ErrorBox } from '../../components/StateBox';
import { useApi } from '../../hooks/useApi';
import { studentDashboard } from '../../api/insights';
import Badge from '../../components/Badge';
import StudentAvatar from '../../components/StudentAvatar';

export default function StudentDashboard() {
  const { hostel } = useParams();
  const { data, loading, error, reload } = useApi(studentDashboard, [hostel]);

  if (loading) return <AppLayout><LoadingBox /></AppLayout>;
  if (error) return <AppLayout><ErrorBox error={error} onRetry={reload} /></AppLayout>;

  const { profile, room, attendance_this_month: attendance } = data;

  return (
    <AppLayout>
      {/* Student Welcome & Profile Header */}
      <div className="card p-20 mb-24 bg-gradient-to-r from-slate-900 to-indigo-950 text-white shadow-lg border-0">
        <div className="flex items-center flex-wrap gap-20">
          <StudentAvatar
            studentPk={profile.id}
            photoPath={profile.photo_path}
            name={profile.name}
            size="2xl"
            shape="rounded"
            className="ring-4 ring-white/20 shadow-md"
          />
          <div className="flex-1 min-w-[240px]">
            <span className="text-xs uppercase font-bold tracking-wider text-indigo-300">
              Resident Student Profile
            </span>
            <h1 className="text-2xl font-bold text-white mt-2">
              Welcome, {profile.name}
            </h1>
            <div className="flex items-center gap-12 flex-wrap text-sm text-indigo-200 mt-6">
              <span>Register No: <strong className="font-mono text-white">{profile.register_number}</strong></span>
              {profile.department && <span>• {profile.department}</span>}
              {profile.year && <span>• {profile.year}</span>}
              {profile.hostel_name && <span>• {profile.hostel_name}</span>}
            </div>
          </div>
          {room?.assigned !== false && room && (
            <div className="text-right p-12 bg-white/10 rounded-xl backdrop-blur-sm border border-white/10">
              <span className="text-xs text-indigo-200 uppercase font-semibold">Allocated Room</span>
              <div className="text-2xl font-black text-white">Room {room.room_number}</div>
              <div className="text-xs text-indigo-300">
                {[room.block && `Block ${room.block}`, room.floor && `Floor ${room.floor}`].filter(Boolean).join(' • ')}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="stat-grid">
        <div className="card">
          <div className="card-title">Face Access &amp; Biometrics</div>
          <Badge status={profile.face_registered ? 'APPROVED' : 'PENDING'}>
            {profile.face_registered ? 'Registered & Active' : 'Not Registered'}
          </Badge>
          {profile.face_registered ? (
            <div className="mt-12">
              <p className="text-xs text-secondary mb-8">Face verified for attendance and mess gates.</p>
              <Link to={`/student/${hostel}/face-register`} className="btn btn-secondary btn-sm btn-block">
                Manage / Add Samples
              </Link>
            </div>
          ) : (
            <div className="mt-12">
              <p className="text-xs text-secondary mb-8">Registration is required for hostel attendance &amp; meals.</p>
              <Link to={`/student/${hostel}/face-register`} className="btn btn-primary btn-sm btn-block">
                Set Up Face Access Now &rarr;
              </Link>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title">Room &amp; Maintenance</div>
          {room?.assigned !== false && room ? (
            <>
              <div className="stat-value">{room.room_number}</div>
              <div className="text-sm text-secondary mb-12">
                {[room.floor && `Floor ${room.floor}`, room.block && `Block ${room.block}`].filter(Boolean).join(' • ')}
              </div>
              <Link to={`/student/${hostel}/maintenance`} className="btn btn-secondary btn-sm btn-block">
                View Room Assets &amp; Repairs &rarr;
              </Link>
            </>
          ) : (
            <>
              <p className="text-sm text-secondary mb-12">Not yet assigned to a room.</p>
              <span className="badge badge-neutral">Pending Allocation</span>
            </>
          )}
        </div>

        <div className="card">
          <div className="card-title">Attendance This Month</div>
          {attendance ? (
            <>
              <div className="stat-value">{attendance.percentage}%</div>
              <div className="text-sm text-secondary mb-12">
                {attendance.present_days} / {attendance.applicable_days} days present
              </div>
              <Link to={`/student/${hostel}/attendance`} className="btn btn-secondary btn-sm btn-block">
                View Attendance History &rarr;
              </Link>
            </>
          ) : (
            <p className="text-sm text-secondary">No attendance data yet.</p>
          )}
        </div>
      </div>
    </AppLayout>
  );
}
