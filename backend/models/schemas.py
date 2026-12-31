from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


PresentationMode = Literal["lesson_plan", "research_deck"]

LayoutType = Literal[
    "auto",
    "bullets",
    "two_columns",
    "cards",
    "numbered_steps",
    "comparison",
    "highlight",
    "stats_kpi",
    "chart",
    "table",
    "timeline",
]

ChartKind = Literal["bar", "line", "pie"]
DesignStyle = Literal["modern_bento", "editorial_minimal", "bold_swiss", "classic_card"]
TransitionType = Literal[
    "fade",
    "push",
    "wipe",
    "zoom",
    "split",
    "cover_slide",
    "reveal",
    "dissolve",
    "strips",
    "none",
]
AnimationType = Literal[
    "stagger_slide",
    "pop_spring",
    "blur_reveal",
    "cascade_axis",
    "fade_in",
    "fly_in",
    "wipe_in",
    "zoom_in",
    "none",
]
AnimationTrigger = Literal["auto", "on_click"]
TextAlignType = Literal["left", "center", "right"]
OverlayKind = Literal["text", "image", "rect", "circle", "arrow", "callout", "line", "badge"]
DocxPageSize = Literal["A4", "Letter"]


class ChartSeries(BaseModel):
    name: str = Field(..., description="Series legend label")
    values: List[float] = Field(default_factory=list, description="Numeric data points matching categories")


class ChartData(BaseModel):
    chart_type: ChartKind = Field("bar", description="Chart visual kind: 'bar', 'line', or 'pie'")
    title: Optional[str] = Field(None, description="Chart title")
    unit: Optional[str] = Field(None, description="Measurement unit e.g. '%', 'tỷ USD', 'triệu người'")
    categories: List[str] = Field(default_factory=list, description="X-axis labels or pie slices")
    series: List[ChartSeries] = Field(default_factory=list, description="One or more numeric data series")
    source_note: Optional[str] = Field(None, description="Data source citation or placeholder note")


class TableData(BaseModel):
    headers: List[str] = Field(default_factory=list, description="Table column headers")
    rows: List[List[str]] = Field(default_factory=list, description="Table body rows")
    caption: Optional[str] = Field(None, description="Optional table footnote or source")


class KpiMetric(BaseModel):
    value: str = Field(..., description="Hero number or placeholder e.g. '74.2%', '3.5x', '[Cần điền %]'")
    label: str = Field(..., description="Short metric title")
    trend: Optional[str] = Field(None, description="Short badge e.g. '+18% YoY', 'Mục tiêu 2030', 'Mẫu gợi ý'")
    description: Optional[str] = Field(None, description="1 concise line explaining the metric")


class ResearchSuggestion(BaseModel):
    missing_data: str = Field(..., description="Exact statistic, evidence, or empirical data recommended to add")
    why_needed: Optional[str] = Field(None, description="Why adding this data strengthens the presentation")
    suggested_sources: List[str] = Field(
        default_factory=list,
        description="Authoritative data sources (e.g. GSO, World Bank, Google Scholar, Statista)",
    )
    search_queries: List[str] = Field(
        default_factory=list,
        description="Ready-to-copy search queries to find the exact numbers quickly",
    )
    how_to_fill: Optional[str] = Field(
        None,
        description="Quick tip on where to plug the found numbers on this slide",
    )


class OverlayElement(BaseModel):
    id: str = Field(..., description="Unique element ID within the slide")
    kind: OverlayKind = Field("text", description="Overlay element type")
    x: float = Field(10.0, ge=0.0, le=98.0, description="Left offset in % of slide width")
    y: float = Field(15.0, ge=0.0, le=98.0, description="Top offset in % of slide height")
    w: float = Field(28.0, ge=1.0, le=100.0, description="Width in % of slide width")
    h: float = Field(16.0, ge=0.5, le=100.0, description="Height in % of slide height")
    text: Optional[str] = Field(None, description="Text inside textbox or shape")
    image_data: Optional[str] = Field(None, description="Base64 data URL for image elements")
    fill_color: Optional[str] = Field(None, description="Hex fill color or 'transparent'")
    border_color: Optional[str] = Field(None, description="Hex border color or 'none'")
    border_width: Optional[float] = Field(1.5, ge=0.5, le=8.0, description="Border stroke width in pt")
    text_color: Optional[str] = Field(None, description="Hex text color")
    font_size: Optional[float] = Field(16.0, ge=8.0, le=72.0, description="Font size in pt")
    bold: bool = False
    italic: bool = False
    underline: bool = False
    align: TextAlignType = "left"
    rotation: float = Field(0.0, ge=-360.0, le=360.0, description="Clockwise rotation angle in degrees")
    opacity: float = Field(1.0, ge=0.1, le=1.0, description="Visual opacity 0.1..1.0")
    z_index: int = Field(0, description="Layer stacking order (higher renders in front)")
    locked: bool = Field(False, description="When True, prevents accidental dragging/resizing in Studio")


