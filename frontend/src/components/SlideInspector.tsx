import React, { useRef } from 'react';
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  Check,
  Copy,
  ImagePlus,
  Italic,
  LayoutGrid,
  Palette,
  Plus,
  RotateCcw,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  AnimationType,
  LayoutType,
  OverlayElement,
  PresentationStyle,
  SlideOverride,
  TextAlignType,
  TransitionType,
} from '../types';
import {
  ANIMATION_OPTIONS,
  LAYOUT_OPTIONS,
  SAMPLE_THEMES,
  TRANSITION_OPTIONS,
} from '../data/themes';

interface SlideInspectorProps {
  slideId: string;
  slideKind: 'cover' | 'toc' | 'divider' | 'content' | 'closing';
  currentLayout?: LayoutType;
  globalStyle: PresentationStyle;
  override: SlideOverride;
  selectedElement: OverlayElement | null;
  onUpdateOverride: (patch: Partial<SlideOverride>) => void;
  onResetOverride: () => void;
  onUpdateGlobalStyle: (patch: Partial<PresentationStyle>) => void;
  onChangeLayout?: (layout: LayoutType) => void;
  onAddContentItem?: () => void;
  onUpdateElement: (id: string, patch: Partial<OverlayElement>) => void;
  onDeleteElement: (id: string) => void;
  onDuplicateElement: (id: string) => void;
  onDeselectElement: () => void;
}

const QUICK_COLORS = [
  '#FFFFFF',
  '#F8FAFC',
  '#DBEAFE',
  '#FEF3C7',
  '#DCFCE7',
  '#FCE7F3',
  '#1E3A8A',
  '#2563EB',
  '#0F766E',
  '#F59E0B',
  '#DC2626',
  '#0F172A',
];

