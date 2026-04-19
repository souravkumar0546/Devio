import { useState, useRef, useEffect } from 'react';

/**
 * A field that shows its value as text, and becomes an editable textarea on click.
 * Saves on blur or Enter. Supports single-line and multi-line.
 */
export default function EditableField({
  value = '',
  placeholder = '',
  onChange,
  multiline = false,
  className = '',
  status,
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const ref = useRef(null);

  // Sync external value changes
  useEffect(() => { setDraft(value); }, [value]);

  useEffect(() => {
    if (editing && ref.current) {
      ref.current.focus();
      // Auto-resize
      ref.current.style.height = 'auto';
      ref.current.style.height = ref.current.scrollHeight + 'px';
    }
  }, [editing]);

  const save = () => {
    setEditing(false);
    if (draft !== value && onChange) {
      onChange(draft);
    }
  };

  const handleKeyDown = (e) => {
    if (!multiline && e.key === 'Enter') {
      e.preventDefault();
      save();
    }
    if (e.key === 'Escape') {
      setDraft(value);
      setEditing(false);
    }
  };

  const bg = status === 'filled' ? '#f0fdf4'
    : status === 'partial' ? '#fffbeb'
    : '#fff';

  if (editing) {
    return (
      <textarea
        ref={ref}
        value={draft}
        onChange={e => {
          setDraft(e.target.value);
          e.target.style.height = 'auto';
          e.target.style.height = e.target.scrollHeight + 'px';
        }}
        onBlur={save}
        onKeyDown={handleKeyDown}
        rows={multiline ? 3 : 1}
        className={`w-full border border-blue-400 rounded-sm px-1.5 py-1 text-[11px] text-gray-900
          outline-none ring-2 ring-blue-100 resize-none ${className}`}
        style={{ background: '#eff6ff', minHeight: multiline ? '60px' : '24px' }}
      />
    );
  }

  const hasContent = value && value.trim();

  return (
    <div
      onClick={() => setEditing(true)}
      className={`min-h-[24px] px-1.5 py-1 cursor-text rounded-sm border border-transparent
        hover:border-gray-300 hover:bg-blue-50/30 transition-colors ${className}`}
      style={{ background: bg }}
      title="Click to edit"
    >
      {hasContent ? (
        <span className="text-gray-900 whitespace-pre-wrap">{value}</span>
      ) : (
        <span className="text-gray-300 italic">{placeholder}</span>
      )}
    </div>
  );
}