class BlockOffset(BaseModel):
    dx: float = Field(0.0, ge=-95.0, le=95.0, description="Horizontal offset in % of slide width")
    dy: float = Field(0.0, ge=-95.0, le=95.0, description="Vertical offset in % of slide height")
    dw: float = Field(0.0, ge=-80.0, le=95.0, description="Width delta in % of slide width")
    dh: float = Field(0.0, ge=-80.0, le=95.0, description="Height delta in % of slide height")
    bg_color: Optional[str] = Field(None, description="Optional per-block background hex override")
    border_color: Optional[str] = Field(None, description="Optional per-block border hex override")
    accent_color: Optional[str] = Field(None, description="Optional per-block accent/strip hex override")
    text_color: Optional[str] = Field(None, description="Optional per-block text hex override")
    font_scale: Optional[float] = Field(None, ge=0.7, le=1.4, description="Optional per-block font scale")
    z_index: Optional[int] = Field(None, description="Optional layer ordering")
    locked: bool = Field(False, description="When True, prevents accidental dragging/resizing in Studio")


class SlideOverride(BaseModel):
    font_family: Optional[str] = None
    font_scale: Optional[float] = Field(None, ge=0.7, le=1.4)
    title_color: Optional[str] = None
    text_color: Optional[str] = None
    text_align: Optional[TextAlignType] = None
    bold: Optional[bool] = None
    italic: Optional[bool] = None
    underline: Optional[bool] = None
    theme_id: Optional[str] = None
    custom_bg_color: Optional[str] = None
    custom_bg_image: Optional[str] = None
    transition: Optional[TransitionType] = None
    animation: Optional[AnimationType] = None
    speaker_notes: Optional[str] = None
    hidden_blocks: List[str] = Field(default_factory=list)
    custom_texts: Dict[str, str] = Field(default_factory=dict)
    block_offsets: Dict[str, BlockOffset] = Field(default_factory=dict)
    elements: List[OverlayElement] = Field(default_factory=list)


class SubItem(BaseModel):
    label: Optional[str] = Field(
        None,
        description="Optional numbering/prefix such as '1.', '2.', 'a)', '2025'",
    )
    title: str = Field(
        ...,
        description="Main point or sub-heading text",
    )
    details: List[str] = Field(
        default_factory=list,
        description="Nested sub-bullets, explanations, or examples under this point",
    )
    highlight: Optional[str] = Field(
        None,
        description="Optional short callout, rule, formula, or key takeaway",
    )


class SectionItem(BaseModel):
    numbering: Optional[str] = Field(
        None,
        description="Major section numbering, e.g. 'I', 'II', 'III', '1', '2'",
    )
    header: str = Field(
        ...,
        description="Clean section title (without duplicate numbering if numbering is set)",
    )
    layout: LayoutType = Field(
        "auto",
        description="Visual slide layout for this section",
    )
    summary: Optional[str] = Field(
        None,
        description="Concise 1-sentence intro or thesis statement for the slide",
    )
    items: List[SubItem] = Field(
        default_factory=list,
        description="Structured sub-items and nested bullet points belonging to this section",
    )
    # Research & Data Visualization payloads
    chart_data: Optional[ChartData] = Field(
        None,
        description="Structured chart dataset for layout='chart'",
    )
    table_data: Optional[TableData] = Field(
        None,
        description="Structured comparison/research table for layout='table'",
    )
    kpi_metrics: List[KpiMetric] = Field(
        default_factory=list,
        description="Hero numeric KPI tiles for layout='stats_kpi'",
    )
    is_data_placeholder: bool = Field(
        False,
        description="True when this slide is an AI-generated data template awaiting real user figures",
    )
    research_suggestion: Optional[ResearchSuggestion] = Field(
        None,
        description="Actionable guide suggesting what statistics/evidence to research and where to find them",
    )
    speaker_notes: Optional[str] = Field(
        None,
        description="AI-generated presenter talking points / deeper textbook context",
    )
    # Legacy fallback field kept for backwards compatibility
    content: List[str] = Field(
        default_factory=list,
        description="Optional legacy flat lines (auto-converted to items if items is empty)",
    )

    @model_validator(mode="after")
    def sync_items_from_legacy_content(self) -> "SectionItem":
        if not self.items and self.content:
            converted: List[SubItem] = []
            for raw in self.content:
                line = raw.strip()
                if not line:
                    continue
                converted.append(SubItem(title=line))
            self.items = converted
        return self


