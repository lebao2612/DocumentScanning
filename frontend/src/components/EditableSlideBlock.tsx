import React, { useRef, useState } from 'react';
import { Lock, Move, RotateCcw, Unlock, X } from 'lucide-react';
import { BlockOffset } from '../types';

export interface SnapGuideState {
  vertical: number[];
  horizontal: number[];
}

interface EditableSlideBlockProps {
  editable: boolean;
  blockKey?: string;
  blockLabel?: string;
  selected?: boolean;
  onSelect?: () => void;
  onDelete: () => void;
  deleteTitle?: string;
  offset?: BlockOffset;
  onMoveOffset?: (next: BlockOffset) => void;
  onResetOffset?: () => void;
  onSnapGuidesChange?: (guides: SnapGuideState | null) => void;
  resizable?: boolean;
  inline?: boolean;
  className?: string;
  style?: React.CSSProperties;
  children: React.ReactNode;
}

const SNAP_THRESHOLD = 0.85;
const SAFE_V_LINES = [4.9, 50.0, 95.1];
const SAFE_H_LINES = [4.0, 50.0, 91.0];

/**
 * Universal interactive wrapper for EVERY built-in PPT component (titles, badges,
 * cards, KPI tiles, comparison columns, two-column panels, steps, timelines,
 * charts, tables, highlight banners, bullets, TOC cards).
 *
 * Supports:
 * - Direct drag-and-drop (dx, dy in % of 16:9 canvas) with Smart Snap Guides
 * - Interactive width/height resize (dw, dh in % of 16:9 canvas)
 * - Click-to-select into SlideInspector for per-component colors, font scale, z-index & lock
 * - Preserves CSS Grid `subgrid` layout at rest (0px misalignment!)
 */
