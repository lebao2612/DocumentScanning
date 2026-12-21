import React, { useRef, useState } from 'react';
import { Copy, Trash2 } from 'lucide-react';
import { OverlayElement } from '../types';

interface OverlayCanvasLayerProps {
  elements: OverlayElement[];
  selectedId: string | null;
  editable: boolean;
  fontFamily: string;
  onSelect: (id: string | null) => void;
  onChangeElement: (id: string, patch: Partial<OverlayElement>) => void;
  onDeleteElement: (id: string) => void;
  onDuplicateElement: (id: string) => void;
}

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
}) => {
  const layerRef = useRef<HTMLDivElement | null>(null);
  const [editingTextId, setEditingTextId] = useState<string | null>(null);
  const [dragBox, setDragBox] = useState<{
    id: string;
    x: number;
    y: number;
    w: number;
    h: number;
  } | null>(null);

  const startPointerAction = (
    e: React.PointerEvent,
    el: OverlayElement,
    mode: 'move' | 'resize'
  ) => {
    if (!editable || editingTextId === el.id) return;
    e.stopPropagation();
    onSelect(el.id);

    const rect = layerRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) return;

    const startX = e.clientX;
    const startY = e.clientY;
    const origX = el.x;
    const origY = el.y;
    const origW = el.w;
    const origH = el.h;
    let latest = { x: origX, y: origY, w: origW, h: origH };
    let moved = false;

    const onMove = (ev: PointerEvent) => {
      const dxPct = ((ev.clientX - startX) / rect.width) * 100;
      const dyPct = ((ev.clientY - startY) / rect.height) * 100;
      if (Math.abs(dxPct) > 0.1 || Math.abs(dyPct) > 0.1) moved = true;
      if (mode === 'move') {
        const nextX = Math.max(0, Math.min(100 - origW, origX + dxPct));
        const nextY = Math.max(0, Math.min(100 - origH, origY + dyPct));
        latest = {
          x: Math.round(nextX * 10) / 10,
          y: Math.round(nextY * 10) / 10,
          w: origW,
          h: origH,
        };
      } else {
        const nextW = Math.max(6, Math.min(100 - origX, origW + dxPct));
        const nextH = Math.max(5, Math.min(100 - origY, origH + dyPct));
        latest = {
          x: origX,
          y: origY,
          w: Math.round(nextW * 10) / 10,
          h: Math.round(nextH * 10) / 10,
        };
      }
      setDragBox({ id: el.id, ...latest });
    };

    const onUp = () => {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      setDragBox(null);
      if (moved) {
        onChangeElement(el.id, latest);
      }
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  };

  if (!elements.length) return null;

  return (
    <div
      ref={layerRef}
      className="absolute inset-0 pointer-events-none z-20"
    >
      {elements.map((el) => {
        const isSelected = editable && selectedId === el.id;
        const isTextEditing = editable && editingTextId === el.id;
        const fill = el.fill_color && el.fill_color !== 'transparent' ? el.fill_color : 'transparent';
        const border = el.border_color && el.border_color !== 'none' ? el.border_color : 'transparent';

        const shapeStyle: React.CSSProperties = {
          backgroundColor: el.kind === 'arrow' ? 'transparent' : fill,
          borderColor: el.kind === 'arrow' ? 'transparent' : border,
          borderWidth: el.kind === 'arrow' ? 0 : border !== 'transparent' ? '2px' : 0,
          borderStyle: 'solid',
          borderRadius:
            el.kind === 'circle'
              ? '9999px'
              : el.kind === 'callout'
              ? '14px'
              : '10px',
          color: el.text_color || '#0F172A',
          fontFamily,
          fontSize: ptToCqw(el.font_size || 16),
          fontWeight: el.bold ? 700 : 500,
          fontStyle: el.italic ? 'italic' : 'normal',
          textAlign: el.align || 'left',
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
              if (!editable || el.kind === 'image') return;
              e.stopPropagation();
              onSelect(el.id);
              setEditingTextId(el.id);
            }}
            className={`absolute pointer-events-auto select-none transition-shadow ${
              editable ? 'cursor-move' : ''
            } ${
              isSelected
                ? 'ring-2 ring-blue-500 ring-offset-1 shadow-lg z-30'
                : editable
                ? 'hover:ring-1 hover:ring-blue-400/70'
                : ''
            }`}
            style={{
              left: `${dragBox?.id === el.id ? dragBox.x : el.x}%`,
              top: `${dragBox?.id === el.id ? dragBox.y : el.y}%`,
              width: `${dragBox?.id === el.id ? dragBox.w : el.w}%`,
              height: `${dragBox?.id === el.id ? dragBox.h : el.h}%`,
            }}
          >
            {/* Floating quick actions when selected */}
            {isSelected && !isTextEditing && (
              <div
                onPointerDown={(e) => e.stopPropagation()}
                className="absolute -top-7 right-0 flex items-center space-x-1 bg-slate-900 text-white rounded-lg px-1.5 py-0.5 shadow-md z-40"
              >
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

            {/* Visual Body */}
            {el.kind === 'image' ? (
              <img
                src={el.image_data || ''}
                alt="Slide visual"
                draggable={false}
                className="w-full h-full object-contain rounded-lg pointer-events-none"
              />
            ) : el.kind === 'arrow' ? (
              <div className="w-full h-full relative flex items-center justify-center">
                <svg viewBox="0 0 100 50" preserveAspectRatio="none" className="w-full h-full">
                  <polygon
                    points="0,15 68,15 68,2 100,25 68,48 68,35 0,35"
                    fill={fill === 'transparent' ? '#2563EB' : fill}
                    stroke={border === 'transparent' ? 'none' : border}
                    strokeWidth="2"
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

            {/* Resize handle (bottom-right) */}
            {isSelected && !isTextEditing && (
              <div
                onPointerDown={(e) => startPointerAction(e, el, 'resize')}
                title="Kéo để thay đổi kích thước"
                className="absolute -bottom-1.5 -right-1.5 w-3.5 h-3.5 rounded-full bg-white border-2 border-blue-600 cursor-nwse-resize shadow-sm z-40"
              />
            )}
          </div>
        );
      })}
    </div>
  );
};
