import React from 'react';

interface RgbColorPickerButtonProps {
  value: string;
  onChange: (hex: string) => void;
  title?: string;
  size?: 'sm' | 'md';
  showActiveDot?: boolean;
}

export const RgbColorPickerButton: React.FC<RgbColorPickerButtonProps> = ({
  value,
  onChange,
  title = 'Chọn màu RGB tùy ý',
  size = 'md',
  showActiveDot = false,
}) => {
  const safeHex = value && value.startsWith('#') && value.length === 7 ? value : '#2563EB';
  const boxCls = size === 'sm' ? 'w-6 h-6' : 'w-7 h-7';
  const svgCls = size === 'sm' ? 'w-5 h-5' : 'w-6 h-6';

  return (
    <label
      title={title}
      className={`relative ${boxCls} rounded-lg border border-slate-200 bg-slate-50 hover:bg-white hover:border-blue-400 cursor-pointer inline-flex items-center justify-center shadow-xs hover:scale-110 transition-all flex-shrink-0`}
    >
      <svg viewBox="0 0 64 64" className={svgCls} fill="none" aria-hidden="true">
        {/* Wooden artist palette */}
        <path
          d="M32 12C17.2 12 6 22.8 6 35.6C6 46.8 15.2 54 27 54C36.6 54 45 48.2 46.6 40.6C47.3 37.2 44.5 34.4 41.2 34.4C38.6 34.4 37 32.5 37.8 30.2C39.2 26.2 44.2 24.4 44.2 19.6C44.2 15 38.8 12 32 12Z"
          fill="#F4B63D"
          stroke="#D9941E"
          strokeWidth="1.6"
        />
        {/* Thumbhole */}
        <circle cx="37.5" cy="40.5" r="3.4" fill="#FFFFFF" stroke="#D9941E" strokeWidth="1" />
        {/* Paint dots: red, yellow, green, blue, purple, charcoal */}
        <circle cx="31.5" cy="20.5" r="3.4" fill="#EF4444" />
        <circle cx="21.5" cy="22.5" r="3.3" fill="#FDE047" />
        <circle cx="14.5" cy="30.5" r="3.3" fill="#22C55E" />
        <circle cx="14.5" cy="40.5" r="3.3" fill="#3B82F6" />
        <circle cx="21.5" cy="47" r="3.3" fill="#8B5CF6" />
        <circle cx="30" cy="48" r="3.3" fill="#334155" />
        {/* Paintbrush */}
        <path
          d="M42.8 17.5L46.4 18.4L39.6 55.2C39.3 56.8 37.2 57.6 36.2 56.2C35.8 55.6 35.8 54.8 36 54L42.8 17.5Z"
          fill="#475569"
        />
        {/* Ferrule */}
        <path d="M43.2 15.5L46.8 16.4L45.8 22L42.2 21.1L43.2 15.5Z" fill="#CBD5E1" />
        {/* Bristle tip */}
        <path
          d="M45.2 16C44 13.4 45.2 9.4 48.2 7.2C48.8 10.6 48.8 13.8 46.8 16.4L45.2 16Z"
          fill="#5C4033"
        />
      </svg>
      {showActiveDot && (
        <span
          className="absolute -bottom-0.5 -right-0.5 w-2.5 h-2.5 rounded-full border border-white shadow-xs pointer-events-none"
          style={{ backgroundColor: safeHex }}
        />
      )}
      <input
        type="color"
        value={safeHex}
        onChange={(e) => onChange(e.target.value)}
        className="opacity-0 absolute inset-0 w-full h-full cursor-pointer"
      />
    </label>
  );
};
