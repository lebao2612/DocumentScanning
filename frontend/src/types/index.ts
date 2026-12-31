export type OutputFormat = 'docx' | 'pptx';
export type PresentationMode = 'lesson_plan' | 'research_deck';

export type LayoutType =
  | 'auto'
  | 'bullets'
  | 'two_columns'
  | 'cards'
  | 'numbered_steps'
  | 'comparison'
  | 'highlight'
  | 'stats_kpi'
  | 'chart'
  | 'table'
  | 'timeline';

export type ChartKind = 'bar' | 'line' | 'pie';
export type DesignStyle = 'modern_bento' | 'editorial_minimal' | 'bold_swiss' | 'classic_card';
export type TransitionType =
  | 'cover_slide'
  | 'reveal'
  | 'fade'
  | 'push'
  | 'wipe'
  | 'zoom'
  | 'split'
  | 'dissolve'
  | 'strips'
  | 'none';
export type AnimationType =
  | 'stagger_slide'
  | 'pop_spring'
  | 'blur_reveal'
  | 'cascade_axis'
  | 'fly_in'
  | 'fade_in'
  | 'wipe_in'
  | 'zoom_in'
  | 'none';
export type AnimationTrigger = 'auto' | 'on_click';
export type TextAlignType = 'left' | 'center' | 'right';
export type OverlayKind =
  | 'text'
  | 'image'
  | 'rect'
  | 'circle'
  | 'arrow'
  | 'callout'
  | 'line'
  | 'badge';
export type DocxPageSize = 'A4' | 'Letter';

export interface ChartSeries {
  name: string;
  values: number[];
}

export interface ChartData {
  chart_type: ChartKind;
  title?: string | null;
  unit?: string | null;
  categories: string[];
  series: ChartSeries[];
  source_note?: string | null;
}

export interface TableData {
  headers: string[];
  rows: string[][];
  caption?: string | null;
}

export interface KpiMetric {
  value: string;
  label: string;
  trend?: string | null;
  description?: string | null;
}

export interface ResearchSuggestion {
  missing_data: string;
  why_needed?: string | null;
  suggested_sources: string[];
  search_queries: string[];
  how_to_fill?: string | null;
}

export interface OverlayElement {
  id: string;
  kind: OverlayKind;
  x: number;
  y: number;
  w: number;
  h: number;
  text?: string | null;
  image_data?: string | null;
  fill_color?: string | null;
  border_color?: string | null;
  border_width?: number | null;
  text_color?: string | null;
  font_size?: number | null;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  align?: TextAlignType;
  rotation?: number;
  opacity?: number;
  z_index?: number;
  locked?: boolean;
}

export interface BlockOffset {
  dx: number;
  dy: number;
  dw?: number;
  dh?: number;
  bg_color?: string | null;
  border_color?: string | null;
  accent_color?: string | null;
  text_color?: string | null;
  font_scale?: number | null;
  z_index?: number | null;
  locked?: boolean;
}

export interface SlideOverride {
  font_family?: string | null;
  font_scale?: number | null;
  title_color?: string | null;
  text_color?: string | null;
  text_align?: TextAlignType | null;
  bold?: boolean | null;
  italic?: boolean | null;
  underline?: boolean | null;
  theme_id?: string | null;
  custom_bg_color?: string | null;
  custom_bg_image?: string | null;
  transition?: TransitionType | null;
  animation?: AnimationType | null;
  speaker_notes?: string | null;
  hidden_blocks?: string[];
  custom_texts?: Record<string, string>;
  block_offsets?: Record<string, BlockOffset>;
  elements?: OverlayElement[];
}

export interface SubItem {
  label?: string | null;
  title: string;
  details: string[];
  highlight?: string | null;
}

export interface SectionItem {
  numbering?: string | null;
  header: string;
  layout: LayoutType;
  summary?: string | null;
  items: SubItem[];
  chart_data?: ChartData | null;
  table_data?: TableData | null;
  kpi_metrics?: KpiMetric[];
  is_data_placeholder?: boolean;
  research_suggestion?: ResearchSuggestion | null;
  speaker_notes?: string | null;
}

export interface ChapterItem {
  chapter_number?: string | null;
  title: string;
  overview?: string | null;
  sections: SectionItem[];
}

export interface PresentationStyle {
  theme_id: string;
  design_style?: DesignStyle;
  font_family?: string;
  custom_bg_color?: string | null;
  custom_bg_image?: string | null;
  transition: TransitionType;
  animation: AnimationType;
  animation_trigger: AnimationTrigger;
  include_toc: boolean;
  include_chapter_dividers: boolean;
  include_closing: boolean;
  docx_page_size?: DocxPageSize;
  docx_include_speaker_notes?: boolean;
  docx_include_research_suggestions?: boolean;
  docx_chapter_page_breaks?: boolean;
}

export interface LessonPlan {
  mode?: PresentationMode;
  title?: string | null;
  subtitle?: string | null;
  teacher_name?: string | null;
  subject?: string | null;
  chapters: ChapterItem[];
  style: PresentationStyle;
  slide_overrides?: Record<string, SlideOverride>;
}

export interface ThemeSpec {
  id: string;
  name: string;
  subtitle: string;
  category: string;
  is_dark: boolean;
  cover_start: string;
  cover_end: string;
  primary: string;
  secondary: string;
  accent: string;
  content_bg: string;
  content_bg_end: string;
  card_bg: string;
  card_border: string;
  text_primary: string;
  text_secondary: string;
  cover_text: string;
  cover_muted: string;
  badge_bg: string;
  badge_text: string;
  pattern: string;
}

export interface UploadFileWithPreview extends File {
  preview?: string;
  id: string;
}
