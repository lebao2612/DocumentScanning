from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


LayoutType = Literal[
    "auto",
    "bullets",
    "two_columns",
    "cards",
    "numbered_steps",
    "comparison",
    "highlight",
]

TransitionType = Literal["fade", "push", "wipe", "zoom", "split", "none"]
AnimationType = Literal["fade_in", "fly_in", "wipe_in", "zoom_in", "none"]
AnimationTrigger = Literal["auto", "on_click"]
TextAlignType = Literal["left", "center", "right"]
OverlayKind = Literal["text", "image", "rect", "circle", "arrow", "callout"]


class OverlayElement(BaseModel):
    id: str = Field(..., description="Unique element ID within the slide")
    kind: OverlayKind = Field("text", description="Overlay element type")
    x: float = Field(10.0, ge=0.0, le=98.0, description="Left offset in % of slide width")
    y: float = Field(15.0, ge=0.0, le=98.0, description="Top offset in % of slide height")
    w: float = Field(28.0, ge=2.0, le=100.0, description="Width in % of slide width")
    h: float = Field(16.0, ge=2.0, le=100.0, description="Height in % of slide height")
    text: Optional[str] = Field(None, description="Text inside textbox or shape")
    image_data: Optional[str] = Field(None, description="Base64 data URL for image elements")
    fill_color: Optional[str] = Field(None, description="Hex fill color or 'transparent'")
    border_color: Optional[str] = Field(None, description="Hex border color or 'none'")
    text_color: Optional[str] = Field(None, description="Hex text color")
    font_size: Optional[float] = Field(16.0, ge=8.0, le=72.0, description="Font size in pt")
    bold: bool = False
    italic: bool = False
    align: TextAlignType = "left"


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
    elements: List[OverlayElement] = Field(default_factory=list)


class SubItem(BaseModel):
    label: Optional[str] = Field(
        None,
        description="Optional numbering/prefix such as '1.', '2.', 'a)', 'VD'",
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
        description="Major section numbering as in notes, e.g. 'I', 'II', 'III', '1', '2'",
    )
    header: str = Field(
        ...,
        description="Clean section title (without duplicate numbering if numbering is set)",
    )
    layout: LayoutType = Field(
        "auto",
        description="Suggested visual slide layout for this section",
    )
    summary: Optional[str] = Field(
        None,
        description="Optional concise 1-sentence intro or takeaway for the slide",
    )
    items: List[SubItem] = Field(
        default_factory=list,
        description="Structured sub-items and nested bullet points belonging to this section",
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
        description="Chapter label from notes, e.g. 'Chương 2', 'Chương 3', 'Phần 1'",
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
    font_family: str = Field(
        "Segoe UI",
        description="Default presentation font family",
    )
    custom_bg_image: Optional[str] = Field(
        None,
        description="Optional global custom background image data URL",
    )
    transition: TransitionType = Field(
        "fade",
        description="Slide-to-slide transition effect",
    )
    animation: AnimationType = Field(
        "fly_in",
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


class LessonPlan(BaseModel):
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
        description="Teacher or presenter name if written in notes",
    )
    subject: Optional[str] = Field(
        None,
        description="Subject / Class / Course name if written in notes",
    )
    chapters: List[ChapterItem] = Field(
        default_factory=list,
        description="Ordered chapters containing sections and structured items",
    )
    # Legacy flat sections kept optional for backwards compatibility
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
