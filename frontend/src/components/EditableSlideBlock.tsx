import React, { useRef, useState } from 'react';
import { Move, X } from 'lucide-react';
import { BlockOffset } from '../types';

interface EditableSlideBlockProps {
  editable: boolean;
  onDelete: () => void;
  deleteTitle?: string;
  offset?: BlockOffset;
  onMoveOffset?: (next: BlockOffset) => void;
  inline?: boolean;
  className?: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}

/**
 * Interactive wrapper for built-in slide blocks (badges, titles, accent bars,
 * subtitles, metadata rows). Supports both direct drag-and-drop positioning
 * (stored in % of 16:9 slide width/height for 1:1 PPTX export) and 1-click delete.
 */
export const EditableSlideBlock: React.FC<EditableSlideBlockProps> = ({
  editable,
  onDelete,
  deleteTitle = 'Xóa thành phần này',
  offset,
  onMoveOffset,
  inline = false,
  className = '',
  style,
  children,
}) => {
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const suppressClickRef = useRef(false);
  const [liveOffset, setLiveOffset] = useState<BlockOffset | null>(null);

  const activeOffset = liveOffset || offset || { dx: 0, dy: 0 };
  const hasTransform = Math.abs(activeOffset.dx) > 0.01 || Math.abs(activeOffset.dy) > 0.01;

  // On a 16:9 container with container-type: inline-size:
  // 1% of slide width = 1cqw, 1% of slide height = (9/16)cqw = 0.5625cqw
  const transformStyle: React.CSSProperties = hasTransform
    ? {
        transform: `translate(${activeOffset.dx.toFixed(2)}cqw, ${(activeOffset.dy * 0.5625).toFixed(2)}cqw)`,
      }
    : {};

  const startDrag = (e: React.PointerEvent, forceDrag = false) => {
    if (!editable || !onMoveOffset) return;
    if (e.button !== 0) return;
    const target = e.target as HTMLElement | null;
    if (!forceDrag && target?.closest('input, textarea, button, select')) return;

    const canvas = wrapperRef.current?.closest('[data-slide-canvas="true"]') as HTMLElement | null;
    const rect = canvas?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;

    if (forceDrag) {
      e.preventDefault();
      e.stopPropagation();
    }

    const startX = e.clientX;
    const startY = e.clientY;
    const baseDx = offset?.dx || 0;
    const baseDy = offset?.dy || 0;
    let dragged = false;
    let latest: BlockOffset = { dx: baseDx, dy: baseDy };

    const onMove = (ev: PointerEvent) => {
      const dist = Math.hypot(ev.clientX - startX, ev.clientY - startY);
      if (!dragged && dist < 4) return;
      dragged = true;
      const dx = Math.max(-90, Math.min(90, baseDx + ((ev.clientX - startX) / rect.width) * 100));
      const dy = Math.max(-90, Math.min(90, baseDy + ((ev.clientY - startY) / rect.height) * 100));
      latest = {
        dx: Math.round(dx * 10) / 10,
        dy: Math.round(dy * 10) / 10,
      };
      setLiveOffset(latest);
    };

    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      if (dragged) {
        suppressClickRef.current = true;
        window.setTimeout(() => {
          suppressClickRef.current = false;
        }, 60);
        setLiveOffset(null);
        onMoveOffset(latest);
      }
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  if (!editable) {
    return (
      <div
        className={`${inline ? 'inline-block' : ''} ${className}`}
        style={{ ...style, ...transformStyle }}
      >
        {children}
      </div>
    );
  }

  return (
    <div
      ref={wrapperRef}
      onPointerDown={(e) => startDrag(e, false)}
      onClickCapture={(e) => {
        if (suppressClickRef.current) {
          e.stopPropagation();
          e.preventDefault();
        }
      }}
      className={`group/blk relative ${inline ? 'inline-block' : ''} rounded-lg transition-shadow hover:outline hover:outline-1 hover:outline-dashed hover:outline-sky-400/90 ${
        onMoveOffset ? 'cursor-grab active:cursor-grabbing' : ''
      } ${liveOffset ? 'z-30 outline outline-2 outline-blue-500 shadow-lg' : ''} ${className}`}
      style={{ ...style, ...transformStyle }}
    >
      {children}

      {/* Drag handle pill (top-left on hover) */}
      {onMoveOffset && (
        <button
          type="button"
          onPointerDown={(e) => startDrag(e, true)}
          onClick={(e) => e.stopPropagation()}
          title="Kéo để di chuyển vị trí"
          aria-label="Kéo để di chuyển vị trí"
          className="opacity-0 group-hover/blk:opacity-100 focus:opacity-100 absolute -top-2.5 -left-2.5 z-30 w-5 h-5 rounded-full bg-blue-600 hover:bg-blue-700 text-white shadow-md flex items-center justify-center transition-opacity cursor-grab active:cursor-grabbing"
        >
          <Move className="w-3 h-3" />
        </button>
      )}

      {/* Delete pill (top-right on hover) */}
      <button
        type="button"
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => {
          e.stopPropagation();
          onDelete();
        }}
        title={deleteTitle}
        aria-label={deleteTitle}
        className="opacity-0 group-hover/blk:opacity-100 focus:opacity-100 absolute -top-2.5 -right-2.5 z-30 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow-md flex items-center justify-center transition-opacity cursor-pointer"
      >
        <X className="w-3 h-3 stroke-[2.75]" />
      </button>
    </div>
  );
};
