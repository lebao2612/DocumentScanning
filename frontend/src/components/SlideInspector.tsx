import React, { useRef } from 'react';
import { toast } from 'sonner';
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  BarChart3,
  Bold,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  ImagePlus,
  Italic,
  LayoutGrid,
  Lightbulb,
  Palette,
  Plus,
  RotateCcw,
  Search,
  Sparkles,
  Table2,
  Trash2,
} from 'lucide-react';
import {
  AnimationType,
  ChartKind,
  LayoutType,
  OverlayElement,
  PresentationStyle,
  SectionItem,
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
import { RgbColorPickerButton } from './RgbColorPickerButton';

interface SlideInspectorProps {
  slideId: string;
  slideKind: 'cover' | 'toc' | 'divider' | 'content' | 'closing';
  currentLayout?: LayoutType;
  section?: SectionItem;
  globalStyle: PresentationStyle;
  override: SlideOverride;
  selectedElement: OverlayElement | null;
  onUpdateOverride: (patch: Partial<SlideOverride>) => void;
  onResetOverride: () => void;
  onApplyBackgroundToAll: () => void;
  onClearCustomBackground: () => void;
  onApplyEffectsToAll: () => void;
  onChangeLayout?: (layout: LayoutType) => void;
  onAddContentItem?: () => void;
  onUpdateSection?: (updater: (sec: SectionItem) => SectionItem) => void;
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

const QUICK_BG_COLORS: { hex: string; label: string }[] = [
  { hex: '#FFFFFF', label: 'Trắng tinh' },
  { hex: '#F8FAFC', label: 'Xám sáng' },
  { hex: '#FFFBEB', label: 'Kem ấm' },
  { hex: '#EFF6FF', label: 'Xanh nhẹ' },
  { hex: '#0F172A', label: 'Đen Navy' },
  { hex: '#1E3A8A', label: 'Xanh đậm' },
];

export const SlideInspector: React.FC<SlideInspectorProps> = ({
  slideKind,
  currentLayout,
  section,
  globalStyle,
  override,
  selectedElement,
  onUpdateOverride,
  onResetOverride,
  onApplyBackgroundToAll,
  onClearCustomBackground,
  onApplyEffectsToAll,
  onChangeLayout,
  onAddContentItem,
  onUpdateSection,
  onUpdateElement,
  onDeleteElement,
  onDuplicateElement,
  onDeselectElement,
}) => {
  const bgFileRef = useRef<HTMLInputElement | null>(null);

  const copyQuery = (q: string) => {
    navigator.clipboard?.writeText(q).then(
      () => toast.success('Đã sao chép từ khóa tìm kiếm!'),
      () => toast.info(q)
    );
  };

  const handleUploadBg = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || '');
      onUpdateOverride({ custom_bg_image: dataUrl, custom_bg_color: null, theme_id: null });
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

        {/* Colors & Background / Border Toggles */}
        {el.kind !== 'image' && (() => {
          const hasFill = Boolean(el.fill_color && el.fill_color !== 'transparent');
          const hasBorder = Boolean(el.border_color && el.border_color !== 'none');

          return (
            <div className="space-y-3 border-t border-slate-100 pt-3">
              {/* Background Fill Toggle + Palette */}
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-slate-700">Nền khung chữ:</span>
                  <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-[10.5px] font-bold">
                    <button
                      type="button"
                      onClick={() => onUpdateElement(el.id, { fill_color: 'transparent' })}
                      className={`px-2 py-0.5 rounded-md transition-all ${
                        !hasFill
                          ? 'bg-white text-slate-900 shadow-xs'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      Không nền
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        onUpdateElement(el.id, {
                          fill_color: hasFill ? el.fill_color : '#FFFFFF',
                        })
                      }
                      className={`px-2 py-0.5 rounded-md transition-all ${
                        hasFill
                          ? 'bg-blue-600 text-white shadow-xs'
                          : 'text-slate-500 hover:text-slate-800'
                      }`}
                    >
                      Có nền
                    </button>
                  </div>
                </div>

                {hasFill && (
                  <div className="flex flex-wrap gap-1.5 items-center pt-0.5">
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
                    <RgbColorPickerButton
                      size="sm"
                      value={el.fill_color && el.fill_color.startsWith('#') ? el.fill_color : '#2563EB'}
                      onChange={(hex) => onUpdateElement(el.id, { fill_color: hex })}
                      title="Chọn màu nền RGB tùy ý"
                    />
                  </div>
                )}
              </div>

              {/* Text Color & Border Toggle */}
              <div className="grid grid-cols-2 gap-2.5 pt-1 border-t border-slate-100">
                <div className="space-y-1.5">
                  <span className="font-bold text-slate-700 block">Màu chữ:</span>
                  <div className="flex items-center space-x-1.5">
                    <RgbColorPickerButton
                      showActiveDot
                      value={el.text_color && el.text_color.startsWith('#') ? el.text_color : '#0F172A'}
                      onChange={(hex) => onUpdateElement(el.id, { text_color: hex })}
                      title="Chọn màu chữ RGB tùy ý"
                    />
                    <button
                      type="button"
                      onClick={() => onUpdateElement(el.id, { text_color: '#FFFFFF' })}
                      className="px-2 py-1 rounded-md border border-slate-200 hover:bg-slate-50 text-[10.5px] font-semibold"
                    >
                      Trắng
                    </button>
                    <button
                      type="button"
                      onClick={() => onUpdateElement(el.id, { text_color: '#0F172A' })}
                      className="px-2 py-1 rounded-md border border-slate-200 hover:bg-slate-50 text-[10.5px] font-semibold"
                    >
                      Đen
                    </button>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-700">Viền khung:</span>
                    <button
                      type="button"
                      onClick={() =>
                        onUpdateElement(el.id, {
                          border_color: hasBorder ? 'none' : '#2563EB',
                        })
                      }
                      className={`px-2 py-0.5 rounded-md text-[10px] font-bold border transition-colors ${
                        hasBorder
                          ? 'bg-blue-50 border-blue-200 text-blue-700'
                          : 'bg-slate-100 border-slate-200 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {hasBorder ? 'Đang bật' : 'Đã tắt'}
                    </button>
                  </div>
                  {hasBorder && (
                    <div className="flex items-center space-x-1.5">
                      <RgbColorPickerButton
                        showActiveDot
                        value={el.border_color && el.border_color.startsWith('#') ? el.border_color : '#2563EB'}
                        onChange={(hex) => onUpdateElement(el.id, { border_color: hex })}
                        title="Chọn màu viền RGB tùy ý"
                      />
                      <span className="text-[10.5px] text-slate-500 font-mono">
                        {el.border_color?.toUpperCase()}
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })()}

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

      {/* Restore Hidden / Repositioned Built-in Blocks Banner */}
      {override.hidden_blocks && override.hidden_blocks.length > 0 && (
        <div className="rounded-xl bg-blue-50/80 border border-blue-200 px-3 py-2 flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold text-blue-900">
            Đã ẩn {override.hidden_blocks.length} thành phần gốc
          </span>
          <button
            type="button"
            onClick={() => onUpdateOverride({ hidden_blocks: [] })}
            className="px-2 py-0.5 rounded-md bg-white border border-blue-200 hover:bg-blue-100 text-[10.5px] font-bold text-blue-700 transition-colors"
          >
            Khôi phục
          </button>
        </div>
      )}
      {override.block_offsets && Object.keys(override.block_offsets).length > 0 && (
        <div className="rounded-xl bg-slate-50 border border-slate-200 px-3 py-2 flex items-center justify-between gap-2">
          <span className="text-[11px] font-semibold text-slate-700">
            Đã kéo di chuyển {Object.keys(override.block_offsets).length} khối
          </span>
          <button
            type="button"
            onClick={() => onUpdateOverride({ block_offsets: {} })}
            className="px-2 py-0.5 rounded-md bg-white border border-slate-200 hover:bg-slate-100 text-[10.5px] font-bold text-slate-700 transition-colors"
          >
            Về vị trí gốc
          </button>
        </div>
      )}

      {/* 0. RESEARCH DATA SUGGESTION PANEL (when present) */}
      {slideKind === 'content' && section?.research_suggestion && onUpdateSection && (
        <div
          className={`rounded-xl p-3 border space-y-2.5 ${
            section.is_data_placeholder
              ? 'bg-amber-50/90 border-amber-300'
              : 'bg-emerald-50/80 border-emerald-200'
          }`}
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center space-x-1.5 font-extrabold text-[11px] uppercase tracking-wide">
              <Lightbulb
                className={`w-4 h-4 flex-shrink-0 ${
                  section.is_data_placeholder ? 'text-amber-600' : 'text-emerald-600'
                }`}
              />
              <span
                className={
                  section.is_data_placeholder ? 'text-amber-900' : 'text-emerald-900'
                }
              >
                {section.is_data_placeholder
                  ? 'Gợi ý tìm số liệu nghiên cứu'
                  : 'Đã cập nhật số liệu thật'}
              </span>
            </div>
          </div>

          <div className="space-y-1.5 text-[11px] leading-relaxed text-slate-700">
            <div>
              <strong className="text-slate-900">Cần bổ sung:</strong>{' '}
              {section.research_suggestion.missing_data}
            </div>
            {section.research_suggestion.why_needed && (
              <div>
                <strong className="text-slate-900">Lý do:</strong>{' '}
                {section.research_suggestion.why_needed}
              </div>
            )}
            {section.research_suggestion.suggested_sources?.length > 0 && (
              <div className="space-y-1">
                <strong className="text-slate-900 block">Nguồn uy tín:</strong>
                <div className="flex flex-wrap gap-1">
                  {section.research_suggestion.suggested_sources.map((src, i) => (
                    <span
                      key={i}
                      className="px-2 py-0.5 rounded-md bg-white border border-amber-200 text-[10px] font-semibold text-amber-900"
                    >
                      {src}
                    </span>
                  ))}
                </div>
              </div>
            )}
            {section.research_suggestion.search_queries?.length > 0 && (
              <div className="space-y-1">
                <strong className="text-slate-900 block">Từ khóa tìm nhanh (copy hoặc mở Google):</strong>
                <div className="space-y-1">
                  {section.research_suggestion.search_queries.map((q, i) => (
                    <div
                      key={i}
                      className="w-full rounded-lg bg-white border border-amber-200 flex items-center justify-between overflow-hidden"
                    >
                      <button
                        type="button"
                        onClick={() => copyQuery(q)}
                        title="Bấm để sao chép từ khóa"
                        className="flex-1 min-w-0 text-left px-2 py-1.5 hover:bg-amber-100/60 flex items-center space-x-1.5 transition-colors"
                      >
                        <Search className="w-3 h-3 text-amber-600 flex-shrink-0" />
                        <span className="truncate font-medium text-slate-800">{q}</span>
                        <Copy className="w-3 h-3 text-slate-400 flex-shrink-0 ml-auto" />
                      </button>
                      <a
                        href={`https://www.google.com/search?q=${encodeURIComponent(q)}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        title="Mở tìm kiếm Google trên tab mới"
                        className="px-2 py-1.5 border-l border-amber-200 hover:bg-amber-100/80 text-amber-700 flex-shrink-0"
                      >
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {section.research_suggestion.how_to_fill && (
              <div className="text-[10.5px] italic text-slate-600 pt-0.5">
                <strong>Cách điền:</strong> {section.research_suggestion.how_to_fill}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() =>
              onUpdateSection((s) => ({ ...s, is_data_placeholder: !s.is_data_placeholder }))
            }
            className={`w-full py-1.5 px-2.5 rounded-lg font-bold text-[11px] flex items-center justify-center space-x-1.5 transition-colors ${
              section.is_data_placeholder
                ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                : 'bg-white border border-amber-300 text-amber-800 hover:bg-amber-50'
            }`}
          >
            <CheckCircle2 className="w-3.5 h-3.5" />
            <span>
              {section.is_data_placeholder
                ? 'Đánh dấu đã điền số liệu thật'
                : 'Đặt lại nhãn Slide mẫu'}
            </span>
          </button>
        </div>
      )}

      {/* 1. Layout Selector (Content Slides Only) */}
      {slideKind === 'content' && onChangeLayout && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-bold text-slate-700 flex items-center space-x-1">
              <LayoutGrid className="w-3.5 h-3.5 text-indigo-600" />
              <span>Bố cục Slide:</span>
            </span>
            {onAddContentItem && currentLayout !== 'chart' && currentLayout !== 'table' && currentLayout !== 'stats_kpi' && (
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

      {/* 1b. VISUAL DATA QUICK EDITORS (Chart / Table / KPI) */}
      {slideKind === 'content' && currentLayout === 'chart' && section?.chart_data && onUpdateSection && (
        <div className="space-y-2.5 border-t border-slate-100 pt-3">
          <div className="flex items-center justify-between">
            <span className="font-bold text-slate-700 flex items-center space-x-1">
              <BarChart3 className="w-3.5 h-3.5 text-indigo-600" />
              <span>Dữ liệu Biểu đồ:</span>
            </span>
            <div className="flex items-center space-x-1">
              {(['bar', 'line', 'pie'] as ChartKind[]).map((ct) => (
                <button
                  key={ct}
                  type="button"
                  onClick={() =>
                    onUpdateSection((s) => ({
                      ...s,
                      chart_data: s.chart_data ? { ...s.chart_data, chart_type: ct } : s.chart_data,
                    }))
                  }
                  className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${
                    section.chart_data?.chart_type === ct
                      ? 'bg-indigo-600 text-white border-indigo-600'
                      : 'border-slate-200 text-slate-600 hover:bg-slate-50'
                  }`}
                >
                  {ct === 'bar' ? 'Cột' : ct === 'line' ? 'Đường' : 'Tròn'}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-3 gap-1.5">
            <input
              type="text"
              value={section.chart_data.title || ''}
              onChange={(e) =>
                onUpdateSection((s) => ({
                  ...s,
                  chart_data: s.chart_data ? { ...s.chart_data, title: e.target.value } : s.chart_data,
                }))
              }
              placeholder="Tên biểu đồ..."
              className="col-span-2 px-2 py-1 rounded-lg border border-slate-200 text-[11px] outline-none focus:border-indigo-500"
            />
            <input
              type="text"
              value={section.chart_data.unit || ''}
              onChange={(e) =>
                onUpdateSection((s) => ({
                  ...s,
                  chart_data: s.chart_data ? { ...s.chart_data, unit: e.target.value } : s.chart_data,
                }))
              }
              placeholder="Đơn vị (%)"
              className="px-2 py-1 rounded-lg border border-slate-200 text-[11px] outline-none focus:border-indigo-500"
            />
          </div>

          {/* Categories & Series Values Grid */}
          <div className="space-y-1.5 max-h-48 overflow-y-auto pr-0.5">
            {section.chart_data.categories.map((cat, cIdx) => (
              <div key={cIdx} className="flex items-center gap-1">
                <input
                  type="text"
                  value={cat}
                  onChange={(e) =>
                    onUpdateSection((s) => {
                      if (!s.chart_data) return s;
                      const cats = [...s.chart_data.categories];
                      cats[cIdx] = e.target.value;
                      return { ...s, chart_data: { ...s.chart_data, categories: cats } };
                    })
                  }
                  className="flex-1 min-w-0 px-2 py-1 rounded-md border border-slate-200 text-[11px] font-semibold"
                />
                {section.chart_data!.series.slice(0, section.chart_data!.chart_type === 'pie' ? 1 : 2).map((ser, sIdx) => (
                  <input
                    key={sIdx}
                    type="number"
                    step="any"
                    value={ser.values[cIdx] ?? 0}
                    title={ser.name}
                    onChange={(e) =>
                      onUpdateSection((s) => {
                        if (!s.chart_data) return s;
                        const nextSer = s.chart_data.series.map((sr, i) => {
                          if (i !== sIdx) return sr;
                          const vals = [...sr.values];
                          vals[cIdx] = Number(e.target.value || 0);
                          return { ...sr, values: vals };
                        });
                        return { ...s, chart_data: { ...s.chart_data, series: nextSer } };
                      })
                    }
                    className="w-14 px-1.5 py-1 rounded-md border border-slate-200 text-[11px] text-right font-mono"
                  />
                ))}
                {section.chart_data!.categories.length > 2 && (
                  <button
                    type="button"
                    onClick={() =>
                      onUpdateSection((s) => {
                        if (!s.chart_data) return s;
                        return {
                          ...s,
                          chart_data: {
                            ...s.chart_data,
                            categories: s.chart_data.categories.filter((_, i) => i !== cIdx),
                            series: s.chart_data.series.map((sr) => ({
                              ...sr,
                              values: sr.values.filter((_, i) => i !== cIdx),
                            })),
                          },
                        };
                      })
                    }
                    className="p-1 text-slate-400 hover:text-red-500"
                    title="Xóa mục này"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                )}
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() =>
                onUpdateSection((s) => {
                  if (!s.chart_data) return s;
                  return {
                    ...s,
                    chart_data: {
                      ...s.chart_data,
                      categories: [...s.chart_data.categories, `Mục ${s.chart_data.categories.length + 1}`],
                      series: s.chart_data.series.map((sr) => ({
                        ...sr,
                        values: [...sr.values, 50],
                      })),
                    },
                  };
                })
              }
              className="inline-flex items-center space-x-1 text-[11px] font-bold text-indigo-600 hover:underline"
            >
              <Plus className="w-3 h-3" />
              <span>Thêm mốc/nhóm</span>
            </button>
          </div>

          <input
            type="text"
            value={section.chart_data.source_note || ''}
            onChange={(e) =>
              onUpdateSection((s) => ({
                ...s,
                chart_data: s.chart_data ? { ...s.chart_data, source_note: e.target.value } : s.chart_data,
              }))
            }
            placeholder="Nguồn số liệu (VD: UNESCO, 2024)..."
            className="w-full px-2 py-1 rounded-lg border border-slate-200 text-[11px] italic text-slate-600 outline-none focus:border-indigo-500"
          />
        </div>
      )}

      {slideKind === 'content' && currentLayout === 'table' && section?.table_data && onUpdateSection && (
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <span className="font-bold text-slate-700 flex items-center space-x-1">
            <Table2 className="w-3.5 h-3.5 text-indigo-600" />
            <span>Cấu trúc Bảng (nhấp vào ô trên slide để sửa):</span>
          </span>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={() =>
                onUpdateSection((s) => {
                  if (!s.table_data) return s;
                  const newRow = s.table_data.headers.map((_, i) => (i === 0 ? 'Tiêu chí mới' : '...'));
                  return {
                    ...s,
                    table_data: { ...s.table_data, rows: [...s.table_data.rows, newRow] },
                  };
                })
              }
              className="py-1.5 px-2 rounded-lg border border-slate-200 hover:bg-indigo-50 font-bold text-indigo-700 flex items-center justify-center space-x-1 text-[11px]"
            >
              <Plus className="w-3 h-3" />
              <span>Thêm hàng</span>
            </button>
            <button
              type="button"
              disabled={(section.table_data.headers?.length || 0) >= 6}
              onClick={() =>
                onUpdateSection((s) => {
                  if (!s.table_data) return s;
                  return {
                    ...s,
                    table_data: {
                      ...s.table_data,
                      headers: [...s.table_data.headers, `Cột ${s.table_data.headers.length + 1}`],
                      rows: s.table_data.rows.map((r) => [...r, '...']),
                    },
                  };
                })
              }
              className="py-1.5 px-2 rounded-lg border border-slate-200 hover:bg-indigo-50 font-bold text-indigo-700 flex items-center justify-center space-x-1 text-[11px] disabled:opacity-40"
            >
              <Plus className="w-3 h-3" />
              <span>Thêm cột</span>
            </button>
          </div>
          <input
            type="text"
            value={section.table_data.caption || ''}
            onChange={(e) =>
              onUpdateSection((s) => ({
                ...s,
                table_data: s.table_data ? { ...s.table_data, caption: e.target.value } : s.table_data,
              }))
            }
            placeholder="Chú thích / Nguồn bảng..."
            className="w-full px-2 py-1 rounded-lg border border-slate-200 text-[11px] italic text-slate-600 outline-none focus:border-indigo-500"
          />
        </div>
      )}

      {slideKind === 'content' && currentLayout === 'stats_kpi' && onUpdateSection && (
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <div className="flex items-center justify-between">
            <span className="font-bold text-slate-700">Thẻ Chỉ số KPI ({section?.kpi_metrics?.length || 0}/4):</span>
            {(section?.kpi_metrics?.length || 0) < 4 && (
              <button
                type="button"
                onClick={() =>
                  onUpdateSection((s) => ({
                    ...s,
                    kpi_metrics: [
                      ...(s.kpi_metrics || []),
                      {
                        value: '00%',
                        label: 'Chỉ số mới',
                        description: 'Mô tả ngắn ý nghĩa chỉ số này.',
                        trend: '+0%',
                      },
                    ],
                  }))
                }
                className="inline-flex items-center space-x-1 text-[11px] font-bold text-indigo-600 hover:underline"
              >
                <Plus className="w-3 h-3" />
                <span>Thêm KPI</span>
              </button>
            )}
          </div>
          <p className="text-[10.5px] text-slate-500">
            Nhấp trực tiếp vào con số, tên chỉ số hoặc mô tả trên slide để sửa ngay.
          </p>
        </div>
      )}

      {/* 2. Per-Slide Background Sample / Color / Upload */}
      {(() => {
        const effectiveBgColor =
          override.custom_bg_color || (!override.theme_id ? globalStyle.custom_bg_color : null);
        const effectiveBgImage =
          override.custom_bg_image || (!override.theme_id ? globalStyle.custom_bg_image : null);
        const activeThemeObj = SAMPLE_THEMES.find((t) => t.id === activeThemeId);

        return (
          <div className="space-y-2.5 border-t border-slate-100 pt-3">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold text-slate-700 flex items-center space-x-1">
                <Palette className="w-3.5 h-3.5 text-blue-600" />
                <span>Nền Slide này:</span>
              </span>
              <button
                type="button"
                onClick={onApplyBackgroundToAll}
                title="Áp dụng nền mẫu, màu đơn sắc hoặc ảnh nền đang chọn cho toàn bộ các slide"
                className="px-2 py-0.5 rounded-md bg-blue-50 hover:bg-blue-100 text-[10.5px] font-bold text-blue-700 transition-colors"
              >
                Áp dụng toàn bài
              </button>
            </div>

            <div className="text-[10.5px] text-slate-500">
              {effectiveBgColor ? (
                <span>
                  Đang dùng: <strong className="text-slate-800">Màu đơn sắc ({effectiveBgColor.toUpperCase()})</strong>
                </span>
              ) : effectiveBgImage ? (
                <span>
                  Đang dùng: <strong className="text-slate-800">Ảnh nền tự tải lên</strong>
                </span>
              ) : (
                <span>
                  Mẫu nền: <strong className="text-slate-800">{activeThemeObj?.name || activeThemeId}</strong>
                </span>
              )}
            </div>

            <div className="grid grid-cols-4 gap-1.5">
              {SAMPLE_THEMES.map((t) => {
                const active = activeThemeId === t.id && !effectiveBgColor && !effectiveBgImage;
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
                      active ? 'border-blue-600 ring-2 ring-blue-500/25 scale-105' : 'border-slate-200 hover:border-slate-300'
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

            {/* Quick Solid Background Colors + Custom Picker & Image Upload */}
            <div className="space-y-2 pt-1">
              <div className="flex items-center justify-between gap-1.5">
                <div className="flex items-center gap-1">
                  {QUICK_BG_COLORS.map((c) => {
                    const isPicked = effectiveBgColor?.toUpperCase() === c.hex.toUpperCase();
                    return (
                      <button
                        key={c.hex}
                        type="button"
                        title={`Màu nền: ${c.label}`}
                        onClick={() =>
                          onUpdateOverride({
                            custom_bg_color: c.hex,
                            custom_bg_image: null,
                            theme_id: null,
                          })
                        }
                        className={`w-5 h-5 rounded-md border transition-transform ${
                          isPicked
                            ? 'ring-2 ring-blue-600 border-white scale-110'
                            : 'border-slate-300 hover:scale-105'
                        }`}
                        style={{ backgroundColor: c.hex }}
                      />
                    );
                  })}
                  <RgbColorPickerButton
                    value={effectiveBgColor || '#FFFFFF'}
                    onChange={(hex) =>
                      onUpdateOverride({
                        custom_bg_color: hex,
                        custom_bg_image: null,
                        theme_id: null,
                      })
                    }
                    title="Chọn màu nền RGB tùy ý"
                  />
                </div>

                <input
                  ref={bgFileRef}
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={handleUploadBg}
                />
                <button
                  type="button"
                  onClick={() => bgFileRef.current?.click()}
                  className="inline-flex items-center space-x-1 px-2 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 font-semibold text-[10.5px] text-slate-700 flex-shrink-0"
                >
                  <ImagePlus className="w-3.5 h-3.5 text-blue-600" />
                  <span>Ảnh nền</span>
                </button>
              </div>
            </div>

            {(effectiveBgColor || effectiveBgImage) && (
              <div className="flex items-center justify-between bg-slate-50 rounded-lg px-2.5 py-1.5 border border-slate-200">
                <span className="text-[10px] font-semibold text-slate-600">
                  Đang dùng nền tùy chỉnh
                </span>
                <button
                  type="button"
                  onClick={onClearCustomBackground}
                  className="text-[10px] font-bold text-red-600 hover:underline"
                >
                  Về nền mẫu
                </button>
              </div>
            )}
          </div>
        );
      })()}

      {/* 3. Per-Slide Transitions & Animations */}
      <div className="space-y-2.5 border-t border-slate-100 pt-3">
        <div className="flex items-center justify-between gap-2">
          <span className="font-bold text-slate-700 flex items-center space-x-1">
            <Sparkles className="w-3.5 h-3.5 text-amber-500" />
            <span>Hiệu ứng Slide này:</span>
          </span>
          <button
            type="button"
            onClick={onApplyEffectsToAll}
            title="Áp dụng hiệu ứng chuyển slide và xuất hiện nội dung này cho toàn bài"
            className="px-2 py-0.5 rounded-md bg-blue-50 hover:bg-blue-100 text-[10.5px] font-bold text-blue-700 transition-colors"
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
