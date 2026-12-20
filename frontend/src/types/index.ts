export type OutputFormat = 'docx' | 'pptx';

export type LayoutType =
  | 'auto'
  | 'bullets'
  | 'two_columns'
  | 'cards'
  | 'numbered_steps'
  | 'comparison'
  | 'highlight';

export type TransitionType = 'fade' | 'push' | 'wipe' | 'zoom' | 'split' | 'none';
export type AnimationType = 'fade_in' | 'fly_in' | 'wipe_in' | 'zoom_in' | 'none';
export type AnimationTrigger = 'auto' | 'on_click';
export type TextAlignType = 'left' | 'center' | 'right';
export type OverlayKind = 'text' | 'image' | 'rect' | 'circle' | 'arrow' | 'callout';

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
  text_color?: string | null;
  font_size?: number | null;
  bold?: boolean;
  italic?: boolean;
  align?: TextAlignType;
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
}

export interface ChapterItem {
  chapter_number?: string | null;
  title: string;
  overview?: string | null;
  sections: SectionItem[];
}

export interface PresentationStyle {
  theme_id: string;
  font_family?: string;
  custom_bg_image?: string | null;
  transition: TransitionType;
  animation: AnimationType;
  animation_trigger: AnimationTrigger;
  include_toc: boolean;
  include_chapter_dividers: boolean;
  include_closing: boolean;
}

export interface LessonPlan {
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
