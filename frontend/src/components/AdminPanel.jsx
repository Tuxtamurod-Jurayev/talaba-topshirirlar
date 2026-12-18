import React, { useEffect, useState, useCallback, useMemo } from 'react';
import {
  LayoutDashboard,
  Users,
  FileCheck2,
  Trophy,
  LogOut,
  Plus,
  Pencil,
  Trash2,
  Search,
  Download,
  CheckCircle2,
  XCircle,
  X,
  Check,
  ShieldCheck,
  FileSpreadsheet,
  KeyRound,
  Copy,
  AlertTriangle,
  Bell,
} from 'lucide-react';
import { api } from '../api';
import AssignmentModal from './AssignmentModal';

const TABS = [
  { id: 'dashboard', label: 'Umumiy ko‘rinish', icon: LayoutDashboard },
  { id: 'groups', label: 'Guruhlar', icon: Users },
  { id: 'assignments', label: 'Topshiriqlar', icon: FileCheck2 },
  { id: 'results', label: 'Natijalar va Reyting', icon: Trophy },
  { id: 'credentials', label: 'Login va Parollar', icon: KeyRound },
  { id: 'alerts', label: 'Ogohlantirishlar', icon: Bell },
];

const CHECK_LABELS = {
  exact_match: 'Aniq moslik',
  rule_based: 'Qoidalar',
  document_check: 'Hujjat/Jadval',
  media_check: 'Rasm/Media',
};

