import React, { useState, useEffect, useCallback } from 'react';
import { CheckCircle2, AlertCircle } from 'lucide-react';
import { getStoredSession, saveSession, clearSession } from './api';
import AuthPage from './components/AuthPage';
import StudentPanel from './components/StudentPanel';
import AdminPanel from './components/AdminPanel';

export default function App() {
  const [session, setSession] = useState(() => getStoredSession());
  const [toast, setToast] = useState(null);

  const notify = useCallback((message, type = 'success') => {
    setToast({ message, type, id: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    const onUnauth = () => {
      setSession(null);
      notify('Sessiya tugadi. Qaytadan kiring.', 'error');
    };
    window.addEventListener('topshiriq:unauthorized', onUnauth);
    return () => window.removeEventListener('topshiriq:unauthorized', onUnauth);
  }, [notify]);

  const handleLoginSuccess = (newSession) => {
    saveSession(newSession);
    setSession(newSession);
  };

  const handleLogout = () => {
    clearSession();
    setSession(null);
  };

  return (
    <div className="relative min-h-screen overflow-hidden">
      {/* Ambient Liquid Glass Orbs */}
      <div className="liquid-orb liquid-orb-1" />
      <div className="liquid-orb liquid-orb-2" />
      <div className="liquid-orb liquid-orb-3" />

      {/* Toast Notification */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-[60] max-w-sm animate-fade-in">
          <div
            className={`glass-panel-strong px-4 py-3 flex items-center gap-2.5 text-sm font-medium ${
              toast.type === 'error' ? 'text-red-700 border-red-200' : 'text-emerald-800 border-emerald-200'
            }`}
          >
            {toast.type === 'error' ? (
              <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            )}
            <span>{toast.message}</span>
          </div>
        </div>
      )}

      {/* Active View */}
      {!session ? (
        <AuthPage onLoginSuccess={handleLoginSuccess} />
      ) : session.role === 'admin' ? (
        <AdminPanel onLogout={handleLogout} notify={notify} />
      ) : (
        <StudentPanel onLogout={handleLogout} notify={notify} />
      )}
    </div>
  );
}
