import React, { useEffect, useRef, useState } from 'react';

interface InlineEditableTextProps {
  value: string;
  onChange: (nextVal: string) => void;
  editable: boolean;
  multiline?: boolean;
  placeholder?: string;
  className?: string;
  style?: React.CSSProperties;
}

export const InlineEditableText: React.FC<InlineEditableTextProps> = ({
  value,
  onChange,
  editable,
  multiline = false,
  placeholder = 'Nhấp để nhập...',
  className = '',
  style = {},
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement | null>(null);

  useEffect(() => {
    setDraft(value);
  }, [value]);

  useEffect(() => {
    if (isEditing && inputRef.current) {
      inputRef.current.focus();
      inputRef.current.select();
    }
  }, [isEditing]);

  const commit = () => {
    setIsEditing(false);
    if (draft !== value) {
      onChange(draft);
    }
  };

  if (!editable) {
    if (!value) return null;
    return (
      <span className={className} style={style}>
        {value}
      </span>
    );
  }

  if (isEditing) {
    const sharedProps = {
      value: draft,
      onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
        setDraft(e.target.value),
      onBlur: commit,
      onClick: (e: React.MouseEvent) => e.stopPropagation(),
      onKeyDown: (e: React.KeyboardEvent) => {
        e.stopPropagation();
        if (e.key === 'Escape') {
          setDraft(value);
          setIsEditing(false);
        } else if (e.key === 'Enter' && (!multiline || !e.shiftKey)) {
          e.preventDefault();
          commit();
        }
      },
      className: `w-full bg-white/95 text-slate-900 rounded-md px-1.5 py-0.5 ring-2 ring-blue-500 outline-none shadow-sm ${className}`,
      style: {
        ...style,
        color: '#0F172A',
        minWidth: '4ch',
      },
    };

    if (multiline) {
      return (
        <textarea
          ref={inputRef as React.RefObject<HTMLTextAreaElement>}
          rows={Math.max(2, Math.ceil((draft.length || 1) / 36))}
          {...sharedProps}
        />
      );
    }

    return <input ref={inputRef as React.RefObject<HTMLInputElement>} type="text" {...sharedProps} />;
  }

  return (
    <span
      onClick={(e) => {
        e.stopPropagation();
        setIsEditing(true);
      }}
      title="Nhấp để sửa trực tiếp"
      className={`cursor-text rounded px-0.5 -mx-0.5 transition-all hover:ring-1 hover:ring-blue-400/80 hover:bg-blue-500/10 ${className}`}
      style={style}
    >
      {value || <span className="opacity-45 italic">{placeholder}</span>}
    </span>
  );
};