export const EditableSlideBlock: React.FC<EditableSlideBlockProps> = ({
  editable,
  blockLabel,
  selected = false,
  onSelect,
  onDelete,
  deleteTitle = 'Ẩn / Xóa thành phần này',
  offset,
  onMoveOffset,
  onResetOffset,
  onSnapGuidesChange,
  resizable = true,
  inline = false,
  className = '',
  style,
  children,
}) => {
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const suppressClickRef = useRef(false);
  const [liveOffset, setLiveOffset] = useState<BlockOffset | null>(null);
  const [actionMode, setActionMode] = useState<'drag' | 'resize' | null>(null);

  const isLocked = Boolean(offset?.locked);
  const active: BlockOffset = liveOffset || offset || { dx: 0, dy: 0 };
  const dx = active.dx || 0;
  const dy = active.dy || 0;
  const dw = active.dw || 0;
  const dh = active.dh || 0;

  const hasMove = Math.abs(dx) > 0.01 || Math.abs(dy) > 0.01;
  const hasResize = Math.abs(dw) > 0.01 || Math.abs(dh) > 0.01;
  const hasAnyTransform = hasMove || hasResize;

  // On a 16:9 container with container-type: inline-size:
  // 1% of slide width = 1cqw, 1% of slide height = (9/16)cqw = 0.5625cqw
  const transformStyle: React.CSSProperties = {
    ...(hasMove
      ? {
          transform: `translate(${dx.toFixed(2)}cqw, ${(dy * 0.5625).toFixed(2)}cqw)`,
        }
      : {}),
    ...(Math.abs(dw) > 0.01
      ? {
          width: `calc(100% + ${dw.toFixed(2)}cqw)`,
        }
      : {}),
    ...(Math.abs(dh) > 0.01
      ? {
          height: `calc(100% + ${(dh * 0.5625).toFixed(2)}cqw)`,
        }
      : {}),
    ...(active.z_index ? { zIndex: 10 + active.z_index } : {}),
  };

  const startDrag = (e: React.PointerEvent, forceDrag = false) => {
    if (!editable || !onMoveOffset) return;
    if (e.button !== 0) return;
    const target = e.target as HTMLElement | null;
    if (!forceDrag && target?.closest('input, textarea, button, select, [data-resize-handle="true"]')) {
      return;
    }

    if (isLocked) {
      e.stopPropagation();
      onSelect?.();
      return;
    }

    const el = wrapperRef.current;
    const canvas = el?.closest('[data-slide-canvas="true"]') as HTMLElement | null;
    const rect = canvas?.getBoundingClientRect();
    const elRect = el?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0 || !elRect) return;

    if (forceDrag) {
      e.preventDefault();
      e.stopPropagation();
    }

    const startX = e.clientX;
    const startY = e.clientY;
    const base: BlockOffset = { ...(offset || { dx: 0, dy: 0 }) };
    const baseDx = base.dx || 0;
    const baseDy = base.dy || 0;
    // Element's current center & edges in canvas % before this drag delta
    const origLeftPct = ((elRect.left - rect.left) / rect.width) * 100;
    const origTopPct = ((elRect.top - rect.top) / rect.height) * 100;
    const elWPct = (elRect.width / rect.width) * 100;
    const elHPct = (elRect.height / rect.height) * 100;

    let dragged = false;
    let latest: BlockOffset = base;

    const onMove = (ev: PointerEvent) => {
      const dist = Math.hypot(ev.clientX - startX, ev.clientY - startY);
      if (!dragged && dist < 4) return;
      if (!dragged) {
        dragged = true;
        setActionMode('drag');
        onSelect?.();
      }

      const deltaX = ((ev.clientX - startX) / rect.width) * 100;
      const deltaY = ((ev.clientY - startY) / rect.height) * 100;
      let nextDx = Math.max(-92, Math.min(92, baseDx + deltaX));
      let nextDy = Math.max(-92, Math.min(92, baseDy + deltaY));

      const vGuides: number[] = [];
      const hGuides: number[] = [];

      // Hold Alt to bypass snapping for free micro-positioning
      if (!ev.altKey) {
        // Snap back to grid origin (0, 0)
        if (Math.abs(nextDx) < SNAP_THRESHOLD) {
          nextDx = 0;
          vGuides.push(Math.round((origLeftPct - baseDx) * 10) / 10);
        } else {
          const curLeft = origLeftPct + (nextDx - baseDx);
          const curCenter = curLeft + elWPct / 2;
          const curRight = curLeft + elWPct;
          for (const g of SAFE_V_LINES) {
            if (Math.abs(curCenter - g) < SNAP_THRESHOLD) {
              nextDx += g - curCenter;
              vGuides.push(g);
              break;
            }
            if (Math.abs(curLeft - g) < SNAP_THRESHOLD) {
              nextDx += g - curLeft;
              vGuides.push(g);
              break;
            }
            if (Math.abs(curRight - g) < SNAP_THRESHOLD) {
              nextDx += g - curRight;
              vGuides.push(g);
              break;
            }
          }
        }

        if (Math.abs(nextDy) < SNAP_THRESHOLD) {
          nextDy = 0;
          hGuides.push(Math.round((origTopPct - baseDy) * 10) / 10);
        } else {
          const curTop = origTopPct + (nextDy - baseDy);
          const curMid = curTop + elHPct / 2;
          const curBot = curTop + elHPct;
          for (const g of SAFE_H_LINES) {
            if (Math.abs(curMid - g) < SNAP_THRESHOLD) {
              nextDy += g - curMid;
              hGuides.push(g);
              break;
            }
            if (Math.abs(curTop - g) < SNAP_THRESHOLD) {
              nextDy += g - curTop;
              hGuides.push(g);
              break;
            }
            if (Math.abs(curBot - g) < SNAP_THRESHOLD) {
              nextDy += g - curBot;
              hGuides.push(g);
              break;
            }
          }
        }
      }

      onSnapGuidesChange?.(
        vGuides.length || hGuides.length ? { vertical: vGuides, horizontal: hGuides } : null
      );

      latest = {
        ...base,
        dx: Math.round(nextDx * 10) / 10,
        dy: Math.round(nextDy * 10) / 10,
      };
      setLiveOffset(latest);
    };

    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      onSnapGuidesChange?.(null);
      setActionMode(null);
      if (dragged) {
        suppressClickRef.current = true;
        window.setTimeout(() => {
          suppressClickRef.current = false;
        }, 70);
        setLiveOffset(null);
        onMoveOffset(latest);
      }
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  const startResize = (e: React.PointerEvent, axis: 'e' | 's' | 'se') => {
    if (!editable || !onMoveOffset || isLocked) return;
    e.preventDefault();
    e.stopPropagation();
    onSelect?.();

    const canvas = wrapperRef.current?.closest('[data-slide-canvas="true"]') as HTMLElement | null;
    const rect = canvas?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const base: BlockOffset = { ...(offset || { dx: 0, dy: 0 }) };
    const baseDw = base.dw || 0;
    const baseDh = base.dh || 0;
    let resized = false;
    let latest: BlockOffset = base;
    setActionMode('resize');

    const onMove = (ev: PointerEvent) => {
      const deltaW = ((ev.clientX - startX) / rect.width) * 100;
      const deltaH = ((ev.clientY - startY) / rect.height) * 100;
      if (Math.abs(deltaW) > 0.15 || Math.abs(deltaH) > 0.15) resized = true;

      let nextDw = axis === 's' ? baseDw : Math.max(-65, Math.min(85, baseDw + deltaW));
      let nextDh = axis === 'e' ? baseDh : Math.max(-65, Math.min(85, baseDh + deltaH));
      if (!ev.altKey) {
        if (axis !== 's' && Math.abs(nextDw) < 0.7) nextDw = 0;
        if (axis !== 'e' && Math.abs(nextDh) < 0.7) nextDh = 0;
      }

      latest = {
        ...base,
        dw: Math.round(nextDw * 10) / 10,
        dh: Math.round(nextDh * 10) / 10,
      };
      setLiveOffset(latest);
    };

    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      setActionMode(null);
      setLiveOffset(null);
      if (resized) {
        suppressClickRef.current = true;
        window.setTimeout(() => {
          suppressClickRef.current = false;
        }, 70);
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
      onClick={(e) => {
        if (suppressClickRef.current) return;
        e.stopPropagation();
        onSelect?.();
      }}
      onClickCapture={(e) => {
        if (suppressClickRef.current) {
          e.stopPropagation();
          e.preventDefault();
        }
      }}
      className={`group/blk relative ${inline ? 'inline-block' : ''} transition-shadow ${
        isLocked
          ? 'cursor-default'
          : onMoveOffset
          ? 'cursor-grab active:cursor-grabbing'
          : ''
      } ${
        liveOffset
          ? 'z-40 outline outline-2 outline-blue-500 shadow-xl'
          : selected
          ? 'z-30 outline outline-2 outline-blue-500 shadow-md'
          : 'hover:outline hover:outline-1 hover:outline-dashed hover:outline-sky-400/90'
      } ${className}`}
      style={{ ...style, ...transformStyle }}
    >
      {children}

      {/* Floating Smart Action Bar (visible on select or hover) */}
      <div
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
        className={`${
          selected || liveOffset
            ? 'opacity-100 pointer-events-auto'
            : 'opacity-0 group-hover/blk:opacity-100 pointer-events-none group-hover/blk:pointer-events-auto'
        } absolute -top-3 left-1.5 right-1.5 z-40 flex items-center justify-between gap-1 transition-opacity`}
      >
        {/* Left: Drag Handle + Component Label */}
        {onMoveOffset ? (
          <button
            type="button"
            onPointerDown={(e) => startDrag(e, true)}
            title={isLocked ? 'Khối đang khóa (bấm biểu tượng khóa để mở)' : 'Kéo để di chuyển vị trí (giữ Alt để tắt bắt dính)'}
            className={`inline-flex items-center space-x-1 h-5 px-1.5 rounded-full text-[9.5px] font-bold shadow-md transition-colors ${
              isLocked
                ? 'bg-slate-600 text-white cursor-default'
                : 'bg-blue-600 hover:bg-blue-700 text-white cursor-grab active:cursor-grabbing'
            }`}
          >
            {isLocked ? <Lock className="w-2.5 h-2.5" /> : <Move className="w-2.5 h-2.5" />}
            {blockLabel && <span className="max-w-[110px] truncate hidden sm:inline">{blockLabel}</span>}
          </button>
        ) : (
          <span />
        )}

        {/* Right: Quick actions (Reset / Lock / Delete) */}
        <div className="flex items-center space-x-1">
          {hasAnyTransform && onResetOffset && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onResetOffset();
              }}
              title="Đưa khối này về vị trí & kích thước gốc"
              className="w-5 h-5 rounded-full bg-slate-800 hover:bg-slate-900 text-white shadow-md flex items-center justify-center cursor-pointer"
            >
              <RotateCcw className="w-2.5 h-2.5" />
            </button>
          )}
          {onMoveOffset && selected && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onMoveOffset({ ...(offset || { dx: 0, dy: 0 }), locked: !isLocked });
              }}
              title={isLocked ? 'Mở khóa vị trí khối' : 'Khóa vị trí khối'}
              className={`w-5 h-5 rounded-full shadow-md flex items-center justify-center cursor-pointer ${
                isLocked
                  ? 'bg-amber-500 hover:bg-amber-600 text-white'
                  : 'bg-slate-700 hover:bg-slate-800 text-white'
              }`}
            >
              {isLocked ? <Lock className="w-2.5 h-2.5" /> : <Unlock className="w-2.5 h-2.5" />}
            </button>
          )}
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onDelete();
            }}
            title={deleteTitle}
            aria-label={deleteTitle}
            className="w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow-md flex items-center justify-center cursor-pointer"
          >
            <X className="w-3 h-3 stroke-[2.75]" />
          </button>
        </div>
      </div>

      {/* Live coordinate HUD pill while dragging or resizing */}
      {liveOffset && actionMode && (
        <div className="pointer-events-none absolute -bottom-6 left-1/2 -translate-x-1/2 z-50 px-2 py-0.5 rounded-md bg-slate-900/95 text-white text-[10px] font-mono font-bold whitespace-nowrap shadow-md">
          {actionMode === 'drag'
            ? `ΔX: ${dx > 0 ? '+' : ''}${dx}%  ΔY: ${dy > 0 ? '+' : ''}${dy}%`
            : `ΔW: ${dw > 0 ? '+' : ''}${dw}%  ΔH: ${dh > 0 ? '+' : ''}${dh}%`}
        </div>
      )}

      {/* Interactive Resize Handles (E, S, SE) when selected & unlocked */}
      {resizable && selected && !isLocked && onMoveOffset && (
        <>
          <div
            data-resize-handle="true"
            onPointerDown={(e) => startResize(e, 'e')}
            title="Kéo để chỉnh chiều rộng"
            className="absolute top-1/2 -right-1.5 -translate-y-1/2 w-2.5 h-6 rounded-full bg-white border-2 border-blue-600 cursor-ew-resize shadow-sm z-40"
          />
          <div
            data-resize-handle="true"
            onPointerDown={(e) => startResize(e, 's')}
            title="Kéo để chỉnh chiều cao"
            className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 h-2.5 w-6 rounded-full bg-white border-2 border-blue-600 cursor-ns-resize shadow-sm z-40"
          />
          <div
            data-resize-handle="true"
            onPointerDown={(e) => startResize(e, 'se')}
            title="Kéo góc để thay đổi kích thước"
            className="absolute -bottom-1.5 -right-1.5 w-3.5 h-3.5 rounded-full bg-white border-2 border-blue-600 cursor-nwse-resize shadow-sm z-40"
          />
        </>
      )}
    </div>
  );
};
