import { useState, useRef, useEffect } from 'react';

export default function ChatInput({ onSend, disabled, placeholder }) {
  const [text, setText] = useState('');
  const textareaRef = useRef(null);

  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 200) + 'px';
    }
  }, [text]);

  const handleSubmit = () => {
    if (!text.trim() || disabled) return;
    onSend(text.trim());
    setText('');
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  return (
    <div className="flex items-end gap-2 p-4 border-t border-gray-100 bg-white">
      <textarea
        ref={textareaRef}
        value={text}
        onChange={e => setText(e.target.value)}
        onKeyDown={handleKeyDown}
        disabled={disabled}
        rows={1}
        placeholder={placeholder || "Describe the deviation..."}
        className="flex-1 resize-none rounded-xl border border-gray-200 px-4 py-3 text-sm
          focus:outline-none focus:ring-2 focus:ring-gray-900 focus:border-transparent
          disabled:opacity-50 disabled:bg-gray-50
          placeholder:text-gray-400"
      />
      <button
        onClick={handleSubmit}
        disabled={disabled || !text.trim()}
        className="shrink-0 h-11 w-11 rounded-xl bg-gray-900 text-white flex items-center justify-center
          hover:bg-gray-800 transition-colors
          disabled:opacity-30 disabled:cursor-not-allowed"
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <line x1="22" y1="2" x2="11" y2="13" />
          <polygon points="22 2 15 22 11 13 2 9 22 2" />
        </svg>
      </button>
    </div>
  );
}
