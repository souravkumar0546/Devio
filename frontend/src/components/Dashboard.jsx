import { useState, useEffect } from 'react';
import { listSessions } from '../lib/api';

export default function Dashboard({ user, onNewSession, onOpenSession, onLogout }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    listSessions().then(data => {
      setSessions(Array.isArray(data) ? data : []);
    }).catch(() => {}).finally(() => setLoading(false));
  }, []);

  const PHASE_LABELS = {
    intake: 'In Progress',
    gap_analysis: 'In Progress',
    targeted_qa: 'In Progress',
    drafting: 'Nearly Done',
    review: 'In Review',
    complete: 'Complete',
  };

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200">
        <div className="max-w-4xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 flex items-center justify-center">
              <span className="text-sm font-bold text-white">D</span>
            </div>
            <div>
              <h1 className="text-sm font-semibold text-gray-900">Devio</h1>
              <p className="text-[11px] text-gray-400">Investigation Agent</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <span className="text-xs text-gray-500">{user.name} ({user.employee_id})</span>
            <button onClick={onLogout} className="text-xs text-gray-400 hover:text-gray-600">Logout</button>
          </div>
        </div>
      </header>

      <div className="max-w-4xl mx-auto px-6 py-8">
        {/* New investigation button */}
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-lg font-semibold text-gray-900">Investigations</h2>
          <button
            onClick={onNewSession}
            className="px-4 py-2 rounded-lg bg-gray-900 text-white text-sm font-medium hover:bg-gray-800 transition-colors"
          >
            + New Investigation
          </button>
        </div>

        {/* Sessions list */}
        {loading ? (
          <div className="text-center py-12 text-sm text-gray-400">Loading...</div>
        ) : sessions.length === 0 ? (
          <div className="text-center py-16 bg-white rounded-xl border border-gray-200">
            <div className="w-14 h-14 rounded-2xl bg-gray-100 flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" strokeWidth="1.5" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m0 12.75h7.5m-7.5 3H12M10.5 2.25H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
              </svg>
            </div>
            <p className="text-sm text-gray-500 mb-1">No investigations yet</p>
            <p className="text-xs text-gray-400">Click "New Investigation" to start one</p>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            {sessions.map(s => (
              <button
                key={s.id}
                onClick={() => onOpenSession(s.id)}
                className="bg-white rounded-xl border border-gray-200 px-5 py-4 text-left hover:border-gray-300 hover:shadow-sm transition-all"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-medium text-gray-900">
                      {s.description_preview || `Investigation ${s.id.slice(0, 8)}`}
                    </p>
                    <p className="text-xs text-gray-400 mt-1">
                      {new Date(s.created_at).toLocaleDateString()} · {PHASE_LABELS[s.phase] || s.phase}
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="text-right">
                      <span className="text-sm font-semibold text-gray-700">{s.coverage_pct}%</span>
                      <div className="w-16 h-1.5 bg-gray-100 rounded-full mt-1">
                        <div className="h-full bg-green-400 rounded-full" style={{ width: `${s.coverage_pct}%` }} />
                      </div>
                    </div>
                    <svg className="w-4 h-4 text-gray-300" fill="none" stroke="currentColor" strokeWidth="2" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                    </svg>
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
