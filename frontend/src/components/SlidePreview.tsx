import React, { useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  Bold,
  ChevronLeft,
  ChevronRight,
  Circle,
  Copy,
  Edit3,
  Eye,
  ImagePlus,
  Italic,
  Layers,
  Maximize2,
  MessageSquare,
  Minimize2,
  MousePointerClick,
  Plus,
  Redo2,
  RotateCcw,
  Square,
  StickyNote,
  Trash2,
  Type,
  Underline,
  Undo2,
  X,
} from 'lucide-react';
import {
  ChartData,
  KpiMetric,
  LayoutType,
  LessonPlan,
  OverlayElement,
  OverlayKind,
  PresentationStyle,
  ResearchSuggestion,
  SectionItem,
  SlideOverride,
  SubItem,
  TableData,
  TextAlignType,
  ThemeSpec,
} from '../types';
import { FONT_OPTIONS, getThemeById } from '../data/themes';
import { getThemePreviewUrl } from '../services/api';
import { EditableSlideBlock } from './EditableSlideBlock';
import { InlineEditableText } from './InlineEditableText';
import { OverlayCanvasLayer } from './OverlayCanvasLayer';
import { RgbColorPickerButton } from './RgbColorPickerButton';
import { SlideChartVisual } from './SlideChartVisual';
import { SlideInspector } from './SlideInspector';

interface SlidePreviewProps {
  plan: LessonPlan;
  onPlanChange: (updated: LessonPlan) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  jumpToSlideId?: string | null;
  onJumpHandled?: () => void;
}

const isLightHex = (hex?: string | null): boolean => {
  if (!hex || !hex.startsWith('#')) return false;
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return false;
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.299 * r + 0.587 * g + 0.114 * b > 150;
};

type SlideModel =
  | {
      id: string;
      kind: 'cover';
      title: string;
      subtitle?: string | null;
      subject?: string | null;
      teacher?: string | null;
      chapterCount: number;
      sectionCount: number;
    }
  | {
      id: string;
      kind: 'toc';
      chapters: {
        label: string;
        title: string;
        sections: { num: string; title: string }[];
      }[];
    }
  | {
      id: string;
      kind: 'divider';
      chIdx: number;
      chapterLabel: string;
      title: string;
      overview?: string | null;
      sections: string[];
    }
  | {
      id: string;
      kind: 'content';
      chIdx: number;
      secIdx: number;
      chunkIdx: number;
      chunkOffset: number;
      chapterBadge: string;
      numbering?: string | null;
      rawHeader: string;
      title: string;
      summary?: string | null;
      layout: LayoutType;
      items: SubItem[];
      chartData?: ChartData | null;
      tableData?: TableData | null;
      kpiMetrics?: KpiMetric[] | null;
      isDataPlaceholder?: boolean;
      researchSuggestion?: ResearchSuggestion | null;
      speakerNotes?: string | null;
    }
  | {
      id: string;
      kind: 'closing';
      title: string;
      meta: string;
    };

const truncateWords = (text: string, maxChars = 34): string => {
  const cleaned = (text || '').trim();
  if (cleaned.length <= maxChars) return cleaned;
  const slice = cleaned.slice(0, maxChars);
  const lastSpace = slice.lastIndexOf(' ');
  const cut = (lastSpace > 8 ? slice.slice(0, lastSpace) : slice).replace(/[,;:\-•\s]+$/, '');
  return `${cut}…`;
};

const itemCharWeight = (item: SubItem): number =>
  (item.title?.length || 0) +
  (item.details || []).reduce((acc, d) => acc + (d?.length || 0), 0) +
  (item.highlight?.length || 0);

const computeAdaptivePt = (
  items: SubItem[],
  baseTitle: number,
  baseDetail: number,
  denseThreshold = 230,
  veryDenseThreshold = 380,
  perItem = true
): { titlePt: number; detailPt: number; highlightPt: number } => {
  if (!items.length) {
    return { titlePt: baseTitle, detailPt: baseDetail, highlightPt: Math.max(13.5, baseDetail - 2) };
  }
  if (perItem) {
    const weight = Math.max(...items.map(itemCharWeight));
    const lines = Math.max(
      ...items.map((it) => 1 + (it.details?.length || 0) + (it.highlight ? 1 : 0))
    );
    if (weight > veryDenseThreshold || lines >= 8) {
      const t = Math.max(16.5, baseTitle - 3);
      const d = Math.max(14, baseDetail - 2.5);
      return { titlePt: t, detailPt: d, highlightPt: Math.max(13, d - 1.2) };
    }
    if (weight > denseThreshold || lines >= 6) {
      const t = Math.max(17.5, baseTitle - 1.5);
      const d = Math.max(15, baseDetail - 1.5);
      return { titlePt: t, detailPt: d, highlightPt: Math.max(13.5, d - 1.2) };
    }
  } else {
    const weight = items.reduce((s, it) => s + itemCharWeight(it), 0);
    const lines = items.reduce(
      (sum, it) => sum + 1 + (it.details?.length || 0) + (it.highlight ? 1 : 0),
      0
    );
    if (weight > veryDenseThreshold * 1.4 || lines >= 14) {
      const t = Math.max(16.5, baseTitle - 3);
      const d = Math.max(14, baseDetail - 2.5);
      return { titlePt: t, detailPt: d, highlightPt: Math.max(13, d - 1.2) };
    }
    if (weight > denseThreshold * 1.3 || lines >= 10) {
      const t = Math.max(17.5, baseTitle - 1.5);
      const d = Math.max(15, baseDetail - 1.5);
      return { titlePt: t, detailPt: d, highlightPt: Math.max(13.5, d - 1.2) };
    }
  }
  return {
    titlePt: baseTitle,
    detailPt: baseDetail,
    highlightPt: Math.max(13.5, baseDetail - 2),
  };
};

const normalizeBadgeLabel = (item: SubItem, idx: number): string => {
  const raw = (item.label || '').trim().replace(/[.)]+$/, '').trim();
  if (!raw) return String(idx + 1).padStart(2, '0');
  if (/^\d+$/.test(raw)) return String(parseInt(raw, 10)).padStart(2, '0');
  return raw.toUpperCase().slice(0, 4);
};

const cleanSectionNumbering = (rawNum: string | null | undefined, fallbackIdx?: number): string => {
  const cleaned = (rawNum || '').trim().replace(/\.$/, '').trim();
  if (!cleaned) return fallbackIdx !== undefined ? `${fallbackIdx + 1}` : '';
  // Strip redundant Roman prefix like "I.1", "II.3", "III.2" -> "1", "3", "2"
  const romanCompound = cleaned.match(/^[IVXLCDM]+\.\s*(\d+)$/i);
  if (romanCompound) return romanCompound[1];
  return cleaned;
};

const formatSectionTitle = (sec: SectionItem): string => {
  const header = (sec.header || '').trim();
  const num = cleanSectionNumbering(sec.numbering);
  if (num && !header.toLowerCase().startsWith(`${num.toLowerCase()}.`)) {
    return `${num}. ${header}`;
  }
  return header || 'Nội dung chính';
};

const resolveLayout = (sec: SectionItem): LayoutType => {
  if (sec.layout && sec.layout !== 'auto') {
    if (sec.layout === 'chart' && (!sec.chart_data || !sec.chart_data.categories?.length)) {
      return 'bullets';
    }
    if (sec.layout === 'table' && (!sec.table_data || !sec.table_data.headers?.length)) {
      return 'bullets';
    }
    if (sec.layout === 'stats_kpi' && (!sec.kpi_metrics || !sec.kpi_metrics.length)) {
      return 'cards';
    }
    return sec.layout;
  }
  if (sec.chart_data && sec.chart_data.categories?.length && sec.chart_data.series?.length) {
    return 'chart';
  }
  if (sec.table_data && sec.table_data.headers?.length && sec.table_data.rows?.length) {
    return 'table';
  }
  if (sec.kpi_metrics && sec.kpi_metrics.length >= 2) {
    return 'stats_kpi';
  }
  const items = sec.items || [];
  const n = items.length;
  if (n === 0) return 'bullets';
  if (n === 1) return 'highlight';
  if (n === 2) return 'comparison';
  const hasNumeric =
    items.filter((it) => it.label && /^\d+[\.\)]?$/.test(it.label.trim())).length >=
    Math.max(2, n - 1);
  const avgDetails = items.reduce((s, it) => s + (it.details?.length || 0), 0) / n;
  if (n >= 3 && n <= 4 && avgDetails >= 1) return 'cards';
  if (hasNumeric && n >= 3 && n <= 6) return 'numbered_steps';
  if (n >= 4) return 'two_columns';
  return 'bullets';
};

const estimateItemVisualLines = (item: SubItem, charsPerLine = 44): number => {
  let lines = Math.max(
    1,
    Math.ceil((item.title || '').trim().length / Math.max(16, charsPerLine - 6))
  );
  for (const d of item.details || []) {
    const clean = (d || '').trim();
    if (clean) {
      lines += Math.max(1, Math.ceil(clean.length / Math.max(18, charsPerLine)));
    }
  }
  if (item.highlight && item.highlight.trim()) {
    lines += Math.max(2, Math.ceil(item.highlight.trim().length / Math.max(18, charsPerLine)) + 1);
  }
  return lines;
};

const chunkItems = (
  items: SubItem[],
  layout: LayoutType
): { items: SubItem[]; offset: number }[] => {
  if (layout === 'chart' || layout === 'table' || layout === 'stats_kpi') {
    return [{ items: (items || []).slice(0, 4), offset: 0 }];
  }
  if (!items.length) return [{ items: [], offset: 0 }];

  const budgets: Record<LayoutType, [number, number, number, number]> = {
    cards: [4, 24, 36, 4],
    numbered_steps: [6, 22, 38, 4],
    timeline: [5, 18, 28, 4],
    comparison: [2, 24, 42, 5],
    two_columns: [4, 22, 42, 5],
    highlight: [2, 16, 46, 5],
    bullets: [4, 12, 68, 5],
    stats_kpi: [4, 16, 34, 4],
    chart: [4, 16, 34, 4],
    table: [4, 16, 34, 4],
    auto: [4, 14, 52, 5],
  };

  let [maxItems, maxLines, cpl, maxDets] = budgets[layout] || [4, 12, 52, 5];

  // Expand any oversized single SubItem (> maxDets bullets) into clean continuation cards
  const expanded: { item: SubItem; origIdx: number }[] = [];
  items.forEach((item, origIdx) => {
    const dets = (item.details || []).filter((d) => d && d.trim());
    if (dets.length <= maxDets) {
      expanded.push({ item, origIdx });
    } else {
      for (let start = 0; start < dets.length; start += maxDets) {
        const partDets = dets.slice(start, start + maxDets);
        const isFirst = start === 0;
        const isLast = start + maxDets >= dets.length;
        expanded.push({
          origIdx,
          item: {
            label: item.label,
            title: isFirst ? item.title : `${item.title} (tiếp)`,
            details: partDets,
            highlight: isLast ? item.highlight : null,
          },
        });
      }
    }
  });

  if (layout === 'cards' && expanded.length >= 4) {
    const hasHeavyCard = expanded.some(
      ({ item }) =>
        estimateItemVisualLines(item, 36) >= 5 ||
        (Boolean(item.highlight?.trim()) && (item.details?.length || 0) >= 2)
    );
    if (hasHeavyCard) maxItems = 3;
  }

  if (layout === 'numbered_steps' && expanded.length >= 4) {
    const hasHeavyStep = expanded.some(
      ({ item }) =>
        estimateItemVisualLines(item, 38) >= 5 ||
        (Boolean(item.highlight?.trim()) && (item.details?.length || 0) >= 2)
    );
    if (hasHeavyStep) maxItems = 3;
  }

  const out: { items: SubItem[]; offset: number }[] = [];
  let curItems: SubItem[] = [];
  let curOffset = 0;
  let curLines = 0;

  expanded.forEach(({ item, origIdx }) => {
    const itemLines = estimateItemVisualLines(item, cpl);
    const exceedsCount = curItems.length >= maxItems;
    const exceedsWeight = curItems.length > 0 && curLines + itemLines > maxLines;
    if (exceedsCount || exceedsWeight) {
      out.push({ items: curItems, offset: curOffset });
      curItems = [item];
      curOffset = origIdx;
      curLines = itemLines;
    } else {
      if (curItems.length === 0) curOffset = origIdx;
      curItems.push(item);
      curLines += itemLines;
    }
  });

  if (curItems.length > 0) {
    out.push({ items: curItems, offset: curOffset });
  }

  // Anti-orphan rebalancing: avoid [3, 1] split on multi-card/column/step layouts -> rebalance to [2, 2]
  if (
    (layout === 'cards' || layout === 'two_columns' || layout === 'numbered_steps') &&
    out.length >= 2 &&
    out[out.length - 1].items.length === 1 &&
    out[out.length - 2].items.length === 3
  ) {
    const prev = out[out.length - 2];
    const last = out[out.length - 1];
    const moved = prev.items.pop()!;
    last.items.unshift(moved);
    last.offset = Math.max(0, last.offset - 1);
  }

  return out.length ? out : [{ items: [], offset: 0 }];
};

const buildSlides = (plan: LessonPlan): SlideModel[] => {
  const slides: SlideModel[] = [];
  const chapters = plan.chapters || [];
  const style = plan.style;
  const docTitle = plan.title || 'KẾ HOẠCH BÀI DẠY';

  slides.push({
    id: 'cover',
    kind: 'cover',
    title: docTitle,
    subtitle: plan.subtitle,
    subject: plan.subject,
    teacher: plan.teacher_name,
    chapterCount: chapters.length,
    sectionCount: chapters.reduce((acc, c) => acc + c.sections.length, 0),
  });

  if (style.include_toc && chapters.length > 0) {
    slides.push({
      id: 'toc',
      kind: 'toc',
      chapters: chapters.slice(0, 6).map((ch, i) => ({
        label: ch.chapter_number || `Phần ${i + 1}`,
        title: ch.title,
        sections: ch.sections.slice(0, 9).map((s, sIdx) => ({
          num: cleanSectionNumbering(s.numbering, sIdx),
          title: (s.header || '').trim(),
        })),
      })),
    });
  }

  chapters.forEach((ch, chIdx) => {
    const chLabel = ch.chapter_number || `Phần ${chIdx + 1}`;
    if (style.include_chapter_dividers) {
      slides.push({
        id: `div-${chIdx}`,
        kind: 'divider',
        chIdx,
        chapterLabel: chLabel,
        title: ch.title,
        overview: ch.overview,
        sections: ch.sections.slice(0, 5).map(formatSectionTitle),
      });
    }

    ch.sections.forEach((sec, secIdx) => {
      const resolved = resolveLayout(sec);
      const chunks = chunkItems(sec.items || [], resolved);
      const baseTitle = formatSectionTitle(sec);
      chunks.forEach((chunk, chunkIdx) => {
        slides.push({
          id: `sec-${chIdx}-${secIdx}-${chunkIdx}`,
          kind: 'content',
          chIdx,
          secIdx,
          chunkIdx,
          chunkOffset: chunk.offset,
          chapterBadge: `${chLabel} • ${truncateWords(ch.title, 34)}`,
          numbering: cleanSectionNumbering(sec.numbering),
          rawHeader: sec.header,
          title: chunks.length > 1 ? `${baseTitle} (${chunkIdx + 1}/${chunks.length})` : baseTitle,
          summary: chunkIdx === 0 ? sec.summary : null,
          layout: resolved,
          items: chunk.items,
          chartData: sec.chart_data,
          tableData: sec.table_data,
          kpiMetrics: sec.kpi_metrics,
          isDataPlaceholder: Boolean(sec.is_data_placeholder),
          researchSuggestion: sec.research_suggestion,
          speakerNotes: chunkIdx === 0 ? sec.speaker_notes : null,
        });
      });
    });
  });

  if (style.include_closing) {
    slides.push({
      id: 'closing',
      kind: 'closing',
      title: docTitle,
      meta: [plan.teacher_name, plan.subject, 'Hỏi & Đáp (Q&A)'].filter(Boolean).join('  •  '),
    });
  }

  return slides;
};

const getStepCount = (slide: SlideModel): number => {
  if (slide.kind === 'cover' || slide.kind === 'divider' || slide.kind === 'closing') return 1;
  if (slide.kind === 'toc') return slide.chapters.length + 1;
  if (slide.layout === 'stats_kpi') return (slide.kpiMetrics?.length || 0) + 1;
  if (slide.layout === 'chart') return slide.items.length ? 3 : 2;
  if (slide.layout === 'table') return 2;
  if (slide.layout === 'timeline' || slide.layout === 'cards' || slide.layout === 'numbered_steps')
    return slide.items.length + 1;
  if (slide.layout === 'comparison' || slide.layout === 'two_columns') return 3;
  if (slide.layout === 'highlight') return Math.min(2, slide.items.length) + 2;
  return 2;
};

