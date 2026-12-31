import React, { useState } from 'react';
import {
  ArrowLeft,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Download,
  Edit3,
  Eye,
  FileText,
  Layers,
  Loader2,
  Palette,
  Plus,
  Presentation,
  Sparkles,
  Star,
  Trash2,
  User,
  Wand2,
} from 'lucide-react';
import {
  ChapterItem,
  LayoutType,
  LessonPlan,
  OutputFormat,
  PresentationStyle,
  SectionItem,
  SubItem,
} from '../types';
import { LAYOUT_OPTIONS } from '../data/themes';
import { ThemePicker } from './ThemePicker';
import { SlidePreview } from './SlidePreview';
import { WordPreview } from './WordPreview';
import {
  buildDeleteIndexMap,
  buildSwapIndexMap,
  remapOverridesOnChapterChange,
  remapOverridesOnSectionChange,
} from '../utils/slideOverrides';

interface LessonEditorProps {
  plan: LessonPlan;
  onPlanChange: (updatedPlan: LessonPlan) => void;
  onExport: (format: OutputFormat) => void;
  onOptimizeLayout: () => Promise<void>;
  isExporting: boolean;
  exportElapsedSec?: number;
  isOptimizing: boolean;
  onReset: () => void;
}

export const LessonEditor: React.FC<LessonEditorProps> = ({
  plan,
  onPlanChange,
  onExport,
  onOptimizeLayout,
  isExporting,
  exportElapsedSec = 0,
  isOptimizing,
  onReset,
}) => {
  const [activeTab, setActiveTab] = useState<'structure' | 'theme' | 'preview'>('preview');
  const [format, setFormat] = useState<OutputFormat>('pptx');
  const [jumpToSlideId, setJumpToSlideId] = useState<string | null>(null);
  const [collapsedChapters, setCollapsedChapters] = useState<Record<number, boolean>>({});
  const [past, setPast] = useState<LessonPlan[]>([]);
  const [future, setFuture] = useState<LessonPlan[]>([]);

  const commitPlanChange = (nextPlan: LessonPlan) => {
    setPast((prev) => [...prev.slice(-39), plan]);
    setFuture([]);
    onPlanChange(nextPlan);
  };

  const handleUndo = () => {
    if (past.length === 0) return;
    const previous = past[past.length - 1];
    setPast((prev) => prev.slice(0, -1));
    setFuture((prev) => [plan, ...prev.slice(0, 39)]);
    onPlanChange(previous);
  };

  const handleRedo = () => {
    if (future.length === 0) return;
    const next = future[0];
    setFuture((prev) => prev.slice(1));
    setPast((prev) => [...prev.slice(-39), plan]);
    onPlanChange(next);
  };

  const updateMeta = <K extends keyof LessonPlan>(key: K, value: LessonPlan[K]) => {
    commitPlanChange({ ...plan, [key]: value });
  };

  const updateStyle = (style: PresentationStyle) => {
    const themeChanged = style.theme_id !== plan.style.theme_id;
    const transChanged = style.transition !== plan.style.transition;
    const animChanged = style.animation !== plan.style.animation;

    // When changing global theme or effects from Tab 2, clear conflicting per-slide overrides atomically
    let nextOverrides = plan.slide_overrides;
    if ((themeChanged || transChanged || animChanged) && plan.slide_overrides) {
      const cleaned: typeof plan.slide_overrides = {};
      Object.entries(plan.slide_overrides).forEach(([k, v]) => {
        cleaned[k] = {
          ...v,
          ...(themeChanged ? { theme_id: null, custom_bg_color: null, custom_bg_image: null } : {}),
          ...(transChanged ? { transition: null } : {}),
          ...(animChanged ? { animation: null } : {}),
        };
      });
      nextOverrides = cleaned;
    }

    commitPlanChange({
      ...plan,
      style: themeChanged
        ? { ...style, custom_bg_color: null, custom_bg_image: null }
        : style,
      slide_overrides: nextOverrides,
    });
  };

  const updateChapters = (chapters: ChapterItem[]) => {
    commitPlanChange({ ...plan, chapters });
  };

  // Chapter CRUD
  const addChapter = () => {
    const nextNum = plan.chapters.length + 1;
    const newCh: ChapterItem = {
      chapter_number: `Chương ${nextNum}`,
      title: 'Tên chương mới',
      overview: 'Tóm tắt trọng tâm của chương học.',
      sections: [
        {
          numbering: 'I',
          header: 'Mục nội dung mới',
          layout: 'auto',
          summary: '',
          items: [
            {
              label: '1.',
              title: 'Ý chính thứ nhất',
              details: ['Chi tiết minh họa'],
              highlight: null,
            },
          ],
        },
      ],
    };
    updateChapters([...plan.chapters, newCh]);
  };

  const removeChapter = (chIdx: number) => {
    const nextOverrides = remapOverridesOnChapterChange(
      plan.slide_overrides,
      buildDeleteIndexMap(plan.chapters.length, chIdx)
    );
    commitPlanChange({
      ...plan,
      chapters: plan.chapters.filter((_, idx) => idx !== chIdx),
      slide_overrides: nextOverrides,
    });
  };

  const moveChapter = (chIdx: number, dir: -1 | 1) => {
    const target = chIdx + dir;
    if (target < 0 || target >= plan.chapters.length) return;
    const copy = [...plan.chapters];
    const [moved] = copy.splice(chIdx, 1);
    copy.splice(target, 0, moved);
    const nextOverrides = remapOverridesOnChapterChange(
      plan.slide_overrides,
      buildSwapIndexMap(plan.chapters.length, chIdx, target)
    );
    commitPlanChange({ ...plan, chapters: copy, slide_overrides: nextOverrides });
  };

  const updateChapterField = <K extends keyof ChapterItem>(
    chIdx: number,
    key: K,
    value: ChapterItem[K]
  ) => {
    const copy = [...plan.chapters];
    copy[chIdx] = { ...copy[chIdx], [key]: value };
    updateChapters(copy);
  };

  // Section CRUD
  const addSection = (chIdx: number) => {
    const romans = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII'];
    const ch = plan.chapters[chIdx];
    const nextRoman = romans[ch.sections.length] || `${ch.sections.length + 1}`;
    const newSec: SectionItem = {
      numbering: nextRoman,
      header: 'Mục mới',
      layout: 'auto',
      summary: '',
      items: [{ label: '1.', title: 'Nội dung chính', details: ['Chi tiết...'], highlight: null }],
    };
    updateChapterField(chIdx, 'sections', [...ch.sections, newSec]);
  };

  const removeSection = (chIdx: number, secIdx: number) => {
    const ch = plan.chapters[chIdx];
    const nextOverrides = remapOverridesOnSectionChange(
      plan.slide_overrides,
      chIdx,
      buildDeleteIndexMap(ch.sections.length, secIdx)
    );
    const chapters = [...plan.chapters];
    chapters[chIdx] = {
      ...ch,
      sections: ch.sections.filter((_, idx) => idx !== secIdx),
    };
    commitPlanChange({ ...plan, chapters, slide_overrides: nextOverrides });
  };

  const updateSectionField = <K extends keyof SectionItem>(
    chIdx: number,
    secIdx: number,
    key: K,
    value: SectionItem[K]
  ) => {
    const ch = plan.chapters[chIdx];
    const sections = [...ch.sections];
    sections[secIdx] = { ...sections[secIdx], [key]: value };
    updateChapterField(chIdx, 'sections', sections);
  };

  // SubItem CRUD
  const addSubItem = (chIdx: number, secIdx: number) => {
    const sec = plan.chapters[chIdx].sections[secIdx];
    const newItem: SubItem = {
      label: `${sec.items.length + 1}.`,
      title: 'Ý chính mới',
      details: ['Chi tiết giải thích...'],
      highlight: null,
    };
    updateSectionField(chIdx, secIdx, 'items', [...sec.items, newItem]);
  };

  const removeSubItem = (chIdx: number, secIdx: number, itemIdx: number) => {
    const sec = plan.chapters[chIdx].sections[secIdx];
    updateSectionField(
      chIdx,
      secIdx,
      'items',
      sec.items.filter((_, idx) => idx !== itemIdx)
    );
  };

  const updateSubItem = <K extends keyof SubItem>(
    chIdx: number,
    secIdx: number,
    itemIdx: number,
    key: K,
    value: SubItem[K]
  ) => {
    const sec = plan.chapters[chIdx].sections[secIdx];
    const items = [...sec.items];
    items[itemIdx] = { ...items[itemIdx], [key]: value };
    updateSectionField(chIdx, secIdx, 'items', items);
  };

  const totalSections = plan.chapters.reduce((sum, c) => sum + c.sections.length, 0);

  return (
    <div className="space-y-6">
      {/* Top Action Studio Bar */}
      <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-sm flex flex-col lg:flex-row items-center justify-between gap-4">
        {/* Left: Back + Navigation Tabs */}
        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto">
          <button
            type="button"
            onClick={onReset}
            className="inline-flex items-center space-x-1.5 px-3 py-2 rounded-xl bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 font-bold text-xs shadow-xs transition-all"
            title="Quay lại tải ảnh khác"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Tải ảnh khác</span>
          </button>

          <div className="flex items-center space-x-1 bg-slate-100 p-1 rounded-xl">
            <button
              type="button"
              onClick={() => setActiveTab('structure')}
              className={`flex items-center space-x-1.5 px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-lg font-semibold text-xs sm:text-sm transition-all ${
                activeTab === 'structure'
                  ? 'bg-white text-blue-700 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Edit3 className="w-4 h-4" />
              <span>Chương &amp; Mục</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('theme')}
              className={`flex items-center space-x-1.5 px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-lg font-semibold text-xs sm:text-sm transition-all ${
                activeTab === 'theme'
                  ? 'bg-white text-indigo-700 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Palette className="w-4 h-4" />
              <span>Nền &amp; Hiệu ứng</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('preview')}
              className={`flex items-center space-x-1.5 px-3 py-1.5 sm:px-3.5 sm:py-2 rounded-lg font-semibold text-xs sm:text-sm transition-all ${
                activeTab === 'preview'
                  ? 'bg-white text-blue-700 shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Eye className="w-4 h-4" />
              <span>{format === 'pptx' ? 'Thiết kế Slide (Studio)' : 'Xem trước Word'}</span>
            </button>
          </div>
        </div>

        {/* Right: AI Optimize + Format Toggle + Export */}
        <div className="flex flex-wrap items-center gap-2.5 w-full lg:w-auto justify-end">
          <button
            type="button"
            onClick={onOptimizeLayout}
            disabled={isOptimizing}
            className="inline-flex items-center space-x-1.5 px-3.5 py-2 rounded-xl border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-bold text-xs transition-all disabled:opacity-50"
            title="Dùng Gemini AI chia lại bố cục, đánh số & tóm tắt slide hợp lý nhất"
          >
            {isOptimizing ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Wand2 className="w-3.5 h-3.5" />
            )}
            <span>{isOptimizing ? 'Đang tối ưu...' : 'AI chia bố cục'}</span>
          </button>

          <div className="flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200">
            <button
              type="button"
              onClick={() => setFormat('pptx')}
              className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                format === 'pptx'
                  ? 'bg-orange-500 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Presentation className="w-3.5 h-3.5" />
              <span>PPTX</span>
            </button>
            <button
              type="button"
              onClick={() => setFormat('docx')}
              className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                format === 'docx'
                  ? 'bg-blue-600 text-white shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>DOCX</span>
            </button>
          </div>

          <button
            type="button"
            onClick={() => onExport(format)}
            disabled={isExporting}
            className="py-2 px-4 sm:px-5 rounded-xl bg-blue-600 hover:bg-blue-700 active:scale-95 text-white font-bold text-xs sm:text-sm shadow-md shadow-blue-500/20 flex items-center space-x-2 transition-all disabled:opacity-60"
          >
            {isExporting ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Download className="w-4 h-4" />
            )}
            <span>
              {isExporting
                ? `Đang xuất (${exportElapsedSec.toFixed(1)}s)...`
                : `Tải ${format.toUpperCase()}`}
            </span>
          </button>
        </div>
      </div>

      {/* TAB 1: HIERARCHICAL STRUCTURE EDITOR */}
      {activeTab === 'structure' && (
        <div className="space-y-6">
          {/* General Info Card */}
          <div className="bg-white rounded-2xl p-5 border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div className="flex items-center space-x-2 text-blue-700 font-bold text-sm">
                <BookOpen className="w-4 h-4" />
                <span>Thông tin chung Bài thuyết trình / Giáo án</span>
              </div>
              <span className="text-xs font-semibold text-slate-500">
                {plan.chapters.length} Chương • {totalSections} Mục
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-600">Tiêu đề chính:</label>
                <input
                  type="text"
                  value={plan.title || ''}
                  onChange={(e) => updateMeta('title', e.target.value)}
                  placeholder="Ví dụ: Dẫn Luận Ngôn Ngữ Học..."
                  className="w-full px-3.5 py-2 rounded-xl border border-slate-300 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 outline-none text-sm font-bold text-slate-900"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-600">Phụ đề / Mô tả ngắn:</label>
                <input
                  type="text"
                  value={plan.subtitle || ''}
                  onChange={(e) => updateMeta('subtitle', e.target.value)}
                  placeholder="Nguồn gốc, hệ thống tín hiệu và loại hình..."
                  className="w-full px-3.5 py-2 rounded-xl border border-slate-300 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 outline-none text-sm text-slate-800"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-600 flex items-center space-x-1">
                  <User className="w-3 h-3 text-slate-400" />
                  <span>Giáo viên / Người trình bày:</span>
                </label>
                <input
                  type="text"
                  value={plan.teacher_name || ''}
                  onChange={(e) => updateMeta('teacher_name', e.target.value)}
                  placeholder="Thầy / Cô giáo..."
                  className="w-full px-3.5 py-2 rounded-xl border border-slate-300 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 outline-none text-sm text-slate-800"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-600 flex items-center space-x-1">
                  <Layers className="w-3 h-3 text-slate-400" />
                  <span>Môn học / Học phần / Lớp:</span>
                </label>
                <input
                  type="text"
                  value={plan.subject || ''}
                  onChange={(e) => updateMeta('subject', e.target.value)}
                  placeholder="Ngôn ngữ học đại cương..."
                  className="w-full px-3.5 py-2 rounded-xl border border-slate-300 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 outline-none text-sm text-slate-800"
                />
              </div>
            </div>
          </div>

          {/* Chapters List */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-slate-800 uppercase tracking-wider">
                Nội dung phân chia theo Chương &amp; Mục
              </h3>
              <button
                type="button"
                onClick={addChapter}
                className="inline-flex items-center space-x-1.5 text-xs font-bold text-blue-700 bg-blue-50 hover:bg-blue-100 px-3.5 py-2 rounded-xl transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Thêm Chương mới</span>
              </button>
            </div>

            {plan.chapters.map((ch, chIdx) => {
              const collapsed = !!collapsedChapters[chIdx];
              return (
                <div
                  key={chIdx}
                  className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
                >
                  {/* Chapter Header */}
                  <div className="bg-slate-50/90 border-b border-slate-200 p-4 space-y-3">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <input
                        type="text"
                        value={ch.chapter_number || ''}
                        onChange={(e) => updateChapterField(chIdx, 'chapter_number', e.target.value)}
                        placeholder="Chương..."
                        className="w-28 px-2.5 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-blue-800 font-extrabold text-xs uppercase outline-none focus:border-blue-500"
                      />
                      <input
                        type="text"
                        value={ch.title}
                        onChange={(e) => updateChapterField(chIdx, 'title', e.target.value)}
                        placeholder="Tên chương..."
                        className="flex-1 min-w-[200px] px-3 py-1.5 rounded-lg border border-slate-300 bg-white font-bold text-sm text-slate-900 outline-none focus:border-blue-500"
                      />
                      <div className="flex items-center space-x-1">
                        <button
                          type="button"
                          onClick={() => moveChapter(chIdx, -1)}
                          disabled={chIdx === 0}
                          className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-500 disabled:opacity-25"
                          title="Chuyển chương lên"
                        >
                          <ChevronUp className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveChapter(chIdx, 1)}
                          disabled={chIdx === plan.chapters.length - 1}
                          className="p-1.5 rounded-lg hover:bg-slate-200/70 text-slate-500 disabled:opacity-25"
                          title="Chuyển chương xuống"
                        >
                          <ChevronDown className="w-4 h-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            setCollapsedChapters((prev) => ({ ...prev, [chIdx]: !prev[chIdx] }))
                          }
                          className="px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-100 text-xs font-semibold text-slate-600"
                        >
                          {collapsed ? `Mở (${ch.sections.length} mục)` : 'Thu gọn'}
                        </button>
                        <button
                          type="button"
                          onClick={() => removeChapter(chIdx)}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-red-600 hover:bg-red-50"
                          title="Xóa chương"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>

                    <input
                      type="text"
                      value={ch.overview || ''}
                      onChange={(e) => updateChapterField(chIdx, 'overview', e.target.value)}
                      placeholder="Mô tả ngắn hiển thị trên Slide mở đầu Chương (tùy chọn)..."
                      className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 italic outline-none focus:border-blue-400"
                    />
                  </div>

                  {/* Sections inside Chapter */}
                  {!collapsed && (
                    <div className="p-4 space-y-4">
                      {ch.sections.map((sec, secIdx) => (
                        <div
                          key={secIdx}
                          className="rounded-xl border border-slate-200 bg-slate-50/40 p-4 space-y-3"
                        >
                          {/* Section Header + Layout Picker */}
                          <div className="flex flex-wrap items-center gap-2">
                            <input
                              type="text"
                              value={sec.numbering || ''}
                              onChange={(e) =>
                                updateSectionField(chIdx, secIdx, 'numbering', e.target.value)
                              }
                              placeholder="I, II..."
                              className="w-16 px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-extrabold text-xs text-center text-blue-700 outline-none focus:border-blue-500"
                            />
                            <input
                              type="text"
                              value={sec.header}
                              onChange={(e) =>
                                updateSectionField(chIdx, secIdx, 'header', e.target.value)
                              }
                              placeholder="Tên mục chính..."
                              className="flex-1 min-w-[180px] px-3 py-1.5 rounded-lg border border-slate-300 bg-white font-bold text-sm text-slate-900 outline-none focus:border-blue-500"
                            />
                            <select
                              value={sec.layout || 'auto'}
                              onChange={(e) =>
                                updateSectionField(
                                  chIdx,
                                  secIdx,
                                  'layout',
                                  e.target.value as LayoutType
                                )
                              }
                              className="px-2.5 py-1.5 rounded-lg border border-indigo-200 bg-indigo-50/70 text-indigo-800 text-xs font-bold outline-none focus:border-indigo-500"
                              title="Bố cục hiển thị của Slide"
                            >
                              {LAYOUT_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  Bố cục: {opt.label}
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              onClick={() => removeSection(chIdx, secIdx)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-red-500 hover:bg-red-50"
                              title="Xóa mục"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>

                          <input
                            type="text"
                            value={sec.summary || ''}
                            onChange={(e) =>
                              updateSectionField(chIdx, secIdx, 'summary', e.target.value)
                            }
                            placeholder="Câu tóm tắt 1 dòng dẫn nhập trên slide (tùy chọn)..."
                            className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-600 outline-none focus:border-blue-400"
                          />

                          {/* Visual Research Data Summary Banner (for chart / table / stats_kpi slides) */}
                          {(sec.chart_data ||
                            sec.table_data ||
                            (sec.kpi_metrics && sec.kpi_metrics.length > 0) ||
                            sec.is_data_placeholder) && (
                            <div
                              className={`rounded-xl px-3.5 py-2.5 border flex flex-wrap items-center justify-between gap-2 text-xs ${
                                sec.is_data_placeholder
                                  ? 'bg-amber-50/90 border-amber-200 text-amber-900'
                                  : 'bg-indigo-50/70 border-indigo-200 text-indigo-900'
                              }`}
                            >
                              <div className="flex flex-wrap items-center gap-2 font-semibold">
                                {sec.chart_data && (
                                  <span className="px-2 py-0.5 rounded-md bg-white border border-indigo-200 text-[11px]">
                                    Biểu đồ ({sec.chart_data.chart_type.toUpperCase()}) •{' '}
                                    {sec.chart_data.categories.length} nhóm
                                  </span>
                                )}
                                {sec.table_data && (
                                  <span className="px-2 py-0.5 rounded-md bg-white border border-indigo-200 text-[11px]">
                                    Bảng {sec.table_data.rows.length} hàng ×{' '}
                                    {sec.table_data.headers.length} cột
                                  </span>
                                )}
                                {sec.kpi_metrics && sec.kpi_metrics.length > 0 && (
                                  <span className="px-2 py-0.5 rounded-md bg-white border border-indigo-200 text-[11px]">
                                    {sec.kpi_metrics.length} Thẻ chỉ số KPI
                                  </span>
                                )}
                                {sec.is_data_placeholder && (
                                  <span className="px-2 py-0.5 rounded-md bg-amber-200/70 text-amber-950 font-extrabold text-[10.5px]">
                                    ★ Slide mẫu cần bổ sung số liệu
                                  </span>
                                )}
                              </div>
                              <button
                                type="button"
                                onClick={() => {
                                  setFormat('pptx');
                                  setJumpToSlideId(`sec-${chIdx}-${secIdx}-0`);
                                  setActiveTab('preview');
                                }}
                                className="px-2.5 py-1 rounded-lg bg-white hover:bg-indigo-100 border border-indigo-200 text-indigo-700 font-bold text-[11px] transition-colors"
                              >
                                Sửa trực tiếp trong Studio →
                              </button>
                            </div>
                          )}

                          {/* SubItems */}
                          <div className="space-y-2.5 pl-3 border-l-2 border-blue-200">
                            {sec.items.map((item, itemIdx) => (
                              <div
                                key={itemIdx}
                                className="bg-white rounded-xl border border-slate-200 p-3 space-y-2"
                              >
                                <div className="flex items-center gap-2">
                                  <input
                                    type="text"
                                    value={item.label || ''}
                                    onChange={(e) =>
                                      updateSubItem(chIdx, secIdx, itemIdx, 'label', e.target.value)
                                    }
                                    placeholder="1."
                                    className="w-14 px-2 py-1 rounded-md border border-slate-200 bg-slate-50 text-xs font-bold text-center text-blue-700 outline-none focus:border-blue-400"
                                  />
                                  <input
                                    type="text"
                                    value={item.title}
                                    onChange={(e) =>
                                      updateSubItem(chIdx, secIdx, itemIdx, 'title', e.target.value)
                                    }
                                    placeholder="Tiêu đề ý chính..."
                                    className="flex-1 px-2.5 py-1 rounded-md border border-slate-200 text-xs sm:text-sm font-bold text-slate-800 outline-none focus:border-blue-400"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => removeSubItem(chIdx, secIdx, itemIdx)}
                                    className="p-1 text-slate-300 hover:text-red-500"
                                    title="Xóa ý này"
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </button>
                                </div>

                                <textarea
                                  rows={Math.max(2, item.details.length)}
                                  value={item.details.join('\n')}
                                  onChange={(e) =>
                                    updateSubItem(
                                      chIdx,
                                      secIdx,
                                      itemIdx,
                                      'details',
                                      e.target.value.split('\n')
                                    )
                                  }
                                  placeholder="Mỗi dòng là một ý chi tiết hoặc ví dụ..."
                                  className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs text-slate-700 leading-relaxed outline-none focus:border-blue-400 resize-y"
                                />

                                <div className="flex items-center space-x-2">
                                  <Star className="w-3.5 h-3.5 text-amber-500 flex-shrink-0" />
                                  <input
                                    type="text"
                                    value={item.highlight || ''}
                                    onChange={(e) =>
                                      updateSubItem(
                                        chIdx,
                                        secIdx,
                                        itemIdx,
                                        'highlight',
                                        e.target.value || null
                                      )
                                    }
                                    placeholder="Điểm nhấn / Ví dụ nổi bật (tùy chọn)..."
                                    className="flex-1 px-2.5 py-1 rounded-md border border-amber-200/80 bg-amber-50/40 text-xs text-amber-900 placeholder:text-amber-600/60 outline-none focus:border-amber-400"
                                  />
                                </div>
                              </div>
                            ))}

                            <button
                              type="button"
                              onClick={() => addSubItem(chIdx, secIdx)}
                              className="inline-flex items-center space-x-1 text-xs font-bold text-blue-600 hover:text-blue-700 pt-1"
                            >
                              <Plus className="w-3.5 h-3.5" />
                              <span>Thêm ý chính / thẻ nội dung</span>
                            </button>
                          </div>
                        </div>
                      ))}

                      <button
                        type="button"
                        onClick={() => addSection(chIdx)}
                        className="inline-flex items-center space-x-1.5 text-xs font-bold text-slate-700 hover:text-blue-700 bg-slate-100 hover:bg-blue-50 px-3 py-1.5 rounded-lg transition-colors"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        <span>Thêm mục vào {ch.chapter_number || `Chương ${chIdx + 1}`}</span>
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: SAMPLE BACKGROUNDS & ANIMATIONS */}
      {activeTab === 'theme' && (
        <div className="space-y-6">
          <ThemePicker style={plan.style} onChange={updateStyle} />
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setActiveTab('preview')}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs sm:text-sm font-bold shadow-sm"
            >
              <Sparkles className="w-4 h-4 text-amber-400" />
              <span>Xem trước Slide với nền &amp; hiệu ứng vừa chọn</span>
            </button>
          </div>
        </div>
      )}

      {/* TAB 3: HYBRID POWERPOINT STUDIO OR WORD PREVIEW */}
      {activeTab === 'preview' &&
        (format === 'pptx' ? (
          <SlidePreview
            plan={plan}
            onPlanChange={commitPlanChange}
            canUndo={past.length > 0}
            canRedo={future.length > 0}
            onUndo={handleUndo}
            onRedo={handleRedo}
            jumpToSlideId={jumpToSlideId}
            onJumpHandled={() => setJumpToSlideId(null)}
          />
        ) : (
          <WordPreview plan={plan} onStyleChange={updateStyle} />
        ))}
    </div>
  );
};
