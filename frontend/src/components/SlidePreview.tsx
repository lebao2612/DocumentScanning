import React, { useEffect, useMemo, useRef, useState } from 'react';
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
} from 'lucide-react';
import {
  LayoutType,
  LessonPlan,
  OverlayElement,
  OverlayKind,
  PresentationStyle,
  SectionItem,
  SlideOverride,
  SubItem,
  TextAlignType,
  ThemeSpec,
} from '../types';
import { FONT_OPTIONS, getThemeById } from '../data/themes';
import { getThemePreviewUrl } from '../services/api';
import { InlineEditableText } from './InlineEditableText';
import { OverlayCanvasLayer } from './OverlayCanvasLayer';
import { SlideInspector } from './SlideInspector';

interface SlidePreviewProps {
  plan: LessonPlan;
  onPlanChange: (updated: LessonPlan) => void;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
}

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

const formatSectionTitle = (sec: SectionItem): string => {
  const header = (sec.header || '').trim();
  const num = (sec.numbering || '').trim().replace(/\.$/, '');
  if (num && !header.toLowerCase().startsWith(`${num.toLowerCase()}.`)) {
    return `${num}. ${header}`;
  }
  return header || 'Nội dung chính';
};

const resolveLayout = (sec: SectionItem): LayoutType => {
  if (sec.layout && sec.layout !== 'auto') return sec.layout;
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
  if (!items.length) return [{ items: [], offset: 0 }];

  const budgets: Record<LayoutType, [number, number, number, number]> = {
    cards: [4, 16, 34, 4],
    numbered_steps: [6, 15, 48, 3],
    comparison: [2, 16, 40, 5],
    two_columns: [4, 14, 40, 5],
    highlight: [2, 12, 42, 4],
    bullets: [4, 11, 68, 5],
    auto: [4, 12, 52, 5],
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
        estimateItemVisualLines(item, 34) >= 6 ||
        (Boolean(item.highlight?.trim()) && (item.details?.length || 0) >= 2)
    );
    if (hasHeavyCard) maxItems = 3;
  }

  if (layout === 'numbered_steps') {
    const avgLines =
      expanded.reduce((s, { item }) => s + estimateItemVisualLines(item, 48), 0) /
      Math.max(1, expanded.length);
    if (avgLines >= 3.2) maxItems = 4;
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
        sections: ch.sections.slice(0, 5).map((s, sIdx) => ({
          num: (s.numbering || `${sIdx + 1}`).trim().replace(/\.$/, ''),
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
          numbering: sec.numbering,
          rawHeader: sec.header,
          title: chunks.length > 1 ? `${baseTitle} (${chunkIdx + 1}/${chunks.length})` : baseTitle,
          summary: chunkIdx === 0 ? sec.summary : null,
          layout: resolved,
          items: chunk.items,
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
  if (slide.layout === 'cards' || slide.layout === 'numbered_steps') return slide.items.length + 1;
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
}) => {
  const slides = useMemo(() => buildSlides(plan), [plan]);
  const imgInputRef = useRef<HTMLInputElement | null>(null);

  const [currentIdx, setCurrentIdx] = useState(0);
  const [animKey, setAnimKey] = useState(0);
  const [revealedSteps, setRevealedSteps] = useState(99);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [editMode, setEditMode] = useState(true);
  const [selectedElId, setSelectedElId] = useState<string | null>(null);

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
        e.key === 'PageDown' ||
        (isFullscreen && (e.key === ' ' || e.key === 'Enter'))
      ) {
        e.preventDefault();
        goNext();
      } else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {
        e.preventDefault();
        goPrev();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });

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

  const resetCurrentOverride = () => {
    const next = { ...(plan.slide_overrides || {}) };
    const existing = next[currentSlide.id];
    if (existing) {
      next[currentSlide.id] = {
        speaker_notes: existing.speaker_notes || null,
        elements: existing.elements || [],
      };
    }
    onPlanChange({ ...plan, slide_overrides: next });
  };

  // Overlay element CRUD
  const addOverlayElement = (kind: OverlayKind, imageData?: string) => {
    setEditMode(true);
    const id = `el-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const defaults: Record<OverlayKind, Partial<OverlayElement>> = {
      text: {
        x: 34,
        y: 38,
        w: 32,
        h: 16,
        text: 'Khung chữ mới',
        fill_color: '#FFFFFF',
        border_color: activeTheme.primary,
        text_color: '#0F172A',
        font_size: 18,
        bold: true,
        align: 'center',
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

    const customBgImg = ov.custom_bg_image || plan.style?.custom_bg_image;
    const bgUrl = getThemePreviewUrl(theme.id, variant);
    const isHero = variant !== 'content';

    const bgStyle: React.CSSProperties = {
      containerType: 'inline-size',
      fontFamily: sFont,
      textAlign: ov.text_align || undefined,
      fontWeight: ov.bold ? 700 : undefined,
      fontStyle: ov.italic ? 'italic' : undefined,
      textDecoration: ov.underline ? 'underline' : undefined,
      ...(ov.custom_bg_color
        ? { backgroundColor: ov.custom_bg_color }
        : customBgImg
        ? {
            backgroundImage: `url("${customBgImg}")`,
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

    return (
      <div
        key={`${slide.id}-${animKey}`}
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
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(16), maxWidth: '88%' }}>
              <h1
                {...animClass(1)}
                className="font-extrabold leading-tight tracking-tight"
                style={{
                  color: textColorOverride || theme.cover_text,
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
              <div
                {...animClass(1)}
                className="rounded-full"
                style={{ backgroundColor: theme.accent, height: ptFixed(6), width: ptFixed(120) }}
              />
              {(slide.subtitle || editable) && (
                <p
                  {...animClass(2)}
                  className="font-medium leading-snug"
                  style={{ color: textColorOverride || theme.cover_muted, fontSize: pt(21) }}
                >
                  <InlineEditableText
                    editable={editable}
                    placeholder="Thêm phụ đề bài giảng..."
                    value={slide.subtitle || ''}
                    onChange={(v) => onPlanChange({ ...plan, subtitle: v })}
                  />
                </p>
              )}
            </div>

            <div {...animClass(3)} style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(5) }}>
              <div
                className="font-bold"
                style={{ color: textColorOverride || theme.cover_text, fontSize: pt(18.5) }}
              >
                Người trình bày:{' '}
                <InlineEditableText
                  editable={editable}
                  value={slide.teacher || 'Giáo viên / Giảng viên'}
                  onChange={(v) => onPlanChange({ ...plan, teacher_name: v })}
                />
              </div>
              <div style={{ color: theme.cover_muted, fontSize: pt(15.5) }}>
                {slide.chapterCount} Chương • {slide.sectionCount} Mục nội dung chính
              </div>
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
          const titlePt = isSingleRow ? (cols === 3 ? 18.5 : 21) : 16;
          const secPt = isSingleRow ? (cols === 3 ? 14.5 : 16.5) : 13;

          return (
            <div
              className="flex-1 flex flex-col overflow-hidden"
              style={{ padding: `${ptFixed(22)} ${ptFixed(46)} ${ptFixed(38)}` }}
            >
              <div {...animClass(0)} className="flex-shrink-0" style={{ marginBottom: ptFixed(14) }}>
                <span
                  className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                  style={{
                    backgroundColor: theme.badge_bg,
                    color: theme.badge_text,
                    fontSize: ptFixed(11),
                    padding: `${ptFixed(4)} ${ptFixed(14)}`,
                  }}
                >
                  TỔNG QUAN
                </span>
                <h2
                  className="font-extrabold leading-tight"
                  style={{
                    color: textColorOverride || (theme.is_dark ? theme.primary : theme.text_primary),
                    fontSize: pt(27),
                    marginTop: ptFixed(5),
                  }}
                >
                  Mục Lục Nội Dung Bài Giảng
                </h2>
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
                            style={{ gap: ptFixed(isSingleRow ? 10 : 6) }}
                          >
                            {ch.sections.map((sec, sIdx) => (
                              <div
                                key={sIdx}
                                className="flex items-start leading-snug rounded-xl"
                                style={{
                                  gap: ptFixed(10),
                                  padding: `${ptFixed(isSingleRow ? 7 : 4)} ${ptFixed(10)}`,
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
                                    fontSize: ptFixed(Math.max(11, secPt - 2)),
                                    minWidth: ptFixed(28),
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
            <div {...animClass(0)}>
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
            </div>
            <h2
              {...animClass(1)}
              className="font-extrabold leading-tight"
              style={{
                color: textColorOverride || theme.cover_text,
                fontSize: pt(slide.title.length < 38 ? 44 : 36),
                maxWidth: '90%',
              }}
            >
              <InlineEditableText
                editable={editable}
                multiline
                value={slide.title}
                onChange={(v) => mutateChapter(slide.chIdx, (c) => ({ ...c, title: v }))}
              />
            </h2>
            {(slide.overview || editable) && (
              <p
                {...animClass(2)}
                className="leading-relaxed"
                style={{
                  color: textColorOverride || theme.cover_muted,
                  fontSize: pt(19.5),
                  maxWidth: '86%',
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
            )}
            {slide.sections.length > 0 && (
              <div
                {...animClass(3)}
                style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(10), marginTop: ptFixed(10) }}
              >
                {slide.sections.map((s, i) => (
                  <div
                    key={i}
                    className="font-bold flex items-center"
                    style={{
                      color: textColorOverride || theme.cover_text,
                      fontSize: pt(18),
                      gap: ptFixed(10),
                    }}
                  >
                    <span style={{ color: theme.accent }}>▸</span>
                    <span>{s}</span>
                  </div>
                ))}
              </div>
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
              <span
                className="inline-block rounded-full font-extrabold uppercase tracking-wider"
                style={{
                  backgroundColor: theme.badge_bg,
                  color: theme.badge_text,
                  fontSize: ptFixed(11),
                  padding: `${ptFixed(4)} ${ptFixed(14)}`,
                }}
              >
                {slide.chapterBadge}
              </span>
              <h2
                className="font-extrabold leading-tight"
                style={{
                  color: textColorOverride || (theme.is_dark ? theme.primary : theme.text_primary),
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
              {(slide.summary || editable) && slide.chunkIdx === 0 && (
                <p
                  className="italic leading-snug"
                  style={{
                    color: textColorOverride || theme.text_secondary,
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
              )}
            </div>

            {/* Body Layouts */}
            <div className="flex-1 min-h-0 overflow-hidden">
              {/* CARDS LAYOUT */}
              {slide.layout === 'cards' && (() => {
                const isSingleRow = slide.items.length <= 3;
                const cols = isSingleRow ? Math.max(1, slide.items.length) : 2;
                const sizes = computeAdaptivePt(
                  slide.items,
                  isSingleRow ? 20 : 17.5,
                  isSingleRow ? 17 : 14,
                  isSingleRow ? 220 : 160,
                  isSingleRow ? 340 : 260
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
                      const hlFontPt = maxHl > 62 ? 13.5 : 14.2;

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
                                className={`rounded-2xl border overflow-hidden group/card ${a.className}`}
                                style={{
                                  ...a.style,
                                  gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                                  display: 'grid',
                                  gridTemplateRows: 'subgrid',
                                  backgroundColor: theme.card_bg,
                                  borderColor: theme.card_border,
                                  borderTopWidth: ptFixed(5),
                                  borderTopColor: acc,
                                  padding: `${ptFixed(isSingleRow ? 16 : 11)} ${ptFixed(isSingleRow ? 20 : 18)}`,
                                }}
                              >
                                {/* ZONE 1: Header */}
                                <div
                                  className="flex items-center border-b"
                                  style={{
                                    gap: ptFixed(11),
                                    paddingBottom: ptFixed(isSingleRow ? 11 : 7),
                                    marginBottom: ptFixed(isSingleRow ? 12 : 8),
                                    borderColor: theme.card_border,
                                  }}
                                >
                                  <span
                                    className="rounded-full font-extrabold text-white flex-shrink-0 text-center"
                                    style={{
                                      backgroundColor: acc,
                                      fontSize: ptFixed(isSingleRow ? 13 : 11.5),
                                      minWidth: ptFixed(isSingleRow ? 42 : 38),
                                      padding: `${ptFixed(isSingleRow ? 4 : 3)} ${ptFixed(8)}`,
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
                                  style={{ gap: ptFixed(isSingleRow ? 9 : 5) }}
                                >
                                  {item.details.map((d, di) => (
                                    <div
                                      key={di}
                                      className="flex items-start leading-snug"
                                      style={{
                                        color: textColorOverride || theme.text_secondary,
                                        fontSize: pt(sizes.detailPt),
                                        gap: ptFixed(8),
                                      }}
                                    >
                                      <span style={{ color: theme.secondary, fontWeight: 700 }}>▸</span>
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

              {/* NUMBERED STEPS LAYOUT */}
              {slide.layout === 'numbered_steps' && (() => {
                const oneCol = slide.items.length <= 4;
                const sizes = computeAdaptivePt(slide.items, oneCol ? 20 : 18, oneCol ? 16.5 : 15);
                return (
                  <div
                    className={`grid h-full ${oneCol ? 'grid-cols-1' : 'grid-cols-2'}`}
                    style={{ gap: ptFixed(14) }}
                  >
                    {slide.items.map((item, idx) => {
                      const globalItemIdx = slide.chunkOffset + idx;
                      const a = animClass(idx + 1);
                      return (
                        <div
                          key={idx}
                          className={`rounded-2xl border flex items-center overflow-hidden ${a.className}`}
                          style={{
                            ...a.style,
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                            padding: `${ptFixed(12)} ${ptFixed(20)}`,
                            gap: ptFixed(16),
                          }}
                        >
                          <div
                            className="rounded-xl flex items-center justify-center font-extrabold text-white flex-shrink-0"
                            style={{
                              backgroundColor: idx % 2 === 0 ? theme.primary : theme.secondary,
                              width: ptFixed(oneCol ? 52 : 46),
                              height: ptFixed(oneCol ? 42 : 38),
                              fontSize: ptFixed(oneCol ? 17 : 15.5),
                            }}
                          >
                            {normalizeBadgeLabel(item, idx)}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div
                              className="font-bold leading-snug"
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
                            {item.details.length > 0 && (
                              <div
                                className="leading-snug"
                                style={{
                                  color: textColorOverride || theme.text_secondary,
                                  fontSize: pt(sizes.detailPt),
                                  marginTop: ptFixed(3),
                                }}
                              >
                                <InlineEditableText
                                  editable={editable}
                                  value={item.details.join(' • ')}
                                  onChange={(v) =>
                                    mutateSubItem(slide.chIdx, slide.secIdx, globalItemIdx, (it) => ({
                                      ...it,
                                      details: v.split('•').map((s) => s.trim()).filter(Boolean),
                                    }))
                                  }
                                />
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                );
              })()}

              {/* COMPARISON LAYOUT */}
              {slide.layout === 'comparison' && (() => {
                const pair = slide.items.slice(0, 2);
                const sizes = computeAdaptivePt(pair, 20, 17.5, 220, 340);
                const rowHasHl = pair.some((it) => Boolean(it.highlight?.trim()));
                return (
                  <div
                    className="grid h-full"
                    style={{
                      gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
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
                          className={`rounded-2xl border overflow-hidden ${a.className}`}
                          style={{
                            ...a.style,
                            gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                            display: 'grid',
                            gridTemplateRows: 'subgrid',
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                          }}
                        >
                          <div
                            className="text-white font-bold leading-snug flex items-center"
                            style={{
                              backgroundColor: hColor,
                              fontSize: pt(sizes.titlePt),
                              padding: `${ptFixed(14)} ${ptFixed(22)}`,
                            }}
                          >
                            {normalizeBadgeLabel(item, idx)} •{' '}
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
                          <div
                            className="flex flex-col overflow-hidden min-h-0"
                            style={{
                              padding: `${ptFixed(20)} ${ptFixed(24)} ${rowHasHl ? ptFixed(8) : ptFixed(20)}`,
                              gap: ptFixed(12),
                            }}
                          >
                            {(item.details.length ? item.details : [item.title]).map((d, di) => (
                              <div
                                key={di}
                                className="flex items-start leading-relaxed"
                                style={{
                                  color: textColorOverride || theme.text_primary,
                                  fontSize: pt(sizes.detailPt),
                                  gap: ptFixed(10),
                                }}
                              >
                                <span style={{ color: hColor, fontSize: pt(sizes.detailPt - 2) }}>●</span>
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
                              style={{ padding: `${ptFixed(8)} ${ptFixed(22)} ${ptFixed(18)}` }}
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
                                    fontSize: pt(14.5),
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
                const maxColItems = Math.max(...nonEmpty.map((c) => c.length), 1);

                const sizes = computeAdaptivePt(
                  slide.items,
                  bothSingle ? 21.5 : maxColItems === 2 ? 18.5 : 16,
                  bothSingle ? 18 : maxColItems === 2 ? 15.5 : 13.8,
                  240,
                  380,
                  bothSingle
                );

                if (bothSingle) {
                  const rowHasHl = nonEmpty.some((c) => Boolean(c[0].it.highlight?.trim()));
                  return (
                    <div
                      className="grid h-full"
                      style={{
                        gridTemplateColumns: `repeat(${nonEmpty.length}, minmax(0, 1fr))`,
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
                            className={`rounded-2xl border overflow-hidden group/col ${a.className}`}
                            style={{
                              ...a.style,
                              gridRow: rowHasHl ? '1 / span 3' : '1 / span 2',
                              display: 'grid',
                              gridTemplateRows: 'subgrid',
                              backgroundColor: theme.card_bg,
                              borderColor: theme.card_border,
                              borderLeftWidth: ptFixed(6),
                              borderLeftColor: colAccent,
                              padding: `${ptFixed(20)} ${ptFixed(26)}`,
                            }}
                          >
                            <div
                              className="flex items-center border-b"
                              style={{
                                gap: ptFixed(12),
                                paddingBottom: ptFixed(12),
                                marginBottom: ptFixed(14),
                                borderColor: theme.card_border,
                              }}
                            >
                              <span
                                className="rounded-full font-extrabold text-white flex-shrink-0 text-center"
                                style={{
                                  backgroundColor: colAccent,
                                  fontSize: ptFixed(13.5),
                                  minWidth: ptFixed(44),
                                  padding: `${ptFixed(4)} ${ptFixed(9)}`,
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
                              style={{ gap: ptFixed(11) }}
                            >
                              {item.details.map((d, di) => (
                                <div
                                  key={di}
                                  className="flex items-start leading-snug"
                                  style={{
                                    color: textColorOverride || theme.text_secondary,
                                    fontSize: pt(sizes.detailPt),
                                    gap: ptFixed(10),
                                  }}
                                >
                                  <span style={{ color: theme.secondary, fontWeight: 700 }}>▸</span>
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
                                      fontSize: pt(14.5),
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
                  <div className="grid grid-cols-2 h-full" style={{ gap: ptFixed(22) }}>
                    {nonEmpty.map((col, cIdx) => {
                      const a = animClass(cIdx + 1);
                      const colAccent = cIdx === 0 ? theme.primary : theme.secondary;

                      return (
                        <div
                          key={cIdx}
                          className={`rounded-2xl border flex flex-col overflow-hidden ${a.className}`}
                          style={{
                            ...a.style,
                            backgroundColor: theme.card_bg,
                            borderColor: theme.card_border,
                            borderLeftWidth: ptFixed(6),
                            borderLeftColor: colAccent,
                            padding: `${ptFixed(20)} ${ptFixed(26)}`,
                          }}
                        >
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
                                    <span style={{ color: theme.secondary, fontWeight: 700 }}>▸</span>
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
                const sizes = computeAdaptivePt(pair, 20, 16.5);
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
                            className={`rounded-2xl border overflow-hidden ${a.className}`}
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
                                  <span style={{ color: theme.secondary, fontWeight: 700 }}>▸</span>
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
                          style={{ display: 'flex', flexDirection: 'column', gap: ptFixed(7) }}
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
                                gap: ptFixed(10),
                                paddingLeft: ptFixed(14),
                              }}
                            >
                              <span style={{ color: theme.secondary, fontWeight: 700 }}>▸</span>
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
            <h2
              {...animClass(0)}
              className="font-extrabold tracking-wide"
              style={{ color: textColorOverride || theme.cover_text, fontSize: pt(44) }}
            >
              CẢM ƠN ĐÃ LẮNG NGHE!
            </h2>
            <div
              {...animClass(1)}
              className="rounded-full"
              style={{ backgroundColor: theme.accent, height: ptFixed(6), width: ptFixed(140) }}
            />
            <div
              {...animClass(1)}
              className="font-bold"
              style={{ color: textColorOverride || theme.cover_muted, fontSize: pt(22) }}
            >
              {slide.title}
            </div>
            {slide.meta && (
              <div {...animClass(2)} style={{ color: theme.cover_muted, fontSize: pt(15.5) }}>
                {slide.meta}
              </div>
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
              <span className="truncate max-w-[70%]" style={{ color: theme.text_secondary }}>
                {plan.title || 'Giáo Án Số Hóa AI'}
              </span>
              <span className="font-bold" style={{ color: theme.primary }}>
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

          <input
            type="color"
            value={currentOverride.text_color || activeTheme.text_primary}
            onChange={(e) => updateSlideOverride(currentSlide.id, { text_color: e.target.value })}
            className="w-7 h-7 rounded-lg border border-slate-200 cursor-pointer p-0.5"
            title="Đổi màu chữ slide"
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
        <div className="xl:col-span-2 bg-white rounded-2xl border border-slate-200 shadow-sm p-3 space-y-2.5">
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
                  <strong className="text-blue-700">Chế độ Sửa:</strong> Nhấp trực tiếp lên chữ để sửa • Kéo thả các đối tượng đã chèn • Phím <kbd className="px-1 bg-white border rounded">←</kbd> <kbd className="px-1 bg-white border rounded">→</kbd> chuyển slide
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

            <div className="flex items-center space-x-1 flex-shrink-0">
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
              {currentOverride.speaker_notes && (
                <span className="text-[10px] font-semibold text-emerald-600">Đã lưu</span>
              )}
            </div>
            <textarea
              rows={2}
              value={currentOverride.speaker_notes || ''}
              onChange={(e) =>
                updateSlideOverride(currentSlide.id, { speaker_notes: e.target.value })
              }
              placeholder="Ghi lời thoại, ý nhấn mạnh hoặc ví dụ nói thêm khi thuyết trình slide này..."
              className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-700 outline-none focus:border-blue-400 resize-y"
            />
          </div>
        </div>

        {/* RIGHT PANE: POWERPOINT INSPECTOR */}
        <div className="xl:col-span-3">
          <SlideInspector
            slideId={currentSlide.id}
            slideKind={currentSlide.kind}
            currentLayout={currentSlide.kind === 'content' ? currentSlide.layout : undefined}
            globalStyle={plan.style}
            override={currentOverride}
            selectedElement={selectedElement}
            onUpdateOverride={(patch) => updateSlideOverride(currentSlide.id, patch)}
            onResetOverride={resetCurrentOverride}
            onUpdateGlobalStyle={updateGlobalStyle}
            onChangeLayout={
              currentSlide.kind === 'content'
                ? (layout) =>
                    mutateSection(currentSlide.chIdx, currentSlide.secIdx, (s) => ({
                      ...s,
                      layout,
                    }))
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
              • Phím ← / → / Space để chuyển • ESC để thoát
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
