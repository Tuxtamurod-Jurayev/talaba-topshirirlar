import React, { useState } from 'react';
import { GraduationCap, ShieldCheck, ArrowRight, Sparkles, AlertCircle, KeyRound, User } from 'lucide-react';
import { api } from '../api';

export default function AuthPage({ onLoginSuccess }) {
  const [tab, setTab] = useState('student'); // 'student' | 'admin'

  // Student login form
  const [studentUsername, setStudentUsername] = useState('');
  const [studentPassword, setStudentPassword] = useState('');

  // Admin login form
  const [adminUsername, setAdminUsername] = useState('');
  const [adminPassword, setAdminPassword] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleStudentSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!studentUsername.trim() || !studentPassword) {
      setError('Iltimos, login va parolingizni kiriting.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.studentLogin(studentUsername.trim(), studentPassword);
      onLoginSuccess({
        role: 'student',
        access_token: res.access_token,
        student: res.student,
      });
    } catch (err) {
      setError(err.message || 'Login yoki parol noto‘g‘ri.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAdminSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!adminUsername.trim() || !adminPassword) {
      setError('Login va parolni kiriting.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.adminLogin(adminUsername.trim(), adminPassword);
      onLoginSuccess({
        role: 'admin',
        access_token: res.access_token,
        user: res.user,
      });
    } catch (err) {
      setError(err.message || 'Login yoki parol noto‘g‘ri.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="relative z-10 min-h-screen flex flex-col items-center justify-center px-4 py-10">
      <div className="w-full max-w-md animate-fade-in">
        {/* Brand Header */}
        <div className="text-center mb-7">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl glass-card mb-4 text-indigo-600">
            <Sparkles className="w-7 h-7" />
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-slate-900">
            Topshiriq Tizimi
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Avtomatik tekshirish va ballash platformasi
          </p>
        </div>

        {/* Main Liquid Glass Card */}
        <div className="glass-card p-6 sm:p-8">
          {/* Segmented Pill Tabs */}
          <div className="grid grid-cols-2 gap-1.5 p-1.5 rounded-2xl bg-slate-900/[0.05] border border-white/60 mb-6">
            <button
              type="button"
              onClick={() => {
                setTab('student');
                setError('');
              }}
              className={`flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl text-sm font-semibold transition-all duration-200 cursor-pointer ${
                tab === 'student'
                  ? 'bg-white/90 text-indigo-700 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <GraduationCap className="w-4 h-4" />
              Talaba
            </button>
            <button
              type="button"
              onClick={() => {
                setTab('admin');
                setError('');
              }}
              className={`flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl text-sm font-semibold transition-all duration-200 cursor-pointer ${
                tab === 'admin'
                  ? 'bg-white/90 text-indigo-700 shadow-sm'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <ShieldCheck className="w-4 h-4" />
              Admin
            </button>
          </div>

          {/* Error Alert */}
          {error && (
            <div className="mb-5 flex items-start gap-2.5 p-3.5 rounded-2xl badge-wrong text-sm animate-fade-in">
              <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Student Login Form */}
          {tab === 'student' ? (
            <form onSubmit={handleStudentSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5 ml-1">
                  Talaba logini
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    value={studentUsername}
                    onChange={(e) => setStudentUsername(e.target.value)}
                    placeholder="Masalan: abdukarimova.sarvinoz"
                    className="w-full pl-10 pr-4 py-3 text-sm text-slate-900 glass-input"
                    autoComplete="username"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5 ml-1">
                  Parol
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    value={studentPassword}
                    onChange={(e) => setStudentPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-10 pr-4 py-3 text-sm text-slate-900 glass-input"
                    autoComplete="current-password"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full mt-2 py-3.5 px-5 btn-primary font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer"
              >
                {submitting ? 'Kirilmoqda...' : 'Kabinetga kirish'}
                <ArrowRight className="w-4 h-4" />
              </button>

              <p className="text-center text-xs text-slate-500 pt-1">
                O‘qituvchi bergan login va parol bilan kiring — tizim sizni ism-familiyangiz va guruhingiz bo‘yicha avtomatik taniydi.
              </p>
            </form>
          ) : (
            /* Admin Form */
            <form onSubmit={handleAdminSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5 ml-1">
                  Login
                </label>
                <div className="relative">
                  <User className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    required
                    value={adminUsername}
                    onChange={(e) => setAdminUsername(e.target.value)}
                    placeholder="admin"
                    className="w-full pl-10 pr-4 py-3 text-sm text-slate-900 glass-input"
                    autoComplete="username"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1.5 ml-1">
                  Parol
                </label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="password"
                    required
                    value={adminPassword}
                    onChange={(e) => setAdminPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full pl-10 pr-4 py-3 text-sm text-slate-900 glass-input"
                    autoComplete="current-password"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full mt-2 py-3.5 px-5 btn-primary font-semibold text-sm flex items-center justify-center gap-2 cursor-pointer"
              >
                {submitting ? 'Tekshirilmoqda...' : 'Admin paneliga kirish'}
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
