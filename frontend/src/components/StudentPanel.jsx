import React, { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import {
  LogOut,
  UploadCloud,
  CheckCircle2,
  XCircle,
  Clock,
  FileText,
  Download,
  Lock,
  Sparkles,
  Send,
  RefreshCw,
  X,
  ChevronRight,
  AlertCircle,
  RotateCcw,
  Trophy,
  CalendarClock,
} from 'lucide-react';
import { api } from '../api';

const MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

const CHECK_TYPE_LABELS = {
  exact_match: 'Aniq moslik',
  rule_based: 'Kalit elementlar / Qoidalar',
  document_check: 'Hujjat / Jadval / Taqdimot',
  media_check: 'Rasm / PDF / Canva / Access',
};

function formatDate(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString('uz-UZ', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

function validateFileClientSide(file, allowedExtensionsStr) {
  if (!file) return 'Fayl tanlanmagan.';
  if (file.size === 0) return 'Yuklangan fayl bo‘sh. Iltimos, to‘g‘ri fayl tanlang.';
  if (file.size > MAX_FILE_SIZE_BYTES) {
    return 'Fayl hajmi 10 MB dan oshmasligi kerak.';
  }
  if (allowedExtensionsStr && allowedExtensionsStr.trim()) {
    const allowed = allowedExtensionsStr
      .split(',')
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean)
      .map((ext) => (ext.startsWith('.') ? ext : `.${ext}`));

    if (allowed.length > 0) {
      const dotIdx = file.name.lastIndexOf('.');
      const fileExt = dotIdx >= 0 ? file.name.slice(dotIdx).toLowerCase() : '';
      if (!allowed.includes(fileExt)) {
        return `Noto‘g‘ri fayl formati (${fileExt || 'noma’lum'}). Ruxsat etilgan formatlar: ${allowed.join(', ')}`;
      }
    }
  }
  return null;
}

export default function StudentPanel({ onLogout, notify }) {
  const [profile, setProfile] = useState(null);
  const [assignments, setAssignments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [scoreBump, setScoreBump] = useState(false);
  const scoreBumpTimerRef = useRef(null);

  // Quick filter: 'all' | 'not_submitted' | 'correct' | 'wrong'
  const [statusFilter, setStatusFilter] = useState('all');

  // Active assignment modal
  const [activeAssignmentId, setActiveAssignmentId] = useState(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [clientError, setClientError] = useState('');
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);

  // Group Leaderboard modal
  const [leaderboardOpen, setLeaderboardOpen] = useState(false);
  const [leaderboardData, setLeaderboardData] = useState(null);
  const [loadingLeaderboard, setLoadingLeaderboard] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [me, list] = await Promise.all([api.getStudentMe(), api.getStudentAssignments()]);
      setProfile(me);
      setAssignments(list);
    } catch (err) {
      notify(err.message || 'Ma’lumotlarni yuklashda xatolik.', 'error');
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadData();
    return () => {
      if (scoreBumpTimerRef.current) clearTimeout(scoreBumpTimerRef.current);
    };
  }, [loadData]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key !== 'Escape') return;
      if (leaderboardOpen) setLeaderboardOpen(false);
      else if (activeAssignmentId && !isUploading) {
        setActiveAssignmentId(null);
        setSelectedFile(null);
        setClientError('');
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [leaderboardOpen, activeAssignmentId, isUploading]);

  const activeAssignment = useMemo(
    () => assignments.find((a) => a.id === activeAssignmentId) || null,
    [assignments, activeAssignmentId]
  );

  const counts = useMemo(() => {
    return {
      all: assignments.length,
      not_submitted: assignments.filter((a) => a.status === 'not_submitted').length,
      correct: assignments.filter((a) => a.status === 'correct').length,
      wrong: assignments.filter((a) => a.status === 'wrong').length,
    };
  }, [assignments]);

  const filteredAssignments = useMemo(() => {
    if (statusFilter === 'all') return assignments;
    return assignments.filter((a) => a.status === statusFilter);
  }, [assignments, statusFilter]);

  const openAssignment = (assignment) => {
    setActiveAssignmentId(assignment.id);
    setSelectedFile(null);
    setClientError('');
    setIsDragging(false);
  };

  const closeModal = () => {
    if (isUploading) return;
    setActiveAssignmentId(null);
    setSelectedFile(null);
    setClientError('');
  };

  const handleFilePick = (file) => {
    if (!file || !activeAssignment) return;
    const err = validateFileClientSide(file, activeAssignment.allowed_extensions);
    if (err) {
      setClientError(err);
      setSelectedFile(null);
      return;
    }
    setClientError('');
    setSelectedFile(file);
  };

  const handleSubmitFile = async () => {
    if (!activeAssignment || !selectedFile) return;
    const err = validateFileClientSide(selectedFile, activeAssignment.allowed_extensions);
    if (err) {
      setClientError(err);
      return;
    }

    setIsUploading(true);
    setClientError('');
    try {
      const res = await api.submitAssignment(activeAssignment.id, selectedFile);
      if (res.status === 'correct') {
        notify(`To‘g‘ri! +1 ball qo‘shildi. Umumiy ball: ${res.total_score}`, 'success');
        setScoreBump(true);
        if (scoreBumpTimerRef.current) clearTimeout(scoreBumpTimerRef.current);
        scoreBumpTimerRef.current = setTimeout(() => setScoreBump(false), 500);
      } else {
        notify(res.feedback_message || 'Xato! Qaytadan tekshirib yuklang.', 'error');
      }
      setSelectedFile(null);
      await loadData();
    } catch (e) {
      setClientError(e.message || 'Yuklashda xatolik yuz berdi.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleDownloadSample = async (a) => {
    try {
      await api.downloadSampleFile(a.id, a.sample_filename);
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const openLeaderboard = async () => {
    setLeaderboardOpen(true);
    setLoadingLeaderboard(true);
    try {
      const data = await api.getLeaderboard();
      setLeaderboardData(data);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoadingLeaderboard(false);
    }
  };

  const progressPct =
    profile && profile.total_assignments > 0
      ? Math.min(100, Math.round((profile.total_score / profile.total_assignments) * 100))
      : 0;

  const displayName = profile
    ? profile.full_name || `${profile.last_name} ${profile.first_name}`
    : 'Yuklanmoqda...';

  const initials = profile
    ? `${(profile.last_name || 'T')[0]}${(profile.first_name || '')[0] || ''}`.toUpperCase()
    : 'T';

  const filterButtons = [
    { id: 'all', label: 'Barchasi', count: counts.all },
    { id: 'not_submitted', label: 'Yuklanmagan', count: counts.not_submitted },
    { id: 'correct', label: 'To‘g‘ri (+1)', count: counts.correct },
    { id: 'wrong', label: 'Xato', count: counts.wrong },
  ];

  return (
    <div className="relative z-10 min-h-screen pb-16">
      {/* 1.1 Yuqori panel (Header) */}
      <header className="sticky top-0 z-30 px-4 sm:px-6 pt-4 pb-2">
        <div className="max-w-5xl mx-auto glass-card px-5 py-3.5 flex flex-wrap items-center justify-between gap-4">
          {/* Chap taraf: Logo + F.I.Sh. + Guruh */}
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="w-11 h-11 rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white flex items-center justify-center font-bold text-sm shadow-md shrink-0">
              {initials}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h1 className="text-sm sm:text-base font-bold text-slate-900 truncate max-w-[260px] sm:max-w-md">
                  {displayName}
                </h1>
                {profile && (
                  <span className="px-2.5 py-0.5 text-xs font-semibold rounded-full bg-indigo-500/12 text-indigo-700 border border-indigo-400/25 shrink-0">
                    {profile.group_name}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                Topshiriq Tizimi · Talaba kabineti
              </p>
            </div>
          </div>

          {/* O'ng taraf: Umumiy ball kapsulasi + Progress bar + Chiqish */}
          <div className="flex items-center gap-3">
            <div
              className={`glass-pill px-4 py-2 flex items-center gap-3 shadow-sm ${
                scoreBump ? 'animate-score-pop ring-2 ring-emerald-400/60' : ''
              }`}
            >
              <Sparkles className="w-4 h-4 text-indigo-600 shrink-0" />
              <div className="flex flex-col">
                <div className="flex items-baseline gap-1.5">
                  <span className="text-[11px] font-medium text-slate-500">Umumiy ball:</span>
                  <span className="text-sm sm:text-base font-extrabold text-slate-900 tabular-nums leading-none">
                    {profile ? profile.total_score : 0}
                    <span className="text-xs font-semibold text-slate-400 ml-0.5">
                      / {profile ? profile.total_assignments : 0}
                    </span>
                  </span>
                </div>
                <div className="mt-1 h-1.5 w-28 sm:w-32 rounded-full bg-slate-900/[0.08] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-violet-500 to-emerald-500 transition-all duration-500"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={onLogout}
              className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
              title="Chiqish"
            >
              <LogOut className="w-4 h-4" />
              <span className="hidden sm:inline">Chiqish</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-5xl mx-auto px-4 sm:px-6 mt-5 space-y-5">
        {/* 1.2 Tezkor filtrlar paneli */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="glass-card p-1.5 inline-flex flex-wrap gap-1 rounded-2xl">
            {filterButtons.map((btn) => {
              const active = statusFilter === btn.id;
              return (
                <button
                  key={btn.id}
                  type="button"
                  onClick={() => setStatusFilter(btn.id)}
                  className={`px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold flex items-center gap-2 transition-all cursor-pointer ${
                    active
                      ? 'bg-white/95 text-indigo-700 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-white/40'
                  }`}
                >
                  <span>{btn.label}</span>
                  <span
                    className={`px-1.5 py-0.5 rounded-md text-[11px] tabular-nums ${
                      active ? 'bg-indigo-500/12 text-indigo-700' : 'bg-slate-900/[0.06] text-slate-500'
                    }`}
                  >
                    {btn.count}
                  </span>
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={openLeaderboard}
            className="btn-glass px-3.5 py-2 text-xs sm:text-sm font-semibold text-indigo-700 flex items-center gap-1.5 cursor-pointer"
          >
            <Trophy className="w-4 h-4 text-amber-500" />
            <span>Guruh reytingi</span>
          </button>
        </div>

        {/* 2. Topshiriqlar ro'yxati */}
        {loading ? (
          <div className="glass-card p-12 text-center text-slate-500 text-sm">
            Topshiriqlar yuklanmoqda...
          </div>
        ) : filteredAssignments.length === 0 ? (
          <div className="glass-card p-12 text-center space-y-2">
            <p className="text-slate-700 font-semibold text-sm">
              {statusFilter === 'all'
                ? 'Hozircha guruhingiz uchun faol topshiriqlar mavjud emas.'
                : 'Tanlangan filtr bo‘yicha topshiriq topilmadi.'}
            </p>
            {statusFilter !== 'all' && (
              <button
                type="button"
                onClick={() => setStatusFilter('all')}
                className="text-xs font-semibold text-indigo-600 hover:underline cursor-pointer"
              >
                Barcha topshiriqlarni ko‘rish
              </button>
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {filteredAssignments.map((a) => {
              const isCorrect = a.status === 'correct';
              const isWrong = a.status === 'wrong';

              return (
                <div
                  key={a.id}
                  onClick={() => openAssignment(a)}
                  className="glass-card glass-card-hover p-5 flex flex-col justify-between gap-4 cursor-pointer animate-fade-in group"
                >
                  <div>
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <div
                          className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-sm shrink-0 ${
                            isCorrect
                              ? 'bg-emerald-500/15 text-emerald-700'
                              : isWrong
                              ? 'bg-red-500/15 text-red-700'
                              : 'bg-indigo-500/12 text-indigo-700'
                          }`}
                        >
                          {a.order_index}
                        </div>
                        <h3 className="text-base font-bold text-slate-900 leading-snug group-hover:text-indigo-700 transition-colors line-clamp-2">
                          {a.title}
                        </h3>
                      </div>

                      <div className="shrink-0">
                        {isCorrect ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold badge-correct">
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            To‘g‘ri (+1)
                          </span>
                        ) : isWrong ? (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold badge-wrong">
                            <XCircle className="w-3.5 h-3.5" />
                            Xato
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold badge-pending">
                            <Clock className="w-3.5 h-3.5" />
                            Yuklanmagan
                          </span>
                        )}
                      </div>
                    </div>

                    <p className="mt-3 text-xs sm:text-sm text-slate-600 line-clamp-2 leading-relaxed">
                      {a.description}
                    </p>
                  </div>

                  <div className="pt-3 border-t border-white/70 flex items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span className="px-2.5 py-1 rounded-lg bg-white/60 border border-white/80 text-slate-600 font-medium truncate max-w-[165px]">
                        Format: <strong className="text-slate-800">{a.allowed_extensions}</strong>
                      </span>
                      {a.deadline && (
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-1 rounded-lg font-semibold shrink-0 ${
                            a.is_expired && !isCorrect ? 'badge-wrong' : 'bg-amber-500/12 text-amber-800'
                          }`}
                        >
                          <CalendarClock className="w-3 h-3" />
                          {a.is_expired && !isCorrect ? 'Muddat tugagan' : formatDate(a.deadline)}
                        </span>
                      )}
                    </div>

                    <span className="inline-flex items-center gap-1 font-semibold text-indigo-600 group-hover:translate-x-0.5 transition-transform shrink-0">
                      {isCorrect ? 'Natijani ko‘rish' : isWrong ? 'Qayta yuklash' : 'Ochish va yuklash'}
                      <ChevronRight className="w-4 h-4" />
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </main>

      {/* Topshiriq tafsilotlari va yuklash oynasi (Liquid Glass Modal) */}
      {activeAssignment && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-sm overflow-y-auto"
          onClick={closeModal}
        >
          <div
            className="glass-panel-strong w-full max-w-xl p-6 sm:p-7 space-y-5 animate-fade-in"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal Header */}
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="px-2.5 py-0.5 rounded-lg text-xs font-bold bg-indigo-500/12 text-indigo-700">
                    #{activeAssignment.order_index}
                  </span>
                  {activeAssignment.status === 'correct' ? (
                    <span className="inline-flex items-center gap-1 px-3 py-0.5 rounded-full text-xs font-semibold badge-correct">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      To‘g‘ri (+1 ball)
                    </span>
                  ) : activeAssignment.status === 'wrong' ? (
                    <span className="inline-flex items-center gap-1 px-3 py-0.5 rounded-full text-xs font-semibold badge-wrong">
                      <XCircle className="w-3.5 h-3.5" />
                      Xato (0 ball)
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-3 py-0.5 rounded-full text-xs font-semibold badge-pending">
                      <Clock className="w-3.5 h-3.5" />
                      Yuklanmagan
                    </span>
                  )}
                </div>
                <h2 className="text-lg sm:text-xl font-bold text-slate-900">
                  {activeAssignment.title}
                </h2>
              </div>

              <button
                type="button"
                onClick={closeModal}
                disabled={isUploading}
                className="w-9 h-9 rounded-xl btn-glass flex items-center justify-center text-slate-500 hover:text-slate-900 cursor-pointer shrink-0"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Full Description */}
            <div className="p-4 rounded-2xl bg-white/60 border border-white/80 text-sm text-slate-700 whitespace-pre-line leading-relaxed">
              {activeAssignment.description}
            </div>

            {/* Metadata + Sample Download */}
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="px-3 py-1.5 rounded-xl bg-white/65 border border-white text-slate-600 font-medium">
                Ruxsat etilgan: <strong className="text-slate-900">{activeAssignment.allowed_extensions}</strong>
              </span>
              <span className="px-3 py-1.5 rounded-xl bg-white/65 border border-white text-slate-600 font-medium">
                Tekshiruv: {CHECK_TYPE_LABELS[activeAssignment.check_type] || activeAssignment.check_type}
              </span>
              {activeAssignment.has_sample_file && (
                <button
                  type="button"
                  onClick={() => handleDownloadSample(activeAssignment)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-indigo-500/12 hover:bg-indigo-500/20 text-indigo-700 font-semibold transition-colors cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  Namuna faylni yuklab olish
                </button>
              )}
            </div>

            {/* Last Submission Result & History */}
            {activeAssignment.feedback_message && (
              <div
                className={`p-3.5 rounded-2xl text-xs space-y-1 ${
                  activeAssignment.status === 'correct' ? 'badge-correct' : 'badge-wrong'
                }`}
              >
                <div className="font-semibold">{activeAssignment.feedback_message}</div>
                {activeAssignment.last_filename && (
                  <div className="opacity-80 flex flex-wrap gap-x-3">
                    <span>Yuklangan fayl: {activeAssignment.last_filename}</span>
                    {activeAssignment.last_submitted_at && (
                      <span>Vaqt: {formatDate(activeAssignment.last_submitted_at)}</span>
                    )}
                  </div>
                )}
              </div>
            )}

            {/* Client-side Validation Error */}
            {clientError && (
              <div className="flex items-start gap-2 p-3.5 rounded-2xl badge-wrong text-xs font-medium animate-fade-in">
                <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{clientError}</span>
              </div>
            )}

            {/* Upload Zone or Locked Banner */}
            {activeAssignment.status === 'correct' ? (
              <div className="flex items-center gap-2.5 text-xs font-semibold text-emerald-700 bg-emerald-500/[0.08] border border-emerald-500/25 rounded-2xl px-4 py-3.5">
                <Lock className="w-4 h-4 shrink-0" />
                <span>
                  Topshiriq muvaffaqiyatli qabul qilingan va qulflangan (+1 ball umumiy ballingizga qo‘shildi).
                </span>
              </div>
            ) : activeAssignment.is_expired ? (
              <div className="flex items-center gap-2.5 text-xs font-semibold badge-wrong rounded-2xl px-4 py-3.5">
                <CalendarClock className="w-4 h-4 shrink-0" />
                <span>
                  Ushbu topshiriqni yuklash muddati ({formatDate(activeAssignment.deadline)}) tugagan.
                </span>
              </div>
            ) : (
              <div className="space-y-3">
                <label
                  onDragOver={(e) => {
                    e.preventDefault();
                    setIsDragging(true);
                  }}
                  onDragLeave={() => setIsDragging(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    setIsDragging(false);
                    const dropped = e.dataTransfer.files?.[0];
                    if (dropped) handleFilePick(dropped);
                  }}
                  className={`flex flex-col items-center justify-center text-center px-5 py-7 rounded-2xl border-2 border-dashed cursor-pointer transition-all duration-200 ${
                    isDragging
                      ? 'border-indigo-500 bg-indigo-500/10 scale-[1.01]'
                      : selectedFile
                      ? 'border-indigo-400/70 bg-white/80'
                      : 'border-slate-300/80 bg-white/45 hover:bg-white/70 hover:border-indigo-300'
                  }`}
                >
                  <input
                    type="file"
                    className="hidden"
                    accept={activeAssignment.allowed_extensions}
                    onChange={(e) => {
                      const picked = e.target.files?.[0];
                      e.target.value = '';
                      if (picked) handleFilePick(picked);
                    }}
                    disabled={isUploading}
                  />
                  {selectedFile ? (
                    <>
                      <FileText className="w-8 h-8 text-indigo-600 mb-2" />
                      <div className="text-sm font-bold text-slate-900 break-all">
                        {selectedFile.name}
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5">
                        {(selectedFile.size / 1024).toFixed(1)} KB · Boshqa fayl tanlash uchun bosing
                      </div>
                    </>
                  ) : (
                    <>
                      <UploadCloud className="w-8 h-8 text-indigo-500/80 mb-2" />
                      <div className="text-sm text-slate-700 font-medium">
                        <span className="font-bold text-indigo-600">Fayl tanlash</span> yoki shu yerga sudrab tashlang
                      </div>
                      <div className="text-xs text-slate-400 mt-1">
                        Maksimal hajm: 10 MB ({activeAssignment.allowed_extensions})
                      </div>
                    </>
                  )}
                </label>

                <button
                  type="button"
                  disabled={!selectedFile || isUploading}
                  onClick={handleSubmitFile}
                  className="w-full py-3.5 px-5 btn-primary text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
                >
                  {isUploading ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      Tekshirilmoqda...
                    </>
                  ) : activeAssignment.status === 'wrong' ? (
                    <>
                      <RotateCcw className="w-4 h-4" />
                      Qayta yuklash va tekshirish
                    </>
                  ) : (
                    <>
                      <Send className="w-4 h-4" />
                      Tekshirishga yuborish
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Group Leaderboard Modal */}
      {leaderboardOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-sm"
          onClick={() => setLeaderboardOpen(false)}
        >
          <div
            className="glass-panel-strong w-full max-w-lg max-h-[85vh] overflow-y-auto p-6 space-y-4 animate-fade-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className="w-9 h-9 rounded-xl bg-amber-500/15 text-amber-600 flex items-center justify-center">
                  <Trophy className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    Guruh reytingi ({leaderboardData?.group_name || profile?.group_name})
                  </h2>
                  <p className="text-xs text-slate-500">Eng faol talabalar jadvali</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setLeaderboardOpen(false)}
                className="w-8 h-8 rounded-xl btn-glass flex items-center justify-center text-slate-500 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {loadingLeaderboard ? (
              <div className="py-10 text-center text-sm text-slate-500">Yuklanmoqda...</div>
            ) : (
              <div className="space-y-2">
                {(leaderboardData?.leaderboard || []).map((row) => (
                  <div
                    key={row.student_id}
                    className={`px-4 py-3 rounded-2xl flex items-center justify-between gap-3 text-sm ${
                      row.is_me
                        ? 'bg-indigo-500/15 border border-indigo-400/50 font-bold text-indigo-950'
                        : 'bg-white/60 border border-white/80 text-slate-800'
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <span
                        className={`w-7 h-7 rounded-lg flex items-center justify-center text-xs font-extrabold tabular-nums shrink-0 ${
                          row.rank === 1
                            ? 'bg-amber-400/30 text-amber-800'
                            : row.rank === 2
                            ? 'bg-slate-300/50 text-slate-700'
                            : row.rank === 3
                            ? 'bg-orange-300/40 text-orange-800'
                            : 'bg-slate-900/[0.06] text-slate-500'
                        }`}
                      >
                        {row.rank}
                      </span>
                      <span className="truncate">
                        {row.full_name} {row.is_me && <span className="text-xs text-indigo-600">(Siz)</span>}
                      </span>
                    </div>
                    <span className="px-2.5 py-1 rounded-full text-xs font-bold badge-correct tabular-nums shrink-0">
                      {row.total_score} / {leaderboardData?.total_assignments || 0}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