export const SlideInspector: React.FC<SlideInspectorProps> = ({
  slideKind,
  currentLayout,
  globalStyle,
  override,
  selectedElement,
  onUpdateOverride,
  onResetOverride,
  onUpdateGlobalStyle,
  onChangeLayout,
  onAddContentItem,
  onUpdateElement,
  onDeleteElement,
  onDuplicateElement,
  onDeselectElement,
}) => {
  const bgFileRef = useRef<HTMLInputElement | null>(null);

  const handleUploadBg = (e: React.ChangeEvent<HTMLInputElement>, applyAll: boolean) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || '');
      if (applyAll) {
        onUpdateGlobalStyle({ custom_bg_image: dataUrl });
        onUpdateOverride({ custom_bg_image: null, custom_bg_color: null });
      } else {
        onUpdateOverride({ custom_bg_image: dataUrl, custom_bg_color: null });
      }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  // ========================================================
  // MODE A: FREEFORM OVERLAY ELEMENT SELECTED
  // ========================================================
  if (selectedElement) {
    const el = selectedElement;
    return (
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 space-y-4 text-xs">
        <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
          <div>
            <h4 className="font-extrabold text-slate-900 text-xs uppercase tracking-wider">
              Tùy chỉnh đối tượng
            </h4>
            <p className="text-[11px] text-slate-500">
              Loại: <strong className="uppercase">{el.kind}</strong> • Kéo trực tiếp để di chuyển
            </p>
          </div>
          <button
            type="button"
            onClick={onDeselectElement}
            className="text-[11px] font-semibold text-blue-600 hover:underline"
          >
            Về slide
          </button>
        </div>

        {/* Text inside element */}
        {el.kind !== 'image' && (
          <div className="space-y-1.5">
            <label className="font-bold text-slate-700">Nội dung chữ:</label>
            <textarea
              rows={3}
              value={el.text || ''}
              onChange={(e) => onUpdateElement(el.id, { text: e.target.value })}
              placeholder="Nhập nội dung..."
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs outline-none focus:border-blue-500"
            />
          </div>
        )}

        {/* Font size & Style */}
        {el.kind !== 'image' && (
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-bold text-slate-700">Cỡ chữ ({Math.round(el.font_size || 16)}pt)</label>
              <div className="flex items-center space-x-1">
                <button
                  type="button"
                  onClick={() => onUpdateElement(el.id, { bold: !el.bold })}
                  className={`p-1.5 rounded-md border ${
                    el.bold ? 'bg-blue-600 text-white border-blue-600' : 'border-slate-200 text-slate-600'
                  }`}
                >
                  <Bold className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => onUpdateElement(el.id, { italic: !el.italic })}
                  className={`p-1.5 rounded-md border ${
                    el.italic ? 'bg-blue-600 text-white border-blue-600' : 'border-slate-200 text-slate-600'
                  }`}
                >
                  <Italic className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
            <input
              type="range"
              min={10}
              max={48}
              value={el.font_size || 16}
              onChange={(e) => onUpdateElement(el.id, { font_size: Number(e.target.value) })}
              className="w-full accent-blue-600"
            />
            <div className="flex items-center space-x-1">
              {(['left', 'center', 'right'] as TextAlignType[]).map((al) => (
                <button
                  key={al}
                  type="button"
                  onClick={() => onUpdateElement(el.id, { align: al })}
                  className={`flex-1 py-1.5 rounded-lg border flex items-center justify-center ${
                    (el.align || 'left') === al
                      ? 'bg-slate-900 text-white border-slate-900'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {al === 'left' && <AlignLeft className="w-3.5 h-3.5" />}
                  {al === 'center' && <AlignCenter className="w-3.5 h-3.5" />}
                  {al === 'right' && <AlignRight className="w-3.5 h-3.5" />}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Colors */}
        {el.kind !== 'image' && (
          <div className="space-y-3 border-t border-slate-100 pt-3">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-700">Màu nền khối:</span>
                <button
                  type="button"
                  onClick={() => onUpdateElement(el.id, { fill_color: 'transparent' })}
                  className="text-[10px] font-semibold text-slate-500 hover:text-blue-600"
                >
                  Trong suốt
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5 items-center">
                {QUICK_COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    onClick={() => onUpdateElement(el.id, { fill_color: c })}
                    className={`w-5 h-5 rounded-full border ${
                      el.fill_color === c ? 'ring-2 ring-blue-500 border-white' : 'border-slate-300'
                    }`}
                    style={{ backgroundColor: c }}
                  />
                ))}
                <input
                  type="color"
                  value={el.fill_color && el.fill_color.startsWith('#') ? el.fill_color : '#2563EB'}
                  onChange={(e) => onUpdateElement(el.id, { fill_color: e.target.value })}
                  className="w-6 h-6 rounded cursor-pointer border-0 p-0"
                  title="Chọn màu tùy ý"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1">
                <span className="font-bold text-slate-700 block">Màu chữ:</span>
                <div className="flex items-center space-x-1.5">
                  <input
                    type="color"
                    value={el.text_color && el.text_color.startsWith('#') ? el.text_color : '#0F172A'}
                    onChange={(e) => onUpdateElement(el.id, { text_color: e.target.value })}
                    className="w-7 h-7 rounded cursor-pointer border border-slate-200"
                  />
                  <button
                    type="button"
                    onClick={() => onUpdateElement(el.id, { text_color: '#FFFFFF' })}
                    className="px-2 py-1 rounded border border-slate-200 text-[10px] font-semibold"
                  >
                    Trắng
                  </button>
                  <button
                    type="button"
                    onClick={() => onUpdateElement(el.id, { text_color: '#0F172A' })}
                    className="px-2 py-1 rounded border border-slate-200 text-[10px] font-semibold"
                  >
                    Đen
                  </button>
                </div>
              </div>

              <div className="space-y-1">
                <span className="font-bold text-slate-700 block">Viền khối:</span>
                <div className="flex items-center space-x-1.5">
                  <input
                    type="color"
                    value={el.border_color && el.border_color.startsWith('#') ? el.border_color : '#2563EB'}
                    onChange={(e) => onUpdateElement(el.id, { border_color: e.target.value })}
                    className="w-7 h-7 rounded cursor-pointer border border-slate-200"
                  />
                  <button
                    type="button"
                    onClick={() => onUpdateElement(el.id, { border_color: 'none' })}
                    className="px-2 py-1 rounded border border-slate-200 text-[10px] font-semibold"
                  >
                    Tắt viền
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Position & Size quick actions */}
        <div className="flex items-center space-x-2 pt-2 border-t border-slate-100">
          <button
            type="button"
            onClick={() => onDuplicateElement(el.id)}
            className="flex-1 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 font-bold text-slate-700 flex items-center justify-center space-x-1"
          >
            <Copy className="w-3.5 h-3.5" />
            <span>Nhân bản</span>
          </button>
          <button
            type="button"
            onClick={() => onDeleteElement(el.id)}
            className="flex-1 py-2 rounded-xl border border-red-200 bg-red-50 hover:bg-red-100 font-bold text-red-600 flex items-center justify-center space-x-1"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Xóa</span>
          </button>
        </div>
      </div>
    );
  }

  // ========================================================
  // MODE B: CURRENT SLIDE PROPERTIES
  // ========================================================
  const activeThemeId = override.theme_id || globalStyle.theme_id;
  const activeTransition = override.transition || globalStyle.transition;
  const activeAnimation = override.animation || globalStyle.animation;

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 space-y-4 text-xs">
      <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
        <h4 className="font-extrabold text-slate-900 uppercase tracking-wider">
          Thuộc tính Slide
        </h4>
        <button
          type="button"
          onClick={onResetOverride}
          title="Đặt lại định dạng slide về mặc định"
          className="inline-flex items-center space-x-1 text-[11px] font-semibold text-slate-500 hover:text-blue-600"
        >
          <RotateCcw className="w-3 h-3" />
          <span>Mặc định</span>
        </button>
      </div>

      {/* 1. Layout Selector (Content Slides Only) */}
      {slideKind === 'content' && onChangeLayout && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-bold text-slate-700 flex items-center space-x-1">
              <LayoutGrid className="w-3.5 h-3.5 text-indigo-600" />
              <span>Bố cục Slide:</span>
            </span>
            {onAddContentItem && (
              <button
                type="button"
                onClick={onAddContentItem}
                className="inline-flex items-center space-x-1 text-[11px] font-bold text-blue-600 hover:text-blue-700"
              >
                <Plus className="w-3 h-3" />
                <span>Thêm thẻ/ý</span>
              </button>
            )}
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {LAYOUT_OPTIONS.filter((o) => o.value !== 'auto').map((opt) => {
              const active = currentLayout === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => onChangeLayout(opt.value)}
                  className={`px-2 py-1.5 rounded-lg border text-left font-semibold text-[11px] transition-all truncate ${
                    active
                      ? 'border-indigo-600 bg-indigo-50 text-indigo-800'
                      : 'border-slate-200 hover:border-slate-300 text-slate-600'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 2. Per-Slide Background Sample / Color / Upload */}
      <div className="space-y-2.5 border-t border-slate-100 pt-3">
        <div className="flex items-center justify-between">
          <span className="font-bold text-slate-700 flex items-center space-x-1">
            <Palette className="w-3.5 h-3.5 text-blue-600" />
            <span>Nền Slide này:</span>
          </span>
          <button
            type="button"
            onClick={() => {
              onUpdateGlobalStyle({ theme_id: activeThemeId });
              onUpdateOverride({ theme_id: null, custom_bg_color: null });
            }}
            className="text-[10px] font-bold text-blue-600 hover:underline"
          >
            Áp dụng toàn bài
          </button>
        </div>

        <div className="grid grid-cols-4 gap-1.5">
          {SAMPLE_THEMES.map((t) => {
            const active = activeThemeId === t.id && !override.custom_bg_color && !override.custom_bg_image;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() =>
                  onUpdateOverride({
                    theme_id: t.id,
                    custom_bg_color: null,
                    custom_bg_image: null,
                  })
                }
                title={t.name}
                className={`h-8 rounded-lg border-2 relative flex items-center justify-center transition-all ${
                  active ? 'border-blue-600 ring-2 ring-blue-500/25 scale-105' : 'border-slate-200'
                }`}
                style={{
                  background: `linear-gradient(135deg, ${t.cover_start}, ${t.cover_end})`,
                }}
              >
                {active && <Check className="w-3.5 h-3.5 text-white drop-shadow" />}
              </button>
            );
          })}
        </div>

        {/* Custom Solid Color & Upload Custom Background Image */}
        <div className="flex items-center justify-between gap-2 pt-1">
          <label className="flex items-center space-x-1.5 text-[11px] font-semibold text-slate-600 cursor-pointer">
            <input
              type="color"
              value={override.custom_bg_color || '#FFFFFF'}
              onChange={(e) =>
                onUpdateOverride({ custom_bg_color: e.target.value, custom_bg_image: null })
              }
              className="w-6 h-6 rounded border border-slate-200 cursor-pointer"
            />
            <span>Màu đơn sắc</span>
          </label>

          <input
            ref={bgFileRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => handleUploadBg(e, false)}
          />
          <button
            type="button"
            onClick={() => bgFileRef.current?.click()}
            className="inline-flex items-center space-x-1 px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 font-semibold text-[11px] text-slate-700"
          >
            <ImagePlus className="w-3.5 h-3.5 text-blue-600" />
            <span>Ảnh nền riêng</span>
          </button>
        </div>

        {(override.custom_bg_color || override.custom_bg_image || globalStyle.custom_bg_image) && (
          <div className="flex items-center justify-between bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-200">
            <span className="text-[10px] font-semibold text-slate-600">
              Đang dùng nền tùy chỉnh
            </span>
            <button
              type="button"
              onClick={() => {
                onUpdateOverride({ custom_bg_color: null, custom_bg_image: null });
                onUpdateGlobalStyle({ custom_bg_image: null });
              }}
              className="text-[10px] font-bold text-red-600 hover:underline"
            >
              Gỡ nền riêng
            </button>
          </div>
        )}
      </div>

      {/* 3. Per-Slide Transitions & Animations */}
      <div className="space-y-2.5 border-t border-slate-100 pt-3">
        <div className="flex items-center justify-between">
          <span className="font-bold text-slate-700 flex items-center space-x-1">
            <Sparkles className="w-3.5 h-3.5 text-amber-500" />
            <span>Hiệu ứng Slide này:</span>
          </span>
          <button
            type="button"
            onClick={() => {
              onUpdateGlobalStyle({
                transition: activeTransition,
                animation: activeAnimation,
              });
              onUpdateOverride({ transition: null, animation: null });
            }}
            className="text-[10px] font-bold text-blue-600 hover:underline"
          >
            Áp dụng toàn bài
          </button>
        </div>

        <div className="space-y-2">
          <div className="space-y-1">
            <label className="text-[11px] font-semibold text-slate-500">Chuyển slide:</label>
            <select
              value={activeTransition}
              onChange={(e) =>
                onUpdateOverride({ transition: e.target.value as TransitionType })
              }
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white outline-none focus:border-blue-500"
            >
              {TRANSITION_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-[11px] font-semibold text-slate-500">Xuất hiện nội dung:</label>
            <select
              value={activeAnimation}
              onChange={(e) =>
                onUpdateOverride({ animation: e.target.value as AnimationType })
              }
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white outline-none focus:border-blue-500"
            >
              {ANIMATION_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>
    </div>
  );
};