function formatDate(iso) {
  if (!iso) return '—';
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

export default function AdminPanel({ onLogout, notify }) {
  const [activeTab, setActiveTab] = useState('dashboard');
  const [groupFilter, setGroupFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  const [dashboard, setDashboard] = useState(null);
  const [groups, setGroups] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [results, setResults] = useState([]);
  const [alerts, setAlerts] = useState([]);

  // Group rename state
  const [editingGroupId, setEditingGroupId] = useState(null);
  const [editingGroupName, setEditingGroupName] = useState('');

  // Assignment modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingAssignment, setEditingAssignment] = useState(null);

  // Student submissions modal
  const [selectedStudentDetail, setSelectedStudentDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Admin password change modal
  const [pwModalOpen, setPwModalOpen] = useState(false);
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [savingPw, setSavingPw] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(searchQuery.trim()), 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const loadGroups = useCallback(async () => {
    const data = await api.getAdminGroups();
    setGroups(data);
  }, []);

  const loadDashboard = useCallback(async () => {
    const data = await api.getDashboard(groupFilter || null);
    setDashboard(data);
  }, [groupFilter]);

  const loadAssignments = useCallback(async () => {
    const data = await api.getAdminAssignments(groupFilter || null);
    setAssignments(data);
  }, [groupFilter]);

  const loadResults = useCallback(async () => {
    const data = await api.getAdminResults(groupFilter || null, debouncedSearch || null);
    setResults(data);
  }, [groupFilter, debouncedSearch]);

  const loadAlerts = useCallback(async () => {
    const data = await api.getAlerts();
    setAlerts(data);
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      await Promise.all([loadGroups(), loadDashboard(), loadAssignments(), loadResults(), loadAlerts()]);
    } catch (err) {
      notify(err.message || 'Ma’lumotlarni yuklashda xatolik.', 'error');
    }
  }, [loadGroups, loadDashboard, loadAssignments, loadResults, loadAlerts, notify]);

  // Load static/global admin lists once on mount
  useEffect(() => {
    Promise.all([loadGroups(), loadAlerts()]).catch((err) => {
      notify(err.message || 'Ma’lumotlarni yuklashda xatolik.', 'error');
    });
  }, [loadGroups, loadAlerts, notify]);

  // Reload dashboard & assignments only when group filter changes
  useEffect(() => {
    Promise.all([loadDashboard(), loadAssignments()]).catch((err) => {
      notify(err.message || 'Ma’lumotlarni yuklashda xatolik.', 'error');
    });
  }, [loadDashboard, loadAssignments, notify]);

  // Reload results when group filter or debounced search changes
  useEffect(() => {
    loadResults().catch((err) => {
      notify(err.message || 'Natijalarni yuklashda xatolik.', 'error');
    });
  }, [loadResults, notify]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key !== 'Escape') return;
      if (pwModalOpen && !savingPw) setPwModalOpen(false);
      else if (selectedStudentDetail) setSelectedStudentDetail(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [pwModalOpen, savingPw, selectedStudentDetail]);

  const handleRenameGroup = async (gid) => {
    if (!editingGroupName.trim()) return;
    try {
      await api.updateGroup(gid, editingGroupName.trim());
      notify('Guruh nomi yangilandi.', 'success');
      setEditingGroupId(null);
      await refreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleDeleteAssignment = async (a) => {
    if (!window.confirm(`«${a.title}» topshirig‘ini o‘chirishni tasdiqlaysizmi?`)) return;
    try {
      await api.deleteAssignment(a.id);
      notify('Topshiriq o‘chirildi.', 'success');
      await refreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleToggleActive = async (a) => {
    try {
      const fd = new FormData();
      fd.append('is_active', String(!a.is_active));
      await api.updateAssignment(a.id, fd);
      notify(a.is_active ? 'Topshiriq nofaol qilindi.' : 'Topshiriq faollashtirildi.', 'success');
      await refreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const openStudentSubmissions = async (studentId) => {
    setLoadingDetail(true);
    try {
      const detail = await api.getStudentSubmissions(studentId);
      setSelectedStudentDetail(detail);
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleOverride = async (submissionId, newStatus) => {
    try {
      await api.overrideSubmission(submissionId, newStatus);
      notify('Natija muvaffaqiyatli o‘zgartirildi.', 'success');
      if (selectedStudentDetail?.student?.id) {
        const updated = await api.getStudentSubmissions(selectedStudentDetail.student.id);
        setSelectedStudentDetail(updated);
      }
      await refreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleExport = async (format) => {
    try {
      await api.exportResults(format, groupFilter || null, searchQuery.trim() || null);
      notify(`Natijalar .${format} formatida yuklab olindi.`, 'success');
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleExportCredentials = async (format) => {
    try {
      await api.exportCredentials(format, groupFilter || null);
      notify(`Talabalar login va parollari .${format} formatida yuklab olindi.`, 'success');
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const copyText = async (text) => {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        document.execCommand('copy');
        ta.remove();
      }
      notify(`Nusxalandi: ${text}`, 'success');
    } catch {
      notify('Nusxalashda xatolik yuz berdi.', 'error');
    }
  };

  const handleDownloadSubmission = async (subId, filename) => {
    try {
      await api.downloadSubmission(subId, filename);
    } catch (err) {
      notify(err.message || 'Faylni yuklab olishda xatolik.', 'error');
    }
  };

  const handleResolveAlert = async (alertId) => {
    try {
      await api.resolveAlert(alertId);
      notify('Ogohlantirish ko‘rib chiqilgan deb belgilandi.', 'success');
      await refreshAll();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    if (newPw.length < 4) {
      notify('Yangi parol kamida 4 ta belgidan iborat bo‘lishi kerak.', 'error');
      return;
    }
    setSavingPw(true);
    try {
      await api.changeAdminPassword(currentPw, newPw);
      notify('Admin paroli muvaffaqiyatli o‘zgartirildi.', 'success');
      setPwModalOpen(false);
      setCurrentPw('');
      setNewPw('');
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSavingPw(false);
    }
  };

  const unresolvedCount = useMemo(() => alerts.filter((a) => !a.is_resolved).length, [alerts]);

  return (
    <div className="relative z-10 min-h-screen pb-16">
      {/* Sticky Liquid Glass Header */}
      <header className="sticky top-0 z-30 px-4 sm:px-6 pt-4 pb-2">
        <div className="max-w-6xl mx-auto glass-card px-5 py-3.5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-600 text-white flex items-center justify-center shadow-md">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold text-slate-900">Admin Paneli</h1>
              <p className="text-xs text-slate-500">Topshiriqlar va guruhlar boshqaruvi</p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => {
                setEditingAssignment(null);
                setModalOpen(true);
              }}
              className="btn-primary px-4 py-2.5 text-xs sm:text-sm font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              <span>Yangi topshiriq</span>
            </button>
            <button
              type="button"
              onClick={() => setPwModalOpen(true)}
              className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-medium text-slate-700 flex items-center gap-1.5 cursor-pointer"
              title="Admin parolini o‘zgartirish"
            >
              <KeyRound className="w-4 h-4" />
              <span className="hidden md:inline">Parol</span>
            </button>
            <button
              type="button"
              onClick={onLogout}
              className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-medium text-slate-700 flex items-center gap-1.5 cursor-pointer"
            >
              <LogOut className="w-4 h-4" />
              <span className="hidden sm:inline">Chiqish</span>
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 mt-4 space-y-6">
        {/* Navigation Tabs + Group Filter */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="glass-card p-1.5 inline-flex flex-wrap gap-1 rounded-2xl">
            {TABS.map((t) => {
              const Icon = t.icon;
              const isActive = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setActiveTab(t.id)}
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs sm:text-sm font-semibold transition-all cursor-pointer ${
                    isActive
                      ? 'bg-white/95 text-indigo-700 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-white/40'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{t.label}</span>
                  {t.id === 'alerts' && unresolvedCount > 0 && (
                    <span className="px-1.5 py-0.5 rounded-full text-[11px] font-bold bg-red-500 text-white leading-none tabular-nums">
                      {unresolvedCount}
                    </span>
                  )}
                </button>
              );
            })}
          </div>

          {activeTab !== 'groups' && (
            <select
              value={groupFilter}
              onChange={(e) => setGroupFilter(e.target.value)}
              className="px-4 py-2.5 text-sm font-medium glass-input cursor-pointer md:w-52"
            >
              <option value="">Barcha guruhlar</option>
              {groups.map((g) => (
                <option key={g.id} value={String(g.id)}>
                  {g.name}
                </option>
              ))}
            </select>
          )}
        </div>

        {/* TAB 1: DASHBOARD */}
        {activeTab === 'dashboard' && dashboard && (
          <div className="space-y-6 animate-fade-in">
            {unresolvedCount > 0 && (
              <div
                onClick={() => setActiveTab('alerts')}
                className="glass-card p-4 border-red-300/70 bg-red-500/[0.08] flex flex-wrap items-center justify-between gap-3 cursor-pointer hover:bg-red-500/[0.12] transition-colors"
              >
                <div className="flex items-center gap-3 text-red-800">
                  <AlertTriangle className="w-5 h-5 text-red-600 shrink-0" />
                  <div className="text-sm font-semibold">
                    Diqqat! {unresolvedCount} ta bir xil javob / rasm (plagiat) ogohlantirishi mavjud.
                  </div>
                </div>
                <span className="text-xs font-bold text-red-700 underline">
                  Ogohlantirishlarni ko‘rish →
                </span>
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <div className="glass-card p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Jami talabalar
                </div>
                <div className="mt-2 text-3xl font-extrabold text-slate-900 tabular-nums">
                  {dashboard.total_students}
                </div>
              </div>
              <div className="glass-card p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Yuklangan ishlar
                </div>
                <div className="mt-2 text-3xl font-extrabold text-slate-900 tabular-nums">
                  {dashboard.total_submissions}
                </div>
              </div>
              <div className="glass-card p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  To‘g‘ri bajarilgan
                </div>
                <div className="mt-2 text-3xl font-extrabold text-emerald-600 tabular-nums">
                  {dashboard.correct_submissions}
                </div>
              </div>
              <div className="glass-card p-5">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  O‘rtacha ball
                </div>
                <div className="mt-2 text-3xl font-extrabold text-indigo-600 tabular-nums">
                  {dashboard.avg_score}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {dashboard.groups.map((g) => (
                <div key={g.id} className="glass-card glass-card-hover p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-base font-bold text-slate-900">{g.name}</h3>
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/12 text-indigo-700">
                      O‘rtacha: {g.avg_score} ball
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 pt-2 border-t border-white/60 text-center">
                    <div>
                      <div className="text-lg font-bold text-slate-900 tabular-nums">{g.student_count}</div>
                      <div className="text-[11px] text-slate-500">Talaba</div>
                    </div>
                    <div>
                      <div className="text-lg font-bold text-slate-900 tabular-nums">{g.assignment_count}</div>
                      <div className="text-[11px] text-slate-500">Topshiriq</div>
                    </div>
                    <div>
                      <div className="text-lg font-bold text-slate-900 tabular-nums">{g.submission_count}</div>
                      <div className="text-[11px] text-slate-500">Yuklanma</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 2: GROUPS */}
        {activeTab === 'groups' && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-5 animate-fade-in">
            {groups.map((g) => {
              const isEditing = editingGroupId === g.id;
              return (
                <div key={g.id} className="glass-card p-6 space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    {isEditing ? (
                      <div className="flex items-center gap-2 flex-1">
                        <input
                          type="text"
                          value={editingGroupName}
                          onChange={(e) => setEditingGroupName(e.target.value)}
                          className="flex-1 px-3 py-1.5 text-sm glass-input"
                          autoFocus
                        />
                        <button
                          type="button"
                          onClick={() => handleRenameGroup(g.id)}
                          className="p-2 rounded-xl bg-emerald-500 text-white cursor-pointer"
                        >
                          <Check className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingGroupId(null)}
                          className="p-2 rounded-xl btn-glass text-slate-600 cursor-pointer"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    ) : (
                      <>
                        <h3 className="text-lg font-bold text-slate-900">{g.name}</h3>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingGroupId(g.id);
                            setEditingGroupName(g.name);
                          }}
                          className="p-2 rounded-xl btn-glass text-slate-600 hover:text-indigo-600 cursor-pointer"
                          title="Nomini tahrirlash"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                      </>
                    )}
                  </div>
                  <div className="flex items-center justify-between text-sm text-slate-600 pt-2 border-t border-white/60">
                    <span>Talabalar soni:</span>
                    <strong className="text-slate-900 tabular-nums">{g.student_count}</strong>
                  </div>
                  <div className="flex items-center justify-between text-sm text-slate-600">
                    <span>Topshiriqlar soni:</span>
                    <strong className="text-slate-900 tabular-nums">{g.assignment_count}</strong>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* TAB 3: ASSIGNMENTS */}
        {activeTab === 'assignments' && (
          <div className="space-y-4 animate-fade-in">
            {assignments.length === 0 ? (
              <div className="glass-card p-12 text-center text-slate-500 text-sm">
                Topshiriqlar topilmadi. «Yangi topshiriq» tugmasi orqali qo‘shing.
              </div>
            ) : (
              assignments.map((a) => (
                <div
                  key={a.id}
                  className="glass-card glass-card-hover p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                >
                  <div className="space-y-1.5 min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/12 text-indigo-700">
                        {a.group_name}
                      </span>
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-white/70 border border-white text-slate-600">
                        {CHECK_LABELS[a.check_type] || a.check_type}
                      </span>
                      <span
                        className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                          a.is_active ? 'badge-correct' : 'badge-pending'
                        }`}
                      >
                        {a.is_active ? 'Faol' : 'Nofaol'}
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-slate-900">{a.title}</h3>
                    <p className="text-xs sm:text-sm text-slate-600 line-clamp-2">{a.description}</p>
                    <div className="text-xs text-slate-500 flex flex-wrap gap-3 pt-1">
                      <span>Formatlar: <strong>{a.allowed_extensions}</strong></span>
                      <span>Yuklanmalar: <strong>{a.submissions_count}</strong></span>
                      <span>To‘g‘ri: <strong className="text-emerald-700">{a.correct_count}</strong></span>
                      {a.deadline && (
                        <span className="text-amber-700 font-semibold">
                          Muddat: {formatDate(a.deadline)}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleToggleActive(a)}
                      className="btn-glass px-3 py-2 text-xs font-semibold cursor-pointer"
                    >
                      {a.is_active ? 'Nofaol qilish' : 'Faollashtirish'}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingAssignment(a);
                        setModalOpen(true);
                      }}
                      className="p-2.5 rounded-xl btn-glass text-indigo-600 cursor-pointer"
                      title="Tahrirlash"
                    >
                      <Pencil className="w-4 h-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDeleteAssignment(a)}
                      className="p-2.5 rounded-xl btn-glass text-red-600 cursor-pointer"
                      title="O‘chirish"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* TAB 4: RESULTS & RATING */}
        {activeTab === 'results' && (
          <div className="space-y-4 animate-fade-in">
            <div className="glass-card p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
              <div className="relative flex-1 max-w-md">
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Ism yoki familiya bo‘yicha qidirish..."
                  className="w-full pl-10 pr-4 py-2.5 text-sm glass-input"
                />
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleExport('xlsx')}
                  className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-emerald-700 flex items-center gap-1.5 cursor-pointer"
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  Excel (.xlsx)
                </button>
                <button
                  type="button"
                  onClick={() => handleExport('csv')}
                  className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
                >
                  <Download className="w-4 h-4" />
                  CSV
                </button>
              </div>
            </div>

            <div className="glass-card overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-white/70 bg-white/40 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-3.5 px-4">№</th>
                      <th className="py-3.5 px-4">F.I.Sh.</th>
                      <th className="py-3.5 px-4">Guruh</th>
                      <th className="py-3.5 px-4">Bajarilgan / Jami</th>
                      <th className="py-3.5 px-4">Umumiy ball</th>
                      <th className="py-3.5 px-4">Oxirgi faollik</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/50 text-sm">
                    {results.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-10 text-center text-slate-500">
                          Hozircha talabalar natijalari mavjud emas.
                        </td>
                      </tr>
                    ) : (
                      results.map((r, idx) => (
                        <tr
                          key={r.id}
                          onClick={() => openStudentSubmissions(r.id)}
                          className="hover:bg-white/60 transition-colors cursor-pointer"
                        >
                          <td className="py-3.5 px-4 font-semibold text-slate-500 tabular-nums">
                            {idx + 1}
                          </td>
                          <td className="py-3.5 px-4 font-semibold text-slate-900">
                            {r.full_name}
                          </td>
                          <td className="py-3.5 px-4">
                            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/10 text-indigo-700">
                              {r.group_name}
                            </span>
                          </td>
                          <td className="py-3.5 px-4 text-slate-700 tabular-nums">
                            {r.completed_count} / {r.total_assignments}
                          </td>
                          <td className="py-3.5 px-4">
                            <span className="inline-flex items-center px-3 py-1 rounded-full text-xs font-bold badge-correct tabular-nums">
                              {r.total_score} ball
                            </span>
                          </td>
                          <td className="py-3.5 px-4 text-xs text-slate-500 tabular-nums">
                            {formatDate(r.last_active_at)}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
            <p className="text-xs text-slate-500 text-center">
              Talabaning yuklagan ishlarini ko‘rish, faylini yuklab olish yoki ballini qo‘lda o‘zgartirish uchun qator ustiga bosing.
            </p>
          </div>
        )}

        {/* TAB 5: STUDENT CREDENTIALS */}
        {activeTab === 'credentials' && (
          <div className="space-y-4 animate-fade-in">
            <div className="glass-card p-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
              <div className="relative flex-1 max-w-md">
                <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="F.I.Sh. yoki login bo‘yicha qidirish..."
                  className="w-full pl-10 pr-4 py-2.5 text-sm glass-input"
                />
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => handleExportCredentials('xlsx')}
                  className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-emerald-700 flex items-center gap-1.5 cursor-pointer"
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  Loginlarni Excel (.xlsx)
                </button>
                <button
                  type="button"
                  onClick={() => handleExportCredentials('csv')}
                  className="btn-glass px-3.5 py-2.5 text-xs sm:text-sm font-semibold text-slate-700 flex items-center gap-1.5 cursor-pointer"
                >
                  <Download className="w-4 h-4" />
                  CSV
                </button>
              </div>
            </div>

            <div className="glass-card overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-white/70 bg-white/40 text-xs font-semibold uppercase tracking-wider text-slate-500">
                      <th className="py-3.5 px-4">№</th>
                      <th className="py-3.5 px-4">F.I.Sh.</th>
                      <th className="py-3.5 px-4">Guruh</th>
                      <th className="py-3.5 px-4">Login</th>
                      <th className="py-3.5 px-4">Parol</th>
                      <th className="py-3.5 px-4 text-right">Nusxa</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/50 text-sm">
                    {results.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="py-10 text-center text-slate-500">
                          Talabalar topilmadi.
                        </td>
                      </tr>
                    ) : (
                      results.map((r, idx) => (
                        <tr key={r.id} className="hover:bg-white/55 transition-colors">
                          <td className="py-3 px-4 font-semibold text-slate-500 tabular-nums">
                            {idx + 1}
                          </td>
                          <td className="py-3 px-4 font-semibold text-slate-900">
                            {r.full_name}
                          </td>
                          <td className="py-3 px-4">
                            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/10 text-indigo-700">
                              {r.group_name}
                            </span>
                          </td>
                          <td className="py-3 px-4 font-mono text-xs font-semibold text-indigo-700">
                            {r.username}
                          </td>
                          <td className="py-3 px-4 font-mono text-xs font-semibold text-slate-700">
                            {r.initial_password || '••••••'}
                          </td>
                          <td className="py-3 px-4 text-right">
                            <button
                              type="button"
                              onClick={() =>
                                copyText(`Login: ${r.username} | Parol: ${r.initial_password || ''}`)
                              }
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl btn-glass text-xs font-semibold text-slate-600 hover:text-indigo-700 cursor-pointer"
                            >
                              <Copy className="w-3.5 h-3.5" />
                              Nusxa
                            </button>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* TAB 6: PLAGIARISM ALERTS */}
        {activeTab === 'alerts' && (
          <div className="space-y-4 animate-fade-in">
            {alerts.length === 0 ? (
              <div className="glass-card p-12 text-center space-y-2">
                <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto" />
                <p className="text-slate-700 font-semibold text-sm">
                  Bir xil javob yoki rasm bo‘yicha ogohlantirishlar yo‘q.
                </p>
                <p className="text-xs text-slate-500">
                  Agar ikki talaba bir xil rasm, fayl yoki hujjat yuklasa, bu yerda darhol xabar chiqadi.
                </p>
              </div>
            ) : (
              alerts.map((al) => (
                <div
                  key={al.id}
                  className={`glass-card p-5 space-y-4 ${
                    al.is_resolved ? 'opacity-70' : 'border-red-300/75'
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="flex items-start gap-3">
                      <div
                        className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${
                          al.is_resolved
                            ? 'bg-emerald-500/15 text-emerald-700'
                            : 'bg-red-500/15 text-red-600'
                        }`}
                      >
                        {al.is_resolved ? (
                          <CheckCircle2 className="w-5 h-5" />
                        ) : (
                          <AlertTriangle className="w-5 h-5" />
                        )}
                      </div>
                      <div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-xs font-bold ${
                              al.is_resolved ? 'badge-correct' : 'badge-wrong'
                            }`}
                          >
                            {al.is_resolved ? 'Ko‘rib chiqilgan' : `O‘xshashlik: ${al.similarity_pct}%`}
                          </span>
                          <span className="text-xs text-slate-500">{formatDate(al.created_at)}</span>
                        </div>
                        <p className="mt-1.5 text-sm font-bold text-slate-900">{al.message}</p>
                      </div>
                    </div>

                    {!al.is_resolved && (
                      <button
                        type="button"
                        onClick={() => handleResolveAlert(al.id)}
                        className="btn-glass px-3.5 py-2 text-xs font-semibold text-emerald-700 cursor-pointer"
                      >
                        Ko‘rib chiqildi
                      </button>
                    )}
                  </div>

                  {/* Side-by-side Student Comparison */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2 border-t border-white/60">
                    {[
                      {
                        label: '1-talaba',
                        name: al.student1_name,
                        group: al.student1_group,
                        subId: al.submission1_id,
                        filename: al.submission1_filename,
                        status: al.submission1_status,
                      },
                      {
                        label: '2-talaba',
                        name: al.student2_name,
                        group: al.student2_group,
                        subId: al.submission2_id,
                        filename: al.submission2_filename,
                        status: al.submission2_status,
                      },
                    ].map((item) => (
                      <div
                        key={item.label}
                        className="p-3.5 rounded-2xl bg-white/60 border border-white/80 space-y-2"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-slate-800">{item.name}</span>
                          <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-indigo-500/10 text-indigo-700">
                            {item.group}
                          </span>
                        </div>
                        <div className="text-xs text-slate-500 truncate">Fayl: {item.filename}</div>
                        <div className="flex items-center gap-2 pt-1">
                          <button
                            type="button"
                            onClick={() => handleDownloadSubmission(item.subId, item.filename)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl btn-glass text-xs font-semibold text-indigo-700 cursor-pointer"
                          >
                            <Download className="w-3.5 h-3.5" />
                            Faylni ko‘rish
                          </button>
                          {item.status === 'correct' && (
                            <button
                              type="button"
                              onClick={() => handleOverride(item.subId, 'wrong')}
                              className="px-2.5 py-1 rounded-xl badge-wrong text-xs font-semibold cursor-pointer"
                            >
                              Ballni bekor qilish (0)
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </main>

      {/* Admin Password Change Modal */}
      {pwModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-sm"
          onClick={() => setPwModalOpen(false)}
        >
          <div
            className="glass-panel-strong w-full max-w-md p-6 space-y-4 animate-fade-in"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-bold text-slate-900">Admin parolini o‘zgartirish</h2>
              <button
                type="button"
                onClick={() => setPwModalOpen(false)}
                className="w-8 h-8 rounded-xl btn-glass flex items-center justify-center text-slate-500 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleChangePassword} className="space-y-3.5">
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Joriy parol
                </label>
                <input
                  type="password"
                  required
                  value={currentPw}
                  onChange={(e) => setCurrentPw(e.target.value)}
                  className="w-full px-3.5 py-2.5 text-sm glass-input"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-500 mb-1">
                  Yangi parol (kamida 4 belgi)
                </label>
                <input
                  type="password"
                  required
                  minLength={4}
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                  className="w-full px-3.5 py-2.5 text-sm glass-input"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setPwModalOpen(false)}
                  className="btn-glass px-4 py-2 text-xs font-semibold cursor-pointer"
                >
                  Bekor qilish
                </button>
                <button
                  type="submit"
                  disabled={savingPw}
                  className="btn-primary px-4 py-2 text-xs font-semibold cursor-pointer"
                >
                  {savingPw ? 'Saqlanmoqda...' : 'Parolni saqlash'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Create / Edit Assignment Modal */}
      <AssignmentModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        onSaved={refreshAll}
        groups={groups}
        editingAssignment={editingAssignment}
        notify={notify}
      />

      {/* Student Submissions Detail Modal */}
      {(selectedStudentDetail || loadingDetail) && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-sm"
          onClick={() => { if (!loadingDetail) setSelectedStudentDetail(null); }}
        >
          <div
            className="glass-panel-strong w-full max-w-2xl max-h-[85vh] overflow-y-auto p-6 animate-fade-in"
            onClick={(e) => e.stopPropagation()}
          >
            {loadingDetail ? (
              <div className="py-12 text-center text-sm text-slate-500">Yuklanmoqda...</div>
            ) : (
              <>
                <div className="flex items-start justify-between gap-3 mb-5">
                  <div>
                    <h2 className="text-lg font-bold text-slate-900">
                      {selectedStudentDetail.student.full_name ||
                        `${selectedStudentDetail.student.last_name} ${selectedStudentDetail.student.first_name}`}
                    </h2>
                    <div className="flex items-center gap-2 mt-1">
                      <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/12 text-indigo-700">
                        {selectedStudentDetail.student.group_name}
                      </span>
                      <span className="text-xs font-bold text-emerald-700">
                        Umumiy ball: {selectedStudentDetail.student.total_score}
                      </span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedStudentDetail(null)}
                    className="w-9 h-9 rounded-xl btn-glass flex items-center justify-center text-slate-500 cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                {selectedStudentDetail.submissions.length === 0 ? (
                  <div className="py-8 text-center text-sm text-slate-500">
                    Bu talaba hali topshiriq yuklamagan.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {selectedStudentDetail.submissions.map((sub) => (
                      <div
                        key={sub.id}
                        className="p-4 rounded-2xl bg-white/65 border border-white/80 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-semibold text-sm text-slate-900">
                            {sub.assignment_title}
                          </div>
                          {sub.status === 'correct' ? (
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold badge-correct">
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              To‘g‘ri (+1)
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold badge-wrong">
                              <XCircle className="w-3.5 h-3.5" />
                              Xato (0)
                            </span>
                          )}
                        </div>

                        <div className="text-xs text-slate-600">{sub.feedback_message}</div>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200/60 text-xs">
                          <div className="text-slate-500">
                            Fayl: <strong className="text-slate-700">{sub.original_filename}</strong> ·{' '}
                            {formatDate(sub.submitted_at)}
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleDownloadSubmission(sub.id, sub.original_filename)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl btn-glass font-semibold text-indigo-700 cursor-pointer"
                            >
                              <Download className="w-3.5 h-3.5" />
                              Yuklab olish
                            </button>
                            {sub.status !== 'correct' ? (
                              <button
                                type="button"
                                onClick={() => handleOverride(sub.id, 'correct')}
                                className="px-2.5 py-1.5 rounded-xl badge-correct font-semibold cursor-pointer"
                              >
                                To‘g‘ri qilish
                              </button>
                            ) : (
                              <button
                                type="button"
                                onClick={() => handleOverride(sub.id, 'wrong')}
                                className="px-2.5 py-1.5 rounded-xl badge-wrong font-semibold cursor-pointer"
                              >
                                Xato qilish
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