class ChapterItem(BaseModel):
    chapter_number: Optional[str] = Field(
        None,
        description="Chapter/Part label, e.g. 'Chương 2', 'Phần 1', 'Nghiên cứu thực chứng'",
    )
    title: str = Field(
        ...,
        description="Chapter title",
    )
    overview: Optional[str] = Field(
        None,
        description="Short overview or learning focus shown on the chapter divider slide",
    )
    sections: List[SectionItem] = Field(
        default_factory=list,
        description="Ordered major sections belonging to this chapter",
    )


class PresentationStyle(BaseModel):
    theme_id: str = Field(
        "academic_navy",
        description="Selected sample background theme identifier",
    )
    design_style: DesignStyle = Field(
        "modern_bento",
        description="Overall slide visual language: 'modern_bento', 'editorial_minimal', 'bold_swiss', or 'classic_card'",
    )
    font_family: str = Field(
        "Segoe UI",
        description="Default presentation font family",
    )
    custom_bg_color: Optional[str] = Field(
        None,
        description="Optional global solid background color hex (e.g. '#FFFFFF')",
    )
    custom_bg_image: Optional[str] = Field(
        None,
        description="Optional global custom background image data URL",
    )
    transition: TransitionType = Field(
        "cover_slide",
        description="Slide-to-slide transition effect",
    )
    animation: AnimationType = Field(
        "stagger_slide",
        description="Content entrance animation style",
    )
    animation_trigger: AnimationTrigger = Field(
        "auto",
        description="Whether animations cascade automatically on slide open or advance on click",
    )
    include_toc: bool = Field(
        True,
        description="Include an Agenda / Table of Contents slide",
    )
    include_chapter_dividers: bool = Field(
        True,
        description="Include dedicated divider slides before each chapter",
    )
    include_closing: bool = Field(
        True,
        description="Include a closing summary / Thank You slide",
    )
    # Word (.docx) universal export options
    docx_page_size: DocxPageSize = Field(
        "A4",
        description="Page size for Word exports ('A4' or 'Letter')",
    )
    docx_include_speaker_notes: bool = Field(
        True,
        description="Include presenter/extended speaker notes callouts in Word export",
    )
    docx_include_research_suggestions: bool = Field(
        True,
        description="Include research data suggestion callouts in Word export",
    )
    docx_chapter_page_breaks: bool = Field(
        False,
        description="Start each chapter (from chapter 2 onward) on a new page in Word export",
    )


class LessonPlan(BaseModel):
    mode: PresentationMode = Field(
        "lesson_plan",
        description="'lesson_plan' for handwritten notes digitization, 'research_deck' for textbook/research presentation synthesis",
    )
    title: Optional[str] = Field(
        None,
        description="Overall presentation/lesson document title",
    )
    subtitle: Optional[str] = Field(
        None,
        description="Optional subtitle or course topic",
    )
    teacher_name: Optional[str] = Field(
        None,
        description="Teacher, author, or presenter name",
    )
    subject: Optional[str] = Field(
        None,
        description="Subject / Field / Course name",
    )
    chapters: List[ChapterItem] = Field(
        default_factory=list,
        description="Ordered chapters containing sections and structured visual slides",
    )
    sections: List[SectionItem] = Field(
        default_factory=list,
        description="Legacy flat sections list (migrated automatically into chapters[0])",
    )
    style: PresentationStyle = Field(
        default_factory=PresentationStyle,
        description="Visual theme, background sample, transitions, and animation settings",
    )
    slide_overrides: Dict[str, SlideOverride] = Field(
        default_factory=dict,
        description="Per-slide formatting, custom background, speaker notes, and freeform overlay elements keyed by slide ID",
    )

    @model_validator(mode="after")
    def migrate_legacy_sections(self) -> "LessonPlan":
        if not self.chapters and self.sections:
            self.chapters = [
                ChapterItem(
                    chapter_number="Phần 1",
                    title=self.title or "Nội dung bài học",
                    sections=self.sections,
                )
            ]
        return self


class ExportRequest(BaseModel):
    plan: LessonPlan
    output_format: Literal["pptx", "docx"] = "pptx"


class OptimizeLayoutRequest(BaseModel):
    plan: LessonPlan


class ErrorResponse(BaseModel):
    detail: str
