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
  Minus,
  MousePointerClick,
  Plus,
  Redo2,
  RotateCcw,
  Square,
  StickyNote,
  Tag,
  Trash2,
  Type,
  Underline,
  Undo2,
  X,
} from 'lucide-react';
import {
  BlockOffset,
  ChartData,
  DesignStyle,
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
import { EditableSlideBlock, SnapGuideState } from './EditableSlideBlock';
import { InlineEditableText } from './InlineEditableText';
import { OverlayCanvasLayer } from './OverlayCanvasLayer';
import { RgbColorPickerButton } from './RgbColorPickerButton';
import { SlideChartVisual } from './SlideChartVisual';
import { SelectedSlideBlock, SlideInspector } from './SlideInspector';
import {
  buildDeleteIndexMap,
  buildInsertIndexMap,
  buildSwapIndexMap,
  remapOverridesOnChapterChange,
  remapOverridesOnSectionChange,
} from '../utils/slideOverrides';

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
      tocPageIdx: number;
      tocPageCount: number;
      chapters: {
        origChIdx: number;
        label: string;
        title: string;
        totalSectionsCount: number;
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
      extraSectionsCount: number;
    }
  | {
      id: string;
      kind: 'content';
      chIdx: number;
      secIdx: number;
      chunkIdx: number;
      chunkOffset: number;
      rowOffset?: number;
      kpiOffset?: number;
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

const chunkTablePages = (
  td: TableData,
  maxRows = 7
): { tableData: TableData; rowOffset: number }[] => {
  const rows = td.rows || [];
  if (rows.length <= maxRows) return [{ tableData: td, rowOffset: 0 }];
  const pages: { tableData: TableData; rowOffset: number }[] = [];
  for (let start = 0; start < rows.length; start += maxRows) {
    const isLast = start + maxRows >= rows.length;
    pages.push({
      rowOffset: start,
      tableData: {
        headers: td.headers,
        rows: rows.slice(start, start + maxRows),
        caption: isLast ? td.caption : null,
      },
    });
  }
  return pages;
};

const chunkKpiPages = (
  metrics: KpiMetric[],
  maxPerSlide = 4
): { kpiMetrics: KpiMetric[]; kpiOffset: number }[] => {
  if (!metrics.length) return [{ kpiMetrics: [], kpiOffset: 0 }];
  if (metrics.length <= maxPerSlide) return [{ kpiMetrics: metrics, kpiOffset: 0 }];
  const nPages = Math.ceil(metrics.length / maxPerSlide);
  const base = Math.floor(metrics.length / nPages);
  const rem = metrics.length % nPages;
  const out: { kpiMetrics: KpiMetric[]; kpiOffset: number }[] = [];
  let cursor = 0;
  for (let p = 0; p < nPages; p++) {
    const sz = base + (p < rem ? 1 : 0);
    out.push({ kpiMetrics: metrics.slice(cursor, cursor + sz), kpiOffset: cursor });
    cursor += sz;
  }
  return out;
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
    const tocPageCount = Math.ceil(chapters.length / 6);
    for (let tp = 0; tp < tocPageCount; tp++) {
      const slice = chapters.slice(tp * 6, (tp + 1) * 6);
      slides.push({
        id: tp === 0 ? 'toc' : `toc-${tp}`,
        kind: 'toc',
        tocPageIdx: tp,
        tocPageCount,
        chapters: slice.map((ch, i) => {
          const origChIdx = tp * 6 + i;
          return {
            origChIdx,
            label: ch.chapter_number || `Phần ${origChIdx + 1}`,
            title: ch.title,
            totalSectionsCount: ch.sections.length,
            sections: ch.sections.slice(0, 9).map((s, sIdx) => ({
              num: cleanSectionNumbering(s.numbering, sIdx),
              title: (s.header || '').trim(),
            })),
          };
        }),
      });
    }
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
        sections: ch.sections.slice(0, 10).map(formatSectionTitle),
        extraSectionsCount: Math.max(0, ch.sections.length - 10),
      });
    }

    ch.sections.forEach((sec, secIdx) => {
      const resolved = resolveLayout(sec);
      const baseTitle = formatSectionTitle(sec);

      if (resolved === 'table' && sec.table_data && sec.table_data.headers?.length) {
        const tblPages = chunkTablePages(sec.table_data, 7);
        tblPages.forEach((tp, chunkIdx) => {
          slides.push({
            id: `sec-${chIdx}-${secIdx}-${chunkIdx}`,
            kind: 'content',
            chIdx,
            secIdx,
            chunkIdx,
            chunkOffset: 0,
            rowOffset: tp.rowOffset,
            chapterBadge: `${chLabel} • ${truncateWords(ch.title, 34)}`,
            numbering: cleanSectionNumbering(sec.numbering),
            rawHeader: sec.header,
            title:
              tblPages.length > 1
                ? `${baseTitle} (${chunkIdx + 1}/${tblPages.length})`
                : baseTitle,
            summary: chunkIdx === 0 ? sec.summary : null,
            layout: resolved,
            items: sec.items || [],
            chartData: sec.chart_data,
            tableData: tp.tableData,
            kpiMetrics: sec.kpi_metrics,
            isDataPlaceholder: Boolean(sec.is_data_placeholder),
            researchSuggestion: sec.research_suggestion,
            speakerNotes: chunkIdx === 0 ? sec.speaker_notes : null,
          });
        });
        return;
      }

      if (resolved === 'stats_kpi' && sec.kpi_metrics && sec.kpi_metrics.length > 0) {
        const kpiPages = chunkKpiPages(sec.kpi_metrics, 4);
        kpiPages.forEach((kp, chunkIdx) => {
          slides.push({
            id: `sec-${chIdx}-${secIdx}-${chunkIdx}`,
            kind: 'content',
            chIdx,
            secIdx,
            chunkIdx,
            chunkOffset: 0,
            kpiOffset: kp.kpiOffset,
            chapterBadge: `${chLabel} • ${truncateWords(ch.title, 34)}`,
            numbering: cleanSectionNumbering(sec.numbering),
            rawHeader: sec.header,
            title:
              kpiPages.length > 1
                ? `${baseTitle} (${chunkIdx + 1}/${kpiPages.length})`
                : baseTitle,
            summary: chunkIdx === 0 ? sec.summary : null,
            layout: resolved,
            items: sec.items || [],
            chartData: sec.chart_data,
            tableData: sec.table_data,
            kpiMetrics: kp.kpiMetrics,
            isDataPlaceholder: Boolean(sec.is_data_placeholder),
            researchSuggestion: sec.research_suggestion,
            speakerNotes: chunkIdx === 0 ? sec.speaker_notes : null,
          });
        });
        return;
      }

      const chunks = chunkItems(sec.items || [], resolved);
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
  const [selectedBlock, setSelectedBlock] = useState<SelectedSlideBlock | null>(null);
  const [snapGuides, setSnapGuides] = useState<SnapGuideState | null>(null);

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
  const activeDesignStyle: DesignStyle = plan.style?.design_style || 'modern_bento';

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
    setSelectedBlock(null);
    setSnapGuides(null);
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
    setSelectedBlock(null);
    setSnapGuides(null);
    setAnimKey((k) => k + 1);
    setRevealedSteps(
      activeAnimation !== 'none' &&
        plan.style.animation_trigger === 'on_click' &&
        (currentSlide.kind === 'content' || currentSlide.kind === 'toc')
        ? 1
        : 99
    );
  };

  // Global keyboard shortcuts (Arrows nudge selected component OR switch slides, Undo/Redo, Delete, ESC)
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

      // Keyboard arrow nudging when an overlay element or built-in block is selected in Edit Mode
      const isArrow =
        e.key === 'ArrowRight' ||
        e.key === 'ArrowLeft' ||
        e.key === 'ArrowUp' ||
        e.key === 'ArrowDown';

      if (editMode && !isFullscreen && isArrow && (selectedElId || selectedBlock)) {
        const step = e.shiftKey ? 2 : e.altKey ? 0.2 : 0.5;
        const dX = e.key === 'ArrowRight' ? step : e.key === 'ArrowLeft' ? -step : 0;
        const dY = e.key === 'ArrowDown' ? step : e.key === 'ArrowUp' ? -step : 0;
        e.preventDefault();

        if (selectedElId) {
          const el = (currentOverride.elements || []).find((it) => it.id === selectedElId);
          if (el && !el.locked) {
            updateOverlayElement(el.id, {
              x: Math.round(Math.max(0, Math.min(100 - el.w, el.x + dX)) * 10) / 10,
              y: Math.round(Math.max(0, Math.min(100 - el.h, el.y + dY)) * 10) / 10,
            });
          }
          return;
        }

        if (selectedBlock) {
          const cur = currentOverride.block_offsets?.[selectedBlock.key] || { dx: 0, dy: 0 };
          if (!cur.locked) {
            patchSlideBlockOffset(currentSlide.id, selectedBlock.key, {
              dx: Math.round(Math.max(-92, Math.min(92, (cur.dx || 0) + dX)) * 10) / 10,
              dy: Math.round(Math.max(-92, Math.min(92, (cur.dy || 0) + dY)) * 10) / 10,
            });
          }
          return;
        }
      }

      if ((e.key === 'Delete' || e.key === 'Backspace') && editMode && !isFullscreen) {
        if (selectedElId) {
          e.preventDefault();
          deleteOverlayElement(selectedElId);
          return;
        }
        if (selectedBlock) {
          e.preventDefault();
          hideSlideBlock(currentSlide.id, selectedBlock.key);
          setSelectedBlock(null);
          return;
        }
      }

      if (e.key === 'Escape') {
        if (isFullscreen) setIsFullscreen(false);
        else if (selectedElId) setSelectedElId(null);
        else if (selectedBlock) setSelectedBlock(null);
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

  const setSlideBlockOffset = (slideId: string, blockKey: string, offset: BlockOffset) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    updateSlideOverride(slideId, {
      block_offsets: { ...(prev.block_offsets || {}), [blockKey]: offset },
    });
  };

  const patchSlideBlockOffset = (
    slideId: string,
    blockKey: string,
    patch: Partial<BlockOffset>
  ) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    const cur = prev.block_offsets?.[blockKey] || { dx: 0, dy: 0 };
    updateSlideOverride(slideId, {
      block_offsets: {
        ...(prev.block_offsets || {}),
        [blockKey]: { ...cur, ...patch },
      },
    });
  };

  const resetSingleBlockOffset = (slideId: string, blockKey: string) => {
    const prev = plan.slide_overrides?.[slideId] || {};
    const nextMap = { ...(prev.block_offsets || {}) };
    delete nextMap[blockKey];
    updateSlideOverride(slideId, { block_offsets: nextMap });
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
      line: {
        x: 30,
        y: 50,
        w: 40,
        h: 1.5,
        text: '',
        fill_color: activeTheme.accent,
        border_color: activeTheme.accent,
        border_width: 2.5,
      },
      badge: {
        x: 68,
        y: 12,
        w: 20,
        h: 7,
        text: '★ NỔI BẬT',
        fill_color: activeTheme.accent,
        border_color: 'none',
        text_color: isLightHex(activeTheme.accent) ? '#0F172A' : '#FFFFFF',
        font_size: 13,
        bold: true,
        align: 'center',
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
    setSelectedBlock(null);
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
    const oldLen = ch.sections.length;
    ch.sections.splice(insertPos, 0, newSec);
    nextChapters[targetChIdx] = ch;
    const nextOverrides = remapOverridesOnSectionChange(
      plan.slide_overrides,
      targetChIdx,
      buildInsertIndexMap(oldLen, insertPos, 1)
    );
    onPlanChange({ ...plan, chapters: nextChapters, slide_overrides: nextOverrides });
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
    const delta = splitSections.length - 1;
    const map = new Map<number, number>();
    for (let i = 0; i < ch.sections.length; i++) {
      if (i <= slide.secIdx) map.set(i, i);
      else map.set(i, i + delta);
    }
    const nextChapters = [...plan.chapters];
    const secs = [...ch.sections];
    secs.splice(slide.secIdx, 1, ...splitSections);
    nextChapters[slide.chIdx] = { ...ch, sections: secs };
    const nextOverrides = remapOverridesOnSectionChange(plan.slide_overrides, slide.chIdx, map);
    onPlanChange({ ...plan, chapters: nextChapters, slide_overrides: nextOverrides });
  };

  const duplicateSlide = (slide: SlideModel) => {
    if (slide.kind !== 'content') return;
    const ch = plan.chapters[slide.chIdx];
    const orig = ch.sections[slide.secIdx];
    const cloned: SectionItem = JSON.parse(JSON.stringify(orig));
    cloned.header = `${orig.header} (Bản sao)`;
    const insertAt = slide.secIdx + 1;
    const nextOverrides = remapOverridesOnSectionChange(
      plan.slide_overrides,
      slide.chIdx,
      buildInsertIndexMap(ch.sections.length, insertAt, 1)
    );
    const srcOv = plan.slide_overrides?.[slide.id];
    if (srcOv) {
      nextOverrides[`sec-${slide.chIdx}-${insertAt}-0`] = JSON.parse(JSON.stringify(srcOv));
    }
    const nextChapters = [...plan.chapters];
    const secs = [...ch.sections];
    secs.splice(insertAt, 0, cloned);
    nextChapters[slide.chIdx] = { ...ch, sections: secs };
    onPlanChange({ ...plan, chapters: nextChapters, slide_overrides: nextOverrides });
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
      const ch = plan.chapters[slide.chIdx];
      const nextOverrides = remapOverridesOnSectionChange(
        plan.slide_overrides,
        slide.chIdx,
        buildDeleteIndexMap(ch.sections.length, slide.secIdx)
      );
      const nextChapters = [...plan.chapters];
      nextChapters[slide.chIdx] = {
        ...ch,
        sections: ch.sections.filter((_, i) => i !== slide.secIdx),
      };
      onPlanChange({ ...plan, chapters: nextChapters, slide_overrides: nextOverrides });
      setCurrentIdx(Math.max(0, safeIdx - 1));
    } else if (slide.kind === 'divider') {
      const nextOverrides = remapOverridesOnChapterChange(
        plan.slide_overrides,
        buildDeleteIndexMap(plan.chapters.length, slide.chIdx)
      );
      onPlanChange({
        ...plan,
        chapters: plan.chapters.filter((_, i) => i !== slide.chIdx),
        slide_overrides: nextOverrides,
      });
      setCurrentIdx(Math.max(0, safeIdx - 1));
    }
  };

  const moveSlide = (slide: SlideModel, dir: -1 | 1) => {
    if (slide.kind === 'content') {
      const ch = plan.chapters[slide.chIdx];
      const target = slide.secIdx + dir;
      if (target < 0 || target >= ch.sections.length) return;
      const nextOverrides = remapOverridesOnSectionChange(
        plan.slide_overrides,
        slide.chIdx,
        buildSwapIndexMap(ch.sections.length, slide.secIdx, target)
      );
      const nextChapters = [...plan.chapters];
      const secs = [...ch.sections];
      const [moved] = secs.splice(slide.secIdx, 1);
      secs.splice(target, 0, moved);
      nextChapters[slide.chIdx] = { ...ch, sections: secs };
      onPlanChange({ ...plan, chapters: nextChapters, slide_overrides: nextOverrides });
      setCurrentIdx(Math.max(0, Math.min(slides.length - 1, safeIdx + dir)));
    } else if (slide.kind === 'divider') {
      const target = slide.chIdx + dir;
      if (target < 0 || target >= plan.chapters.length) return;
      const nextOverrides = remapOverridesOnChapterChange(
        plan.slide_overrides,
        buildSwapIndexMap(plan.chapters.length, slide.chIdx, target)
      );
      const chs = [...plan.chapters];
      const [moved] = chs.splice(slide.chIdx, 1);
      chs.splice(target, 0, moved);
      onPlanChange({ ...plan, chapters: chs, slide_overrides: nextOverrides });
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
    const titleColorOverride = ov.title_color || textColorOverride;
    const progressPct = Math.round((slideNumber / Math.max(1, slides.length)) * 100);
    const editable = isEditCanvas && editMode;
    const hiddenSet = new Set(ov.hidden_blocks || []);
    const isHidden = (key: string) => hiddenSet.has(key);
    const customTexts = ov.custom_texts || {};
    const blockOffsets = ov.block_offsets || {};
    const blkOffset = (key: string): BlockOffset | undefined => blockOffsets[key];
    const blkBg = (key: string, fallback: string): string => blkOffset(key)?.bg_color || fallback;
    const blkBorder = (key: string, fallback: string): string =>
      blkOffset(key)?.border_color || fallback;
    const blkAccent = (key: string, fallback: string): string =>
      blkOffset(key)?.accent_color || fallback;
    const blkText = (key: string, fallback: string): string =>
      blkOffset(key)?.text_color || textColorOverride || fallback;
    const ptBlk = (sizePt: number, key: string): string =>
      pt(sizePt * (blkOffset(key)?.font_scale || 1));

    // Unified Modern Design System helpers (1:1 synced with backend PPTX engine — ZERO curved border-top horns!)
    const ds: DesignStyle = activeDesignStyle;
    const isMinimal = ds === 'editorial_minimal';
    const isSwiss = ds === 'bold_swiss';
    const isBento = ds === 'modern_bento';

    const getCardStyle = (
      cardBg: string,
      cardBorder: string,
      hasCustomBg = false
    ): { radiusClass: string; surfaceStyle: React.CSSProperties } => {
      if (isMinimal) {
        return {
          radiusClass: 'rounded-none',
          surfaceStyle: {
            backgroundColor: hasCustomBg ? cardBg : 'transparent',
            borderWidth: hasCustomBg ? '1px' : '0px',
            borderStyle: 'solid',
            borderColor: cardBorder,
            boxShadow: 'none',
          },
        };
      }
      if (isSwiss) {
        return {
          radiusClass: 'rounded-lg',
          surfaceStyle: {
            backgroundColor: cardBg,
            borderWidth: '1.5px',
            borderStyle: 'solid',
            borderColor: cardBorder,
            boxShadow: theme.is_dark
              ? '0 8px 20px -10px rgba(0,0,0,0.45)'
              : '0 6px 18px -10px rgba(15,23,42,0.14)',
          },
        };
      }
      if (isBento) {
        return {
          radiusClass: 'rounded-2xl',
          surfaceStyle: {
            backgroundColor: cardBg,
            borderWidth: '1px',
            borderStyle: 'solid',
            borderColor: cardBorder,
            boxShadow: theme.is_dark
              ? '0 12px 28px -12px rgba(0,0,0,0.52)'
              : '0 10px 26px -12px rgba(15,23,42,0.14), 0 2px 6px -2px rgba(15,23,42,0.05)',
          },
        };
      }
      return {
        radiusClass: 'rounded-2xl',
        surfaceStyle: {
          backgroundColor: cardBg,
          borderWidth: '1px',
          borderStyle: 'solid',
          borderColor: cardBorder,
          boxShadow: '0 2px 8px -4px rgba(15,23,42,0.08)',
        },
      };
    };

    const renderTopAccent = (acc: string) => {
      if (isBento) {
        return (
          <div
            className="pointer-events-none absolute rounded-full"
            style={{
              top: ptFixed(10),
              left: ptFixed(18),
              width: ptFixed(38),
              height: ptFixed(4.5),
              backgroundColor: acc,
            }}
          />
        );
      }
      if (isMinimal) {
        return (
          <div
            className="pointer-events-none absolute top-0 left-0 right-0"
            style={{ height: ptFixed(3), backgroundColor: acc }}
          />
        );
      }
      if (isSwiss) {
        return (
          <div
            className="pointer-events-none absolute top-0 left-0 right-0 rounded-t-[6px]"
            style={{ height: ptFixed(7), backgroundColor: acc }}
          />
        );
      }
      // classic_card: crisp inset accent stripe (zero corner curvature horns!)
      return (
        <div
          className="pointer-events-none absolute rounded-b-full"
          style={{
            top: 0,
            left: ptFixed(16),
            right: ptFixed(16),
            height: ptFixed(4.5),
            backgroundColor: acc,
          }}
        />
      );
    };

    const renderWatermark = (label: string, acc: string, sizePt = 36) => {
      if (!isBento) return null;
      return (
        <div
          className="pointer-events-none select-none absolute font-black leading-none tracking-tighter"
          style={{
            top: ptFixed(7),
            right: ptFixed(14),
            fontSize: ptFixed(sizePt),
            color: acc,
            opacity: theme.is_dark ? 0.12 : 0.075,
          }}
        >
          {label}
        </div>
      );
    };

    const blockDragProps = (key: string, label?: string, supportsCardStyle = false) => ({
      blockKey: key,
      blockLabel: label,
      selected: editable && selectedBlock?.key === key,
      onSelect: () => {
        setSelectedElId(null);
        setSelectedBlock({ key, label: label || key, supportsCardStyle });
      },
      offset: blockOffsets[key],
      onMoveOffset: (next: BlockOffset) => setSlideBlockOffset(slide.id, key, next),
      onResetOffset: () => resetSingleBlockOffset(slide.id, key),
      onSnapGuidesChange: setSnapGuides,
    });

    return (
      <div
        key={`${slide.id}-${animKey}`}
        data-slide-canvas="true"
        onClick={() => {
          if (editable) {
            setSelectedElId(null);
            setSelectedBlock(null);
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
                  {...blockDragProps('cover_badge', 'Nhãn môn học')}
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
                  {...blockDragProps('cover_title', 'Tiêu đề chính')}
                >
                  <h1
                    {...animClass(1)}
                    className="font-extrabold leading-tight tracking-tight"
                    style={{
                      color: blkOffset('cover_title')?.text_color || titleColorOverride || coverTextColor,
                      fontSize: ptBlk(slide.title.length <= 34 ? 46 : 38, 'cover_title'),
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
                  {...blockDragProps('cover_divider', 'Thanh gạch ngang')}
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
                  {...blockDragProps('cover_subtitle', 'Phụ đề bài giảng')}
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
                  {...blockDragProps('cover_teacher', 'Người trình bày')}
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
                  {...blockDragProps('cover_stats', 'Thống kê tổng quan')}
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
                    {...blockDragProps('toc_badge', 'Nhãn Tổng quan')}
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
                    {...blockDragProps('toc_title', 'Tiêu đề Mục lục')}
                  >
                    <h2
                      className="font-extrabold leading-tight"
                      style={{
                        color: blkOffset('toc_title')?.text_color || titleColorOverride || contentHeadingColor,
                        fontSize: ptBlk(27, 'toc_title'),
                        marginTop: ptFixed(5),
                      }}
                    >
                      <InlineEditableText
                        editable={editable}
                        value={
                          customTexts.toc_title ??
                          (slide.tocPageCount > 1
                            ? `Mục Lục Nội Dung Bài Giảng (${slide.tocPageIdx + 1}/${slide.tocPageCount})`
                            : 'Mục Lục Nội Dung Bài Giảng')
                        }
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
                      const bKey = `toc_card_${idx}`;
                      if (isHidden(bKey)) return <div key={idx} />;
                      const a = animClass(idx + 1);
                      const acc = blkAccent(
                        bKey,
                        [theme.primary, theme.secondary, theme.accent][ch.origChIdx % 3]
                      );
                      const cardBg = blkBg(bKey, theme.card_bg);
                      const cardBorder = blkBorder(bKey, theme.card_border);
                      const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                      const maxTocSecs = isSingleRow ? 9 : 6;
                      return (
                        <EditableSlideBlock
                          key={idx}
                          editable={editable}
                          deleteTitle="Ẩn thẻ mục lục này"
                          onDelete={() => hideSlideBlock(slide.id, bKey)}
                          {...blockDragProps(bKey, `Mục lục • ${ch.label}`, true)}
                          className={`${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                          style={{
                            ...a.style,
                            ...surf.surfaceStyle,
                            gridRow: '1 / span 2',
                            display: 'grid',
                            gridTemplateRows: 'subgrid',
                            padding: isMinimal
                              ? `${ptFixed(16)} ${ptFixed(6)} ${ptFixed(8)} ${ptFixed(2)}`
                              : `${ptFixed(isSingleRow ? 22 : 18)} ${ptFixed(isSingleRow ? 20 : 18)} ${ptFixed(isSingleRow ? 16 : 14)}`,
                          }}
                        >
                          {renderTopAccent(acc)}
                          {renderWatermark(String(ch.origChIdx + 1).padStart(2, '0'), acc, 34)}
                          <div
                            className="flex flex-col border-b"
                            style={{
                              gap: ptFixed(7),
                              paddingBottom: ptFixed(10),
                              marginBottom: ptFixed(12),
                              borderColor: cardBorder,
                            }}
                          >
                            <div>
                              <span
                                className={`inline-block ${isSwiss ? 'rounded' : 'rounded-lg'} font-extrabold uppercase tracking-wide`}
                                style={{
                                  backgroundColor: isMinimal ? 'transparent' : acc,
                                  color: isMinimal ? acc : isLightHex(acc) ? '#0F172A' : '#FFFFFF',
                                  fontSize: ptFixed(isSingleRow ? 12 : 11),
                                  padding: isMinimal ? '0' : `${ptFixed(3.5)} ${ptFixed(12)}`,
                                }}
                              >
                                {ch.label}
                              </span>
                            </div>
                            <h3
                              className="font-extrabold leading-snug"
                              style={{
                                color: blkText(bKey, theme.text_primary),
                                fontSize: ptBlk(titlePt, bKey),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={ch.title}
                                onChange={(v) =>
                                  mutateChapter(ch.origChIdx, (c) => ({ ...c, title: v }))
                                }
                              />
                            </h3>
                          </div>

                          <div
                            className="flex flex-col overflow-hidden min-h-0"
                            style={{
                              gap: ptFixed(
                                isVeryDenseToc ? 4 : isDenseToc ? 6 : isSingleRow ? 10 : 6
                              ),
                            }}
                          >
                            {ch.sections.slice(0, maxTocSecs).map((sec, sIdx) => (
                              <div
                                key={sIdx}
                                className="flex items-start leading-snug rounded-xl"
                                style={{
                                  gap: ptFixed(8),
                                  padding: `${ptFixed(
                                    isVeryDenseToc ? 3 : isDenseToc ? 4.5 : isSingleRow ? 7 : 4
                                  )} ${ptFixed(10)}`,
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
                                    color: blkText(bKey, theme.text_primary),
                                    fontSize: ptBlk(secPt, bKey),
                                  }}
                                >
                                  <InlineEditableText
                                    editable={editable}
                                    value={sec.title}
                                    onChange={(v) =>
                                      mutateSection(ch.origChIdx, sIdx, (s) => ({
                                        ...s,
                                        header: v,
                                      }))
                                    }
                                  />
                                </span>
                              </div>
                            ))}
                            {ch.totalSectionsCount > maxTocSecs && (
                              <div
                                className="italic"
                                style={{
                                  color: theme.text_secondary,
                                  fontSize: ptFixed(Math.max(10.5, secPt - 1.5)),
                                  paddingLeft: ptFixed(8),
                                }}
                              >
                                … và {ch.totalSectionsCount - maxTocSecs} mục khác
                              </div>
                            )}
                          </div>
                        </EditableSlideBlock>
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
                  {...blockDragProps('div_badge', 'Nhãn Chương / Phần')}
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
                {...blockDragProps('div_title', 'Tên Chương / Phần')}
                style={{ maxWidth: '90%' }}
              >
                <h2
                  {...animClass(1)}
                  className="font-extrabold leading-tight"
                  style={{
                    color: blkOffset('div_title')?.text_color || titleColorOverride || coverTextColor,
                    fontSize: ptBlk(slide.title.length < 38 ? 44 : 36, 'div_title'),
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
                {...blockDragProps('div_overview', 'Mô tả Chương')}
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
                {...blockDragProps('div_sections', 'Danh sách mục con')}
                style={{ marginTop: ptFixed(10) }}
              >
                <div
                  {...animClass(3)}
                  className={slide.sections.length > 5 ? 'grid grid-cols-2' : 'flex flex-col'}
                  style={{ gap: ptFixed(slide.sections.length > 5 ? 8 : 10), columnGap: ptFixed(28) }}
                >
                  {slide.sections.map((s, i) => (
                    <div
                      key={i}
                      className="font-bold flex items-center"
                      style={{
                        color: blkText('div_sections', coverTextColor),
                        fontSize: ptBlk(slide.sections.length > 5 ? 15.5 : 18, 'div_sections'),
                        gap: ptFixed(10),
                      }}
                    >
                      <span style={{ color: theme.accent }}>•</span>
                      <span>{s}</span>
                    </div>
                  ))}
                  {slide.extraSectionsCount > 0 && (
                    <div
                      className="italic"
                      style={{ color: coverMutedColor, fontSize: ptFixed(13.5) }}
                    >
                      … và {slide.extraSectionsCount} mục khác
                    </div>
                  )}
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
                    {...blockDragProps('sec_badge', 'Nhãn Chương (Breadcrumb)')}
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
                    {...blockDragProps('sec_placeholder_badge', 'Nhãn Slide mẫu')}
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
                  {...blockDragProps('sec_title', 'Tiêu đề Slide')}
                >
                  <h2
                    className="font-extrabold leading-tight"
                    style={{
                      color: blkOffset('sec_title')?.text_color || titleColorOverride || contentHeadingColor,
                      fontSize: ptBlk(slide.title.length < 46 ? 28 : 24, 'sec_title'),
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
                  {...blockDragProps('sec_summary', 'Câu dẫn nhập')}
                >
                  <p
                    className="italic leading-snug"
                    style={{
                      color: blkText('sec_summary', contentSubColor),
                      fontSize: ptBlk(15, 'sec_summary'),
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

            {/* Body Layouts (overflow-visible in Edit Mode so dragged/resized blocks never clip!) */}
            <div className={`flex-1 min-h-0 ${editable ? 'overflow-visible' : 'overflow-hidden'}`}>
              {/* STATS KPI LAYOUT */}
              {slide.layout === 'stats_kpi' && slide.kpiMetrics && slide.kpiMetrics.length > 0 && (() => {
                const metrics = slide.kpiMetrics.slice(0, 4);
                const kpiBaseOffset = slide.kpiOffset || 0;
                const cols = metrics.length;
                const labelPt = cols <= 3 ? 17.5 : 15.5;
                const descPt = cols <= 3 ? 15 : 14;
                const accentCycle = [theme.primary, theme.secondary, theme.accent, theme.primary];
                const showRs = Boolean(
                  slide.isDataPlaceholder && slide.researchSuggestion && !isHidden('rs_bar')
                );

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
                        const bKey = `kpi_${mIdx}`;
                        if (isHidden(bKey)) return <div key={mIdx} />;
                        const realKpiIdx = kpiBaseOffset + mIdx;
                        const a = animClass(mIdx + 1);
                        const acc = blkAccent(
                          bKey,
                          slide.isDataPlaceholder
                            ? '#F59E0B'
                            : accentCycle[mIdx % accentCycle.length]
                        );
                        const cardBg = blkBg(bKey, theme.card_bg);
                        const cardBorder = blkBorder(
                          bKey,
                          slide.isDataPlaceholder ? '#F59E0B' : theme.card_border
                        );
                        const valStr = (m.value || '--').trim();
                        let valPt = valStr.length <= 6 ? 42 : valStr.length <= 10 ? 33 : 26;
                        if (cols === 4) valPt = Math.max(24, valPt - 5);
                        const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));

                        return (
                          <EditableSlideBlock
                            key={mIdx}
                            editable={editable}
                            deleteTitle={metrics.length > 1 ? 'Xóa thẻ KPI này' : 'Ẩn thẻ KPI này'}
                            onDelete={() =>
                              metrics.length > 1
                                ? deleteKpiMetric(slide.chIdx, slide.secIdx, realKpiIdx)
                                : hideSlideBlock(slide.id, bKey)
                            }
                            {...blockDragProps(bKey, `KPI ${mIdx + 1} • ${m.value}`, true)}
                            className={`${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                            style={{
                              ...a.style,
                              ...surf.surfaceStyle,
                              gridRow: '1 / span 3',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              padding: isMinimal
                                ? `${ptFixed(18)} ${ptFixed(6)} ${ptFixed(8)} ${ptFixed(2)}`
                                : `${ptFixed(22)} ${ptFixed(20)} ${ptFixed(18)}`,
                            }}
                          >
                            {renderTopAccent(acc)}
                            {renderWatermark(String(mIdx + 1).padStart(2, '0'), acc, 34)}
                            {/* ZONE 1: Trend + Hero Value */}
                            <div
                              className="flex flex-col border-b"
                              style={{
                                gap: ptFixed(8),
                                paddingBottom: ptFixed(12),
                                marginBottom: ptFixed(12),
                                borderColor: cardBorder,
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
                                          arr[realKpiIdx] = { ...arr[realKpiIdx], trend: v || null };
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
                                  color: theme.is_dark && !blkOffset(bKey)?.accent_color ? theme.accent : acc,
                                  fontSize: ptBlk(valPt, bKey),
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={m.value}
                                  onChange={(v) =>
                                    mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                      const arr = [...(s.kpi_metrics || [])];
                                      arr[realKpiIdx] = { ...arr[realKpiIdx], value: v };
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
                                color: blkText(bKey, theme.text_primary),
                                fontSize: ptBlk(labelPt, bKey),
                                marginBottom: ptFixed(8),
                              }}
                            >
                              <InlineEditableText
                                editable={editable}
                                value={m.label}
                                onChange={(v) =>
                                  mutateSection(slide.chIdx, slide.secIdx, (s) => {
                                    const arr = [...(s.kpi_metrics || [])];
                                    arr[realKpiIdx] = { ...arr[realKpiIdx], label: v };
                                    return { ...s, kpi_metrics: arr };
                                  })
                                }
                              />
                            </div>

                            {/* ZONE 3: Description */}
                            <div
                              className="leading-relaxed overflow-hidden"
                              style={{
                                color: blkText(bKey, theme.text_secondary),
                                fontSize: ptBlk(descPt, bKey),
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
                                    arr[realKpiIdx] = {
                                      ...arr[realKpiIdx],
                                      description: v || null,
                                    };
                                    return { ...s, kpi_metrics: arr };
                                  })
                                }
                              />
                            </div>
                          </EditableSlideBlock>
                        );
                      })}
                    </div>

                    {showRs && slide.researchSuggestion && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn thanh gợi ý số liệu"
                        onDelete={() => hideSlideBlock(slide.id, 'rs_bar')}
                        {...blockDragProps('rs_bar', 'Gợi ý số liệu', true)}
                        className="rounded-xl border flex items-center flex-shrink-0"
                        style={{
                          backgroundColor: blkBg('rs_bar', theme.is_dark ? '#451A03' : '#FFFBEB'),
                          borderColor: blkBorder('rs_bar', '#F59E0B'),
                          padding: `${ptFixed(8)} ${ptFixed(16)}`,
                          fontSize: ptBlk(11.8, 'rs_bar'),
                          color: blkText('rs_bar', theme.is_dark ? '#FEF3C7' : '#78350F'),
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
                      </EditableSlideBlock>
                    )}
                  </div>
                );
              })()}

              {/* CHART LAYOUT (SVG Bar / Line / Pie + Key Insights — Both Draggable & Resizable!) */}
              {slide.layout === 'chart' && slide.chartData && (() => {
                const cd = slide.chartData;
                const showChart = !isHidden('chart_card');
                const hasRight =
                  !isHidden('chart_insights') &&
                  (slide.items.length > 0 ||
                    Boolean(slide.isDataPlaceholder && slide.researchSuggestion));
                const insItems = slide.items.slice(0, 4);
                const sizes = computeAdaptivePt(insItems, 16.5, 14.2, 200, 320, false);

                return (
                  <div
                    className="grid h-full"
                    style={{
                      gridTemplateColumns: showChart && hasRight ? '1.6fr 1fr' : '1fr',
                      gap: ptFixed(18),
                    }}
                  >
                    {/* Left Chart Card */}
                    {showChart && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn khung biểu đồ"
                        onDelete={() => hideSlideBlock(slide.id, 'chart_card')}
                        {...blockDragProps('chart_card', 'Biểu đồ chính', true)}
                        className={`rounded-2xl border flex flex-col ${editable ? '' : 'overflow-hidden'} ${animClass(1).className}`}
                        style={{
                          ...animClass(1).style,
                          backgroundColor: blkBg('chart_card', theme.card_bg),
                          borderColor: blkBorder(
                            'chart_card',
                            slide.isDataPlaceholder ? '#F59E0B' : theme.card_border
                          ),
                          padding: `${ptFixed(14)} ${ptFixed(18)}`,
                          gap: ptFixed(6),
                        }}
                      >
                        {cd.title && (
                          <div
                            className="font-bold flex-shrink-0 truncate"
                            style={{
                              color: blkText('chart_card', theme.text_primary),
                              fontSize: ptBlk(14.5, 'chart_card'),
                            }}
                          >
                            {cd.title}
                            {cd.unit && !cd.title.toLowerCase().includes(`(${cd.unit.trim().toLowerCase()})`)
                              ? ` (${cd.unit})`
                              : ''}
                          </div>
                        )}
                        <div className="flex-1 min-h-0">
                          <SlideChartVisual
                            chartData={cd}
                            theme={{
                              ...theme,
                              primary: blkAccent('chart_card', theme.primary),
                              card_bg: blkBg('chart_card', theme.card_bg),
                            }}
                          />
                        </div>
                        {cd.source_note && (
                          <div
                            className="italic flex-shrink-0 truncate"
                            style={{ color: theme.text_secondary, fontSize: ptFixed(10.5) }}
                          >
                            {cd.source_note}
                          </div>
                        )}
                      </EditableSlideBlock>
                    )}

                    {/* Right Key Insights + Research Hint */}
                    {hasRight && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn khung phân tích & nhận định"
                        onDelete={() => hideSlideBlock(slide.id, 'chart_insights')}
                        {...blockDragProps('chart_insights', 'Phân tích & Nhận định', true)}
                        className={`rounded-2xl border flex flex-col justify-between ${editable ? '' : 'overflow-hidden'} ${animClass(2).className}`}
                        style={{
                          ...animClass(2).style,
                          backgroundColor: blkBg('chart_insights', theme.card_bg),
                          borderColor: blkBorder('chart_insights', theme.card_border),
                          padding: `${ptFixed(16)} ${ptFixed(18)}`,
                          gap: ptFixed(10),
                        }}
                      >
                        <div className="flex flex-col min-h-0 overflow-hidden" style={{ gap: ptFixed(10) }}>
                          <div>
                            <span
                              className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                              style={{
                                backgroundColor: blkOffset('chart_insights')?.accent_color || theme.badge_bg,
                                color: blkOffset('chart_insights')?.accent_color
                                  ? isLightHex(blkOffset('chart_insights')?.accent_color)
                                    ? '#0F172A'
                                    : '#FFFFFF'
                                  : theme.badge_text,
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
                                      color: blkText('chart_insights', theme.text_primary),
                                      fontSize: ptBlk(Math.max(15, sizes.titlePt), 'chart_insights'),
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
                                  {item.details.map((d, di) => (
                                    <div
                                      key={di}
                                      className="flex items-start leading-snug"
                                      style={{
                                        color: blkText('chart_insights', theme.text_secondary),
                                        fontSize: ptBlk(Math.max(13.5, sizes.detailPt), 'chart_insights'),
                                        gap: ptFixed(7),
                                      }}
                                    >
                                      <span style={{ color: blkAccent('chart_insights', theme.secondary), fontWeight: 700 }}>
                                        •
                                      </span>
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
                      </EditableSlideBlock>
                    )}
                  </div>
                );
              })()}

              {/* TABLE LAYOUT (Structured Editable & Draggable Research Table) */}
              {slide.layout === 'table' && slide.tableData && (() => {
                const td = slide.tableData;
                const rowBaseOffset = slide.rowOffset || 0;
                const headers = td.headers.slice(0, 8);
                const rows = td.rows;
                const nCols = headers.length;
                const headerPt = nCols <= 4 ? 14.5 : nCols <= 6 ? 13 : 11.5;
                const cellPt = rows.length <= 4 && nCols <= 4 ? 14 : nCols <= 6 ? 12.8 : 11.2;
                const altBg = theme.is_dark ? '#1E293B' : theme.badge_bg;
                const tblHdrBg = blkAccent('table_card', theme.primary);
                const tblBodyBg = blkBg('table_card', theme.card_bg);
                const showRs = Boolean(
                  slide.isDataPlaceholder && slide.researchSuggestion && !isHidden('rs_bar')
                );

                return (
                  <div className="flex flex-col h-full justify-between" style={{ gap: ptFixed(10) }}>
                    {!isHidden('table_card') && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn bảng dữ liệu"
                        onDelete={() => hideSlideBlock(slide.id, 'table_card')}
                        {...blockDragProps('table_card', 'Bảng dữ liệu', true)}
                        className={`rounded-2xl border flex-1 min-h-0 flex flex-col ${animClass(1).className}`}
                        style={{
                          ...animClass(1).style,
                          borderColor: blkBorder('table_card', theme.card_border),
                          backgroundColor: tblBodyBg,
                        }}
                      >
                        <div className="w-full h-full rounded-2xl overflow-hidden flex-1 flex flex-col">
                          <table className="w-full h-full border-collapse table-auto">
                            <thead>
                              <tr style={{ backgroundColor: tblHdrBg }}>
                                {headers.map((h, cIdx) => (
                                  <th
                                    key={cIdx}
                                    className="relative group/colhdr text-left font-bold align-middle"
                                    style={{
                                      color: isLightHex(tblHdrBg) ? '#0F172A' : '#FFFFFF',
                                      fontSize: ptBlk(headerPt, 'table_card'),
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
                                          return {
                                            ...s,
                                            table_data: { ...s.table_data, headers: nextH },
                                          };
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
                              {rows.map((row, rIdx) => {
                                const realRowIdx = rowBaseOffset + rIdx;
                                return (
                                  <tr
                                    key={rIdx}
                                    className="group/trow"
                                    style={{
                                      backgroundColor: rIdx % 2 === 1 ? altBg : tblBodyBg,
                                      borderTop: `1px solid ${theme.card_border}`,
                                    }}
                                  >
                                    {headers.map((_, cIdx) => (
                                      <td
                                        key={cIdx}
                                        className={`relative align-middle leading-snug ${cIdx === 0 ? 'font-bold' : ''}`}
                                        style={{
                                          fontSize: ptBlk(cellPt, 'table_card'),
                                          padding: `${ptFixed(9)} ${ptFixed(14)}`,
                                          color:
                                            cIdx === 0
                                              ? blkOffset('table_card')?.text_color ||
                                                (theme.is_dark ? theme.accent : theme.primary)
                                              : blkText('table_card', theme.text_primary),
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
                                                if (ri !== realRowIdx) return r;
                                                const copy = [...r];
                                                copy[cIdx] = v;
                                                return copy;
                                              });
                                              return {
                                                ...s,
                                                table_data: { ...s.table_data, rows: nextRows },
                                              };
                                            })
                                          }
                                        />
                                        {editable && cIdx === headers.length - 1 && rows.length > 1 && (
                                          <button
                                            type="button"
                                            onClick={(e) => {
                                              e.stopPropagation();
                                              deleteTableRow(slide.chIdx, slide.secIdx, realRowIdx);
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
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </EditableSlideBlock>
                    )}

                    {td.caption && !isHidden('table_caption') && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn chú thích bảng"
                        onDelete={() => hideSlideBlock(slide.id, 'table_caption')}
                        {...blockDragProps('table_caption', 'Chú thích bảng')}
                        className="italic flex-shrink-0 truncate"
                        style={{ color: blkText('table_caption', theme.text_secondary), fontSize: ptBlk(12, 'table_caption') }}
                      >
                        {td.caption}
                      </EditableSlideBlock>
                    )}

                    {showRs && slide.researchSuggestion && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn thanh gợi ý số liệu"
                        onDelete={() => hideSlideBlock(slide.id, 'rs_bar')}
                        {...blockDragProps('rs_bar', 'Gợi ý số liệu', true)}
                        className="rounded-xl border flex items-center flex-shrink-0"
                        style={{
                          backgroundColor: blkBg('rs_bar', theme.is_dark ? '#451A03' : '#FFFBEB'),
                          borderColor: blkBorder('rs_bar', '#F59E0B'),
                          padding: `${ptFixed(8)} ${ptFixed(14)}`,
                          fontSize: ptBlk(11.5, 'rs_bar'),
                          color: blkText('rs_bar', theme.is_dark ? '#FEF3C7' : '#78350F'),
                        }}
                      >
                        <span className="truncate">
                          <strong style={{ color: theme.is_dark ? '#FCD34D' : '#B45309' }}>
                            GỢI Ý SỐ LIỆU:{' '}
                          </strong>
                          {slide.researchSuggestion.missing_data}
                        </span>
                      </EditableSlideBlock>
                    )}
                  </div>
                );
              })()}

              {/* TIMELINE LAYOUT (Alternating Zig-Zag Central Axis for 4-5 milestones; Wide Balanced Stepper for 1-3) */}
              {slide.layout === 'timeline' && (() => {
                const milestones = slide.items.slice(0, 5);
                const n = Math.max(1, milestones.length);
                const accentCycle = [theme.primary, theme.secondary, theme.accent];
                const isSpineDraw = !editMode && activeAnimation === 'cascade_axis';

                // ZIG-ZAG ALTERNATING CENTRAL-AXIS TIMELINE (4-5 milestones: sleek spine dots + GĐ badge centered inside top of each card!)
                if (n >= 4) {
                  const centers =
                    n === 5 ? [16.5, 33.25, 50.0, 66.75, 83.5] : [20.0, 40.0, 60.0, 80.0];
                  const cardW = n === 5 ? 31.0 : 38.0;
                  const sizes = computeAdaptivePt(
                    milestones,
                    n === 4 ? 19.0 : 18.0,
                    n === 4 ? 16.0 : 15.0,
                    190,
                    310
                  );

                  return (
                    <div className="relative w-full h-full">
                      {/* Central Glowing Gradient Progression Spine + Minimal Precision Nodes */}
                      {!isHidden('tl_track') && (
                        <div
                          className="absolute left-0 right-0 z-10"
                          style={{ top: '41.5%', height: '17%' }}
                        >
                          <EditableSlideBlock
                            editable={editable}
                            deleteTitle="Ẩn trục thời gian trung tâm"
                            onDelete={() => hideSlideBlock(slide.id, 'tl_track')}
                            {...blockDragProps('tl_track', 'Trục tiến trình trung tâm')}
                            resizable={false}
                            className="w-full h-full"
                          >
                            {/* Outer positioning wrapper (never animated directly so translateY(-50%) stays locked!) */}
                            <div
                              className="absolute"
                              style={{
                                left: '2.5%',
                                right: '1.5%',
                                top: '50%',
                                transform: 'translateY(-50%)',
                              }}
                            >
                              <div
                                className={`w-full flex items-center ${isSpineDraw ? 'anim-spine_draw' : ''}`}
                                style={{ animationDelay: isSpineDraw ? '60ms' : undefined }}
                              >
                                <div
                                  className="flex-1 rounded-full"
                                  style={{
                                    height: ptFixed(4),
                                    background: `linear-gradient(90deg, ${theme.primary}, ${theme.secondary}, ${theme.accent})`,
                                    opacity: theme.is_dark ? 0.88 : 0.78,
                                  }}
                                />
                                <div
                                  style={{
                                    width: 0,
                                    height: 0,
                                    borderTop: `${ptFixed(6.5)} solid transparent`,
                                    borderBottom: `${ptFixed(6.5)} solid transparent`,
                                    borderLeft: `${ptFixed(11)} solid ${theme.accent}`,
                                    marginLeft: `-${ptFixed(1)}`,
                                  }}
                                />
                              </div>
                            </div>

                            {/* Precision Connector Stems + Glowing Minimal Circular Nodes */}
                            {milestones.map((_, idx) => {
                              const bKey = `tl_${idx}`;
                              const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                              const isTop = idx % 2 === 0;
                              const cx = centers[idx];
                              const dotAnim =
                                !editMode && activeAnimation !== 'none'
                                  ? {
                                      className: `anim-${activeAnimation}`,
                                      style: {
                                        animationDelay: isSpineDraw
                                          ? `${160 + idx * 130}ms`
                                          : `${(idx + 1) * 110}ms`,
                                      },
                                    }
                                  : { className: '', style: {} };

                              return (
                                <React.Fragment key={idx}>
                                  {/* Vertical Connector Stem */}
                                  <div
                                    className="pointer-events-none absolute"
                                    style={{
                                      left: `${cx}%`,
                                      top: isTop ? '0%' : '50%',
                                      height: '50%',
                                      width: ptFixed(2.5),
                                      transform: 'translateX(-50%)',
                                      backgroundColor: acc,
                                      opacity: 0.7,
                                    }}
                                  />
                                  {/* Tiny Anchor Dot where stem touches card edge */}
                                  <div
                                    className="pointer-events-none absolute rounded-full"
                                    style={{
                                      left: `${cx}%`,
                                      top: isTop ? '0%' : '100%',
                                      width: ptFixed(6.5),
                                      height: ptFixed(6.5),
                                      transform: 'translate(-50%, -50%)',
                                      backgroundColor: acc,
                                    }}
                                  />
                                  {/* Minimal Glowing Ring-Dot Dead-Centered on Central Spine */}
                                  <div
                                    className="pointer-events-none absolute z-20"
                                    style={{
                                      left: `${cx}%`,
                                      top: '50%',
                                      transform: 'translate(-50%, -50%)',
                                    }}
                                  >
                                    <div
                                      className={`rounded-full flex items-center justify-center ${dotAnim.className}`}
                                      style={{
                                        ...dotAnim.style,
                                        width: ptFixed(18),
                                        height: ptFixed(18),
                                        backgroundColor: acc,
                                        boxShadow: `0 0 0 ${ptFixed(3.5)} ${
                                          theme.is_dark ? 'rgba(15,23,42,0.92)' : 'rgba(255,255,255,0.96)'
                                        }, 0 4px 10px -2px rgba(15,23,42,0.22)`,
                                      }}
                                    >
                                      <div
                                        className="rounded-full"
                                        style={{
                                          width: ptFixed(6),
                                          height: ptFixed(6),
                                          backgroundColor: isLightHex(acc) ? '#0F172A' : '#FFFFFF',
                                          opacity: 0.92,
                                        }}
                                      />
                                    </div>
                                  </div>
                                </React.Fragment>
                              );
                            })}
                          </EditableSlideBlock>
                        </div>
                      )}

                      {/* Alternating Wide Milestone Cards (Top: 1, 3, 5 | Bottom: 2, 4) with GĐ Badge Centered at Top */}
                      {milestones.map((item, idx) => {
                        const bKey = `tl_${idx}`;
                        if (isHidden(bKey)) return null;
                        const gIdx = slide.chunkOffset + idx;
                        const isTop = idx % 2 === 0;
                        const cx = centers[idx];
                        const leftPct = Math.max(0, Math.min(100 - cardW, cx - cardW / 2));
                        const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                        const cardBg = blkBg(bKey, theme.card_bg);
                        const cardBorder = blkBorder(bKey, theme.card_border);
                        const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                        const nodeLbl = (item.label || `GĐ ${idx + 1}`).trim();
                        const a = isSpineDraw
                          ? {
                              className: 'anim-cascade_axis',
                              style: { animationDelay: `${200 + idx * 140}ms` },
                            }
                          : animClass(idx + 1);

                        return (
                          <div
                            key={idx}
                            className="absolute"
                            style={{
                              left: `${leftPct}%`,
                              width: `${cardW}%`,
                              top: isTop ? '0%' : '58.5%',
                              height: '41.5%',
                            }}
                          >
                            <EditableSlideBlock
                              editable={editable}
                              deleteTitle="Xóa mốc thời gian này"
                              onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, gIdx)}
                              {...blockDragProps(bKey, `Mốc ${idx + 1} • ${item.title}`, true)}
                              className={`w-full h-full flex flex-col group/tl ${surf.radiusClass} ${
                                editable ? '' : 'overflow-hidden'
                              } ${a.className}`}
                              style={{
                                ...a.style,
                                ...surf.surfaceStyle,
                                padding: isMinimal
                                  ? `${ptFixed(11)} ${ptFixed(10)} ${ptFixed(8)}`
                                  : `${ptFixed(isSwiss ? 14 : 12)} ${ptFixed(18)} ${ptFixed(12)}`,
                                gap: ptFixed(6),
                              }}
                            >
                              {(isMinimal || isSwiss) && renderTopAccent(acc)}

                              {/* Centered Stage Pill Badge inside Top of Card (aligned straight with vertical stem!) */}
                              <div className="flex justify-center flex-shrink-0">
                                <span
                                  className={`inline-flex items-center justify-center ${
                                    isSwiss ? 'rounded-md' : 'rounded-full'
                                  } font-extrabold uppercase tracking-wider`}
                                  style={{
                                    backgroundColor: isMinimal ? 'transparent' : acc,
                                    color: isMinimal ? acc : isLightHex(acc) ? '#0F172A' : '#FFFFFF',
                                    fontSize: ptFixed(11.2),
                                    padding: isMinimal ? '0' : `${ptFixed(3)} ${ptFixed(14)}`,
                                  }}
                                >
                                  <InlineEditableText
                                    editable={editable}
                                    value={nodeLbl}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                        ...it,
                                        label: v,
                                      }))
                                    }
                                  />
                                </span>
                              </div>

                              {/* Centered Bold Title */}
                              <div
                                className="font-extrabold leading-snug text-center border-b flex-shrink-0"
                                style={{
                                  color: blkText(bKey, theme.text_primary),
                                  fontSize: ptBlk(sizes.titlePt, bKey),
                                  paddingBottom: ptFixed(6),
                                  borderColor: cardBorder,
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

                              {/* Crisp Bullet Details */}
                              <div
                                className="flex flex-col flex-1 justify-center overflow-hidden min-h-0"
                                style={{ gap: ptFixed(4) }}
                              >
                                {item.details.map((d, di) => (
                                  <div
                                    key={di}
                                    className="group/det flex items-start leading-snug"
                                    style={{
                                      color: blkText(bKey, theme.text_secondary),
                                      fontSize: ptBlk(sizes.detailPt, bKey),
                                      gap: ptFixed(7),
                                    }}
                                  >
                                    <span style={{ color: acc, fontWeight: 800 }}>•</span>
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
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                        ...it,
                                        details: [...it.details, 'Ý mới...'],
                                      }));
                                    }}
                                    className="opacity-0 group-hover/tl:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity"
                                  >
                                    + Thêm dòng
                                  </button>
                                )}
                                {item.highlight && (
                                  <div
                                    className="font-bold leading-snug"
                                    style={{
                                      color: theme.is_dark ? theme.accent : theme.primary,
                                      fontSize: ptBlk(Math.max(13, sizes.detailPt - 0.8), bKey),
                                    }}
                                  >
                                    ★{' '}
                                    <InlineEditableText
                                      editable={editable}
                                      value={item.highlight}
                                      onChange={(v) =>
                                        mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                          ...it,
                                          highlight: v || null,
                                        }))
                                      }
                                    />
                                  </div>
                                )}
                              </div>
                            </EditableSlideBlock>
                          </div>
                        );
                      })}
                    </div>
                  );
                }

                // 1..3 MILESTONES: Wide Balanced Connected Horizontal Timeline
                const baseT = n <= 2 ? 21 : 19.5;
                const baseD = n <= 2 ? 17.5 : 16;
                const sizes = computeAdaptivePt(milestones, baseT, baseD);
                const maxDets = Math.max(...milestones.map((m) => (m.details?.length || 0) + (m.highlight ? 1 : 0)), 1);
                const isConciseTl = maxDets <= 2;

                return (
                  <div
                    className={`flex flex-col h-full ${isConciseTl ? 'justify-center' : ''}`}
                    style={{ gap: ptFixed(16) }}
                  >
                    {/* Top Horizontal Node Track */}
                    {!isHidden('tl_track') && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn thanh mốc thời gian"
                        onDelete={() => hideSlideBlock(slide.id, 'tl_track')}
                        {...blockDragProps('tl_track', 'Trục mốc thời gian')}
                        resizable={false}
                        className="relative grid flex-shrink-0 items-center"
                        style={{
                          gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                          columnGap: ptFixed(20),
                        }}
                      >
                        {n > 1 && (
                          <div
                            className="absolute left-0 right-0"
                            style={{
                              top: '50%',
                              transform: 'translateY(-50%)',
                              marginLeft: `${50 / n}%`,
                              marginRight: `${50 / n}%`,
                            }}
                          >
                            <div
                              className={`w-full rounded-full ${
                                isSpineDraw ? 'anim-spine_draw' : ''
                              }`}
                              style={{
                                height: ptFixed(4),
                                background: `linear-gradient(90deg, ${theme.primary}, ${theme.secondary}, ${theme.accent})`,
                                opacity: 0.65,
                              }}
                            />
                          </div>
                        )}
                        {milestones.map((item, idx) => {
                          const bKey = `tl_${idx}`;
                          const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                          const nodeLbl = (item.label || `GĐ ${idx + 1}`).trim();
                          const gIdx = slide.chunkOffset + idx;
                          return (
                            <div key={idx} className="relative z-10 flex justify-center">
                              <span
                                className={`${
                                  isSwiss ? 'rounded-md' : 'rounded-full'
                                } font-extrabold uppercase tracking-wide`}
                                style={{
                                  backgroundColor: acc,
                                  color: isLightHex(acc) ? '#0F172A' : '#FFFFFF',
                                  fontSize: ptFixed(13),
                                  padding: `${ptFixed(6)} ${ptFixed(18)}`,
                                  boxShadow: `0 0 0 ${ptFixed(3.5)} ${
                                    theme.is_dark ? 'rgba(15,23,42,0.88)' : 'rgba(255,255,255,0.95)'
                                  }, 0 6px 14px -4px rgba(15,23,42,0.18)`,
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={nodeLbl}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                      ...it,
                                      label: v,
                                    }))
                                  }
                                />
                              </span>
                            </div>
                          );
                        })}
                      </EditableSlideBlock>
                    )}

                    {/* Synchronized Draggable Milestone Cards */}
                    <div
                      className={`grid ${isConciseTl ? '' : 'flex-1'} min-h-0`}
                      style={{
                        gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                        gridTemplateRows: 'auto 1fr',
                        columnGap: ptFixed(20),
                        rowGap: 0,
                        height: isConciseTl ? '64%' : undefined,
                      }}
                    >
                      {milestones.map((item, idx) => {
                        const bKey = `tl_${idx}`;
                        if (isHidden(bKey)) return <div key={idx} />;
                        const gIdx = slide.chunkOffset + idx;
                        const a = animClass(idx + 1);
                        const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                        const cardBg = blkBg(bKey, theme.card_bg);
                        const cardBorder = blkBorder(bKey, theme.card_border);
                        const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));

                        return (
                          <EditableSlideBlock
                            key={idx}
                            editable={editable}
                            deleteTitle="Xóa mốc thời gian này"
                            onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, gIdx)}
                            {...blockDragProps(bKey, `Mốc ${idx + 1} • ${item.title}`, true)}
                            className={`group/tl ${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                            style={{
                              ...a.style,
                              ...surf.surfaceStyle,
                              gridRow: '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              padding: isMinimal
                                ? `${ptFixed(18)} ${ptFixed(6)} ${ptFixed(8)} ${ptFixed(2)}`
                                : `${ptFixed(24)} ${ptFixed(22)} ${ptFixed(18)}`,
                            }}
                          >
                            {renderTopAccent(acc)}
                            {renderWatermark(String(idx + 1).padStart(2, '0'), acc, 36)}
                            <div
                              className="font-extrabold leading-snug border-b"
                              style={{
                                color: blkText(bKey, theme.text_primary),
                                fontSize: ptBlk(sizes.titlePt, bKey),
                                paddingBottom: ptFixed(10),
                                marginBottom: ptFixed(12),
                                borderColor: cardBorder,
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
                            <div className="flex flex-col overflow-hidden min-h-0" style={{ gap: ptFixed(9) }}>
                              {item.details.map((d, di) => (
                                <div
                                  key={di}
                                  className="group/det flex items-start leading-snug"
                                  style={{
                                    color: blkText(bKey, theme.text_secondary),
                                    fontSize: ptBlk(sizes.detailPt, bKey),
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
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => {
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
                                    mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                      ...it,
                                      details: [...it.details, 'Ý mới...'],
                                    }));
                                  }}
                                  className="opacity-0 group-hover/tl:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity"
                                >
                                  + Thêm dòng
                                </button>
                              )}
                              {item.highlight && (
                                <div
                                  className="font-bold leading-snug mt-auto"
                                  style={{
                                    color: theme.is_dark ? theme.accent : theme.primary,
                                    fontSize: ptBlk(Math.max(14, sizes.detailPt - 0.8), bKey),
                                  }}
                                >
                                  ★{' '}
                                  <InlineEditableText
                                    editable={editable}
                                    value={item.highlight}
                                    onChange={(v) =>
                                      mutateSubItem(slide.chIdx, slide.secIdx, gIdx, (it) => ({
                                        ...it,
                                        highlight: v || null,
                                      }))
                                    }
                                  />
                                </div>
                              )}
                            </div>
                          </EditableSlideBlock>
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
                            const bKey = `card_${localIdx}`;
                            if (isHidden(bKey)) return <div key={localIdx} />;
                            const globalItemIdx = slide.chunkOffset + localIdx;
                            const a = animClass(localIdx + 1);
                            const acc = blkAccent(
                              bKey,
                              [theme.primary, theme.secondary, theme.accent, theme.primary][
                                localIdx % 4
                              ]
                            );
                            const cardBg = blkBg(bKey, theme.card_bg);
                            const cardBorder = blkBorder(bKey, theme.card_border);
                            const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                            const badgeStr = normalizeBadgeLabel(item, localIdx);
                            return (
                              <EditableSlideBlock
                                key={localIdx}
                                editable={editable}
                                deleteTitle="Xóa thẻ này"
                                onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx)}
                                {...blockDragProps(bKey, `Thẻ ${localIdx + 1} • ${item.title}`, true)}
                                className={`group/card ${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                                style={{
                                  ...a.style,
                                  ...surf.surfaceStyle,
                                  gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                                  display: 'grid',
                                  gridTemplateRows: 'subgrid',
                                  padding: isMinimal
                                    ? `${ptFixed(isHeroSingle ? 22 : 16)} ${ptFixed(8)} ${ptFixed(10)} ${ptFixed(2)}`
                                    : `${ptFixed(isHeroSingle ? 30 : isSingleRow ? 22 : 18)} ${ptFixed(
                                        isHeroSingle ? 34 : isSingleRow ? 22 : 18
                                      )} ${ptFixed(isHeroSingle ? 24 : isSingleRow ? 18 : 13)}`,
                                }}
                              >
                                {renderTopAccent(acc)}
                                {renderWatermark(badgeStr, acc, isHeroSingle ? 46 : isSingleRow ? 36 : 30)}
                                {/* ZONE 1: Header */}
                                <div
                                  className="flex items-center border-b"
                                  style={{
                                    gap: ptFixed(isHeroSingle ? 14 : 11),
                                    paddingBottom: ptFixed(isHeroSingle ? 16 : isSingleRow ? 11 : 7),
                                    marginBottom: ptFixed(isHeroSingle ? 20 : isSingleRow ? 12 : 8),
                                    borderColor: cardBorder,
                                  }}
                                >
                                  <span
                                    className={`${
                                      isMinimal ? '' : isSwiss ? 'rounded-md' : 'rounded-full'
                                    } font-extrabold flex-shrink-0 text-center`}
                                    style={{
                                      backgroundColor: isMinimal ? 'transparent' : acc,
                                      color: isMinimal ? acc : isLightHex(acc) ? '#0F172A' : '#FFFFFF',
                                      fontSize: ptFixed(
                                        isMinimal
                                          ? isHeroSingle
                                            ? 26
                                            : isSingleRow
                                            ? 21
                                            : 17
                                          : isHeroSingle
                                          ? 15.5
                                          : isSingleRow
                                          ? 13
                                          : 11.5
                                      ),
                                      minWidth: isMinimal ? undefined : ptFixed(isHeroSingle ? 50 : isSingleRow ? 42 : 38),
                                      padding: isMinimal
                                        ? '0'
                                        : `${ptFixed(isHeroSingle ? 5 : isSingleRow ? 4 : 3)} ${ptFixed(
                                            isHeroSingle ? 12 : 8
                                          )}`,
                                    }}
                                  >
                                    {badgeStr}
                                  </span>
                                  <h3
                                    className="font-bold leading-snug flex-1"
                                    style={{
                                      color: blkText(bKey, theme.text_primary),
                                      fontSize: ptBlk(sizes.titlePt, bKey),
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
                                        color: blkText(bKey, theme.text_secondary),
                                        fontSize: ptBlk(sizes.detailPt, bKey),
                                        gap: ptFixed(8),
                                      }}
                                    >
                                      <span style={{ color: blkAccent(bKey, theme.secondary), fontWeight: 700 }}>•</span>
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
                                          borderColor: theme.is_dark ? theme.accent : cardBorder,
                                          color: theme.is_dark ? theme.accent : theme.primary,
                                          fontSize: ptBlk(hlFontPt, bKey),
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
                              </EditableSlideBlock>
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
                      {!isHidden('step_rail') && (
                        <EditableSlideBlock
                          editable={editable}
                          deleteTitle="Ẩn thanh tiến trình bước"
                          onDelete={() => hideSlideBlock(slide.id, 'step_rail')}
                          {...blockDragProps('step_rail', 'Thanh tiến trình')}
                          resizable={false}
                          className="relative grid flex-shrink-0 items-center"
                          style={{
                            gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))`,
                            columnGap: ptFixed(20),
                          }}
                        >
                          <div
                            className="absolute left-0 right-0"
                            style={{
                              top: '50%',
                              marginLeft: `${50 / n}%`,
                              marginRight: `${50 / n}%`,
                              transform: 'translateY(-50%)',
                            }}
                          >
                            <div
                              className={`w-full rounded-full ${
                                !editMode && activeAnimation === 'cascade_axis' ? 'anim-spine_draw' : ''
                              }`}
                              style={{
                                height: ptFixed(3.5),
                                background: `linear-gradient(90deg, ${theme.primary}, ${theme.secondary})`,
                                opacity: 0.45,
                              }}
                            />
                          </div>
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
                            const acc = blkAccent(`step_${idx}`, accentCycle[idx % accentCycle.length]);
                            return (
                              <div key={idx} className="relative z-10 flex justify-center">
                                <div
                                  className="rounded-full flex items-center justify-center font-extrabold shadow-md"
                                  style={{
                                    backgroundColor: acc,
                                    color: isLightHex(acc) ? '#0F172A' : '#FFFFFF',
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
                        </EditableSlideBlock>
                      )}

                      {/* Equal-Height Symmetric Step Cards (Subgrid locked & Draggable!) */}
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
                          const bKey = `step_${idx}`;
                          if (isHidden(bKey)) return <div key={idx} />;
                          const globalItemIdx = slide.chunkOffset + idx;
                          const a = animClass(idx + 1);
                          const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                          const cardBg = blkBg(bKey, theme.card_bg);
                          const cardBorder = blkBorder(bKey, theme.card_border);
                          const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                          return (
                            <EditableSlideBlock
                              key={idx}
                              editable={editable}
                              deleteTitle="Xóa bước này"
                              onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx)}
                              {...blockDragProps(bKey, `Bước ${idx + 1} • ${item.title}`, true)}
                              className={`group/step ${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                              style={{
                                ...a.style,
                                ...surf.surfaceStyle,
                                gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                                display: 'grid',
                                gridTemplateRows: 'subgrid',
                                padding: isMinimal
                                  ? `${ptFixed(16)} ${ptFixed(6)} ${ptFixed(8)} ${ptFixed(2)}`
                                  : `${ptFixed(22)} ${ptFixed(22)} ${ptFixed(18)}`,
                              }}
                            >
                              {renderTopAccent(acc)}
                              {renderWatermark(normalizeBadgeLabel(item, idx), acc, 34)}
                              {/* ZONE 1: Stage Title */}
                              <div
                                className="font-extrabold leading-snug border-b"
                                style={{
                                  color: blkText(bKey, theme.text_primary),
                                  fontSize: ptBlk(sizes.titlePt, bKey),
                                  paddingBottom: ptFixed(10),
                                  marginBottom: ptFixed(12),
                                  borderColor: cardBorder,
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
                                      color: blkText(bKey, theme.text_secondary),
                                      fontSize: ptBlk(sizes.detailPt, bKey),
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
                                        borderColor: theme.is_dark ? theme.accent : cardBorder,
                                        color: theme.is_dark ? theme.accent : theme.primary,
                                        fontSize: ptBlk(hlPt, bKey),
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
                            </EditableSlideBlock>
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
                      const bKey = `step_${idx}`;
                      if (isHidden(bKey)) return <div key={idx} />;
                      const globalItemIdx = slide.chunkOffset + idx;
                      const a = animClass(idx + 1);
                      const acc = blkAccent(bKey, accentCycle[idx % accentCycle.length]);
                      const cardBg = blkBg(bKey, theme.card_bg);
                      const cardBorder = blkBorder(bKey, theme.card_border);
                      const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                      const badgeStr = normalizeBadgeLabel(item, idx);
                      return (
                        <EditableSlideBlock
                          key={idx}
                          editable={editable}
                          deleteTitle="Xóa bước này"
                          onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx)}
                          {...blockDragProps(bKey, `Bước ${idx + 1} • ${item.title}`, true)}
                          className={`group/step ${surf.radiusClass} flex flex-col ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                          style={{
                            ...a.style,
                            ...surf.surfaceStyle,
                            padding: isMinimal
                              ? `${ptFixed(isHeroStep ? 20 : 14)} ${ptFixed(6)} ${ptFixed(8)} ${ptFixed(2)}`
                              : `${ptFixed(isHeroStep ? 28 : 19)} ${ptFixed(isHeroStep ? 34 : 18)} ${ptFixed(isHeroStep ? 24 : 14)}`,
                            gap: ptFixed(isHeroStep ? 18 : 8),
                          }}
                        >
                          {renderTopAccent(acc)}
                          {renderWatermark(badgeStr, acc, isHeroStep ? 44 : 30)}
                          <div
                            className="flex items-center border-b"
                            style={{
                              gap: ptFixed(isHeroStep ? 14 : 10),
                              paddingBottom: ptFixed(isHeroStep ? 14 : 7),
                              borderColor: cardBorder,
                            }}
                          >
                            <span
                              className="rounded-full flex items-center justify-center font-extrabold flex-shrink-0"
                              style={{
                                backgroundColor: acc,
                                color: isLightHex(acc) ? '#0F172A' : '#FFFFFF',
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
                                color: blkText(bKey, theme.text_primary),
                                fontSize: ptBlk(sizes.titlePt, bKey),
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
                                  color: blkText(bKey, theme.text_secondary),
                                  fontSize: ptBlk(sizes.detailPt, bKey),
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
                                borderColor: theme.is_dark ? theme.accent : cardBorder,
                                color: theme.is_dark ? theme.accent : theme.primary,
                                fontSize: ptBlk(hlPt, bKey),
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
                        </EditableSlideBlock>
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
                      const bKey = `cmp_${idx}`;
                      if (isHidden(bKey)) return <div key={idx} />;
                      const globalItemIdx = slide.chunkOffset + idx;
                      const a = animClass(idx + 1);
                      const hColor = blkAccent(bKey, idx === 0 ? theme.primary : theme.secondary);
                      const cardBg = blkBg(bKey, theme.card_bg);
                      const cardBorder = blkBorder(bKey, theme.card_border);
                      const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                      return (
                        <EditableSlideBlock
                          key={idx}
                          editable={editable}
                          deleteTitle="Xóa cột so sánh này"
                          onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, globalItemIdx)}
                          {...blockDragProps(bKey, `So sánh ${idx + 1} • ${item.title}`, true)}
                          className={`group/cmp ${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                          style={{
                            ...a.style,
                            ...surf.surfaceStyle,
                            gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                            display: 'grid',
                            gridTemplateRows: 'subgrid',
                          }}
                        >
                          <div
                            className={`font-bold leading-snug flex items-center ${
                              isMinimal ? 'border-b-2' : isSwiss ? 'rounded-t-[6px]' : 'rounded-t-2xl'
                            }`}
                            style={{
                              backgroundColor: isMinimal ? 'transparent' : hColor,
                              borderColor: isMinimal ? hColor : undefined,
                              color: isMinimal ? hColor : isLightHex(hColor) ? '#0F172A' : '#FFFFFF',
                              fontSize: ptBlk(sizes.titlePt, bKey),
                              padding: isMinimal
                                ? `${ptFixed(10)} ${ptFixed(4)} ${ptFixed(12)}`
                                : `${ptFixed(isSingleCmp ? 18 : 14)} ${ptFixed(isSingleCmp ? 30 : 22)}`,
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
                                className="group/det flex items-start leading-relaxed"
                                style={{
                                  color: blkText(bKey, theme.text_primary),
                                  fontSize: ptBlk(sizes.detailPt, bKey),
                                  gap: ptFixed(12),
                                }}
                              >
                                <span style={{ color: hColor, fontSize: ptBlk(sizes.detailPt - 2, bKey) }}>•</span>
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
                                {editable && item.details.length > 0 && (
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
                                className="opacity-0 group-hover/cmp:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity"
                              >
                                + Thêm dòng
                              </button>
                            )}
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
                                    borderColor: theme.is_dark ? theme.accent : cardBorder,
                                    color: theme.is_dark ? theme.accent : theme.primary,
                                    fontSize: ptBlk(cmpHlPt, bKey),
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
                        </EditableSlideBlock>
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
                        const bKey = `col_${cIdx}`;
                        if (isHidden(bKey)) return <div key={cIdx} />;
                        const { it: item, gIdx } = col[0];
                        const a = animClass(cIdx + 1);
                        const colAccent = blkAccent(bKey, cIdx === 0 ? theme.primary : theme.secondary);
                        const cardBg = blkBg(bKey, theme.card_bg);
                        const cardBorder = blkBorder(bKey, theme.card_border);
                        const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));

                        return (
                          <EditableSlideBlock
                            key={cIdx}
                            editable={editable}
                            deleteTitle="Xóa cột này"
                            onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, gIdx)}
                            {...blockDragProps(bKey, `Cột ${cIdx + 1} • ${item.title}`, true)}
                            className={`${surf.radiusClass} group/col ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                            style={{
                              ...a.style,
                              ...surf.surfaceStyle,
                              gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              padding: isMinimal
                                ? `${ptFixed(18)} ${ptFixed(8)} ${ptFixed(12)} ${ptFixed(16)}`
                                : `${ptFixed(isHeroSingleCol ? 26 : 20)} ${ptFixed(isHeroSingleCol ? 34 : 26)} ${ptFixed(isHeroSingleCol ? 26 : 20)} ${ptFixed(isHeroSingleCol ? 38 : 30)}`,
                            }}
                          >
                            <div
                              className={`pointer-events-none absolute left-0 ${isBento ? 'rounded-full' : ''}`}
                              style={{
                                top: isBento ? ptFixed(18) : 0,
                                bottom: isBento ? ptFixed(18) : 0,
                                left: isBento ? ptFixed(8) : 0,
                                width: ptFixed(isMinimal ? 3 : 5),
                                backgroundColor: colAccent,
                              }}
                            />
                            {renderWatermark(normalizeBadgeLabel(item, cIdx), colAccent, 40)}
                            <div
                              className="flex items-center border-b"
                              style={{
                                gap: ptFixed(isHeroSingleCol ? 14 : 12),
                                paddingBottom: ptFixed(isHeroSingleCol ? 16 : 12),
                                marginBottom: ptFixed(isHeroSingleCol ? 20 : 14),
                                borderColor: cardBorder,
                              }}
                            >
                              <span
                                className="rounded-full font-extrabold flex-shrink-0 text-center"
                                style={{
                                  backgroundColor: colAccent,
                                  color: isLightHex(colAccent) ? '#0F172A' : '#FFFFFF',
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
                                  color: blkText(bKey, theme.text_primary),
                                  fontSize: ptBlk(sizes.titlePt, bKey),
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
                                    color: blkText(bKey, theme.text_secondary),
                                    fontSize: ptBlk(sizes.detailPt, bKey),
                                    gap: ptFixed(10),
                                  }}
                                >
                                  <span style={{ color: blkAccent(bKey, theme.secondary), fontWeight: 700 }}>•</span>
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
                                      borderColor: theme.is_dark ? theme.accent : cardBorder,
                                      color: theme.is_dark ? theme.accent : theme.primary,
                                      fontSize: ptBlk(colHlPt, bKey),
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
                          </EditableSlideBlock>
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
                      const bKey = `col_${cIdx}`;
                      if (isHidden(bKey)) return <div key={cIdx} />;
                      const a = animClass(cIdx + 1);
                      const colAccent = blkAccent(bKey, cIdx === 0 ? theme.primary : theme.secondary);
                      const cardBg = blkBg(bKey, theme.card_bg);
                      const cardBorder = blkBorder(bKey, theme.card_border);
                      const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));

                      return (
                        <EditableSlideBlock
                          key={cIdx}
                          editable={editable}
                          deleteTitle="Ẩn cột này"
                          onDelete={() => hideSlideBlock(slide.id, bKey)}
                          {...blockDragProps(bKey, `Cột ${cIdx + 1}`, true)}
                          className={`${surf.radiusClass} flex flex-col group/col ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                          style={{
                            ...a.style,
                            ...surf.surfaceStyle,
                            padding: isMinimal
                              ? `${ptFixed(14)} ${ptFixed(8)} ${ptFixed(12)} ${ptFixed(16)}`
                              : `${ptFixed(20)} ${ptFixed(26)} ${ptFixed(20)} ${ptFixed(30)}`,
                          }}
                        >
                          <div
                            className={`pointer-events-none absolute ${isBento ? 'rounded-full' : ''}`}
                            style={{
                              top: isBento ? ptFixed(18) : 0,
                              bottom: isBento ? ptFixed(18) : 0,
                              left: isBento ? ptFixed(8) : 0,
                              width: ptFixed(isMinimal ? 3 : 5),
                              backgroundColor: colAccent,
                            }}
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
                                    color: blkText(bKey, theme.text_primary),
                                    fontSize: ptBlk(sizes.titlePt, bKey),
                                  }}
                                >
                                  {item.label && (
                                    <span
                                      style={{
                                        color: colAccent,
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
                                    className="group/det flex items-start leading-snug"
                                    style={{
                                      color: blkText(bKey, theme.text_secondary),
                                      fontSize: ptBlk(sizes.detailPt, bKey),
                                      gap: ptFixed(9),
                                      paddingLeft: ptFixed(4),
                                    }}
                                  >
                                    <span style={{ color: blkAccent(bKey, theme.secondary), fontWeight: 700 }}>•</span>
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
                                {item.highlight && (
                                  <div
                                    className="font-bold italic leading-snug"
                                    style={{
                                      color: theme.is_dark ? theme.accent : theme.secondary,
                                      fontSize: ptBlk(sizes.highlightPt, bKey),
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
                        </EditableSlideBlock>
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
                    {!isHidden('hl_banner') && (
                      <EditableSlideBlock
                        editable={editable}
                        deleteTitle="Ẩn khung Trọng tâm"
                        onDelete={() => hideSlideBlock(slide.id, 'hl_banner')}
                        {...blockDragProps('hl_banner', 'Khung Trọng tâm', true)}
                        className={`rounded-2xl border-2 flex items-center flex-shrink-0 ${animClass(1).className}`}
                        style={{
                          ...animClass(1).style,
                          backgroundColor: blkBg(
                            'hl_banner',
                            theme.is_dark ? theme.card_bg : theme.primary
                          ),
                          borderColor: blkBorder(
                            'hl_banner',
                            blkAccent('hl_banner', theme.accent)
                          ),
                          color:
                            blkOffset('hl_banner')?.text_color ||
                            (theme.is_dark
                              ? theme.accent
                              : isLightHex(blkBg('hl_banner', theme.primary))
                              ? '#0F172A'
                              : '#FFFFFF'),
                          padding: `${ptFixed(16)} ${ptFixed(24)}`,
                        }}
                      >
                        <p
                          className="font-bold leading-snug"
                          style={{ fontSize: ptBlk(spotlight.length < 90 ? 18.5 : 16, 'hl_banner') }}
                        >
                          ★ TRỌNG TÂM: {spotlight}
                        </p>
                      </EditableSlideBlock>
                    )}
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
                        const bKey = `hl_card_${idx}`;
                        if (isHidden(bKey)) return <div key={idx} />;
                        const gIdx = slide.chunkOffset + idx;
                        const a = animClass(idx + 2);
                        const cardBg = blkBg(bKey, theme.card_bg);
                        const cardBorder = blkBorder(bKey, theme.card_border);
                        const acc = blkAccent(bKey, theme.is_dark ? theme.accent : theme.primary);
                        const surf = getCardStyle(cardBg, cardBorder, Boolean(blkOffset(bKey)?.bg_color));
                        return (
                          <EditableSlideBlock
                            key={idx}
                            editable={editable}
                            deleteTitle="Xóa thẻ này"
                            onDelete={() => deleteSubItem(slide.chIdx, slide.secIdx, gIdx)}
                            {...blockDragProps(bKey, `Thẻ trọng tâm ${idx + 1}`, true)}
                            className={`group/hlcard ${surf.radiusClass} ${editable ? '' : 'overflow-hidden'} ${a.className}`}
                            style={{
                              ...a.style,
                              ...surf.surfaceStyle,
                              gridRow: '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              padding: isMinimal
                                ? `${ptFixed(16)} ${ptFixed(8)} ${ptFixed(10)} ${ptFixed(2)}`
                                : `${ptFixed(22)} ${ptFixed(24)} ${ptFixed(18)}`,
                            }}
                          >
                            {renderTopAccent(acc)}
                            {renderWatermark(normalizeBadgeLabel(item, idx), acc, 34)}
                            <div
                              className="font-bold leading-snug border-b flex items-center"
                              style={{
                                color: blkText(bKey, theme.text_primary),
                                fontSize: ptBlk(sizes.titlePt, bKey),
                                paddingBottom: ptFixed(10),
                                marginBottom: ptFixed(10),
                                borderColor: cardBorder,
                              }}
                            >
                              <span style={{ color: acc, marginRight: ptFixed(8) }}>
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
                                  className="group/det flex items-start leading-snug"
                                  style={{
                                    color: blkText(bKey, theme.text_secondary),
                                    fontSize: ptBlk(sizes.detailPt, bKey),
                                    gap: ptFixed(9),
                                  }}
                                >
                                  <span style={{ color: blkAccent(bKey, theme.secondary), fontWeight: 700 }}>•</span>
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
                                  className="opacity-0 group-hover/hlcard:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity"
                                >
                                  + Thêm dòng
                                </button>
                              )}
                            </div>
                          </EditableSlideBlock>
                        );
                      })}
                    </div>
                  </div>
                );
              })()}

              {/* BULLETS LAYOUT */}
              {(slide.layout === 'bullets' || slide.layout === 'auto') && !isHidden('bullets_card') && (() => {
                const bKey = 'bullets_card';
                const few = slide.items.length <= 2;
                const sizes = computeAdaptivePt(
                  slide.items,
                  few ? 22 : slide.items.length === 3 ? 19.5 : 17,
                  few ? 18.5 : slide.items.length === 3 ? 16.5 : 14.8,
                  230,
                  380,
                  false
                );
                const surf = getCardStyle(
                  blkBg(bKey, theme.card_bg),
                  blkBorder(bKey, theme.card_border),
                  Boolean(blkOffset(bKey)?.bg_color)
                );
                return (
                  <EditableSlideBlock
                    editable={editable}
                    deleteTitle="Ẩn khung danh sách nội dung"
                    onDelete={() => hideSlideBlock(slide.id, bKey)}
                    {...blockDragProps(bKey, 'Khung Danh sách nội dung', true)}
                    className={`${surf.radiusClass} h-full flex flex-col ${
                      few ? 'justify-center' : ''
                    } ${editable ? '' : 'overflow-hidden'} ${animClass(1).className}`}
                    style={{
                      ...animClass(1).style,
                      ...surf.surfaceStyle,
                      padding: isMinimal
                        ? `${ptFixed(16)} ${ptFixed(6)}`
                        : `${ptFixed(24)} ${ptFixed(30)}`,
                      gap: ptFixed(16),
                    }}
                  >
                    {renderTopAccent(blkAccent(bKey, theme.primary))}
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
                              color: blkText(bKey, theme.text_primary),
                              fontSize: ptBlk(sizes.titlePt, bKey),
                            }}
                          >
                            {item.label && (
                              <span
                                style={{
                                  color: blkAccent(bKey, theme.is_dark ? theme.accent : theme.primary),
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
                              className="group/det flex items-start leading-snug"
                              style={{
                                color: blkText(bKey, theme.text_secondary),
                                fontSize: ptBlk(sizes.detailPt, bKey),
                                gap: ptFixed(10),
                                paddingLeft: ptFixed(14),
                              }}
                            >
                              <span style={{ color: blkAccent(bKey, theme.secondary), fontWeight: 700 }}>•</span>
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
                              className="opacity-0 group-hover/bitem:opacity-100 self-start text-[11px] font-bold text-blue-600 hover:underline transition-opacity pl-3"
                            >
                              + Thêm dòng
                            </button>
                          )}
                          {item.highlight && (
                            <div
                              className="font-bold italic"
                              style={{
                                color: theme.is_dark ? theme.accent : theme.secondary,
                                fontSize: ptBlk(sizes.highlightPt, bKey),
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
                  </EditableSlideBlock>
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
                {...blockDragProps('closing_title', 'Lời cảm ơn')}
              >
                <h2
                  {...animClass(0)}
                  className="font-extrabold tracking-wide"
                  style={{
                    color: blkOffset('closing_title')?.text_color || titleColorOverride || coverTextColor,
                    fontSize: ptBlk(44, 'closing_title'),
                  }}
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
                {...blockDragProps('closing_divider', 'Thanh gạch ngang')}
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
                {...blockDragProps('closing_subtitle', 'Tên bài thuyết trình')}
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
                {...blockDragProps('closing_meta', 'Thông tin cuối / Q&A')}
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
          onSelect={(id) => {
            if (id) setSelectedBlock(null);
            setSelectedElId(id);
          }}
          onChangeElement={updateOverlayElement}
          onDeleteElement={deleteOverlayElement}
          onDuplicateElement={duplicateOverlayElement}
          onSnapGuidesChange={setSnapGuides}
        />

        {/* SMART ALIGNMENT SNAP GUIDES OVERLAY */}
        {editable && snapGuides && (
          <div className="pointer-events-none absolute inset-0 z-50">
            {snapGuides.vertical.map((xPct, i) => (
              <div
                key={`v-${i}`}
                className="absolute top-0 bottom-0 border-l border-dashed border-fuchsia-500/90"
                style={{ left: `${xPct}%` }}
              />
            ))}
            {snapGuides.horizontal.map((yPct, i) => (
              <div
                key={`h-${i}`}
                className="absolute left-0 right-0 border-t border-dashed border-fuchsia-500/90"
                style={{ top: `${yPct}%` }}
              />
            ))}
          </div>
        )}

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
          <button
            type="button"
            onClick={() => addOverlayElement('line')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn đường kẻ phân cách"
          >
            <Minus className="w-3.5 h-3.5 text-slate-600" />
          </button>
          <button
            type="button"
            onClick={() => addOverlayElement('badge')}
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-blue-50 text-slate-700"
            title="Chèn huy hiệu / nhãn nổi bật"
          >
            <Tag className="w-3.5 h-3.5 text-violet-600" />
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
            selectedBlock={selectedBlock}
            onUpdateOverride={(patch) => updateSlideOverride(currentSlide.id, patch)}
            onResetOverride={() => {
              resetCurrentOverride();
              setSelectedBlock(null);
            }}
            onApplyBackgroundToAll={applyBackgroundToAll}
            onClearCustomBackground={clearCustomBackground}
            onApplyEffectsToAll={applyEffectsToAll}
            onChangeDesignStyle={(ds) => updateGlobalStyle({ design_style: ds })}
            onReplayAnimation={replayAnimations}
            onUpdateBlockOffset={(blockKey, patch) =>
              patchSlideBlockOffset(currentSlide.id, blockKey, patch)
            }
            onResetBlockOffset={(blockKey) => resetSingleBlockOffset(currentSlide.id, blockKey)}
            onHideBlock={(blockKey) => hideSlideBlock(currentSlide.id, blockKey)}
            onDeselectBlock={() => setSelectedBlock(null)}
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