export const SlidePreview: React.FC<SlidePreviewProps> = ({
  plan,
  onPlanChange,
  canUndo,
  canRedo,
  onUndo,
  onRedo,
  jumpToSlideId,
  onJumpHandled,
}) => {
  const slides = useMemo(() => buildSlides(plan), [plan]);
  const imgInputRef = useRef<HTMLInputElement | null>(null);

  const [currentIdx, setCurrentIdx] = useState(0);
  const [animKey, setAnimKey] = useState(0);
  const [revealedSteps, setRevealedSteps] = useState(99);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [editMode, setEditMode] = useState(true);
  const [selectedElId, setSelectedElId] = useState<string | null>(null);

  useEffect(() => {
    if (!jumpToSlideId) return;
    const found = slides.findIndex((s) => s.id === jumpToSlideId);
    if (found >= 0) {
      setCurrentIdx(found);
      setEditMode(true);
    }
    onJumpHandled?.();
  }, [jumpToSlideId, slides, onJumpHandled]);

  const safeIdx = Math.min(currentIdx, Math.max(0, slides.length - 1));
  const currentSlide = slides[safeIdx];
  const currentOverride: SlideOverride = plan.slide_overrides?.[currentSlide.id] || {};
  const activeTheme: ThemeSpec = getThemeById(currentOverride.theme_id || plan.style?.theme_id);
  const activeFont = currentOverride.font_family || plan.style?.font_family || 'Segoe UI';
  const fontScale = currentOverride.font_scale || 1;
  const activeTransition = currentOverride.transition || plan.style.transition;
  const activeAnimation = currentOverride.animation || plan.style.animation;

  const pt = (sizePt: number): string => `${(sizePt * fontScale * 0.1042).toFixed(3)}cqw`;
  const ptFixed = (sizePt: number): string => `${(sizePt * 0.1042).toFixed(3)}cqw`;

  const totalSteps = getStepCount(currentSlide);
  const isClickMode =
    !editMode &&
    activeAnimation !== 'none' &&
    plan.style.animation_trigger === 'on_click' &&
    (currentSlide.kind === 'content' || currentSlide.kind === 'toc');

  useEffect(() => {
    setSelectedElId(null);
    setAnimKey((k) => k + 1);
    setRevealedSteps(isClickMode ? 1 : 99);
  }, [safeIdx, activeTheme.id, activeTransition, activeAnimation, plan.style.animation_trigger, isClickMode]);

  const goNext = () => {
    if (isClickMode && revealedSteps < totalSteps) {
      setRevealedSteps((s) => s + 1);
      return;
    }
    if (safeIdx < slides.length - 1) setCurrentIdx(safeIdx + 1);
  };

  const goPrev = () => {
    if (safeIdx > 0) setCurrentIdx(safeIdx - 1);
  };

  const replayAnimations = () => {
    setEditMode(false);
    setSelectedElId(null);
    setAnimKey((k) => k + 1);
    setRevealedSteps(
      activeAnimation !== 'none' &&
        plan.style.animation_trigger === 'on_click' &&
        (currentSlide.kind === 'content' || currentSlide.kind === 'toc')
        ? 1
        : 99
    );
  };

  // Global keyboard shortcuts (Arrows, Undo/Redo, Delete overlay, ESC)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      const inInput =
        tag === 'input' || tag === 'textarea' || tag === 'select' || target?.isContentEditable;

      if ((e.ctrlKey || e.metaKey) && !inInput) {
        if (e.key.toLowerCase() === 'z' && !e.shiftKey) {
          e.preventDefault();
          onUndo();
          return;
        }
        if (e.key.toLowerCase() === 'y' || (e.key.toLowerCase() === 'z' && e.shiftKey)) {
          e.preventDefault();
          onRedo();
          return;
        }
      }

      if (inInput) return;

      if (e.key === 'Delete' && selectedElId && editMode) {
        e.preventDefault();
        deleteOverlayElement(selectedElId);
        return;
      }

      if (e.key === 'Escape') {
        if (isFullscreen) setIsFullscreen(false);
        else if (selectedElId) setSelectedElId(null);
      } else if (
        e.key === 'ArrowRight' ||
        e.key === 'ArrowDown' ||
        e.key === 'PageDown' ||
        (isFullscreen && (e.key === ' ' || e.key === 'Enter'))
      ) {
        e.preventDefault();
        goNext();
      } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp' || e.key === 'PageUp') {
        e.preventDefault();
        goPrev();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

  // Auto-scroll active slide card into view in the left sidebar (like PowerPoint)
  useEffect(() => {
    const activeCard = document.querySelector(`[data-slide-thumb="${currentSlide.id}"]`);
    if (activeCard) {
      activeCard.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
    }
  }, [currentSlide.id]);

  // ========================================================
  // MUTATION HELPERS (All route through onPlanChange -> Undo stack)
  // ========================================================
  const updateGlobalStyle = (patch: Partial<PresentationStyle>) => {
    onPlanChange({ ...plan, style: { ...plan.style, ...patch } });
  };

  const updateSlideOverride = (slideId: string, patch: Partial<SlideOverride>) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    onPlanChange({
      ...plan,
      slide_overrides: {
        ...(plan.slide_overrides || {}),
        [slideId]: { ...prev, ...patch },
      },
    });
  };

  // Atomic single-commit Apply-to-All handlers (prevents stale closure overwrites & clears other slide overrides)
  const applyBackgroundToAll = () => {
    const effectiveThemeId = currentOverride.theme_id || plan.style.theme_id;
    const effectiveColor =
      currentOverride.custom_bg_color ||
      (!currentOverride.theme_id ? plan.style.custom_bg_color || null : null);
    const effectiveImage =
      currentOverride.custom_bg_image ||
      (!currentOverride.theme_id ? plan.style.custom_bg_image || null : null);

    const cleanedOverrides: Record<string, SlideOverride> = {};
    Object.entries(plan.slide_overrides || {}).forEach(([k, v]) => {
      cleanedOverrides[k] = {
        ...v,
        theme_id: null,
        custom_bg_color: null,
        custom_bg_image: null,
      };
    });

    onPlanChange({
      ...plan,
      style: {
        ...plan.style,
        theme_id: effectiveThemeId,
        custom_bg_color: effectiveColor,
        custom_bg_image: effectiveColor ? null : effectiveImage,
      },
      slide_overrides: cleanedOverrides,
    });

    const bgDesc = effectiveColor
      ? `màu nền ${effectiveColor.toUpperCase()}`
      : effectiveImage
      ? 'ảnh nền tùy chỉnh'
      : `mẫu nền "${getThemeById(effectiveThemeId).name}"`;
    toast.success(`Đã áp dụng ${bgDesc} cho toàn bộ ${slides.length} slide!`);
  };

  const clearCustomBackground = () => {
    const cleanedOverrides: Record<string, SlideOverride> = {
      ...(plan.slide_overrides || {}),
      [currentSlide.id]: {
        ...(plan.slide_overrides?.[currentSlide.id] || {}),
        custom_bg_color: null,
        custom_bg_image: null,
      },
    };
    onPlanChange({
      ...plan,
      style: {
        ...plan.style,
        custom_bg_color: null,
        custom_bg_image: null,
      },
      slide_overrides: cleanedOverrides,
    });
    toast.info('Đã khôi phục về mẫu nền chuẩn.');
  };

  const applyEffectsToAll = () => {
    const cleanedOverrides: Record<string, SlideOverride> = {};
    Object.entries(plan.slide_overrides || {}).forEach(([k, v]) => {
      cleanedOverrides[k] = {
        ...v,
        transition: null,
        animation: null,
      };
    });
    onPlanChange({
      ...plan,
      style: {
        ...plan.style,
        transition: activeTransition,
        animation: activeAnimation,
      },
      slide_overrides: cleanedOverrides,
    });
    toast.success(`Đã áp dụng hiệu ứng cho toàn bộ ${slides.length} slide!`);
  };

  const resetCurrentOverride = () => {
    const next = { ...(plan.slide_overrides || {}) };
    const existing = next[currentSlide.id];
    if (existing) {
      next[currentSlide.id] = {
        speaker_notes: existing.speaker_notes || null,
        elements: existing.elements || [],
        hidden_blocks: [],
        custom_texts: {},
        block_offsets: {},
      };
    }
    onPlanChange({ ...plan, slide_overrides: next });
  };

  const hideSlideBlock = (slideId: string, blockKey: string) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    const curHidden = prev.hidden_blocks || [];
    if (curHidden.includes(blockKey)) return;
    updateSlideOverride(slideId, { hidden_blocks: [...curHidden, blockKey] });
  };

  const setSlideCustomText = (slideId: string, textKey: string, value: string) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    updateSlideOverride(slideId, {
      custom_texts: { ...(prev.custom_texts || {}), [textKey]: value },
    });
  };

  const setSlideBlockOffset = (
    slideId: string,
    blockKey: string,
    offset: { dx: number; dy: number }
  ) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    updateSlideOverride(slideId, {
      block_offsets: { ...(prev.block_offsets || {}), [blockKey]: offset },
    });
  };

  const deleteSubItem = (chIdx: number, secIdx: number, globalItemIdx: number) => {
    mutateSection(chIdx, secIdx, (sec) => ({
      ...sec,
      items: sec.items.filter((_, idx) => idx !== globalItemIdx),
    }));
  };

  const deleteSubItemDetail = (
    chIdx: number,
    secIdx: number,
    globalItemIdx: number,
    detailIdx: number
  ) => {
    mutateSubItem(chIdx, secIdx, globalItemIdx, (it) => ({
      ...it,
      details: it.details.filter((_, idx) => idx !== detailIdx),
    }));
  };

  const deleteKpiMetric = (chIdx: number, secIdx: number, kpiIdx: number) => {
    mutateSection(chIdx, secIdx, (sec) => ({
      ...sec,
      kpi_metrics: (sec.kpi_metrics || []).filter((_, idx) => idx !== kpiIdx),
    }));
  };

  const deleteTableRow = (chIdx: number, secIdx: number, rowIdx: number) => {
    mutateSection(chIdx, secIdx, (sec) => {
      if (!sec.table_data) return sec;
      return {
        ...sec,
        table_data: {
          ...sec.table_data,
          rows: sec.table_data.rows.filter((_, idx) => idx !== rowIdx),
        },
      };
    });
  };

  const deleteTableCol = (chIdx: number, secIdx: number, colIdx: number) => {
    mutateSection(chIdx, secIdx, (sec) => {
      if (!sec.table_data || sec.table_data.headers.length <= 1) return sec;
      return {
        ...sec,
        table_data: {
          ...sec.table_data,
          headers: sec.table_data.headers.filter((_, idx) => idx !== colIdx),
          rows: sec.table_data.rows.map((r) => r.filter((_, idx) => idx !== colIdx)),
        },
      };
    });
  };

  // Overlay element CRUD
  const addOverlayElement = (kind: OverlayKind, imageData?: string) => {
    setEditMode(true);
    const id = `el-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const curBgColor =
      currentOverride.custom_bg_color ||
      (!currentOverride.theme_id ? plan.style.custom_bg_color || null : null);
    const isHeroSlide =
      currentSlide.kind === 'cover' ||
      currentSlide.kind === 'divider' ||
      currentSlide.kind === 'closing';
    const slideIsDark = curBgColor
      ? !isLightHex(curBgColor)
      : isHeroSlide || activeTheme.is_dark;
    const defaultTextColor = slideIsDark ? '#FFFFFF' : activeTheme.text_primary;

    const defaults: Record<OverlayKind, Partial<OverlayElement>> = {
      text: {
        x: 32,
        y: 38,
        w: 36,
        h: 13,
        text: 'Nhập chữ tại đây',
        fill_color: 'transparent',
        border_color: 'none',
        text_color: defaultTextColor,
        font_size: 20,
        bold: true,
        align: 'left',
      },
      image: {
        x: 62,
        y: 26,
        w: 30,
        h: 42,
        image_data: imageData || '',
        fill_color: 'transparent',
        border_color: 'none',
      },
      rect: {
        x: 36,
        y: 36,
        w: 28,
        h: 18,
        text: 'Điểm nhấn',
        fill_color: activeTheme.primary,
        border_color: 'none',
        text_color: '#FFFFFF',
        font_size: 16,
        bold: true,
        align: 'center',
      },
      circle: {
        x: 42,
        y: 34,
        w: 16,
        h: 26,
        text: 'KEY',
        fill_color: activeTheme.accent,
        border_color: 'none',
        text_color: '#0F172A',
        font_size: 16,
        bold: true,
        align: 'center',
      },
      arrow: {
        x: 40,
        y: 44,
        w: 20,
        h: 11,
        text: '',
        fill_color: activeTheme.secondary,
        border_color: 'none',
        text_color: '#FFFFFF',
        font_size: 14,
        bold: true,
        align: 'center',
      },
      callout: {
        x: 56,
        y: 20,
        w: 34,
        h: 18,
        text: 'Ghi chú quan trọng!',
        fill_color: '#FEF3C7',
        border_color: '#F59E0B',
        text_color: '#92400E',
        font_size: 15,
        bold: true,
        align: 'left',
      },
    };
    const newEl: OverlayElement = {
      id,
      kind,
      x: 35,
      y: 35,
      w: 28,
      h: 16,
      ...defaults[kind],
    };
    const prevEls = currentOverride.elements || [];
    updateSlideOverride(currentSlide.id, { elements: [...prevEls, newEl] });
    setSelectedElId(id);
  };

  const updateOverlayElement = (elId: string, patch: Partial<OverlayElement>) => {
    const prevEls = currentOverride.elements || [];
    updateSlideOverride(currentSlide.id, {
      elements: prevEls.map((e) => (e.id === elId ? { ...e, ...patch } : e)),
    });
  };

  const deleteOverlayElement = (elId: string) => {
    const prevEls = currentOverride.elements || [];
    updateSlideOverride(currentSlide.id, {
      elements: prevEls.filter((e) => e.id !== elId),
    });
    if (selectedElId === elId) setSelectedElId(null);
  };

  const duplicateOverlayElement = (elId: string) => {
    const prevEls = currentOverride.elements || [];
    const target = prevEls.find((e) => e.id === elId);
    if (!target) return;
    const copy: OverlayElement = {
      ...target,
      id: `el-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      x: Math.min(92 - target.w, target.x + 3),
      y: Math.min(92 - target.h, target.y + 4),
    };
    updateSlideOverride(currentSlide.id, { elements: [...prevEls, copy] });
    setSelectedElId(copy.id);
  };

  const handleInsertImageFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => addOverlayElement('image', String(reader.result || ''));
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  // Inline content mutations
  const mutateChapter = (chIdx: number, updater: (ch: LessonPlan['chapters'][number]) => LessonPlan['chapters'][number]) => {
    const next = [...plan.chapters];
    next[chIdx] = updater({ ...next[chIdx] });
    onPlanChange({ ...plan, chapters: next });
  };

  const mutateSection = (
    chIdx: number,
    secIdx: number,
    updater: (sec: SectionItem) => SectionItem
  ) => {
    mutateChapter(chIdx, (ch) => {
      const secs = [...ch.sections];
      secs[secIdx] = updater({ ...secs[secIdx] });
      return { ...ch, sections: secs };
    });
  };

  const mutateSubItem = (
    chIdx: number,
    secIdx: number,
    globalItemIdx: number,
    updater: (item: SubItem) => SubItem
  ) => {
    mutateSection(chIdx, secIdx, (sec) => {
      const items = [...sec.items];
      items[globalItemIdx] = updater({ ...items[globalItemIdx] });
      return { ...sec, items };
    });
  };

  const addSlideAfterCurrent = () => {
    const romans = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'];
    const nextChapters = [...plan.chapters];
    if (!nextChapters.length) {
      nextChapters.push({
        chapter_number: 'Chương 1',
        title: 'Nội dung mới',
        overview: '',
        sections: [],
      });
    }
    const targetChIdx =
      currentSlide.kind === 'content' || currentSlide.kind === 'divider'
        ? currentSlide.chIdx
        : nextChapters.length - 1;
    const ch = { ...nextChapters[targetChIdx], sections: [...nextChapters[targetChIdx].sections] };
    const insertPos =
      currentSlide.kind === 'content' ? currentSlide.secIdx + 1 : ch.sections.length;
    const newSec: SectionItem = {
      numbering: romans[ch.sections.length] || `${ch.sections.length + 1}`,
      header: 'Tiêu đề slide mới',
      layout: 'two_columns',
      summary: 'Tóm tắt ngắn gọn nội dung của slide.',
      items: [
        { label: '1.', title: 'Ý chính thứ nhất', details: ['Chi tiết minh họa 1', 'Chi tiết minh họa 2'], highlight: null },
        { label: '2.', title: 'Ý chính thứ hai', details: ['Chi tiết minh họa 1', 'Chi tiết minh họa 2'], highlight: null },
      ],
    };
    ch.sections.splice(insertPos, 0, newSec);
    nextChapters[targetChIdx] = ch;
    onPlanChange({ ...plan, chapters: nextChapters });
    setCurrentIdx(Math.min(slides.length, safeIdx + 1));
  };

  const splitSectionIntoSlides = (slide: SlideModel) => {
    if (slide.kind !== 'content') return;
    const ch = plan.chapters[slide.chIdx];
    const orig = ch?.sections?.[slide.secIdx];
    if (!orig || (orig.items?.length || 0) < 2) return;
    const splitSections: SectionItem[] = orig.items.map((it, idx) => ({
      numbering: `${slide.secIdx + idx + 1}`,
      header: (it.title || `${orig.header} (${idx + 1})`).trim(),
      layout: 'cards',
      summary: orig.header,
      speaker_notes: idx === 0 ? orig.speaker_notes : undefined,
      items: [
        {
          ...it,
          label: String(idx + 1).padStart(2, '0'),
        },
      ],
    }));
    mutateChapter(slide.chIdx, (c) => {
      const secs = [...c.sections];
      secs.splice(slide.secIdx, 1, ...splitSections);
      return { ...c, sections: secs };
    });
  };

  const duplicateSlide = (slide: SlideModel) => {
    if (slide.kind !== 'content') return;
    const ch = plan.chapters[slide.chIdx];
    const orig = ch.sections[slide.secIdx];
    const cloned: SectionItem = JSON.parse(JSON.stringify(orig));
    cloned.header = `${orig.header} (Bản sao)`;
    mutateChapter(slide.chIdx, (c) => {
      const secs = [...c.sections];
      secs.splice(slide.secIdx + 1, 0, cloned);
      return { ...c, sections: secs };
    });
    setCurrentIdx(safeIdx + 1);
  };

  const deleteSlide = (slide: SlideModel) => {
    if (slide.kind === 'toc') {
      updateGlobalStyle({ include_toc: false });
      setCurrentIdx(Math.max(0, safeIdx - 1));
    } else if (slide.kind === 'closing') {
      updateGlobalStyle({ include_closing: false });
      setCurrentIdx(Math.max(0, safeIdx - 1));
    } else if (slide.kind === 'content') {
      mutateChapter(slide.chIdx, (c) => ({
        ...c,
        sections: c.sections.filter((_, i) => i !== slide.secIdx),
      }));
      setCurrentIdx(Math.max(0, safeIdx - 1));
    } else if (slide.kind === 'divider') {
      onPlanChange({
        ...plan,
        chapters: plan.chapters.filter((_, i) => i !== slide.chIdx),
      });
      setCurrentIdx(Math.max(0, safeIdx - 1));
    }
  };

  const moveSlide = (slide: SlideModel, dir: -1 | 1) => {
    if (slide.kind === 'content') {
      const ch = plan.chapters[slide.chIdx];
      const target = slide.secIdx + dir;
      if (target < 0 || target >= ch.sections.length) return;
      mutateChapter(slide.chIdx, (c) => {
        const secs = [...c.sections];
        const [moved] = secs.splice(slide.secIdx, 1);
        secs.splice(target, 0, moved);
        return { ...c, sections: secs };
      });
      setCurrentIdx(Math.max(0, Math.min(slides.length - 1, safeIdx + dir)));
    } else if (slide.kind === 'divider') {
      const target = slide.chIdx + dir;
      if (target < 0 || target >= plan.chapters.length) return;
      const chs = [...plan.chapters];
      const [moved] = chs.splice(slide.chIdx, 1);
      chs.splice(target, 0, moved);
      onPlanChange({ ...plan, chapters: chs });
    }
  };

  const selectedElement = useMemo(
    () => (currentOverride.elements || []).find((e) => e.id === selectedElId) || null,
    [currentOverride.elements, selectedElId]
  );

  const animClass = (stepIndex: number): { className: string; style: React.CSSProperties } => {
    if (editMode || activeAnimation === 'none') {
      return { className: '', style: {} };
    }
    if (isClickMode) {
      if (stepIndex >= revealedSteps) {
        return { className: 'opacity-0 pointer-events-none', style: {} };
      }
      return { className: `anim-${activeAnimation}`, style: { animationDelay: '0ms' } };
    }
    return {
      className: `anim-${activeAnimation}`,
      style: { animationDelay: `${stepIndex * 130}ms` },
    };
  };

  const transitionClass =
    !editMode && activeTransition && activeTransition !== 'none'
      ? `slide-trans-${activeTransition}`
      : '';

  const accentTextOnAccent =
    activeTheme.accent === '#F59E0B' ||
    activeTheme.accent === '#EAB308' ||
    activeTheme.accent === '#34D399' ||
    activeTheme.accent === '#22D3EE'
      ? '#0F172A'
      : '#FFFFFF';

  // ========================================================
  // SLIDE CANVAS RENDERER (Supports both Interactive Edit & Fullscreen Present)
  // ========================================================
  const renderSlideCanvas = (slide: SlideModel, slideNumber: number, isEditCanvas: boolean) => {
    const ov = plan.slide_overrides?.[slide.id] || {};
    const theme = getThemeById(ov.theme_id || plan.style?.theme_id);
    const sFont = ov.font_family || plan.style?.font_family || 'Segoe UI';
    const variant =
      slide.kind === 'cover'
        ? 'cover'
        : slide.kind === 'divider'
        ? 'divider'
        : slide.kind === 'closing'
        ? 'closing'
        : 'content';

    const effectiveBgColor =
      ov.custom_bg_color || (!ov.theme_id ? plan.style?.custom_bg_color || null : null);
    const effectiveBgImg =
      ov.custom_bg_image || (!ov.theme_id ? plan.style?.custom_bg_image || null : null);
    const bgUrl = getThemePreviewUrl(theme.id, variant);
    const isHero = variant !== 'content';
    const heroOnLightSolid = isHero && isLightHex(effectiveBgColor);
    const contentOnDarkSolid = !isHero && Boolean(effectiveBgColor) && !isLightHex(effectiveBgColor);

    const coverTextColor = heroOnLightSolid ? '#0F172A' : theme.cover_text;
    const coverMutedColor = heroOnLightSolid ? '#475569' : theme.cover_muted;
    const contentHeadingColor = contentOnDarkSolid
      ? '#F8FAFC'
      : theme.is_dark
      ? theme.primary
      : theme.text_primary;
    const contentSubColor = contentOnDarkSolid ? '#CBD5E1' : theme.text_secondary;

    const bgStyle: React.CSSProperties = {
      containerType: 'inline-size',
      fontFamily: sFont,
      textAlign: ov.text_align || undefined,
      fontWeight: ov.bold ? 700 : undefined,
      fontStyle: ov.italic ? 'italic' : undefined,
      textDecoration: ov.underline ? 'underline' : undefined,
      ...(effectiveBgColor
        ? { backgroundColor: effectiveBgColor }
        : effectiveBgImg
        ? {
            backgroundImage: `url("${effectiveBgImg}")`,
            backgroundSize: 'cover',
            backgroundPosition: 'center',
          }
        : {
            backgroundImage: `url("${bgUrl}"), linear-gradient(135deg, ${
              isHero ? theme.cover_start : theme.content_bg
            }, ${isHero ? theme.cover_end : theme.content_bg_end})`,
            backgroundSize: 'cover',
            backgroundPosition: 'center',
          }),
    };

    const textColorOverride = ov.text_color || undefined;
    const progressPct = Math.round((slideNumber / Math.max(1, slides.length)) * 100);
    const editable = isEditCanvas && editMode;
    const hiddenSet = new Set(ov.hidden_blocks || []);
    const isHidden = (key: string) => hiddenSet.has(key);
    const customTexts = ov.custom_texts || {};
    const blockOffsets = ov.block_offsets || {};
    const blockDragProps = (key: string) => ({
      offset: blockOffsets[key],
      onMoveOffset: (next: { dx: number; dy: number }) => setSlideBlockOffset(slide.id, key, next),
    });

    return (
      <div
        key={`${slide.id}-${animKey}`}
        data-slide-canvas="true"
        onClick={() => {
          if (editable) {
            setSelectedElId(null);
          } else {
            goNext();
          }
        }}
        className={`w-full h-full relative overflow-hidden select-none flex flex-col ${
          editable ? 'cursor-default' : 'cursor-pointer'
        } ${transitionClass}`}
        style={bgStyle}
      >
        {/* COVER SLIDE */}
        {slide.kind === 'cover' && (
          <div
            className="flex-1 flex flex-col justify-between"
            style={{ padding: `${ptFixed(56)} ${ptFixed(68)}` }}
          >
            <div {...animClass(0)}>
              {!isHidden('cover_badge') && (
                <EditableSlideBlock
                  editable={editable}
                  inline
                  deleteTitle="Xóa nhãn môn học"
                  onDelete={() => hideSlideBlock(slide.id, 'cover_badge')}
                  {...blockDragProps('cover_badge')}
                >
                  <span
                    className="inline-block rounded-full font-extrabold uppercase tracking-wider shadow-xs"
                    style={{
                      backgroundColor: theme.accent,
                      color: accentTextOnAccent,
                      fontSize: pt(13.5),
                      padding: `${ptFixed(6)} ${ptFixed(18)}`,
                    }}
                  >
                    <InlineEditableText
                      editable={editable}
                      value={slide.subject || 'BÀI GIẢNG THUYẾT TRÌNH'}
                      onChange={(v) => onPlanChange({ ...plan, subject: v })}
                    />
                  </span>
                </EditableSlideBlock>
              )}
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(16), maxWidth: '88%' }}>
              {!isHidden('cover_title') && (
                <EditableSlideBlock
                  editable={editable}
                  deleteTitle="Xóa tiêu đề chính"
                  onDelete={() => hideSlideBlock(slide.id, 'cover_title')}
                  {...blockDragProps('cover_title')}
                >
                  <h1
                    {...animClass(1)}
                    className="font-extrabold leading-tight tracking-tight"
                    style={{
                      color: textColorOverride || coverTextColor,
                      fontSize: pt(slide.title.length <= 34 ? 46 : 38),
                    }}
                  >
                    <InlineEditableText
                      editable={editable}
                      multiline
                      value={slide.title}
                      onChange={(v) => onPlanChange({ ...plan, title: v })}
                    />
                  </h1>
                </EditableSlideBlock>
              )}

              {!isHidden('cover_divider') && (
                <EditableSlideBlock
                  editable={editable}
                  inline
                  deleteTitle="Xóa thanh gạch ngang"
                  onDelete={() => hideSlideBlock(slide.id, 'cover_divider')}
                  {...blockDragProps('cover_divider')}
                  className="self-start"
                  style={{ padding: `${ptFixed(4)} 0` }}
                >
                  <div
                    {...animClass(1)}
                    className="rounded-full"
                    style={{ backgroundColor: theme.accent, height: ptFixed(6), width: ptFixed(120) }}
                  />
                </EditableSlideBlock>
              )}

              {!isHidden('cover_subtitle') && (slide.subtitle || editable) && (
                <EditableSlideBlock
                  editable={editable}
                  deleteTitle="Xóa phụ đề"
                  onDelete={() => {
                    onPlanChange({ ...plan, subtitle: null });
                    hideSlideBlock(slide.id, 'cover_subtitle');
                  }}
                  {...blockDragProps('cover_subtitle')}
                >
                  <p
                    {...animClass(2)}
                    className="font-medium leading-snug"
                    style={{ color: textColorOverride || coverMutedColor, fontSize: pt(21) }}
                  >
                    <InlineEditableText
                      editable={editable}
                      placeholder="Thêm phụ đề bài giảng..."
                      value={slide.subtitle || ''}
                      onChange={(v) => onPlanChange({ ...plan, subtitle: v })}
                    />
                  </p>
                </EditableSlideBlock>
              )}
            </div>

            <div {...animClass(3)} style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(5) }}>
              {!isHidden('cover_teacher') && (
                <EditableSlideBlock
                  editable={editable}
                  inline
                  className="self-start"
                  deleteTitle="Xóa dòng người trình bày"
                  onDelete={() => hideSlideBlock(slide.id, 'cover_teacher')}
                  {...blockDragProps('cover_teacher')}
                >
                  <div
                    className="font-bold"
                    style={{ color: textColorOverride || coverTextColor, fontSize: pt(18.5) }}
                  >
                    <InlineEditableText
                      editable={editable}
                      value={
                        customTexts.cover_teacher ??
                        `Người trình bày: ${slide.teacher || 'Giáo viên / Giảng viên'}`
                      }
                      onChange={(v) => setSlideCustomText(slide.id, 'cover_teacher', v)}
                    />
                  </div>
                </EditableSlideBlock>
              )}
              {!isHidden('cover_stats') && (
                <EditableSlideBlock
                  editable={editable}
                  inline
                  className="self-start"
                  deleteTitle="Xóa dòng thống kê chương"
                  onDelete={() => hideSlideBlock(slide.id, 'cover_stats')}
                  {...blockDragProps('cover_stats')}
                >
                  <div style={{ color: coverMutedColor, fontSize: pt(15.5) }}>
                    <InlineEditableText
                      editable={editable}
                      value={
                        customTexts.cover_stats ??
                        (() => {
                          const firstLbl = (plan.chapters[0]?.chapter_number || '').trim().toLowerCase();
                          const unit = firstLbl.startsWith('mục')
                            ? 'Mục lớn'
                            : firstLbl.startsWith('phần')
                            ? 'Phần'
                            : firstLbl.startsWith('bài')
                            ? 'Bài'
                            : 'Chương';
                          return `${slide.chapterCount} ${unit} • ${slide.sectionCount} Nội dung chính`;
                        })()
                      }
                      onChange={(v) => setSlideCustomText(slide.id, 'cover_stats', v)}
                    />
                  </div>
                </EditableSlideBlock>
              )}
            </div>
          </div>
        )}

        {/* AGENDA / TOC SLIDE */}
        {slide.kind === 'toc' && (() => {
          const totalCh = slide.chapters.length;
          const cols = totalCh <= 3 ? Math.max(1, totalCh) : totalCh === 4 ? 2 : 3;
          const isSingleRow = totalCh <= 3;
          const rows: typeof slide.chapters[] = isSingleRow
            ? [slide.chapters]
            : [slide.chapters.slice(0, cols), slide.chapters.slice(cols)];
          const tocCpl = cols === 1 ? 72 : cols === 2 ? 34 : 22;
          const maxTocVisualLines = Math.max(
            ...slide.chapters.map((c) =>
              c.sections
                .slice(0, isSingleRow ? 9 : 6)
                .reduce((sum, s) => sum + Math.max(1, Math.ceil((s.title || '').length / tocCpl)), 0)
            ),
            1
          );
          const isDenseToc = isSingleRow ? maxTocVisualLines >= 7 : maxTocVisualLines >= 4;
          const isVeryDenseToc = isSingleRow ? maxTocVisualLines >= 10 : maxTocVisualLines >= 6;
          const titlePt = isSingleRow ? (isVeryDenseToc ? 17.5 : cols === 3 ? 18.5 : 20.5) : 16;
          const secPt = isSingleRow
            ? isVeryDenseToc
              ? 11.8
              : isDenseToc
              ? 13.2
              : cols === 3
              ? 14.2
              : 15.8
            : isDenseToc
            ? 11.2
            : 12.8;

          return (
            <div
              className="flex-1 flex flex-col overflow-hidden"
              style={{ padding: `${ptFixed(22)} ${ptFixed(46)} ${ptFixed(38)}` }}
            >
              <div {...animClass(0)} className="flex-shrink-0 flex flex-col items-start" style={{ marginBottom: ptFixed(14) }}>
                {!isHidden('toc_badge') && (
                  <EditableSlideBlock
                    editable={editable}
                    inline
                    deleteTitle="Xóa nhãn Tổng quan"
                    onDelete={() => hideSlideBlock(slide.id, 'toc_badge')}
                    {...blockDragProps('toc_badge')}
                  >
                    <span
                      className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                      style={{
                        backgroundColor: theme.badge_bg,
                        color: theme.badge_text,
                        fontSize: ptFixed(11),
                        padding: `${ptFixed(4)} ${ptFixed(14)}`,
                      }}
                    >
                      <InlineEditableText
                        editable={editable}
                        value={customTexts.toc_badge ?? 'TỔNG QUAN'}
                        onChange={(v) => setSlideCustomText(slide.id, 'toc_badge', v)}
                      />
                    </span>
                  </EditableSlideBlock>
                )}
                {!isHidden('toc_title') && (
                  <EditableSlideBlock
                    editable={editable}
                    deleteTitle="Xóa tiêu đề Mục lục"
                    onDelete={() => hideSlideBlock(slide.id, 'toc_title')}
                    {...blockDragProps('toc_title')}
                  >
                    <h2
                      className="font-extrabold leading-tight"
                      style={{
                        color: textColorOverride || contentHeadingColor,
                        fontSize: pt(27),
                        marginTop: ptFixed(5),
                      }}
                    >
                      <InlineEditableText
                        editable={editable}
                        value={customTexts.toc_title ?? 'Mục Lục Nội Dung Bài Giảng'}
                        onChange={(v) => setSlideCustomText(slide.id, 'toc_title', v)}
                      />
                    </h2>
                  </EditableSlideBlock>
                )}
              </div>

              <div className="flex flex-col flex-1 min-h-0" style={{ gap: ptFixed(16) }}>
                {rows.map((rowChapters, rIdx) => (
                  <div
                    key={rIdx}
                    className="grid flex-1 min-h-0"
                    style={{
                      gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                      gridTemplateRows: 'auto 1fr',
                      columnGap: ptFixed(18),
                      rowGap: 0,
                    }}
                  >
                    {rowChapters.map((ch, cIdx) => {
                      const idx = rIdx * cols + cIdx;
                      const a = animClass(idx + 1);
                      const acc = [theme.primary, theme.secondary, theme.accent][idx % 3];
                      return (
                        <div
                          key={idx}
                          className={`rounded-2xl border overflow-hidden shadow-xs ${a.className}`}
                          style={{
                            ...a.style,
                            gridRow: '1 / span 2',
                            display: 'grid',
                            gridTemplateRows: 'subgrid',
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                            borderTopWidth: ptFixed(5),
                            borderTopColor: acc,
                            padding: `${ptFixed(isSingleRow ? 16 : 14)} ${ptFixed(isSingleRow ? 20 : 18)}`,
                          }}
                        >
                          <div
                            className="flex flex-col border-b"
                            style={{
                              gap: ptFixed(7),
                              paddingBottom: ptFixed(10),
                              marginBottom: ptFixed(12),
                              borderColor: theme.card_border,
                            }}
                          >
                            <div>
                              <span
                                className="inline-block rounded-lg font-extrabold uppercase text-white tracking-wide"
                                style={{
                                  backgroundColor: acc,
                                  fontSize: ptFixed(isSingleRow ? 12 : 11),
                                  padding: `${ptFixed(3.5)} ${ptFixed(12)}`,
                                }}
                              >
                                {ch.label}
                              </span>
                            </div>
                            <h3
                              className="font-extrabold leading-snug"
                              style={{
                                color: textColorOverride || theme.text_primary,
                                fontSize: pt(titlePt),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={ch.title}
                                onChange={(v) => mutateChapter(idx, (c) => ({ ...c, title: v }))}
                              />
                            </h3>
                          </div>

                          <div
                            className="flex flex-col overflow-hidden min-h-0"
                            style={{ gap: ptFixed(isVeryDenseToc ? 4 : isDenseToc ? 6 : isSingleRow ? 10 : 6) }}
                          >
                            {ch.sections.slice(0, isSingleRow ? 9 : 6).map((sec, sIdx) => (
                              <div
                                key={sIdx}
                                className="flex items-start leading-snug rounded-xl"
                                style={{
                                  gap: ptFixed(8),
                                  padding: `${ptFixed(isVeryDenseToc ? 3 : isDenseToc ? 4.5 : isSingleRow ? 7 : 4)} ${ptFixed(10)}`,
                                  backgroundColor: theme.is_dark
                                    ? 'rgba(255,255,255,0.04)'
                                    : theme.content_bg,
                                }}
                              >
                                <span
                                  className="rounded-md font-extrabold flex-shrink-0 text-center"
                                  style={{
                                    backgroundColor: theme.badge_bg,
                                    color: theme.badge_text,
                                    fontSize: ptFixed(Math.max(10.5, secPt - 2)),
                                    minWidth: ptFixed(34),
                                    padding: `${ptFixed(2)} ${ptFixed(6)}`,
                                  }}
                                >
                                  {sec.num}
                                </span>
                                <span
                                  className="font-semibold leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_primary,
                                    fontSize: pt(secPt),
                                  }}
                                >
                                  <InlineEditableText
                                    editable={editable}
                                    value={sec.title}
                                    onChange={(v) =>
                                      mutateSection(idx, sIdx, (s) => ({ ...s, header: v }))
                                    }
                                  />
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ))}
              </div>
            </div>
          );
        })()}

        {/* CHAPTER DIVIDER SLIDE */}
        {slide.kind === 'divider' && (
          <div
            className="flex-1 flex flex-col justify-center"
            style={{ padding: `${ptFixed(48)} ${ptFixed(68)}`, gap: ptFixed(18) }}
          >
            {!isHidden('div_badge') && (
              <div {...animClass(0)}>
                <EditableSlideBlock
                  editable={editable}
                  inline
                  deleteTitle="Xóa nhãn chương"
                  onDelete={() => hideSlideBlock(slide.id, 'div_badge')}
                  {...blockDragProps('div_badge')}
                >
                  <span
                    className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                    style={{
                      backgroundColor: theme.accent,
                      color: accentTextOnAccent,
                      fontSize: pt(15),
                      padding: `${ptFixed(6)} ${ptFixed(20)}`,
                    }}
                  >
                    <InlineEditableText
                      editable={editable}
                      value={slide.chapterLabel}
                      onChange={(v) => mutateChapter(slide.chIdx, (c) => ({ ...c, chapter_number: v }))}
                    />
                  </span>
                </EditableSlideBlock>
              </div>
            )}
            {!isHidden('div_title') && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa tên chương"
                onDelete={() => hideSlideBlock(slide.id, 'div_title')}
                {...blockDragProps('div_title')}
                style={{ maxWidth: '90%' }}
              >
                <h2
                  {...animClass(1)}
                  className="font-extrabold leading-tight"
                  style={{
                    color: textColorOverride || coverTextColor,
                    fontSize: pt(slide.title.length < 38 ? 44 : 36),
                  }}
                >
                  <InlineEditableText
                    editable={editable}
                    multiline
                    value={slide.title}
                    onChange={(v) => mutateChapter(slide.chIdx, (c) => ({ ...c, title: v }))}
                  />
                </h2>
              </EditableSlideBlock>
            )}
            {!isHidden('div_overview') && (slide.overview || editable) && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa mô tả chương"
                onDelete={() => hideSlideBlock(slide.id, 'div_overview')}
                {...blockDragProps('div_overview')}
                style={{ maxWidth: '86%' }}
              >
                <p
                  {...animClass(2)}
                  className="leading-relaxed"
                  style={{
                    color: textColorOverride || coverMutedColor,
                    fontSize: pt(19.5),
                  }}
                >
                  <InlineEditableText
                    editable={editable}
                    multiline
                    placeholder="Thêm mô tả tổng quan cho chương..."
                    value={slide.overview || ''}
                    onChange={(v) => mutateChapter(slide.chIdx, (c) => ({ ...c, overview: v }))}
                  />
                </p>
              </EditableSlideBlock>
            )}
            {!isHidden('div_sections') && slide.sections.length > 0 && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa danh sách mục con"
                onDelete={() => hideSlideBlock(slide.id, 'div_sections')}
                {...blockDragProps('div_sections')}
                style={{ marginTop: ptFixed(10) }}
              >
                <div
                  {...animClass(3)}
                  style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(10) }}
                >
                  {slide.sections.map((s, i) => (
                    <div
                      key={i}
                      className="font-bold flex items-center"
                      style={{
                        color: textColorOverride || coverTextColor,
                        fontSize: pt(18),
                        gap: ptFixed(10),
                      }}
                    >
                      <span style={{ color: theme.accent }}>•</span>
                      <span>{s}</span>
                    </div>
                  ))}
                </div>
              </EditableSlideBlock>
            )}
          </div>
        )}

        {/* CONTENT SLIDE WITH INLINE EDITING + CSS SUBGRID ALIGNMENT */}
        {slide.kind === 'content' && (
          <div
            className="flex-1 flex flex-col overflow-hidden"
            style={{ padding: `${ptFixed(22)} ${ptFixed(46)} ${ptFixed(42)}` }}
          >
            {/* Header */}
            <div {...animClass(0)} className="flex-shrink-0" style={{ marginBottom: ptFixed(14) }}>
              <div className="flex items-center justify-between gap-2">
                {!isHidden('sec_badge') ? (
                  <EditableSlideBlock
                    editable={editable}
                    inline
                    deleteTitle="Xóa nhãn chương"
                    onDelete={() => hideSlideBlock(slide.id, 'sec_badge')}
                    {...blockDragProps('sec_badge')}
                  >
                    <span
                      className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                      style={{
                        backgroundColor: theme.badge_bg,
                        color: theme.badge_text,
                        fontSize: ptFixed(11),
                        padding: `${ptFixed(4)} ${ptFixed(14)}`,
                      }}
                    >
                      <InlineEditableText
                        editable={editable}
                        value={customTexts.sec_badge ?? slide.chapterBadge}
                        onChange={(v) => setSlideCustomText(slide.id, 'sec_badge', v)}
                      />
                    </span>
                  </EditableSlideBlock>
                ) : (
                  <span />
                )}
                {slide.isDataPlaceholder && !isHidden('sec_placeholder_badge') && (
                  <EditableSlideBlock
                    editable={editable}
                    inline
                    deleteTitle="Gỡ nhãn Slide mẫu"
                    onDelete={() =>
                      mutateSection(slide.chIdx, slide.secIdx, (s) => ({
                        ...s,
                        is_data_placeholder: false,
                      }))
                    }
                    {...blockDragProps('sec_placeholder_badge')}
                  >
                    <span
                      className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                      style={{
                        backgroundColor: theme.is_dark ? '#78350F' : '#FEF3C7',
                        color: theme.is_dark ? '#FDE68A' : '#B45309',
                        fontSize: ptFixed(10.5),
                        padding: `${ptFixed(4)} ${ptFixed(13)}`,
                      }}
                    >
                      ★ SLIDE MẪU • CẦN BỔ SUNG SỐ LIỆU
                    </span>
                  </EditableSlideBlock>
                )}
              </div>
              {!isHidden('sec_title') && (
                <EditableSlideBlock
                  editable={editable}
                  deleteTitle="Xóa tiêu đề mục"
                  onDelete={() => hideSlideBlock(slide.id, 'sec_title')}
                  {...blockDragProps('sec_title')}
                >
                  <h2
                    className="font-extrabold leading-tight"
                    style={{
                      color: textColorOverride || contentHeadingColor,
                      fontSize: pt(slide.title.length < 46 ? 28 : 24),
                      marginTop: ptFixed(6),
                    }}
                  >
                    {slide.numbering ? `${slide.numbering}. ` : ''}
                    <InlineEditableText
                      editable={editable}
                      value={slide.rawHeader}
                      onChange={(v) => mutateSection(slide.chIdx, slide.secIdx, (s) => ({ ...s, header: v }))}
                    />
                  </h2>
                </EditableSlideBlock>
              )}
              {!isHidden('sec_summary') && (slide.summary || editable) && slide.chunkIdx === 0 && (
                <EditableSlideBlock
                  editable={editable}
                  deleteTitle="Xóa câu dẫn nhập"
                  onDelete={() => {
                    mutateSection(slide.chIdx, slide.secIdx, (s) => ({ ...s, summary: null }));
                    hideSlideBlock(slide.id, 'sec_summary');
                  }}
                  {...blockDragProps('sec_summary')}
                >
                  <p
                    className="italic leading-snug"
                    style={{
                      color: textColorOverride || contentSubColor,
                      fontSize: pt(15),
                      marginTop: ptFixed(4),
                    }}
                  >
                    <InlineEditableText
                      editable={editable}
                      placeholder="Thêm câu dẫn nhập ngắn gọn..."
                      value={slide.summary || ''}
                      onChange={(v) =>
                        mutateSection(slide.chIdx, slide.secIdx, (s) => ({ ...s, summary: v || null }))
                      }
                    />
                  </p>
                </EditableSlideBlock>
              )}
            </div>

            {/* Body Layouts */}
            <div className="flex-1 min-h-0 overflow-hidden">
              {/* STATS KPI LAYOUT */}
              {slide.layout === 'stats_kpi' && slide.kpiMetrics && slide.kpiMetrics.length > 0 && (() => {
                const metrics = slide.kpiMetrics.slice(0, 4);
                const cols = metrics.length;
                const labelPt = cols <= 3 ? 17.5 : 15.5;
                const descPt = cols <= 3 ? 15 : 14;
                const accentCycle = [theme.primary, theme.secondary, theme.accent, theme.primary];
                const showRs = Boolean(slide.isDataPlaceholder && slide.researchSuggestion);

                return (
                  <div className="flex flex-col h-full" style={{ gap: ptFixed(12) }}>
                    <div
                      className="grid flex-1 min-h-0"
                      style={{
                        gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                        gridTemplateRows: 'auto auto 1fr',
                        columnGap: ptFixed(cols <= 3 ? 20 : 14),
                        rowGap: 0,
                      }}
                    >
                      {metrics.map((m, mIdx) => {
                        const a = animClass(mIdx + 1);
                        const acc = slide.isDataPlaceholder
                          ? '#F59E0B'
                          : accentCycle[mIdx % accentCycle.length];
                        const valStr = (m.value || '--').trim();
                        let valPt = valStr.length <= 6 ? 40 : valStr.length <= 10 ? 32 : 25;
                        if (cols === 4) valPt = Math.max(23, valPt - 5);

                        return (
                          <div
                            key={mIdx}
                            className={`relative group/kpi rounded-2xl border overflow-hidden ${a.className}`}
                            style={{
                              ...a.style,
                              gridRow: '1 / span 3',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              backgroundColor: theme.card_bg,
                              borderColor: slide.isDataPlaceholder ? '#F59E0B' : theme.card_border,
                              borderTopWidth: ptFixed(6),
                              borderTopColor: acc,
                              padding: `${ptFixed(16)} ${ptFixed(18)}`,
                            }}
                          >
                            {editable && metrics.length > 1 && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  deleteKpiMetric(slide.chIdx, slide.secIdx, mIdx);
                                }}
                                title="Xóa thẻ KPI này"
                                className="opacity-0 group-hover/kpi:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            )}
                            {/* ZONE 1: Trend + Hero Value */}
                            <div
                              className="flex flex-col border-b"
                              style={{
                                gap: ptFixed(8),
                                paddingBottom: ptFixed(12),
                                marginBottom: ptFixed(12),
                                borderColor: theme.card_border,
                              }}
                            >
                              {(m.trend || editable) && (
                                <div>
                                  <span
                                    className="inline-block rounded-full font-extrabold"
                                    style={{
                                      backgroundColor: slide.isDataPlaceholder
                                        ? theme.is_dark
                                          ? '#78350F'
                                          : '#FEF3C7'
                                        : theme.badge_bg,
                                      color: slide.isDataPlaceholder
                                        ? theme.is_dark
                                          ? '#FDE68A'
                                          : '#B45309'
                                        : theme.badge_text,
                                      fontSize: ptFixed(11),
                                      padding: `${ptFixed(3)} ${ptFixed(10)}`,
                                    }}
                                  >
                                    <InlineEditableText
                                      editable={editable}
                                      placeholder="+Trend"
                                      value={m.trend || ''}
                                      onChange={(v) =>
                                        mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                          const arr = [...(s.kpi_metrics || [])];
                                          arr[mIdx] = { ...arr[mIdx], trend: v || null };
                                          return { ...s, kpi_metrics: arr };
                                        })
                                      }
                                    />
                                  </span>
                                </div>
                              )}
                              <div
                                className="font-extrabold leading-none tracking-tight"
                                style={{
                                  color: theme.is_dark ? theme.accent : acc,
                                  fontSize: pt(valPt),
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={m.value}
                                  onChange={(v) =>
                                    mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                      const arr = [...(s.kpi_metrics || [])];
                                      arr[mIdx] = { ...arr[mIdx], value: v };
                                      return { ...s, kpi_metrics: arr };
                                    })
                                  }
                                />
                              </div>
                            </div>

                            {/* ZONE 2: Synchronized Label */}
                            <div
                              className="font-bold leading-snug"
                              style={{
                                color: textColorOverride || theme.text_primary,
                                fontSize: pt(labelPt),
                                marginBottom: ptFixed(8),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={m.label}
                                onChange={(v) =>
                                  mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                    const arr = [...(s.kpi_metrics || [])];
                                    arr[mIdx] = { ...arr[mIdx], label: v };
                                    return { ...s, kpi_metrics: arr };
                                  })
                                }
                              />
                            </div>

                            {/* ZONE 3: Description */}
                            <div
                              className="leading-relaxed overflow-hidden"
                              style={{
                                color: textColorOverride || theme.text_secondary,
                                fontSize: pt(descPt),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                multiline
                                placeholder="Mô tả ngắn chỉ số..."
                                value={m.description || ''}
                                onChange={(v) =>
                                  mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                    const arr = [...(s.kpi_metrics || [])];
                                    arr[mIdx] = { ...arr[mIdx], description: v || null };
                                    return { ...s, kpi_metrics: arr };
                                  })
                                }
                              />
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {showRs && slide.researchSuggestion && (
                      <div
                        className="rounded-xl border flex items-center flex-shrink-0"
                        style={{
                          backgroundColor: theme.is_dark ? '#451A03' : '#FFFBEB',
                          borderColor: '#F59E0B',
                          padding: `${ptFixed(8)} ${ptFixed(16)}`,
                          fontSize: ptFixed(11.8),
                          color: theme.is_dark ? '#FEF3C7' : '#78350F',
                        }}
                      >
                        <span className="truncate">
                          <strong style={{ color: theme.is_dark ? '#FCD34D' : '#B45309' }}>
                            GỢI Ý TÌM SỐ LIỆU:{' '}
                          </strong>
                          {slide.researchSuggestion.missing_data}
                          {slide.researchSuggestion.suggested_sources?.length
                            ? ` • Nguồn: ${slide.researchSuggestion.suggested_sources.slice(0, 2).join(', ')}`
                            : ''}
                        </span>
                      </div>
                    )}
                  </div>
                );
              })()}

              {/* CHART LAYOUT (SVG Bar / Line / Pie + Key Insights) */}
              {slide.layout === 'chart' && slide.chartData && (() => {
                const cd = slide.chartData;
                const hasRight =
                  slide.items.length > 0 ||
                  Boolean(slide.isDataPlaceholder && slide.researchSuggestion);
                const insItems = slide.items.slice(0, 3);
                const sizes = computeAdaptivePt(insItems, 16.5, 14.2, 200, 320, false);

                return (
                  <div
                    className="grid h-full"
                    style={{
                      gridTemplateColumns: hasRight ? '1.6fr 1fr' : '1fr',
                      gap: ptFixed(18),
                    }}
                  >
                    {/* Left Chart Card */}
                    <div
                      className={`rounded-2xl border flex flex-col overflow-hidden ${animClass(1).className}`}
                      style={{
                        ...animClass(1).style,
                        backgroundColor: theme.card_bg,
                        borderColor: slide.isDataPlaceholder ? '#F59E0B' : theme.card_border,
                        padding: `${ptFixed(14)} ${ptFixed(18)}`,
                        gap: ptFixed(6),
                      }}
                    >
                      {cd.title && (
                        <div
                          className="font-bold flex-shrink-0 truncate"
                          style={{
                            color: textColorOverride || theme.text_primary,
                            fontSize: pt(14.5),
                          }}
                        >
                          {cd.title}
                          {cd.unit ? ` (${cd.unit})` : ''}
                        </div>
                      )}
                      <div className="flex-1 min-h-0">
                        <SlideChartVisual chartData={cd} theme={theme} />
                      </div>
                      {cd.source_note && (
                        <div
                          className="italic flex-shrink-0 truncate"
                          style={{ color: theme.text_secondary, fontSize: ptFixed(10.5) }}
                        >
                          {cd.source_note}
                        </div>
                      )}
                    </div>

                    {/* Right Key Insights + Research Hint */}
                    {hasRight && (
                      <div
                        className={`rounded-2xl border flex flex-col justify-between overflow-hidden ${animClass(2).className}`}
                        style={{
                          ...animClass(2).style,
                          backgroundColor: theme.card_bg,
                          borderColor: theme.card_border,
                          padding: `${ptFixed(16)} ${ptFixed(18)}`,
                          gap: ptFixed(10),
                        }}
                      >
                        <div className="flex flex-col min-h-0 overflow-hidden" style={{ gap: ptFixed(10) }}>
                          <div>
                            <span
                              className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                              style={{
                                backgroundColor: theme.badge_bg,
                                color: theme.badge_text,
                                fontSize: ptFixed(10.5),
                                padding: `${ptFixed(3.5)} ${ptFixed(12)}`,
                              }}
                            >
                              PHÂN TÍCH &amp; NHẬN ĐỊNH
                            </span>
                          </div>
                          <div className="flex flex-col overflow-hidden" style={{ gap: ptFixed(10) }}>
                            {insItems.map((item, idx) => {
                              const gIdx = slide.chunkOffset + idx;
                              return (
                                <div key={idx} className="flex flex-col" style={{ gap: ptFixed(4) }}>
                                  <div
                                    className="font-bold leading-snug"
                                    style={{
                                      color: textColorOverride || theme.text_primary,
                                      fontSize: pt(Math.max(15, sizes.titlePt)),
                                    }}
                                  >
                                    <InlineEditableText
                                      editable={editable}
                                      value={item.title}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                          ...x,
                                          title: v,
                                        }))
                                      }
                                    />
                                  </div>
                                  {item.details.slice(0, 3).map((d, di) => (
                                    <div
                                      key={di}
                                      className="flex items-start leading-snug"
                                      style={{
                                        color: textColorOverride || theme.text_secondary,
                                        fontSize: pt(Math.max(13.5, sizes.detailPt)),
                                        gap: ptFixed(7),
                                      }}
                                    >
                                      <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                      <InlineEditableText
                                        editable={editable}
                                        multiline
                                        className="flex-1"
                                        value={d.replace(/^[•\-*\s]+/, '')}
                                        onChange={(v) =>
                                          mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => {
                                            const dets = [...x.details];
                                            dets[di] = v;
                                            return { ...x, details: dets };
                                          })
                                        }
                                      />
                                    </div>
                                  ))}
                                </div>
                              );
                            })}
                          </div>
                        </div>

                        {slide.isDataPlaceholder && slide.researchSuggestion && (
                          <div
                            className="rounded-xl border flex-shrink-0"
                            style={{
                              backgroundColor: theme.is_dark ? '#451A03' : '#FFFBEB',
                              borderColor: '#F59E0B',
                              padding: `${ptFixed(9)} ${ptFixed(12)}`,
                              fontSize: ptFixed(11),
                              color: theme.is_dark ? '#FEF3C7' : '#78350F',
                            }}
                          >
                            <div
                              className="font-extrabold"
                              style={{ color: theme.is_dark ? '#FCD34D' : '#B45309' }}
                            >
                              ★ GỢI Ý TÌM SỐ LIỆU THẬT
                            </div>
                            <div className="leading-snug mt-0.5 line-clamp-3">
                              {slide.researchSuggestion.missing_data}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })()}

              {/* TABLE LAYOUT (Structured Editable Research Table) */}
              {slide.layout === 'table' && slide.tableData && (() => {
                const td = slide.tableData;
                const headers = td.headers.slice(0, 6);
                const rows = td.rows.slice(0, 7);
                const nCols = headers.length;
                const headerPt = nCols <= 4 ? 14.5 : 13;
                const cellPt = rows.length <= 4 && nCols <= 4 ? 14 : 12.8;
                const altBg = theme.is_dark ? '#1E293B' : theme.badge_bg;
                const showRs = Boolean(slide.isDataPlaceholder && slide.researchSuggestion);

                return (
                  <div className="flex flex-col h-full justify-between overflow-hidden" style={{ gap: ptFixed(10) }}>
                    <div
                      className={`rounded-2xl border overflow-hidden flex-1 min-h-0 flex flex-col ${animClass(1).className}`}
                      style={{
                        ...animClass(1).style,
                        borderColor: theme.card_border,
                        backgroundColor: theme.card_bg,
                      }}
                    >
                      <table className="w-full h-full border-collapse table-auto">
                        <thead>
                          <tr style={{ backgroundColor: theme.primary }}>
                            {headers.map((h, cIdx) => (
                              <th
                                key={cIdx}
                                className="relative group/colhdr text-left font-bold align-middle"
                                style={{
                                  color: isLightHex(theme.primary) ? '#0F172A' : '#FFFFFF',
                                  fontSize: pt(headerPt),
                                  padding: `${ptFixed(11)} ${ptFixed(14)}`,
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={h}
                                  onChange={(v) =>
                                    mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                      if (!s.table_data) return s;
                                      const nextH = [...s.table_data.headers];
                                      nextH[cIdx] = v;
                                      return { ...s, table_data: { ...s.table_data, headers: nextH } };
                                    })
                                  }
                                />
                                {editable && headers.length > 1 && (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      deleteTableCol(slide.chIdx, slide.secIdx, cIdx);
                                    }}
                                    title="Xóa cột này"
                                    className="opacity-0 group-hover/colhdr:opacity-100 absolute top-1 right-1 w-4 h-4 rounded-full bg-red-500 hover:bg-red-600 text-white flex items-center justify-center transition-opacity"
                                  >
                                    <X className="w-2.5 h-2.5" />
                                  </button>
                                )}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {rows.map((row, rIdx) => (
                            <tr
                              key={rIdx}
                              className="group/trow"
                              style={{
                                backgroundColor: rIdx % 2 === 1 ? altBg : theme.card_bg,
                                borderTop: `1px solid ${theme.card_border}`,
                              }}
                            >
                              {headers.map((_, cIdx) => (
                                <td
                                  key={cIdx}
                                  className={`relative align-middle leading-snug ${cIdx === 0 ? 'font-bold' : ''}`}
                                  style={{
                                    fontSize: pt(cellPt),
                                    padding: `${ptFixed(9)} ${ptFixed(14)}`,
                                    color:
                                      cIdx === 0
                                        ? theme.is_dark
                                          ? theme.accent
                                          : theme.primary
                                        : textColorOverride || theme.text_primary,
                                  }}
                                >
                                  <InlineEditableText
                                    editable={editable}
                                    multiline
                                    value={row[cIdx] || ''}
                                    onChange={(v) =>
                                      mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                        if (!s.table_data) return s;
                                        const nextRows = s.table_data.rows.map((r, ri) => {
                                          if (ri !== rIdx) return r;
                                          const copy = [...r];
                                          copy[cIdx] = v;
                                          return copy;
                                        });
                                        return { ...s, table_data: { ...s.table_data, rows: nextRows } };
                                      })
                                    }
                                  />
                                  {editable && cIdx === headers.length - 1 && rows.length > 1 && (
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        deleteTableRow(slide.chIdx, slide.secIdx, rIdx);
                                      }}
                                      title="Xóa hàng này"
                                      className="opacity-0 group-hover/trow:opacity-100 absolute top-1/2 -translate-y-1/2 right-1.5 w-4 h-4 rounded-full bg-red-500 hover:bg-red-600 text-white flex items-center justify-center transition-opacity"
                                    >
                                      <X className="w-2.5 h-2.5" />
                                    </button>
                                  )}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {td.caption && (
                      <div
                        className="italic flex-shrink-0 truncate"
                        style={{ color: theme.text_secondary, fontSize: ptFixed(12) }}
                      >
                        {td.caption}
                      </div>
                    )}

                    {showRs && slide.researchSuggestion && (
                      <div
                        className="rounded-xl border flex items-center flex-shrink-0"
                        style={{
                          backgroundColor: theme.is_dark ? '#451A03' : '#FFFBEB',
                          borderColor: '#F59E0B',
                          padding: `${ptFixed(8)} ${ptFixed(14)}`,
                          fontSize: ptFixed(11.5),
                          color: theme.is_dark ? '#FEF3C7' : '#78350F',
                        }}
                      >
                        <span className="truncate">
                          <strong style={{ color: theme.is_dark ? '#FCD34D' : '#B45309' }}>
                            GỢI Ý SỐ LIỆU:{' '}
                          </strong>
                          {slide.researchSuggestion.missing_data}
                        </span>
                      </div>
                    )}
                  </div>
                );
              })()}

              {/* TIMELINE LAYOUT (Horizontal Progression with Aligned Cards) */}
              {slide.layout === 'timeline' && (() => {
                const milestones = slide.items.slice(0, 5);
                const n = Math.max(1, milestones.length);
                const baseT = n <= 3 ? 18 : n === 4 ? 16.5 : 15;
                const baseD = n <= 3 ? 15.5 : n === 4 ? 14.2 : 13.5;
                const sizes = computeAdaptivePt(milestones, baseT, baseD);
                const accentCycle = [theme.primary, theme.secondary, theme.accent];

                return (
                  <div className="flex flex-col h-full" style={{ gap: ptFixed(12) }}>
                    {/* Top Horizontal Node Track */}
                    <div
                      className="relative grid flex-shrink-0 items-center"
                      style={{
                        gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                        columnGap: ptFixed(n <= 4 ? 16 : 12),
                      }}
                    >
                      {n > 1 && (
                        <div
                          className="absolute left-0 right-0"
                          style={{
                            top: '50%',
                            height: ptFixed(3),
                            backgroundColor: theme.card_border,
                            marginLeft: `${50 / n}%`,
                            marginRight: `${50 / n}%`,
                          }}
                        />
                      )}
                      {milestones.map((item, idx) => {
                        const acc = accentCycle[idx % accentCycle.length];
                        const nodeLbl = (item.label || `GĐ ${idx + 1}`).trim();
                        return (
                          <div key={idx} className="relative z-10 flex justify-center">
                            <span
                              className="rounded-full font-extrabold text-white uppercase tracking-wide shadow-xs"
                              style={{
                                backgroundColor: acc,
                                fontSize: ptFixed(12),
                                padding: `${ptFixed(5)} ${ptFixed(14)}`,
                              }}
                            >
                              {nodeLbl}
                            </span>
                          </div>
                        );
                      })}
                    </div>

                    {/* Synchronized Milestone Cards */}
                    <div
                      className="grid flex-1 min-h-0"
                      style={{
                        gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                        gridTemplateRows: 'auto 1fr',
                        columnGap: ptFixed(n <= 4 ? 16 : 12),
                        rowGap: 0,
                      }}
                    >
                      {milestones.map((item, idx) => {
                        const gIdx = slide.chunkOffset + idx;
                        const a = animClass(idx + 1);
                        const acc = accentCycle[idx % accentCycle.length];

                        return (
                          <div
                            key={idx}
                            className={`relative group/tl rounded-2xl border overflow-hidden ${a.className}`}
                            style={{
                              ...a.style,
                              gridRow: '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              backgroundColor: theme.card_bg,
                              borderColor: theme.card_border,
                              borderTopWidth: ptFixed(5),
                              borderTopColor: acc,
                              padding: `${ptFixed(14)} ${ptFixed(16)}`,
                            }}
                          >
                            {editable && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  deleteSubItem(slide.chIdx, slide.secIdx, gIdx);
                                }}
                                title="Xóa mốc này"
                                className="opacity-0 group-hover/tl:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            )}
                            <div
                              className="font-bold leading-snug border-b"
                              style={{
                                color: textColorOverride || theme.text_primary,
                                fontSize: pt(sizes.titlePt),
                                paddingBottom: ptFixed(9),
                                marginBottom: ptFixed(10),
                                borderColor: theme.card_border,
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={item.title}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                    ...it,
                                    title: v,
                                  }))
                                }
                              />
                            </div>
                            <div className="flex flex-col overflow-hidden min-h-0" style={{ gap: ptFixed(7) }}>
                              {item.details.slice(0, 4).map((d, di) => (
                                <div
                                  key={di}
                                  className="flex items-start leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_secondary,
                                    fontSize: pt(sizes.detailPt),
                                    gap: ptFixed(6),
                                  }}
                                >
                                  <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                  <InlineEditableText
                                    editable={editable}
                                    multiline
                                    className="flex-1"
                                    value={d.replace(/^[•\-*\s]+/, '')}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => {
                                        const dets = [...it.details];
                                        dets[di] = v;
                                        return { ...it, details: dets };
                                      })
                                    }
                                  />
                                </div>
                              ))}
                              {item.highlight && (
                                <div
                                  className="font-bold leading-snug mt-auto"
                                  style={{
                                    color: theme.is_dark ? theme.accent : theme.primary,
                                    fontSize: pt(Math.max(13, sizes.detailPt - 0.8)),
                                  }}
                                >
                                  ★ {item.highlight}
                                </div>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })()}

              {/* CARDS LAYOUT */}
              {slide.layout === 'cards' && (() => {
                const isHeroSingle = slide.items.length === 1;
                const isTwoCards = slide.items.length === 2;
                const isSingleRow = slide.items.length <= 3;
                const cols = isSingleRow ? Math.max(1, slide.items.length) : 2;
                const sizes = computeAdaptivePt(
                  slide.items,
                  isHeroSingle ? 25 : isTwoCards ? 21.5 : isSingleRow ? 20 : 17.5,
                  isHeroSingle ? 21.5 : isTwoCards ? 18.5 : isSingleRow ? 17 : 14,
                  isHeroSingle ? 320 : isSingleRow ? 240 : 160,
                  isHeroSingle ? 480 : isSingleRow ? 360 : 260
                );
                const cardRows: SubItem[][] = isSingleRow
                  ? [slide.items]
                  : [slide.items.slice(0, 2), slide.items.slice(2, 4)];

                return (
                  <div className="flex flex-col h-full" style={{ gap: ptFixed(isSingleRow ? 18 : 13) }}>
                    {cardRows.map((rowItems, rowIdx) => {
                      const rowHasHl = rowItems.some((it) => Boolean(it.highlight?.trim()));
                      const hlTexts = rowItems
                        .map((it) => it.highlight?.trim())
                        .filter((x): x is string => Boolean(x));
                      const maxHl = hlTexts.length ? Math.max(...hlTexts.map((t) => t.length)) : 0;
                      const hlFontPt = isHeroSingle
                        ? maxHl > 80
                          ? 16.5
                          : 18
                        : isTwoCards
                        ? maxHl > 68
                          ? 14.5
                          : 15.5
                        : maxHl > 62
                        ? 13.5
                        : 14.2;

                      return (
                        <div
                          key={rowIdx}
                          className="grid flex-1 min-h-0"
                          style={{
                            gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                            gridTemplateRows: rowHasHl ? 'auto 1fr auto' : 'auto 1fr',
                            columnGap: ptFixed(18),
                            rowGap: 0,
                          }}
                        >
                          {rowItems.map((item, cIdx) => {
                            const localIdx = rowIdx * cols + cIdx;
                            const globalItemIdx = slide.chunkOffset + localIdx;
                            const a = animClass(localIdx + 1);
                            const acc = [theme.primary, theme.secondary, theme.accent, theme.primary][
                              localIdx % 4
                            ];
                            return (
                              <div
                                key={localIdx}
                                className={`relative rounded-2xl border overflow-hidden group/card ${a.className}`}
                                style={{
                                  ...a.style,
                                  gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                                  display: 'grid',
                                  gridTemplateRows: 'subgrid',
                                  backgroundColor: theme.card_bg,
                                  borderColor: theme.card_border,
                                  borderTopWidth: ptFixed(isHeroSingle ? 6 : 5),
                                  borderTopColor: acc,
                                  padding: `${ptFixed(isHeroSingle ? 26 : isSingleRow ? 16 : 11)} ${ptFixed(
                                    isHeroSingle ? 34 : isSingleRow ? 20 : 18
                                  )}`,
                                }}
                              >
                                {editable && (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx);
                                    }}
                                    title="Xóa thẻ này"
                                    className="opacity-0 group-hover/card:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                )}
                                {/* ZONE 1: Header */}
                                <div
                                  className="flex items-center border-b"
                                  style={{
                                    gap: ptFixed(isHeroSingle ? 14 : 11),
                                    paddingBottom: ptFixed(isHeroSingle ? 16 : isSingleRow ? 11 : 7),
                                    marginBottom: ptFixed(isHeroSingle ? 20 : isSingleRow ? 12 : 8),
                                    borderColor: theme.card_border,
                                  }}
                                >
                                  <span
                                    className="rounded-full font-extrabold text-white flex-shrink-0 text-center"
                                    style={{
                                      backgroundColor: acc,
                                      fontSize: ptFixed(isHeroSingle ? 15.5 : isSingleRow ? 13 : 11.5),
                                      minWidth: ptFixed(isHeroSingle ? 50 : isSingleRow ? 42 : 38),
                                      padding: `${ptFixed(isHeroSingle ? 5 : isSingleRow ? 4 : 3)} ${ptFixed(
                                        isHeroSingle ? 12 : 8
                                      )}`,
                                    }}
                                  >
                                    {normalizeBadgeLabel(item, localIdx)}
                                  </span>
                                  <h3
                                    className="font-bold leading-snug flex-1"
                                    style={{
                                      color: textColorOverride || theme.text_primary,
                                      fontSize: pt(sizes.titlePt),
                                    }}
                                  >
                                    <InlineEditableText
                                      editable={editable}
                                      value={item.title}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                          ...it,
                                          title: v,
                                        }))
                                      }
                                    />
                                  </h3>
                                </div>

                                {/* ZONE 2: Body */}
                                <div
                                  className="flex flex-col overflow-hidden min-h-0"
                                  style={{
                                    gap: ptFixed(isHeroSingle ? 18 : isSingleRow ? 9 : 5),
                                    justifyContent: isHeroSingle && item.details.length <= 4 ? 'center' : 'flex-start',
                                  }}
                                >
                                  {item.details.map((d, di) => (
                                    <div
                                      key={di}
                                      className="group/det flex items-start leading-snug"
                                      style={{
                                        color: textColorOverride || theme.text_secondary,
                                        fontSize: pt(sizes.detailPt),
                                        gap: ptFixed(8),
                                      }}
                                    >
                                      <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                      <InlineEditableText
                                        editable={editable}
                                        multiline
                                        className="flex-1"
                                        value={d.replace(/^[•\-*\s]+/, '')}
                                        onChange={(v) =>
                                          mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => {
                                            const dets = [...it.details];
                                            dets[di] = v;
                                            return { ...it, details: dets };
                                          })
                                        }
                                      />
                                      {editable && (
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            deleteSubItemDetail(slide.chIdx, slide.secIdx, globalItemIdx, di);
                                          }}
                                          title="Xóa dòng này"
                                          className="opacity-0 group-hover/det:opacity-100 text-red-400 hover:text-red-600 p-0.5 flex-shrink-0 transition-opacity"
                                        >
                                          <X className="w-3 h-3" />
                                        </button>
                                      )}
                                    </div>
                                  ))}
                                  {editable && (
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                          ...it,
                                          details: [...it.details, 'Ý mới...'],
                                        }));
                                      }}
                                      className="opacity-0 group-hover/card:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity mt-1"
                                    >
                                      + Thêm dòng
                                    </button>
                                  )}
                                </div>

                                {/* ZONE 3: Footer Highlight */}
                                {rowHasHl && (
                                  <div className="flex flex-col" style={{ paddingTop: ptFixed(12) }}>
                                    {item.highlight?.trim() ? (
                                      <div
                                        className="rounded-xl border font-bold leading-snug flex items-center flex-1"
                                        style={{
                                          backgroundColor: theme.is_dark
                                            ? theme.content_bg
                                            : theme.badge_bg,
                                          borderColor: theme.is_dark ? theme.accent : theme.card_border,
                                          color: theme.is_dark ? theme.accent : theme.primary,
                                          fontSize: pt(hlFontPt),
                                          padding: `${ptFixed(9)} ${ptFixed(13)}`,
                                        }}
                                      >
                                        <span>
                                          ★{' '}
                                          <InlineEditableText
                                            editable={editable}
                                            multiline
                                            value={item.highlight}
                                            onChange={(v) =>
                                              mutateSubItem(
                                                slide.chIdx,
                                                slide.secIdx,
                                                globalItemIdx,
                                                (it) => ({ ...it, highlight: v || null })
                                              )
                                            }
                                          />
                                        </span>
                                      </div>
                                    ) : (
                                      <div className="flex-1" />
                                    )}
                                  </div>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}

              {/* NUMBERED STEPS LAYOUT (Connected Horizontal Step Flow for 2-3 steps, Hero Card for 1, Symmetric Grid for 4-6) */}
              {slide.layout === 'numbered_steps' && (() => {
                const n = slide.items.length;
                const isHeroStep = n <= 1;
                const isFlowRow = n === 2 || n === 3;
                const cols = isHeroStep ? 1 : isFlowRow ? n : n === 4 ? 2 : 3;
                const accentCycle = [theme.primary, theme.secondary, theme.accent];

                if (isFlowRow) {
                  const sizes = computeAdaptivePt(
                    slide.items,
                    n === 2 ? 21 : 19,
                    n === 2 ? 18 : 16,
                    240,
                    360
                  );
                  const rowHasHl = slide.items.some((it) => Boolean(it.highlight?.trim()));
                  const hlPt = n === 2 ? 15 : 13.8;

                  return (
                    <div className="flex flex-col h-full" style={{ gap: ptFixed(14) }}>
                      {/* Connected Stepper Rail: 01 ──▶ 02 ──▶ 03 */}
                      <div
                        className="relative grid flex-shrink-0 items-center"
                        style={{
                          gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                          columnGap: ptFixed(20),
                        }}
                      >
                        {/* Horizontal progress track */}
                        <div
                          className="absolute left-0 right-0"
                          style={{
                            top: '50%',
                            height: ptFixed(3),
                            background: `linear-gradient(90deg, ${theme.primary}, ${theme.secondary})`,
                            opacity: 0.35,
                            marginLeft: `${50 / n}%`,
                            marginRight: `${50 / n}%`,
                            transform: 'translateY(-50%)',
                          }}
                        />
                        {/* Directional chevrons between nodes */}
                        {Array.from({ length: n - 1 }).map((_, k) => (
                          <div
                            key={`arr-${k}`}
                            className="absolute z-10 flex items-center justify-center rounded-full shadow-xs"
                            style={{
                              left: `${((k + 1) * 100) / n}%`,
                              top: '50%',
                              transform: 'translate(-50%, -50%)',
                              width: ptFixed(24),
                              height: ptFixed(24),
                              backgroundColor: theme.card_bg,
                              border: `1.5px solid ${theme.card_border}`,
                              color: theme.secondary,
                              fontSize: ptFixed(13),
                              fontWeight: 900,
                            }}
                          >
                            →
                          </div>
                        ))}
                        {slide.items.map((item, idx) => {
                          const acc = accentCycle[idx % accentCycle.length];
                          return (
                            <div key={idx} className="relative z-10 flex justify-center">
                              <div
                                className="rounded-full flex items-center justify-center font-extrabold text-white shadow-md"
                                style={{
                                  backgroundColor: acc,
                                  width: ptFixed(44),
                                  height: ptFixed(44),
                                  fontSize: ptFixed(16),
                                  boxShadow: `0 0 0 ${ptFixed(4)} ${theme.is_dark ? 'rgba(255,255,255,0.12)' : 'rgba(255,255,255,0.92)'}`,
                                }}
                              >
                                {normalizeBadgeLabel(item, idx)}
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      {/* Equal-Height Symmetric Step Cards (Subgrid locked) */}
                      <div
                        className="grid flex-1 min-h-0"
                        style={{
                          gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                          gridTemplateRows: rowHasHl ? 'auto 1fr auto' : 'auto 1fr',
                          columnGap: ptFixed(20),
                          rowGap: 0,
                        }}
                      >
                        {slide.items.map((item, idx) => {
                          const globalItemIdx = slide.chunkOffset + idx;
                          const a = animClass(idx + 1);
                          const acc = accentCycle[idx % accentCycle.length];
                          return (
                            <div
                              key={idx}
                              className={`relative group/step rounded-2xl border overflow-hidden shadow-xs ${a.className}`}
                              style={{
                                ...a.style,
                                gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                                display: 'grid',
                                gridTemplateRows: 'subgrid',
                                backgroundColor: theme.card_bg,
                                borderColor: theme.card_border,
                                borderTopWidth: ptFixed(5),
                                borderTopColor: acc,
                                padding: `${ptFixed(16)} ${ptFixed(20)}`,
                              }}
                            >
                              {editable && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx);
                                  }}
                                  title="Xóa bước này"
                                  className="opacity-0 group-hover/step:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                                >
                                  <X className="w-3 h-3" />
                                </button>
                              )}
                              {/* ZONE 1: Stage Title */}
                              <div
                                className="font-extrabold leading-snug border-b"
                                style={{
                                  color: textColorOverride || theme.text_primary,
                                  fontSize: pt(sizes.titlePt),
                                  paddingBottom: ptFixed(10),
                                  marginBottom: ptFixed(12),
                                  borderColor: theme.card_border,
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={item.title}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                      ...it,
                                      title: v,
                                    }))
                                  }
                                />
                              </div>
                              {/* ZONE 2: Vertical Round-Dot Bullets */}
                              <div
                                className="flex flex-col overflow-hidden min-h-0"
                                style={{ gap: ptFixed(10) }}
                              >
                                {item.details.map((d, di) => (
                                  <div
                                    key={di}
                                    className="group/det flex items-start leading-snug"
                                    style={{
                                      color: textColorOverride || theme.text_secondary,
                                      fontSize: pt(sizes.detailPt),
                                      gap: ptFixed(8),
                                    }}
                                  >
                                    <span style={{ color: acc, fontWeight: 700 }}>•</span>
                                    <InlineEditableText
                                      editable={editable}
                                      multiline
                                      className="flex-1"
                                      value={d.replace(/^[•\-*\s]+/, '')}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => {
                                          const dets = [...it.details];
                                          dets[di] = v;
                                          return { ...it, details: dets };
                                        })
                                      }
                                    />
                                    {editable && (
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          deleteSubItemDetail(slide.chIdx, slide.secIdx, globalItemIdx, di);
                                        }}
                                        title="Xóa dòng này"
                                        className="opacity-0 group-hover/det:opacity-100 text-red-400 hover:text-red-600 p-0.5 flex-shrink-0 transition-opacity"
                                      >
                                        <X className="w-3 h-3" />
                                      </button>
                                    )}
                                  </div>
                                ))}
                                {editable && (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                        ...it,
                                        details: [...it.details, 'Ý mới...'],
                                      }));
                                    }}
                                    className="opacity-0 group-hover/step:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity mt-1"
                                  >
                                    + Thêm dòng
                                  </button>
                                )}
                              </div>
                              {/* ZONE 3: Bottom-aligned Highlight Callout */}
                              {rowHasHl && (
                                <div className="flex flex-col" style={{ paddingTop: ptFixed(12) }}>
                                  {item.highlight?.trim() ? (
                                    <div
                                      className="rounded-xl border font-bold leading-snug flex items-center flex-1"
                                      style={{
                                        backgroundColor: theme.is_dark ? theme.content_bg : theme.badge_bg,
                                        borderColor: theme.is_dark ? theme.accent : theme.card_border,
                                        color: theme.is_dark ? theme.accent : theme.primary,
                                        fontSize: pt(hlPt),
                                        padding: `${ptFixed(8)} ${ptFixed(12)}`,
                                      }}
                                    >
                                      <span>
                                        ★{' '}
                                        <InlineEditableText
                                          editable={editable}
                                          multiline
                                          value={item.highlight}
                                          onChange={(v) =>
                                            mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                              ...it,
                                              highlight: v || null,
                                            }))
                                          }
                                        />
                                      </span>
                                    </div>
                                  ) : (
                                    <div className="flex-1" />
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                }

                // Hero Single Step (n === 1) or Symmetric Process Grid (n === 4..6)
                const sizes = computeAdaptivePt(
                  slide.items,
                  isHeroStep ? 25 : n === 4 ? 17.5 : 15.5,
                  isHeroStep ? 21 : n === 4 ? 14.5 : 13.5,
                  isHeroStep ? 340 : 180,
                  isHeroStep ? 520 : 280
                );
                const hlPt = isHeroStep ? 17.5 : 12.5;
                return (
                  <div
                    className="grid h-full"
                    style={{
                      gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))`,
                      gap: ptFixed(isHeroStep ? 18 : 14),
                    }}
                  >
                    {slide.items.map((item, idx) => {
                      const globalItemIdx = slide.chunkOffset + idx;
                      const a = animClass(idx + 1);
                      const acc = accentCycle[idx % accentCycle.length];
                      return (
                        <div
                          key={idx}
                          className={`relative group/step rounded-2xl border flex flex-col overflow-hidden shadow-xs ${a.className}`}
                          style={{
                            ...a.style,
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                            borderTopWidth: ptFixed(isHeroStep ? 6 : 5),
                            borderTopColor: acc,
                            padding: `${ptFixed(isHeroStep ? 26 : 13)} ${ptFixed(isHeroStep ? 34 : 18)}`,
                            gap: ptFixed(isHeroStep ? 18 : 8),
                          }}
                        >
                          {editable && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx);
                              }}
                              title="Xóa bước này"
                              className="opacity-0 group-hover/step:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          )}
                          <div
                            className="flex items-center border-b"
                            style={{
                              gap: ptFixed(isHeroStep ? 14 : 10),
                              paddingBottom: ptFixed(isHeroStep ? 14 : 7),
                              borderColor: theme.card_border,
                            }}
                          >
                            <span
                              className="rounded-full flex items-center justify-center font-extrabold text-white flex-shrink-0"
                              style={{
                                backgroundColor: acc,
                                width: ptFixed(isHeroStep ? 46 : 32),
                                height: ptFixed(isHeroStep ? 46 : 32),
                                fontSize: ptFixed(isHeroStep ? 16 : 12.5),
                              }}
                            >
                              {normalizeBadgeLabel(item, idx)}
                            </span>
                            <div
                              className="font-bold leading-snug flex-1 min-w-0"
                              style={{
                                color: textColorOverride || theme.text_primary,
                                fontSize: pt(sizes.titlePt),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={item.title}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                    ...it,
                                    title: v,
                                  }))
                                }
                              />
                            </div>
                          </div>
                          <div
                            className="flex flex-col flex-1 overflow-hidden min-h-0"
                            style={{
                              gap: ptFixed(isHeroStep ? 14 : 5),
                              justifyContent: isHeroStep && item.details.length <= 4 ? 'center' : 'flex-start',
                            }}
                          >
                            {item.details.map((d, di) => (
                              <div
                                key={di}
                                className="group/det flex items-start leading-snug"
                                style={{
                                  color: textColorOverride || theme.text_secondary,
                                  fontSize: pt(sizes.detailPt),
                                  gap: ptFixed(8),
                                }}
                              >
                                <span style={{ color: acc, fontWeight: 700 }}>•</span>
                                <InlineEditableText
                                  editable={editable}
                                  multiline
                                  className="flex-1"
                                  value={d.replace(/^[•\-*\s]+/, '')}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => {
                                      const dets = [...it.details];
                                      dets[di] = v;
                                      return { ...it, details: dets };
                                    })
                                  }
                                />
                                {editable && (
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      deleteSubItemDetail(slide.chIdx, slide.secIdx, globalItemIdx, di);
                                    }}
                                    title="Xóa dòng này"
                                    className="opacity-0 group-hover/det:opacity-100 text-red-400 hover:text-red-600 p-0.5 flex-shrink-0 transition-opacity"
                                  >
                                    <X className="w-3 h-3" />
                                  </button>
                                )}
                              </div>
                            ))}
                            {editable && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                    ...it,
                                    details: [...it.details, 'Ý mới...'],
                                  }));
                                }}
                                className="opacity-0 group-hover/step:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity"
                              >
                                + Thêm dòng
                              </button>
                            )}
                          </div>
                          {item.highlight?.trim() && (
                            <div
                              className="rounded-xl border font-bold leading-snug"
                              style={{
                                backgroundColor: theme.is_dark ? theme.content_bg : theme.badge_bg,
                                borderColor: theme.is_dark ? theme.accent : theme.card_border,
                                color: theme.is_dark ? theme.accent : theme.primary,
                                fontSize: pt(hlPt),
                                padding: `${ptFixed(isHeroStep ? 10 : 5)} ${ptFixed(isHeroStep ? 16 : 10)}`,
                              }}
                            >
                              ★{' '}
                              <InlineEditableText
                                editable={editable}
                                multiline
                                value={item.highlight}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                    ...it,
                                    highlight: v || null,
                                  }))
                                }
                              />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}

              {/* COMPARISON LAYOUT */}
              {slide.layout === 'comparison' && (() => {
                const pair = slide.items.slice(0, 2);
                const isSingleCmp = pair.length <= 1;
                const sizes = computeAdaptivePt(
                  pair,
                  isSingleCmp ? 24 : 20,
                  isSingleCmp ? 21 : 17.5,
                  isSingleCmp ? 320 : 240,
                  isSingleCmp ? 480 : 360
                );
                const rowHasHl = pair.some((it) => Boolean(it.highlight?.trim()));
                const cmpHlPt = isSingleCmp ? 17.5 : 14.5;
                return (
                  <div
                    className="grid h-full"
                    style={{
                      gridTemplateColumns: `repeat(${Math.max(1, pair.length)}, minmax(0, 1fr))`,
                      gridTemplateRows: rowHasHl ? 'auto 1fr auto' : 'auto 1fr',
                      columnGap: ptFixed(24),
                      rowGap: 0,
                    }}
                  >
                    {pair.map((item, idx) => {
                      const globalItemIdx = slide.chunkOffset + idx;
                      const a = animClass(idx + 1);
                      const hColor = idx === 0 ? theme.primary : theme.secondary;
                      return (
                        <div
                          key={idx}
                          className={`relative group/cmp rounded-2xl border overflow-hidden ${a.className}`}
                          style={{
                            ...a.style,
                            gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                            display: 'grid',
                            gridTemplateRows: 'subgrid',
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                          }}
                        >
                          {editable && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx);
                              }}
                              title="Xóa cột so sánh này"
                              className="opacity-0 group-hover/cmp:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          )}
                          <div
                            className="text-white font-bold leading-snug flex items-center"
                            style={{
                              backgroundColor: hColor,
                              fontSize: pt(sizes.titlePt),
                              padding: `${ptFixed(isSingleCmp ? 18 : 14)} ${ptFixed(isSingleCmp ? 30 : 22)}`,
                              gap: ptFixed(10),
                            }}
                          >
                            <span className="flex-shrink-0">{normalizeBadgeLabel(item, idx)}</span>
                            <span className="opacity-75 flex-shrink-0">•</span>
                            <InlineEditableText
                              editable={editable}
                              className="flex-1"
                              value={item.title}
                              onChange={(v) =>
                                mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                  ...it,
                                  title: v,
                                }))
                              }
                            />
                          </div>
                          <div
                            className="flex flex-col overflow-hidden min-h-0"
                            style={{
                              padding: `${ptFixed(isSingleCmp ? 26 : 20)} ${ptFixed(isSingleCmp ? 32 : 24)} ${
                                rowHasHl ? ptFixed(10) : ptFixed(22)
                              }`,
                              gap: ptFixed(isSingleCmp ? 18 : 12),
                              justifyContent: isSingleCmp && item.details.length <= 4 ? 'center' : 'flex-start',
                            }}
                          >
                            {(item.details.length ? item.details : [item.title]).map((d, di) => (
                              <div
                                key={di}
                                className="flex items-start leading-relaxed"
                                style={{
                                  color: textColorOverride || theme.text_primary,
                                  fontSize: pt(sizes.detailPt),
                                  gap: ptFixed(12),
                                }}
                              >
                                <span style={{ color: hColor, fontSize: pt(sizes.detailPt - 2) }}>•</span>
                                <InlineEditableText
                                  editable={editable}
                                  multiline
                                  className="flex-1"
                                  value={d.replace(/^[•\-*\s]+/, '')}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => {
                                      const dets = [...it.details];
                                      dets[di] = v;
                                      return { ...it, details: dets };
                                    })
                                  }
                                />
                              </div>
                            ))}
                          </div>
                          {rowHasHl && (
                            <div
                              className="flex flex-col"
                              style={{
                                padding: `${ptFixed(8)} ${ptFixed(isSingleCmp ? 30 : 22)} ${ptFixed(
                                  isSingleCmp ? 22 : 18
                                )}`,
                              }}
                            >
                              {item.highlight?.trim() ? (
                                <div
                                  className="rounded-xl border font-bold leading-snug flex items-center flex-1"
                                  style={{
                                    backgroundColor: theme.is_dark
                                      ? theme.content_bg
                                      : theme.badge_bg,
                                    borderColor: theme.is_dark ? theme.accent : theme.card_border,
                                    color: theme.is_dark ? theme.accent : theme.primary,
                                    fontSize: pt(cmpHlPt),
                                    padding: `${ptFixed(isSingleCmp ? 12 : 9)} ${ptFixed(isSingleCmp ? 18 : 13)}`,
                                  }}
                                >
                                  <span>
                                    ★{' '}
                                    <InlineEditableText
                                      editable={editable}
                                      multiline
                                      value={item.highlight}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                          ...it,
                                          highlight: v || null,
                                        }))
                                      }
                                    />
                                  </span>
                                </div>
                              ) : (
                                <div className="flex-1" />
                              )}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}

              {/* TWO COLUMNS LAYOUT */}
              {slide.layout === 'two_columns' && (() => {
                const mid = Math.ceil(slide.items.length / 2);
                const columns = [
                  slide.items.slice(0, mid).map((it, i) => ({ it, gIdx: slide.chunkOffset + i })),
                  slide.items.slice(mid).map((it, i) => ({ it, gIdx: slide.chunkOffset + mid + i })),
                ];
                const nonEmpty = columns.filter((c) => c.length > 0);
                const bothSingle = nonEmpty.every((c) => c.length === 1);
                const isHeroSingleCol = nonEmpty.length === 1 && bothSingle;
                const maxColItems = Math.max(...nonEmpty.map((c) => c.length), 1);

                const sizes = computeAdaptivePt(
                  slide.items,
                  isHeroSingleCol ? 25 : bothSingle ? 21.5 : maxColItems === 2 ? 18.5 : 16,
                  isHeroSingleCol ? 21.5 : bothSingle ? 18 : maxColItems === 2 ? 15.5 : 13.8,
                  isHeroSingleCol ? 320 : 240,
                  isHeroSingleCol ? 480 : 380,
                  bothSingle
                );

                if (bothSingle) {
                  const rowHasHl = nonEmpty.some((c) => Boolean(c[0].it.highlight?.trim()));
                  const colHlPt = isHeroSingleCol ? 17.5 : 14.5;
                  return (
                    <div
                      className="grid h-full"
                      style={{
                        gridTemplateColumns: `repeat(${Math.max(1, nonEmpty.length)}, minmax(0, 1fr))`,
                        gridTemplateRows: rowHasHl ? 'auto 1fr auto' : 'auto 1fr',
                        columnGap: ptFixed(22),
                        rowGap: 0,
                      }}
                    >
                      {nonEmpty.map((col, cIdx) => {
                        const { it: item, gIdx } = col[0];
                        const a = animClass(cIdx + 1);
                        const colAccent = cIdx === 0 ? theme.primary : theme.secondary;

                        return (
                          <div
                            key={cIdx}
                            className={`relative rounded-2xl border overflow-hidden group/col ${a.className}`}
                            style={{
                              ...a.style,
                              gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              backgroundColor: theme.card_bg,
                              borderColor: theme.card_border,
                              padding: `${ptFixed(isHeroSingleCol ? 26 : 20)} ${ptFixed(isHeroSingleCol ? 34 : 26)} ${ptFixed(isHeroSingleCol ? 26 : 20)} ${ptFixed(isHeroSingleCol ? 38 : 30)}`,
                            }}
                          >
                            <div
                              className="pointer-events-none absolute left-0 top-0 bottom-0"
                              style={{ width: ptFixed(5), backgroundColor: colAccent }}
                            />
                            {editable && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  deleteSubItem(slide.chIdx, slide.secIdx, gIdx);
                                }}
                                title="Xóa cột này"
                                className="opacity-0 group-hover/col:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            )}
                            <div
                              className="flex items-center border-b"
                              style={{
                                gap: ptFixed(isHeroSingleCol ? 14 : 12),
                                paddingBottom: ptFixed(isHeroSingleCol ? 16 : 12),
                                marginBottom: ptFixed(isHeroSingleCol ? 20 : 14),
                                borderColor: theme.card_border,
                              }}
                            >
                              <span
                                className="rounded-full font-extrabold text-white flex-shrink-0 text-center"
                                style={{
                                  backgroundColor: colAccent,
                                  fontSize: ptFixed(isHeroSingleCol ? 15.5 : 13.5),
                                  minWidth: ptFixed(isHeroSingleCol ? 50 : 44),
                                  padding: `${ptFixed(isHeroSingleCol ? 5 : 4)} ${ptFixed(isHeroSingleCol ? 12 : 9)}`,
                                }}
                              >
                                {normalizeBadgeLabel(item, cIdx)}
                              </span>
                              <h3
                                className="font-bold leading-snug flex-1"
                                style={{
                                  color: textColorOverride || theme.text_primary,
                                  fontSize: pt(sizes.titlePt),
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={item.title}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                      ...x,
                                      title: v,
                                    }))
                                  }
                                />
                              </h3>
                            </div>

                            <div
                              className="flex flex-col overflow-hidden min-h-0"
                              style={{
                                gap: ptFixed(isHeroSingleCol ? 18 : 11),
                                justifyContent: isHeroSingleCol && item.details.length <= 4 ? 'center' : 'flex-start',
                              }}
                            >
                              {item.details.map((d, di) => (
                                <div
                                  key={di}
                                  className="group/det flex items-start leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_secondary,
                                    fontSize: pt(sizes.detailPt),
                                    gap: ptFixed(10),
                                  }}
                                >
                                  <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                  <InlineEditableText
                                    editable={editable}
                                    multiline
                                    className="flex-1"
                                    value={d.replace(/^[•\-*\s]+/, '')}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => {
                                        const dets = [...x.details];
                                        dets[di] = v;
                                        return { ...x, details: dets };
                                      })
                                    }
                                  />
                                  {editable && (
                                    <button
                                      type="button"
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        deleteSubItemDetail(slide.chIdx, slide.secIdx, gIdx, di);
                                      }}
                                      title="Xóa dòng này"
                                      className="opacity-0 group-hover/det:opacity-100 text-red-400 hover:text-red-600 p-0.5 flex-shrink-0 transition-opacity"
                                    >
                                      <X className="w-3 h-3" />
                                    </button>
                                  )}
                                </div>
                              ))}
                              {editable && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                      ...x,
                                      details: [...x.details, 'Ý mới...'],
                                    }));
                                  }}
                                  className="opacity-0 group-hover/col:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity mt-1"
                                >
                                  + Thêm dòng
                                </button>
                              )}
                            </div>

                            {rowHasHl && (
                              <div className="flex flex-col" style={{ paddingTop: ptFixed(14) }}>
                                {item.highlight?.trim() ? (
                                  <div
                                    className="rounded-xl border font-bold leading-snug flex items-center flex-1"
                                    style={{
                                      backgroundColor: theme.is_dark
                                        ? theme.content_bg
                                        : theme.badge_bg,
                                      borderColor: theme.is_dark ? theme.accent : theme.card_border,
                                      color: theme.is_dark ? theme.accent : theme.primary,
                                      fontSize: pt(colHlPt),
                                      padding: `${ptFixed(isHeroSingleCol ? 12 : 9)} ${ptFixed(isHeroSingleCol ? 18 : 13)}`,
                                    }}
                                  >
                                    <span>
                                      ★{' '}
                                      <InlineEditableText
                                        editable={editable}
                                        multiline
                                        value={item.highlight}
                                        onChange={(v) =>
                                          mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                            ...x,
                                            highlight: v || null,
                                          }))
                                        }
                                      />
                                    </span>
                                  </div>
                                ) : (
                                  <div className="flex-1" />
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  );
                }

                return (
                  <div
                    className={`grid h-full ${nonEmpty.length === 1 ? 'grid-cols-1' : 'grid-cols-2'}`}
                    style={{ gap: ptFixed(22) }}
                  >
                    {nonEmpty.map((col, cIdx) => {
                      const a = animClass(cIdx + 1);
                      const colAccent = cIdx === 0 ? theme.primary : theme.secondary;

                      return (
                        <div
                          key={cIdx}
                          className={`relative rounded-2xl border flex flex-col overflow-hidden ${a.className}`}
                          style={{
                            ...a.style,
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                            padding: `${ptFixed(20)} ${ptFixed(26)} ${ptFixed(20)} ${ptFixed(30)}`,
                          }}
                        >
                          <div
                            className="pointer-events-none absolute left-0 top-0 bottom-0"
                            style={{ width: ptFixed(5), backgroundColor: colAccent }}
                          />
                          <div
                            className="flex flex-col flex-1 overflow-hidden"
                            style={{ gap: ptFixed(14) }}
                          >
                            {col.map(({ it: item, gIdx }, iIdx) => (
                              <div
                                key={iIdx}
                                style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(6) }}
                              >
                                <div
                                  className="font-bold leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_primary,
                                    fontSize: pt(sizes.titlePt),
                                  }}
                                >
                                  {item.label && (
                                    <span
                                      style={{
                                        color: theme.is_dark ? theme.accent : theme.primary,
                                        marginRight: ptFixed(8),
                                      }}
                                    >
                                      {item.label}
                                    </span>
                                  )}
                                  <InlineEditableText
                                    editable={editable}
                                    value={item.title}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                        ...x,
                                        title: v,
                                      }))
                                    }
                                  />
                                </div>
                                {item.details.map((d, di) => (
                                  <div
                                    key={di}
                                    className="flex items-start leading-snug"
                                    style={{
                                      color: textColorOverride || theme.text_secondary,
                                      fontSize: pt(sizes.detailPt),
                                      gap: ptFixed(9),
                                      paddingLeft: ptFixed(4),
                                    }}
                                  >
                                    <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                    <InlineEditableText
                                      editable={editable}
                                      multiline
                                      className="flex-1"
                                      value={d.replace(/^[•\-*\s]+/, '')}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => {
                                          const dets = [...x.details];
                                          dets[di] = v;
                                          return { ...x, details: dets };
                                        })
                                      }
                                    />
                                  </div>
                                ))}
                                {item.highlight && (
                                  <div
                                    className="font-bold italic leading-snug"
                                    style={{
                                      color: theme.is_dark ? theme.accent : theme.secondary,
                                      fontSize: pt(sizes.highlightPt),
                                      paddingLeft: ptFixed(4),
                                      marginTop: ptFixed(4),
                                    }}
                                  >
                                    ★{' '}
                                    <InlineEditableText
                                      editable={editable}
                                      value={item.highlight}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                          ...x,
                                          highlight: v || null,
                                        }))
                                      }
                                    />
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                );
              })()}

              {/* HIGHLIGHT LAYOUT */}
              {slide.layout === 'highlight' && (() => {
                const pair = slide.items.slice(0, 2);
                const isSingleHl = pair.length <= 1;
                const sizes = computeAdaptivePt(
                  pair,
                  isSingleHl ? 24 : 20,
                  isSingleHl ? 20.5 : 16.5,
                  isSingleHl ? 300 : 230,
                  isSingleHl ? 460 : 380
                );
                const spotlight =
                  slide.items.find((i) => i.highlight)?.highlight ||
                  slide.summary ||
                  slide.items[0]?.title ||
                  'Nội dung trọng tâm';
                return (
                  <div className="flex flex-col h-full" style={{ gap: ptFixed(18) }}>
                    <div
                      className={`rounded-2xl border-2 flex items-center flex-shrink-0 ${animClass(1).className}`}
                      style={{
                        ...animClass(1).style,
                        backgroundColor: theme.is_dark ? theme.card_bg : theme.primary,
                        borderColor: theme.accent,
                        color: theme.is_dark ? theme.accent : '#FFFFFF',
                        padding: `${ptFixed(16)} ${ptFixed(24)}`,
                      }}
                    >
                      <p
                        className="font-bold leading-snug"
                        style={{ fontSize: pt(spotlight.length < 90 ? 18.5 : 16) }}
                      >
                        ★ TRỌNG TÂM: {spotlight}
                      </p>
                    </div>
                    <div
                      className="grid flex-1 min-h-0"
                      style={{
                        gridTemplateColumns: `repeat(${Math.max(1, pair.length)}, minmax(0, 1fr))`,
                        gridTemplateRows: 'auto 1fr',
                        columnGap: ptFixed(20),
                        rowGap: 0,
                      }}
                    >
                      {pair.map((item, idx) => {
                        const gIdx = slide.chunkOffset + idx;
                        const a = animClass(idx + 2);
                        return (
                          <div
                            key={idx}
                            className={`relative group/hlcard rounded-2xl border overflow-hidden ${a.className}`}
                            style={{
                              ...a.style,
                              gridRow: '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              backgroundColor: theme.card_bg,
                              borderColor: theme.card_border,
                              padding: `${ptFixed(18)} ${ptFixed(24)}`,
                            }}
                          >
                            {editable && (
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  deleteSubItem(slide.chIdx, slide.secIdx, gIdx);
                                }}
                                title="Xóa thẻ này"
                                className="opacity-0 group-hover/hlcard:opacity-100 absolute top-2 right-2 z-20 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                              >
                                <X className="w-3 h-3" />
                              </button>
                            )}
                            <div
                              className="font-bold leading-snug border-b flex items-center"
                              style={{
                                color: textColorOverride || theme.text_primary,
                                fontSize: pt(sizes.titlePt),
                                paddingBottom: ptFixed(10),
                                marginBottom: ptFixed(10),
                                borderColor: theme.card_border,
                              }}
                            >
                              <span
                                style={{
                                  color: theme.is_dark ? theme.accent : theme.primary,
                                  marginRight: ptFixed(8),
                                }}
                              >
                                {normalizeBadgeLabel(item, idx)}.
                              </span>
                              <InlineEditableText
                                editable={editable}
                                value={item.title}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                    ...x,
                                    title: v,
                                  }))
                                }
                              />
                            </div>
                            <div
                              className="flex flex-col overflow-hidden min-h-0"
                              style={{ gap: ptFixed(8) }}
                            >
                              {item.details.map((d, di) => (
                                <div
                                  key={di}
                                  className="flex items-start leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_secondary,
                                    fontSize: pt(sizes.detailPt),
                                    gap: ptFixed(9),
                                  }}
                                >
                                  <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                                  <InlineEditableText
                                    editable={editable}
                                    multiline
                                    className="flex-1"
                                    value={d.replace(/^[•\-*\s]+/, '')}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => {
                                        const dets = [...x.details];
                                        dets[di] = v;
                                        return { ...x, details: dets };
                                      })
                                    }
                                  />
                                </div>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })()}

              {/* BULLETS LAYOUT */}
              {(slide.layout === 'bullets' || slide.layout === 'auto') && (() => {
                const few = slide.items.length <= 2;
                const sizes = computeAdaptivePt(
                  slide.items,
                  few ? 22 : slide.items.length === 3 ? 19.5 : 17,
                  few ? 18.5 : slide.items.length === 3 ? 16.5 : 14.8,
                  230,
                  380,
                  false
                );
                return (
                  <div
                    className={`rounded-2xl border h-full flex flex-col ${
                      few ? 'justify-center' : ''
                    } overflow-hidden ${animClass(1).className}`}
                    style={{
                      ...animClass(1).style,
                      backgroundColor: theme.card_bg,
                      borderColor: theme.card_border,
                      padding: `${ptFixed(22)} ${ptFixed(30)}`,
                      gap: ptFixed(16),
                    }}
                  >
                    {slide.items.map((item, idx) => {
                      const gIdx = slide.chunkOffset + idx;
                      return (
                        <div
                          key={idx}
                          className="relative group/bitem"
                          style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(7) }}
                        >
                          {editable && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                deleteSubItem(slide.chIdx, slide.secIdx, gIdx);
                              }}
                              title="Xóa nhóm ý này"
                              className="opacity-0 group-hover/bitem:opacity-100 absolute -top-1 right-0 w-5 h-5 rounded-full bg-red-500 hover:bg-red-600 text-white shadow flex items-center justify-center transition-opacity"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          )}
                          <div
                            className="font-bold leading-snug"
                            style={{
                              color: textColorOverride || theme.text_primary,
                              fontSize: pt(sizes.titlePt),
                            }}
                          >
                            {item.label && (
                              <span
                                style={{
                                  color: theme.is_dark ? theme.accent : theme.primary,
                                  marginRight: ptFixed(8),
                                }}
                              >
                                {item.label}
                              </span>
                            )}
                            <InlineEditableText
                              editable={editable}
                              value={item.title}
                              onChange={(v) =>
                                mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                  ...x,
                                  title: v,
                                }))
                              }
                            />
                          </div>
                          {item.details.map((d, di) => (
                            <div
                              key={di}
                              className="flex items-start leading-snug"
                              style={{
                                color: textColorOverride || theme.text_secondary,
                                fontSize: pt(sizes.detailPt),
                                gap: ptFixed(10),
                                paddingLeft: ptFixed(14),
                              }}
                            >
                              <span style={{ color: theme.secondary, fontWeight: 700 }}>•</span>
                              <InlineEditableText
                                editable={editable}
                                multiline
                                className="flex-1"
                                value={d.replace(/^[•\-*\s]+/, '')}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => {
                                    const dets = [...x.details];
                                    dets[di] = v;
                                    return { ...x, details: dets };
                                  })
                                }
                              />
                            </div>
                          ))}
                          {item.highlight && (
                            <div
                              className="font-bold italic"
                              style={{
                                color: theme.is_dark ? theme.accent : theme.secondary,
                                fontSize: pt(sizes.highlightPt),
                                paddingLeft: ptFixed(14),
                              }}
                            >
                              ★{' '}
                              <InlineEditableText
                                editable={editable}
                                value={item.highlight}
                                onChange={(v) =>
                                  mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (x) => ({
                                    ...x,
                                    highlight: v || null,
                                  }))
                                }
                              />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })()}
            </div>
          </div>
        )}

        {/* CLOSING SLIDE */}
        {slide.kind === 'closing' && (
          <div
            className="flex-1 flex flex-col items-center justify-center text-center"
            style={{ padding: ptFixed(48), gap: ptFixed(20) }}
          >
            {!isHidden('closing_title') && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa lời cảm ơn"
                onDelete={() => hideSlideBlock(slide.id, 'closing_title')}
                {...blockDragProps('closing_title')}
              >
                <h2
                  {...animClass(0)}
                  className="font-extrabold tracking-wide"
                  style={{ color: textColorOverride || coverTextColor, fontSize: pt(44) }}
                >
                  <InlineEditableText
                    editable={editable}
                    value={customTexts.closing_title ?? 'CẢM ƠN ĐÃ LẮNG NGHE!'}
                    onChange={(v) => setSlideCustomText(slide.id, 'closing_title', v)}
                  />
                </h2>
              </EditableSlideBlock>
            )}
            {!isHidden('closing_divider') && (
              <EditableSlideBlock
                editable={editable}
                inline
                deleteTitle="Xóa thanh gạch ngang"
                onDelete={() => hideSlideBlock(slide.id, 'closing_divider')}
                {...blockDragProps('closing_divider')}
                style={{ padding: `${ptFixed(4)} 0` }}
              >
                <div
                  {...animClass(1)}
                  className="rounded-full"
                  style={{ backgroundColor: theme.accent, height: ptFixed(6), width: ptFixed(140) }}
                />
              </EditableSlideBlock>
            )}
            {!isHidden('closing_subtitle') && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa tên bài giảng"
                onDelete={() => hideSlideBlock(slide.id, 'closing_subtitle')}
                {...blockDragProps('closing_subtitle')}
              >
                <div
                  {...animClass(1)}
                  className="font-bold"
                  style={{ color: textColorOverride || coverMutedColor, fontSize: pt(22) }}
                >
                  <InlineEditableText
                    editable={editable}
                    value={customTexts.closing_subtitle ?? slide.title}
                    onChange={(v) => setSlideCustomText(slide.id, 'closing_subtitle', v)}
                  />
                </div>
              </EditableSlideBlock>
            )}
            {!isHidden('closing_meta') && (slide.meta || editable) && (
              <EditableSlideBlock
                editable={editable}
                deleteTitle="Xóa dòng thông tin cuối"
                onDelete={() => hideSlideBlock(slide.id, 'closing_meta')}
                {...blockDragProps('closing_meta')}
              >
                <div {...animClass(2)} style={{ color: coverMutedColor, fontSize: pt(15.5) }}>
                  <InlineEditableText
                    editable={editable}
                    placeholder="Thêm thông tin liên hệ / Q&A..."
                    value={customTexts.closing_meta ?? slide.meta}
                    onChange={(v) => setSlideCustomText(slide.id, 'closing_meta', v)}
                  />
                </div>
              </EditableSlideBlock>
            )}
          </div>
        )}

        {/* FREEFORM DRAGGABLE & RESIZABLE OVERLAY LAYER */}
        <OverlayCanvasLayer
          elements={ov.elements || []}
          selectedId={editable ? selectedElId : null}
          editable={editable}
          fontFamily={sFont}
          onSelect={setSelectedElId}
          onChangeElement={updateOverlayElement}
          onDeleteElement={deleteOverlayElement}
          onDuplicateElement={duplicateOverlayElement}
        />

        {/* FOOTER & PROGRESS BAR */}
        {(slide.kind === 'content' || slide.kind === 'toc') && (
          <>
            <div
              className="absolute flex items-center justify-between pointer-events-none"
              style={{
                bottom: ptFixed(11),
                left: ptFixed(46),
                right: ptFixed(46),
                fontSize: ptFixed(11),
              }}
            >
              <span className="truncate max-w-[70%]" style={{ color: contentSubColor }}>
                {plan.title || 'Giáo Án Số Hóa AI'}
              </span>
              <span className="font-bold" style={{ color: contentOnDarkSolid ? '#F8FAFC' : theme.primary }}>
                {String(slideNumber).padStart(2, '0')} / {String(slides.length).padStart(2, '0')}
              </span>
            </div>
            <div
              className="absolute bottom-0 left-0 right-0 bg-black/10 pointer-events-none"
              style={{ height: ptFixed(5.5) }}
            >
              <div
                className="h-full transition-all duration-300"
                style={{ width: `${progressPct}%`, backgroundColor: theme.accent }}
              />
            </div>
          </>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      <input
        ref={imgInputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={handleInsertImageFile}
      />

      {/* TOP POWERPOINT RIBBON TOOLBAR */}
      <div className="bg-white rounded-2xl px-3.5 py-2.5 border border-slate-200 shadow-sm flex flex-wrap items-center justify-between gap-2.5">
        {/* Group 1: Undo/Redo + Mode Switch */}
        <div className="flex items-center space-x-1.5">
          <button
            type="button"
            onClick={onUndo}
            disabled={!canUndo}
            title="Hoàn tác (Ctrl+Z)"
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 disabled:opacity-30"
          >
            <Undo2 className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={onRedo}
            disabled={!canRedo}
            title="Làm lại (Ctrl+Y)"
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 disabled:opacity-30"
          >
            <Redo2 className="w-4 h-4" />
          </button>

          <div className="h-5 w-px bg-slate-200 mx-1" />

          <div className="flex items-center bg-slate-100 p-0.5 rounded-lg">
            <button
              type="button"
              onClick={() => setEditMode(true)}
              className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold transition-all ${
                editMode ? 'bg-white text-blue-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Chỉnh sửa</span>
            </button>
            <button
              type="button"
              onClick={replayAnimations}
              className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded-md text-[11px] font-bold transition-all ${
                !editMode ? 'bg-white text-indigo-700 shadow-xs' : 'text-slate-600'
              }`}
            >
              <Eye className="w-3.5 h-3.5" />
              <span>Xem hiệu ứng</span>
            </button>
          </div>
        </div>

        {/* Group 2: Insert Freeform Elements */}
        <div className="flex flex-wrap items-center gap-1">
          <span className="text-[10px] font-bold text-slate-400 uppercase mr-0.5 hidden xl:inline">
            Chèn:
          </span>
          <button
            type="button"
            onClick={() => addOverlayElement('text')}
            className="inline-flex items-center space-x-1 px-2 py-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 hover:border-blue-300 text-[11px] font-semibold text-slate-700"
            title="Chèn hộp văn bản kéo thả tự do"
          >
            <Type className="w-3.5 h-3.5 text-blue-600" />
            <span>Chữ</span>
          </button>
          <button
            type="button"
            onClick={() => imgInputRef.current?.click()}
            className="inline-flex items-center space-x-1 px-2 py-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 hover:border-blue-300 text-[11px] font-semibold text-slate-700"
            title="Chèn ảnh minh họa từ máy"
          >
            <ImagePlus className="w-3.5 h-3.5 text-emerald-600" />
            <span>Ảnh</span>
          </button>
          <button
            type="button"
            onClick={() => addOverlayElement('rect')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn hình chữ nhật / khung nhấn"
          >
            <Square className="w-3.5 h-3.5 text-indigo-600" />
          </button>
          <button
            type="button"
            onClick={() => addOverlayElement('circle')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn hình tròn / huy hiệu"
          >
            <Circle className="w-3.5 h-3.5 text-amber-600" />
          </button>
          <button
            type="button"
            onClick={() => addOverlayElement('arrow')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn mũi tên chỉ dẫn"
          >
            <ArrowRight className="w-3.5 h-3.5 text-blue-600" />
          </button>
          <button
            type="button"
            onClick={() => addOverlayElement('callout')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn hộp chú thích"
          >
            <MessageSquare className="w-3.5 h-3.5 text-orange-500" />
          </button>
        </div>

        {/* Group 3: Font & Text Formatting for Current Slide */}
        <div className="flex flex-wrap items-center gap-1">
          <select
            value={activeFont}
            onChange={(e) =>
              updateSlideOverride(currentSlide.id, { font_family: e.target.value })
            }
            className="px-2 py-1 rounded-lg border border-slate-200 text-[11px] font-semibold text-slate-700 bg-white outline-none focus:border-blue-500"
            title="Font chữ cho slide hiện tại"
          >
            {FONT_OPTIONS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.value}
              </option>
            ))}
          </select>

          <div className="flex items-center border border-slate-200 rounded-lg overflow-hidden">
            <button
              type="button"
              onClick={() =>
                updateSlideOverride(currentSlide.id, {
                  font_scale: Math.max(0.75, Math.round((fontScale - 0.08) * 100) / 100),
                })
              }
              className="px-2 py-1 text-[11px] font-bold text-slate-600 hover:bg-slate-100"
              title="Thu nhỏ cỡ chữ slide"
            >
              A-
            </button>
            <span className="px-1.5 text-[10px] font-bold text-slate-500 border-x border-slate-200">
              {Math.round(fontScale * 100)}%
            </span>
            <button
              type="button"
              onClick={() =>
                updateSlideOverride(currentSlide.id, {
                  font_scale: Math.min(1.35, Math.round((fontScale + 0.08) * 100) / 100),
                })
              }
              className="px-2 py-1 text-[11px] font-bold text-slate-600 hover:bg-slate-100"
              title="Phóng to cỡ chữ slide"
            >
              A+
            </button>
          </div>

          <button
            type="button"
            onClick={() => updateSlideOverride(currentSlide.id, { bold: !currentOverride.bold })}
            className={`p-1.5 rounded-lg border ${
              currentOverride.bold
                ? 'bg-slate-900 text-white border-slate-900'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
            title="In đậm toàn slide"
          >
            <Bold className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() => updateSlideOverride(currentSlide.id, { italic: !currentOverride.italic })}
            className={`p-1.5 rounded-lg border ${
              currentOverride.italic
                ? 'bg-slate-900 text-white border-slate-900'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
            title="In nghiêng toàn slide"
          >
            <Italic className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            onClick={() =>
              updateSlideOverride(currentSlide.id, { underline: !currentOverride.underline })
            }
            className={`p-1.5 rounded-lg border ${
              currentOverride.underline
                ? 'bg-slate-900 text-white border-slate-900'
                : 'border-slate-200 text-slate-600 hover:bg-slate-50'
            }`}
            title="Gạch chân"
          >
            <Underline className="w-3.5 h-3.5" />
          </button>

          {(['left', 'center', 'right'] as TextAlignType[]).map((al) => (
            <button
              key={al}
              type="button"
              onClick={() => updateSlideOverride(currentSlide.id, { text_align: al })}
              className={`p-1.5 rounded-lg border ${
                currentOverride.text_align === al
                  ? 'bg-blue-600 text-white border-blue-600'
                  : 'border-slate-200 text-slate-600 hover:bg-slate-50'
              }`}
              title={`Căn ${al}`}
            >
              {al === 'left' && <AlignLeft className="w-3.5 h-3.5" />}
              {al === 'center' && <AlignCenter className="w-3.5 h-3.5" />}
              {al === 'right' && <AlignRight className="w-3.5 h-3.5" />}
            </button>
          ))}

          <RgbColorPickerButton
            showActiveDot
            value={currentOverride.text_color || activeTheme.text_primary}
            onChange={(hex) => updateSlideOverride(currentSlide.id, { text_color: hex })}
            title="Đổi màu chữ toàn slide (RGB)"
          />
        </div>

        {/* Group 4: Replay & Fullscreen Present */}
        <div className="flex items-center space-x-1.5">
          <button
            type="button"
            onClick={replayAnimations}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700"
            title="Phát lại hiệu ứng slide này"
          >
            <RotateCcw className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={() => {
              setEditMode(false);
              setSelectedElId(null);
              setIsFullscreen(true);
            }}
            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold shadow-xs"
          >
            <Maximize2 className="w-3.5 h-3.5" />
            <span>Trình chiếu</span>
          </button>
        </div>
      </div>

      {/* 3-PANE POWERPOINT STUDIO WORKSPACE */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* LEFT PANE: SLIDE DECK MANAGER */}
        <div className="xl:col-span-2 bg-white rounded-2xl border border-slate-200 shadow-sm p-3 space-y-2.5 xl:sticky xl:top-20">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-extrabold text-slate-700 uppercase tracking-wider">
              Slides ({slides.length})
            </span>
            <button
              type="button"
              onClick={addSlideAfterCurrent}
              className="inline-flex items-center space-x-1 px-2 py-1 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 font-bold text-[11px]"
              title="Thêm slide nội dung mới"
            >
              <Plus className="w-3 h-3" />
              <span>Thêm</span>
            </button>
          </div>

          <div className="flex xl:flex-col gap-2 overflow-x-auto xl:overflow-y-auto xl:max-h-[580px] pr-0.5">
            {slides.map((s, idx) => {
              const active = idx === safeIdx;
              const label =
                s.kind === 'cover'
                  ? 'Trang bìa'
                  : s.kind === 'toc'
                  ? 'Mục lục'
                  : s.kind === 'divider'
                  ? s.chapterLabel
                  : s.kind === 'closing'
                  ? 'Cảm ơn'
                  : s.title;

              return (
                <div
                  key={s.id}
                  data-slide-thumb={s.id}
                  onClick={() => setCurrentIdx(idx)}
                  className={`flex-shrink-0 w-40 xl:w-full rounded-xl border-2 p-2 cursor-pointer transition-all group ${
                    active
                      ? 'border-blue-600 bg-blue-50/70 shadow-xs'
                      : 'border-slate-200 hover:border-slate-300 bg-slate-50/50'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span
                      className={`text-[10px] font-extrabold ${
                        active ? 'text-blue-700' : 'text-slate-500'
                      }`}
                    >
                      #{idx + 1}
                    </span>
                    <div
                      className="flex items-center space-x-0.5 opacity-80 xl:opacity-0 group-hover:opacity-100 transition-opacity"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {(s.kind === 'content' || s.kind === 'divider') && (
                        <>
                          <button
                            type="button"
                            onClick={() => moveSlide(s, -1)}
                            className="p-0.5 rounded hover:bg-white text-slate-500"
                            title="Đưa lên"
                          >
                            <ArrowUp className="w-3 h-3" />
                          </button>
                          <button
                            type="button"
                            onClick={() => moveSlide(s, 1)}
                            className="p-0.5 rounded hover:bg-white text-slate-500"
                            title="Đưa xuống"
                          >
                            <ArrowDown className="w-3 h-3" />
                          </button>
                        </>
                      )}
                      {s.kind === 'content' && (
                        <button
                          type="button"
                          onClick={() => duplicateSlide(s)}
                          className="p-0.5 rounded hover:bg-white text-blue-600"
                          title="Nhân bản slide"
                        >
                          <Copy className="w-3 h-3" />
                        </button>
                      )}
                      {s.kind !== 'cover' && (
                        <button
                          type="button"
                          onClick={() => deleteSlide(s)}
                          className="p-0.5 rounded hover:bg-white text-red-500"
                          title="Xóa slide"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="text-[11px] font-semibold text-slate-800 line-clamp-2 leading-tight">
                    {label}
                  </div>
                  {s.kind === 'content' && s.isDataPlaceholder && (
                    <div className="mt-1">
                      <span className="inline-block px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[9px] font-extrabold uppercase tracking-wide">
                        ★ Mẫu số liệu
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* CENTER PANE: INTERACTIVE 16:9 STAGE + SPEAKER NOTES */}
        <div className="xl:col-span-7 space-y-3">
          {/* Status Hint + Prev/Next */}
          <div className="flex items-center justify-between px-1 text-[11px] text-slate-500">
            <div>
              {editMode ? (
                <span>
                  <strong className="text-blue-700">Chế độ Sửa:</strong> Nhấp trực tiếp lên chữ để sửa • Kéo thả mọi khối • Phím <kbd className="px-1 bg-white border rounded">↑</kbd> <kbd className="px-1 bg-white border rounded">↓</kbd> <kbd className="px-1 bg-white border rounded">←</kbd> <kbd className="px-1 bg-white border rounded">→</kbd> chuyển slide
                </span>
              ) : isClickMode ? (
                <span className="inline-flex items-center text-blue-600 font-semibold">
                  <MousePointerClick className="w-3.5 h-3.5 mr-1" />
                  Bấm vào slide hoặc phím → để hiện ý tiếp theo ({Math.min(revealedSteps, totalSteps)}/{totalSteps})
                </span>
              ) : (
                <span>Đang xem trước hiệu ứng • Phím ← / → để chuyển slide</span>
              )}
            </div>

            <div className="flex items-center space-x-1.5 flex-shrink-0">
              {editMode &&
                currentSlide.kind === 'content' &&
                !['chart', 'table', 'stats_kpi'].includes(currentSlide.layout) &&
                (plan.chapters[currentSlide.chIdx]?.sections[currentSlide.secIdx]?.items?.length || 0) >= 2 && (
                  <button
                    type="button"
                    onClick={() => splitSectionIntoSlides(currentSlide)}
                    title="Tách từng ý nhỏ trong mục này thành các slide riêng biệt (VD: II.1, II.2, II.3)"
                    className="inline-flex items-center space-x-1 px-2 py-1 rounded-lg bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 text-indigo-700 font-bold text-[11px] transition-colors mr-1"
                  >
                    <Layers className="w-3 h-3" />
                    <span>Tách mỗi ý 1 slide</span>
                  </button>
                )}
              <button
                type="button"
                onClick={goPrev}
                disabled={safeIdx === 0}
                title="Slide trước (Phím ←)"
                className="p-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 disabled:opacity-30"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span className="text-xs font-bold text-slate-700 px-1.5 min-w-[54px] text-center">
                {safeIdx + 1} / {slides.length}
              </span>
              <button
                type="button"
                onClick={goNext}
                disabled={
                  safeIdx === slides.length - 1 && (!isClickMode || revealedSteps >= totalSteps)
                }
                title="Slide tiếp theo (Phím →)"
                className="p-1 rounded-lg bg-white border border-slate-200 hover:bg-slate-50 disabled:opacity-30"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* 16:9 Stage */}
          <div className="bg-slate-900/95 rounded-2xl p-3 sm:p-4 shadow-lg">
            <div className="aspect-[16/9] w-full rounded-xl overflow-hidden shadow-2xl ring-1 ring-white/10">
              {renderSlideCanvas(currentSlide, safeIdx + 1, true)}
            </div>
          </div>

          {/* PowerPoint Speaker Notes Bar */}
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-3 space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-xs font-bold text-slate-700 flex items-center space-x-1.5">
                <StickyNote className="w-3.5 h-3.5 text-amber-500" />
                <span>Ghi chú thuyết trình (Speaker Notes — xuất vào Notes của PowerPoint)</span>
              </label>
              {(currentOverride.speaker_notes ||
                (currentSlide.kind === 'content' && currentSlide.speakerNotes)) && (
                <span className="text-[10px] font-semibold text-emerald-600">
                  {currentOverride.speaker_notes ? 'Đã lưu' : 'Gợi ý từ AI'}
                </span>
              )}
            </div>
            <textarea
              rows={2}
              value={
                currentOverride.speaker_notes ??
                (currentSlide.kind === 'content' ? currentSlide.speakerNotes || '' : '')
              }
              onChange={(e) =>
                updateSlideOverride(currentSlide.id, { speaker_notes: e.target.value })
              }
              placeholder="Ghi lời thoại, ý nhấn mạnh hoặc ví dụ nói thêm khi thuyết trình slide này..."
              className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-700 outline-none focus:border-blue-400 resize-y"
            />
          </div>
        </div>

        {/* RIGHT PANE: POWERPOINT INSPECTOR */}
        <div className="xl:col-span-3 xl:sticky xl:top-20 xl:max-h-[calc(100vh-110px)] xl:overflow-y-auto pr-0.5">
          <SlideInspector
            slideId={currentSlide.id}
            slideKind={currentSlide.kind}
            currentLayout={currentSlide.kind === 'content' ? currentSlide.layout : undefined}
            section={
              currentSlide.kind === 'content'
                ? plan.chapters[currentSlide.chIdx]?.sections[currentSlide.secIdx]
                : undefined
            }
            globalStyle={plan.style}
            override={currentOverride}
            selectedElement={selectedElement}
            onUpdateOverride={(patch) => updateSlideOverride(currentSlide.id, patch)}
            onResetOverride={resetCurrentOverride}
            onApplyBackgroundToAll={applyBackgroundToAll}
            onClearCustomBackground={clearCustomBackground}
            onApplyEffectsToAll={applyEffectsToAll}
            onUpdateSection={
              currentSlide.kind === 'content'
                ? (updater) => mutateSection(currentSlide.chIdx, currentSlide.secIdx, updater)
                : undefined
            }
            onChangeLayout={
              currentSlide.kind === 'content'
                ? (layout) =>
                    mutateSection(currentSlide.chIdx, currentSlide.secIdx, (s) => {
                      const next: SectionItem = { ...s, layout };
                      if (
                        layout === 'chart' &&
                        (!next.chart_data || !next.chart_data.categories?.length)
                      ) {
                        next.chart_data = {
                          chart_type: 'bar',
                          title: next.header || 'Biểu đồ minh họa',
                          unit: '%',
                          categories: ['Nhóm A', 'Nhóm B', 'Nhóm C', 'Nhóm D'],
                          series: [{ name: 'Tỷ lệ (%)', values: [35, 58, 72, 85] }],
                          source_note: 'Số liệu minh họa — nhấp bảng bên phải để chỉnh sửa',
                        };
                      }
                      if (
                        layout === 'table' &&
                        (!next.table_data || !next.table_data.headers?.length)
                      ) {
                        next.table_data = {
                          headers: ['Tiêu chí', 'Đặc điểm chính', 'Ghi chú'],
                          rows: (next.items.length
                            ? next.items.slice(0, 4).map((it) => [
                                it.title,
                                it.details[0] || '...',
                                it.highlight || it.details[1] || '—',
                              ])
                            : [
                                ['Tiêu chí 1', 'Mô tả ngắn gọn', 'Ghi chú'],
                                ['Tiêu chí 2', 'Mô tả ngắn gọn', 'Ghi chú'],
                              ]),
                          caption: 'Bảng tổng hợp — nhấp vào từng ô trên slide để chỉnh sửa',
                        };
                      }
                      if (
                        layout === 'stats_kpi' &&
                        (!next.kpi_metrics || !next.kpi_metrics.length)
                      ) {
                        next.kpi_metrics = [
                          { value: '75%', label: 'Chỉ số thứ nhất', description: 'Nhấp để chỉnh sửa nội dung', trend: '+12%' },
                          { value: '2.4x', label: 'Chỉ số thứ hai', description: 'Nhấp để chỉnh sửa nội dung', trend: 'Tăng trưởng' },
                          { value: '90%', label: 'Chỉ số thứ ba', description: 'Nhấp để chỉnh sửa nội dung', trend: 'Mục tiêu' },
                        ];
                      }
                      return next;
                    })
                : undefined
            }
            onAddContentItem={
              currentSlide.kind === 'content'
                ? () =>
                    mutateSection(currentSlide.chIdx, currentSlide.secIdx, (s) => ({
                      ...s,
                      items: [
                        ...s.items,
                        {
                          label: `${s.items.length + 1}.`,
                          title: 'Ý chính mới',
                          details: ['Chi tiết giải thích...'],
                          highlight: null,
                        },
                      ],
                    }))
                : undefined
            }
            onUpdateElement={updateOverlayElement}
            onDeleteElement={deleteOverlayElement}
            onDuplicateElement={duplicateOverlayElement}
            onDeselectElement={() => setSelectedElId(null)}
          />
        </div>
      </div>

      {/* FULLSCREEN SLIDESHOW MODAL */}
      {isFullscreen && (
        <div className="fixed inset-0 z-[100] bg-black flex flex-col items-center justify-center p-4 sm:p-8">
          <div className="w-full max-w-6xl aspect-[16/9] rounded-xl overflow-hidden shadow-2xl">
            {renderSlideCanvas(currentSlide, safeIdx + 1, false)}
          </div>

          <div className="mt-4 flex items-center space-x-3 bg-slate-900/90 border border-slate-700 px-4 py-2 rounded-full text-white text-xs">
            <button
              type="button"
              onClick={goPrev}
              disabled={safeIdx === 0}
              className="p-1.5 rounded-full hover:bg-slate-800 disabled:opacity-30"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="font-bold px-2">
              Slide {safeIdx + 1} / {slides.length}
            </span>
            <button
              type="button"
              onClick={goNext}
              disabled={
                safeIdx === slides.length - 1 && (!isClickMode || revealedSteps >= totalSteps)
              }
              className="p-1.5 rounded-full hover:bg-slate-800 disabled:opacity-30"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
            <span className="text-slate-400 hidden sm:inline">
              • Phím ↑ / ↓ / ← / → / Space để chuyển • ESC để thoát
            </span>
            <button
              type="button"
              onClick={() => setIsFullscreen(false)}
              className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-full bg-slate-800 hover:bg-slate-700 font-semibold"
            >
              <Minimize2 className="w-3.5 h-3.5" />
              <span>Thoát</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
