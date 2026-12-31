import React, { useRef, useState } from 'react';
import { ArrowDown, ArrowUp, Copy, Lock, Trash2, Unlock } from 'lucide-react';
import { OverlayElement } from '../types';
import { SnapGuideState } from './EditableSlideBlock';

interface OverlayCanvasLayerProps {
  elements: OverlayElement[];
  selectedId: string | null;
  editable: boolean;
  fontFamily: string;
  onSelect: (id: string | null) => void;
  onChangeElement: (id: string, patch: Partial<OverlayElement>) => void;
  onDeleteElement: (id: string) => void;
  onDuplicateElement: (id: string) => void;
  onSnapGuidesChange?: (guides: SnapGuideState | null) => void;
}

type ResizeHandle = 'nw' | 'n' | 'ne' | 'e' | 'se' | 's' | 'sw' | 'w';

const SNAP_DIST = 0.85;
const ptToCqw = (sizePt: number): string => `${(sizePt * 0.1042).toFixed(3)}cqw`;

export const OverlayCanvasLayer: React.FC<OverlayCanvasLayerProps> = ({
  elements,
  selectedId,
  editable,
  fontFamily,
  onSelect,
  onChangeElement,
  onDeleteElement,
  onDuplicateElement,
  onSnapGuidesChange,
}) => {
  const layerRef = useRef<HTMLDivElement | null>(null);
  const [editingTextId, setEditingTextId] = useState<string | null>(null);
  const [dragBox, setDragBox] = useState<{
    id: string;
    x: number;
    y: number;
    w: number;
    h: number;
    mode: 'move' | 'resize';
  } | null>(null);

  const orderedElements = [...elements].sort(
    (a, b) => (a.z_index || 0) - (b.z_index || 0)
  );

  const startPointerAction = (
    e: React.PointerEvent,
    el: OverlayElement,
    mode: 'move' | ResizeHandle
  ) => {
    if (!editable || editingTextId === el.id) return;
    e.stopPropagation();
    onSelect(el.id);

    if (el.locked) return;

    const rect = layerRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const origX = el.x;
    const origY = el.y;
    const origW = el.w;
    const origH = el.h;
    const minW = el.kind === 'line' ? 4 : 5;
    const minH = el.kind === 'line' ? 0.6 : 4;

    // Collect snap targets from canvas center, safe margins, and sibling overlay edges/centers
    const vTargets = [4.9, 50.0, 95.1];
    const hTargets = [4.0, 50.0, 91.0];
    elements.forEach((other) => {
      if (other.id === el.id) return;
      vTargets.push(other.x, other.x + other.w / 2, other.x + other.w);
      hTargets.push(other.y, other.y + other.h / 2, other.y + other.h);
    });

    let latest = { x: origX, y: origY, w: origW, h: origH };
    let moved = false;

    const onMove = (ev: PointerEvent) => {
      const dxPct = ((ev.clientX - startX) / rect.width) * 100;
      const dyPct = ((ev.clientY - startY) / rect.height) * 100;
      if (Math.abs(dxPct) > 0.1 || Math.abs(dyPct) > 0.1) moved = true;

      const vGuides: number[] = [];
      const hGuides: number[] = [];

      if (mode === 'move') {
        let nextX = Math.max(0, Math.min(100 - origW, origX + dxPct));
        let nextY = Math.max(0, Math.min(100 - origH, origY + dyPct));

        if (!ev.altKey) {
          const cx = nextX + origW / 2;
          const rx = nextX + origW;
          for (const g of vTargets) {
            if (Math.abs(cx - g) < SNAP_DIST) {
              nextX = g - origW / 2;
              vGuides.push(g);
              break;
            }
            if (Math.abs(nextX - g) < SNAP_DIST) {
              nextX = g;
              vGuides.push(g);
              break;
            }
            if (Math.abs(rx - g) < SNAP_DIST) {
              nextX = g - origW;
              vGuides.push(g);
              break;
            }
          }

          const cy = nextY + origH / 2;
          const by = nextY + origH;
          for (const g of hTargets) {
            if (Math.abs(cy - g) < SNAP_DIST) {
              nextY = g - origH / 2;
              hGuides.push(g);
              break;
            }
            if (Math.abs(nextY - g) < SNAP_DIST) {
              nextY = g;
              hGuides.push(g);
              break;
            }
            if (Math.abs(by - g) < SNAP_DIST) {
              nextY = g - origH;
              hGuides.push(g);
              break;
            }
          }
        }

        latest = {
          x: Math.round(Math.max(0, Math.min(100 - origW, nextX)) * 10) / 10,
          y: Math.round(Math.max(0, Math.min(100 - origH, nextY)) * 10) / 10,
          w: origW,
          h: origH,
        };
      } else {
        let nx = origX;
        let ny = origY;
        let nw = origW;
        let nh = origH;

        if (mode.includes('e')) {
          nw = Math.max(minW, Math.min(100 - origX, origW + dxPct));
        }
        if (mode.includes('s')) {
          nh = Math.max(minH, Math.min(100 - origY, origH + dyPct));
        }
        if (mode.includes('w')) {
          const maxShift = origW - minW;
          const shift = Math.max(-origX, Math.min(maxShift, dxPct));
          nx = origX + shift;
          nw = origW - shift;
        }
        if (mode.includes('n')) {
          const maxShift = origH - minH;
          const shift = Math.max(-origY, Math.min(maxShift, dyPct));
          ny = origY + shift;
          nh = origH - shift;
        }

        latest = {
          x: Math.round(nx * 10) / 10,
          y: Math.round(ny * 10) / 10,
          w: Math.round(nw * 10) / 10,
          h: Math.round(nh * 10) / 10,
        };
      }

      onSnapGuidesChange?.(
        vGuides.length || hGuides.length ? { vertical: vGuides, horizontal: hGuides } : null
      );
      setDragBox({ id: el.id, ...latest, mode: mode === 'move' ? 'move' : 'resize' });
    };

    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      onSnapGuidesChange?.(null);
      setDragBox(null);
      if (moved) {
        onChangeElement(el.id, latest);
      }
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  if (!elements.length) return null;

  const resizeHandles: { key: ResizeHandle; cls: string; cursor: string }[] = [
    { key: 'nw', cls: '-top-1.5 -left-1.5 w-3 h-3', cursor: 'cursor-nwse-resize' },
    { key: 'n', cls: '-top-1.5 left-1/2 -translate-x-1/2 w-5 h-2.5', cursor: 'cursor-ns-resize' },
    { key: 'ne', cls: '-top-1.5 -right-1.5 w-3 h-3', cursor: 'cursor-nesw-resize' },
    { key: 'e', cls: 'top-1/2 -right-1.5 -translate-y-1/2 w-2.5 h-5', cursor: 'cursor-ew-resize' },
    { key: 'se', cls: '-bottom-1.5 -right-1.5 w-3.5 h-3.5', cursor: 'cursor-nwse-resize' },
    { key: 's', cls: '-bottom-1.5 left-1/2 -translate-x-1/2 w-5 h-2.5', cursor: 'cursor-ns-resize' },
    { key: 'sw', cls: '-bottom-1.5 -left-1.5 w-3 h-3', cursor: 'cursor-nesw-resize' },
    { key: 'w', cls: 'top-1/2 -left-1.5 -translate-y-1/2 w-2.5 h-5', cursor: 'cursor-ew-resize' },
  ];

  return (
    <div ref={layerRef} className="absolute inset-0 pointer-events-none z-20">
      {orderedElements.map((el) => {
        const isSelected = editable && selectedId === el.id;
        const isTextEditing = editable && editingTextId === el.id;
        const fill =
          el.fill_color && el.fill_color !== 'transparent' ? el.fill_color : 'transparent';
        const border =
          el.border_color && el.border_color !== 'none' ? el.border_color : 'transparent';
        const borderW = el.border_width ?? 2;
        const opacity = el.opacity ?? 1;
        const rotation = el.rotation ?? 0;

        const curX = dragBox?.id === el.id ? dragBox.x : el.x;
        const curY = dragBox?.id === el.id ? dragBox.y : el.y;
        const curW = dragBox?.id === el.id ? dragBox.w : el.w;
        const curH = dragBox?.id === el.id ? dragBox.h : el.h;

        const shapeStyle: React.CSSProperties = {
          backgroundColor: el.kind === 'arrow' || el.kind === 'line' ? 'transparent' : fill,
          borderColor: el.kind === 'arrow' || el.kind === 'line' ? 'transparent' : border,
          borderWidth:
            el.kind === 'arrow' || el.kind === 'line'
              ? 0
              : border !== 'transparent'
              ? `${borderW}px`
              : 0,
          borderStyle: 'solid',
          borderRadius:
            el.kind === 'circle' || el.kind === 'badge'
              ? '9999px'
              : el.kind === 'callout'
              ? '14px'
              : '10px',
          color: el.text_color || '#0F172A',
          fontFamily,
          fontSize: ptToCqw(el.font_size || 16),
          fontWeight: el.bold ? 700 : 500,
          fontStyle: el.italic ? 'italic' : 'normal',
          textDecoration: el.underline ? 'underline' : 'none',
          textAlign: el.align || 'left',
          opacity,
        };

        return (
          <div
            key={el.id}
            onPointerDown={(e) => startPointerAction(e, el, 'move')}
            onClick={(e) => {
              if (!editable) return;
              e.stopPropagation();
              onSelect(el.id);
            }}
            onDoubleClick={(e) => {
              if (!editable || el.kind === 'image' || el.kind === 'line' || el.locked) return;
              e.stopPropagation();
              onSelect(el.id);
              setEditingTextId(el.id);
            }}
            className={`absolute pointer-events-auto select-none transition-shadow ${
              editable ? (el.locked ? 'cursor-default' : 'cursor-move') : ''
            } ${
              isSelected
                ? 'ring-2 ring-blue-500 ring-offset-1 shadow-lg z-30'
                : editable
                ? 'hover:ring-1 hover:ring-blue-400/70'
                : ''
            }`}
            style={{
              left: `${curX}%`,
              top: `${curY}%`,
              width: `${curW}%`,
              height: `${curH}%`,
              transform: rotation ? `rotate(${rotation}deg)` : undefined,
              zIndex: isSelected ? 35 : 20 + (el.z_index || 0),
            }}
          >
            {/* Floating Quick Toolbar when selected */}
            {isSelected && !isTextEditing && (
              <div
                onPointerDown={(e) => e.stopPropagation()}
                className="absolute -top-8 right-0 flex items-center space-x-0.5 bg-slate-900 text-white rounded-lg px-1.5 py-0.5 shadow-md z-40"
              >
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onChangeElement(el.id, { z_index: (el.z_index || 0) + 1 });
                  }}
                  title="Đưa lên lớp trên"
                  className="p-1 hover:text-sky-300"
                >
                  <ArrowUp className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onChangeElement(el.id, { z_index: Math.max(-5, (el.z_index || 0) - 1) });
                  }}
                  title="Đưa xuống lớp dưới"
                  className="p-1 hover:text-sky-300"
                >
                  <ArrowDown className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onChangeElement(el.id, { locked: !el.locked });
                  }}
                  title={el.locked ? 'Mở khóa' : 'Khóa vị trí'}
                  className={`p-1 ${el.locked ? 'text-amber-400' : 'hover:text-amber-300'}`}
                >
                  {el.locked ? <Lock className="w-3 h-3" /> : <Unlock className="w-3 h-3" />}
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDuplicateElement(el.id);
                  }}
                  title="Nhân bản"
                  className="p-1 hover:text-blue-300"
                >
                  <Copy className="w-3 h-3" />
                </button>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteElement(el.id);
                  }}
                  title="Xóa đối tượng"
                  className="p-1 hover:text-red-400"
                >
                  <Trash2 className="w-3 h-3" />
                </button>
              </div>
            )}

            {/* Live HUD pill during drag or resize */}
            {dragBox?.id === el.id && (
              <div className="pointer-events-none absolute -bottom-6 left-1/2 -translate-x-1/2 z-50 px-2 py-0.5 rounded-md bg-slate-900/95 text-white text-[10px] font-mono font-bold whitespace-nowrap shadow-md">
                {dragBox.mode === 'move'
                  ? `X: ${curX}%  Y: ${curY}%`
                  : `${curW}% × ${curH}%`}
              </div>
            )}

            {/* Visual Body */}
            {el.kind === 'image' ? (
              <img
                src={el.image_data || ''}
                alt="Slide visual"
                draggable={false}
                style={{ opacity }}
                className="w-full h-full object-contain rounded-lg pointer-events-none"
              />
            ) : el.kind === 'line' ? (
              <div className="w-full h-full flex items-center" style={{ opacity }}>
                <div
                  className="w-full rounded-full"
                  style={{
                    height: `${Math.max(2, borderW * 1.5)}px`,
                    backgroundColor:
                      fill !== 'transparent'
                        ? fill
                        : border !== 'transparent'
                        ? border
                        : '#2563EB',
                  }}
                />
              </div>
            ) : el.kind === 'arrow' ? (
              <div className="w-full h-full relative flex items-center justify-center" style={{ opacity }}>
                <svg viewBox="0 0 100 50" preserveAspectRatio="none" className="w-full h-full">
                  <polygon
                    points="0,15 68,15 68,2 100,25 68,48 68,35 0,35"
                    fill={fill === 'transparent' ? '#2563EB' : fill}
                    stroke={border === 'transparent' ? 'none' : border}
                    strokeWidth={borderW}
                  />
                </svg>
                {el.text && !isTextEditing && (
                  <span
                    className="absolute inset-0 flex items-center justify-center px-2 font-bold pointer-events-none truncate"
                    style={{
                      color: el.text_color || '#FFFFFF',
                      fontFamily,
                      fontSize: ptToCqw(el.font_size || 14),
                    }}
                  >
                    {el.text}
                  </span>
                )}
              </div>
            ) : (
              <div
                className={`w-full h-full flex ${
                  el.kind === 'text' ? 'items-start' : 'items-center justify-center'
                } p-2 overflow-hidden relative`}
                style={shapeStyle}
              >
                {isTextEditing ? (
                  <textarea
                    autoFocus
                    value={el.text || ''}
                    onChange={(e) => onChangeElement(el.id, { text: e.target.value })}
                    onBlur={() => setEditingTextId(null)}
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => {
                      e.stopPropagation();
                      if (e.key === 'Escape') setEditingTextId(null);
                    }}
                    className="w-full h-full bg-white/95 text-slate-900 rounded p-1 outline-none resize-none"
                    style={{
                      fontFamily,
                      fontSize: ptToCqw(el.font_size || 16),
                      fontWeight: el.bold ? 700 : 500,
                      fontStyle: el.italic ? 'italic' : 'normal',
                      textDecoration: el.underline ? 'underline' : 'none',
                      textAlign: el.align || 'left',
                    }}
                  />
                ) : (
                  <div className="w-full whitespace-pre-wrap leading-snug break-words">
                    {el.text || (editable ? 'Nhấp đúp để nhập chữ' : '')}
                  </div>
                )}
              </div>
            )}

            {/* Full 8-Direction Resize Handles (when selected & unlocked) */}
            {isSelected && !isTextEditing && !el.locked && (
              <>
                {(el.kind === 'line'
                  ? resizeHandles.filter((h) => h.key === 'e' || h.key === 'w')
                  : resizeHandles
                ).map((h) => (
                  <div
                    key={h.key}
                    onPointerDown={(e) => startPointerAction(e, el, h.key)}
                    title="Kéo để thay đổi kích thước"
                    className={`absolute rounded-full bg-white border-2 border-blue-600 shadow-sm z-40 ${h.cls} ${h.cursor}`}
                  />
                ))}
              </>
            )}
          </div>
        );
      })}
    </div>
  );
};
