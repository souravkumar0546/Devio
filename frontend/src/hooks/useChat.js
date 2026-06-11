import { useState, useCallback, useRef } from 'react';
import { createSession, sendMessage, switchModel, getSession, updateFieldValue } from '../lib/api';

export function useChat() {
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [coverage, setCoverage] = useState({});
  const [coveragePct, setCoveragePct] = useState(0);
  const [phase, setPhase] = useState('intake');
  const [modelId, setModelId] = useState('azure-gpt5.3');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [fields, setFields] = useState({});
  const debounceTimers = useRef({});

  const reset = useCallback(() => {
    setSessionId(null);
    setMessages([]);
    setCoverage({});
    setCoveragePct(0);
    setPhase('intake');
    setFields({});
    setError(null);
  }, []);

  const loadSession = useCallback(async (sid) => {
    try {
      const data = await getSession(sid);
      setSessionId(sid);
      setModelId(data.model_id);
      setPhase(data.phase);
      setCoverage(data.coverage);
      setCoveragePct(data.coverage_pct);
      if (data.fields) {
        const fieldMap = {};
        for (const [fid, f] of Object.entries(data.fields)) {
          fieldMap[fid] = { value: f.value, status: f.status };
        }
        setFields(fieldMap);
      }
      if (data.messages) {
        setMessages(data.messages.map(m => ({
          id: m.id,
          role: m.role,
          content: m.content,
          fields_updated: m.fields_updated,
        })));
      }
    } catch (e) {
      setError(e.message);
    }
  }, []);

  const send = useCallback(async (text, files = []) => {
    if (!text.trim() && files.length === 0) return;
    setLoading(true);
    setError(null);

    const attachments = files.map(f => ({ filename: f.name, size: f.size }));
    const userMsg = { id: `u-${Date.now()}`, role: 'user', content: text, attachments };
    setMessages(prev => [...prev, userMsg]);

    try {
      let sid = sessionId;
      if (!sid) {
        const data = await createSession(modelId);
        sid = data.session_id;
        setSessionId(sid);
        setModelId(data.model_id);
      }

      const data = await sendMessage(sid, text, files);
      setMessages(prev => [...prev, {
        id: data.message.id,
        role: 'agent',
        content: data.message.content,
        fields_updated: data.message.fields_updated,
      }]);
      setCoverage(data.coverage);
      setCoveragePct(data.coverage_pct);
      setPhase(data.phase);

      // Fetch full session for field values
      const sessionData = await getSession(sid);
      if (sessionData.fields) {
        const fieldMap = {};
        let filledCount = 0;
        for (const [fid, f] of Object.entries(sessionData.fields)) {
          fieldMap[fid] = { value: f.value, status: f.status };
          if (f.value) filledCount++;
        }
        console.log(`[Devio] ${filledCount} fields filled`);
        setFields(fieldMap);
      }
    } catch (e) {
      setError(e.message);
      setMessages(prev => prev.filter(m => m.id !== userMsg.id));
    } finally {
      setLoading(false);
    }
  }, [sessionId, modelId]);

  const changeModel = useCallback(async (newModelId) => {
    if (!sessionId) { setModelId(newModelId); return; }
    try {
      await switchModel(sessionId, newModelId);
      setModelId(newModelId);
    } catch (e) { setError(e.message); }
  }, [sessionId]);

  const clearError = useCallback(() => setError(null), []);

  const updateField = useCallback((fieldId, value) => {
    setFields(prev => ({
      ...prev,
      [fieldId]: { value, status: value.trim() ? 'filled' : 'empty' },
    }));
    setCoverage(prev => ({
      ...prev,
      [fieldId]: value.trim() ? 'filled' : 'empty',
    }));
    if (!sessionId) return;
    if (debounceTimers.current[fieldId]) clearTimeout(debounceTimers.current[fieldId]);
    debounceTimers.current[fieldId] = setTimeout(async () => {
      try {
        const result = await updateFieldValue(sessionId, fieldId, value);
        setCoveragePct(result.coverage_pct);
      } catch (e) { console.error('Field sync failed:', e); }
    }, 800);
  }, [sessionId]);

  return {
    sessionId, messages, coverage, coveragePct, phase, modelId,
    loading, error, clearError, fields,
    send, changeModel, updateField, reset, loadSession,
  };
}
