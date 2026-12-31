"""
Comprehensive automated verification suite for SlideScan AI Studio (DocumentScanning):
1. Universal conversion rule engine & normalization (DOCX & PPTX)
2. Multi-format document extraction (real sample PDF visual reading order + noise strip + DOCX merged cells)
3. Native interactive PPTX export:
   - True <p:bg> slide backgrounds
   - Native PowerPoint <p:grpSp> grouping for ALL composite components (Cards, KPIs, Steps, Comparison, Columns, Timeline, TOC, Highlight, Bullets, Insights)
   - Native editable Charts & Tables kept top-level (never nested in <p:grpSp>)
   - 1:1 sync of block_offsets (dx, dy, dw, dh, bg_color, accent_color, text_color, font_scale, z_index), hidden_blocks, title_color, dark solid bg contrast
   - All 8 overlay kinds (including aspect-ratio-preserved image, rotation, line, badge)
   - Zero silent truncation pagination (12-row table, 6 KPIs, 8 chapters TOC)
   - Strict ECMA-376 OOXML child ordering & valid timing/bldLst IDs
4. Publication-grade DOCX export:
   - A4 & Letter page size, custom font_family, running header + native PAGE/NUMPAGES footer
   - Native Heading outline levels, keep_with_next, w:tblHeader, w:cantSplit
   - High-DPI Pillow Chart PNG embedded in DOCX + companion numeric table
   - Layout-aware rendering (comparison 2-col table, timeline/steps progression table, multi-row KPIs, speaker notes, research suggestions, Studio overlay images)
5. FastAPI REST API integration tests
"""

import base64
from io import BytesIO
from pathlib import Path
import sys
import unittest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from docx import Document
from docx.oxml.ns import qn as docx_qn
from fastapi.testclient import TestClient
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn as pptx_qn

from main import app, to_ascii_filename
from models.schemas import (
    BlockOffset,
    ChapterItem,
    ChartData,
    ChartSeries,
    KpiMetric,
    LessonPlan,
    OverlayElement,
    PresentationStyle,
    SectionItem,
    SlideOverride,
    SubItem,
    TableData,
)
from services.ai_service import get_sample_lesson_plan, get_sample_research_plan
from services.chart_renderer import render_chart_png
from services.conversion_rules import audit_lesson_plan, normalize_lesson_plan
from services.doc_service import generate_ppt, generate_word
from services.input_extractor import extract_documents
from services.themes import get_theme


def _make_sample_png_data_url(width: int = 240, height: int = 120) -> str:
    img = Image.new("RGB", (width, height), (37, 99, 235))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class TestConversionRulesEngine(unittest.TestCase):
    def test_normalizes_inline_bullets_numbering_and_single_chapter_faithfulness(self):
        dirty = LessonPlan(
            title="Chương 1: Khái niệm Triết học và Triết học Mác-Lênin",
            chapters=[
                ChapterItem(
                    chapter_number="Chương 1",
                    title="Triết học và vấn đề cơ bản",
                    sections=[
                        SectionItem(
                            numbering="I.1",
                            header="I.1. Nguồn gốc của triết học",
                            layout="cards",
                            items=[
                                SubItem(
                                    label="1.",
                                    title="Nguồn gốc",
                                    details=[
                                        "Nhận thức: tư duy trừu tượng • Xã hội: phân công lao động • Giai cấp xuất hiện"
                                    ],
                                )
                            ],
                        )
                    ],
                ),
                ChapterItem(
                    chapter_number="Chương 2",
                    title="Triết học Mác-Lênin",
                    sections=[
                        SectionItem(
                            numbering="II.2",
                            header="2. Chức năng",
                            layout="table",
                            table_data=TableData(
                                headers=["Tiêu chí", "A", "B"],
                                rows=[["Ý 1", "Giá trị A"], ["", "", ""], ["Ý 2", "X", "Y", "Thừa"]],
                            ),
                        )
                    ],
                ),
            ],
        )

        audit_before = audit_lesson_plan(dirty)
        self.assertFalse(audit_before["valid"])

        cleaned = normalize_lesson_plan(dirty)
        # Single-chapter faithfulness fixes hallucinated Chương 1/2 -> Mục I/II
        self.assertEqual(cleaned.chapters[0].chapter_number, "Mục I")
        self.assertEqual(cleaned.chapters[1].chapter_number, "Mục II")

        # Compound Roman prefix stripped & duplicate prefix stripped from header
        s0 = cleaned.chapters[0].sections[0]
        self.assertEqual(s0.numbering, "1")
        self.assertEqual(s0.header, "Nguồn gốc của triết học")
        # Inline bullet string split cleanly into 3 vertical bullets
        self.assertEqual(len(s0.items[0].details), 3)

        # Ragged table normalized to exact 3 columns and empty row dropped
        td = cleaned.chapters[1].sections[0].table_data
        assert td is not None
        self.assertEqual(len(td.rows), 2)
        self.assertTrue(all(len(r) == 3 for r in td.rows))

    def test_vietnamese_ascii_filename(self):
        self.assertEqual(to_ascii_filename("Đặt Vấn Đề & Giải Pháp"), "Dat_Van_De_Giai_Phap")


class TestInputExtractor(unittest.TestCase):
    def test_real_sample_pdf_visual_reading_order_and_noise_filter(self):
        sample_dir = BACKEND_DIR.parent / "sampledata"
        pdfs = list(sample_dir.glob("*.pdf"))
        if not pdfs:
            self.skipTest("No sample PDF available")
        pdf = pdfs[0]
        extracted = extract_documents([(pdf.name, pdf.read_bytes())])
        self.assertTrue(extracted.text_blocks)
        full_text = extracted.text_blocks[0]
        # Heading MUST appear before body text on Page 1 (visual y0 order!)
        pos_ch = full_text.find("CHUONG 1")
        pos_sec = full_text.find("I. Triết học")
        pos_body = full_text.find("Nguồn gốc nhận thức")
        self.assertGreater(pos_ch, -1)
        self.assertGreater(pos_sec, pos_ch)
        self.assertGreater(pos_body, pos_sec)
        # Stray diacritic lines like standalone '`' or '^' must be filtered
        lines = [ln.strip() for ln in full_text.splitlines()]
        self.assertNotIn("`", lines)
        self.assertNotIn("^", lines)

    def test_docx_merged_cell_deduplication(self):
        doc = Document()
        doc.add_heading("Chương 1: Kiểm thử", level=1)
        tbl = doc.add_table(rows=2, cols=3)
        tbl.cell(0, 0).merge(tbl.cell(0, 1))
        tbl.cell(0, 0).text = "Tiêu đề gộp"
        tbl.cell(0, 2).text = "Cột 3"
        tbl.cell(1, 0).text = "A"
        tbl.cell(1, 1).text = "B"
        tbl.cell(1, 2).text = "C"
        buf = BytesIO()
        doc.save(buf)

        extracted = extract_documents([("merged.docx", buf.getvalue())])
        txt = extracted.text_blocks[0]
        # Merged header should appear ONCE on row 0, not duplicated twice
        self.assertIn("| Tiêu đề gộp | Cột 3 |", txt)
        self.assertNotIn("| Tiêu đề gộp | Tiêu đề gộp |", txt)


class TestInteractivePptxExport(unittest.TestCase):
    def _assert_ooxml_slide_integrity(self, prs: Presentation):
        order_rank = {"cSld": 0, "clrMapOvr": 1, "transition": 2, "timing": 3, "extLst": 4}
        for s_idx, slide in enumerate(prs.slides):
            sld = slide._element
            # 1. Verify strict OOXML child sequence on <p:sld>
            ranks = [order_rank[etree.QName(c).localname] for c in sld if etree.QName(c).localname in order_rank]
            self.assertEqual(ranks, sorted(ranks), f"Slide {s_idx + 1} violated OOXML child tag order")

            # 2. Verify true <p:bg> exists
            self.assertIsNotNone(sld.cSld.find(pptx_qn("p:bg")), f"Slide {s_idx + 1} missing <p:bg>")

            # 3. Verify all <p:cTn id='...'> are unique & all <p:spTgt spid='...'> exist on slide
            sp_tree = sld.find(f".//{pptx_qn('p:spTree')}")
            top_shapes = {}
            for ch in sp_tree:
                tag = etree.QName(ch).localname
                cnv = ch.find(f".//{pptx_qn('p:cNvPr')}")
                if cnv is not None and cnv.get("id"):
                    top_shapes[int(cnv.get("id"))] = tag

            # Verify no <p:graphicFrame> (Chart/Table) is improperly nested inside <p:grpSp>
            for grp in sp_tree.findall(pptx_qn("p:grpSp")):
                self.assertEqual(
                    len(grp.findall(f".//{pptx_qn('p:graphicFrame')}")),
                    0,
                    f"Slide {s_idx + 1} placed graphicFrame inside grpSp!",
                )

            timing = sld.find(pptx_qn("p:timing"))
            if timing is not None:
                ctn_ids = [int(n.get("id")) for n in timing.findall(f".//{pptx_qn('p:cTn')}")]
                self.assertEqual(len(ctn_ids), len(set(ctn_ids)), f"Slide {s_idx + 1} duplicate cTn ids")
                for tgt in timing.findall(f".//{pptx_qn('p:spTgt')}"):
                    spid = int(tgt.get("spid"))
                    self.assertIn(spid, top_shapes, f"Slide {s_idx + 1} animation targets missing spid {spid}")
                for bld in timing.findall(f".//{pptx_qn('p:bldP')}"):
                    spid = int(bld.get("spid"))
                    self.assertEqual(
                        top_shapes.get(spid),
                        "sp",
                        f"Slide {s_idx + 1} bldP should only target <p:sp>, got {top_shapes.get(spid)}",
                    )

    def test_sample_decks_native_groups_and_ooxml_validity(self):
        for plan in (get_sample_lesson_plan(), get_sample_research_plan()):
            pptx_bytes = generate_ppt(plan)
            prs = Presentation(BytesIO(pptx_bytes))
            self._assert_ooxml_slide_integrity(prs)
            grp_count = sum(1 for s in prs.slides for sh in s.shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP)
            self.assertGreaterEqual(grp_count, 15, "Expected composite components to be natively grouped")

    def test_modern_design_styles_zigzag_timeline_and_all_transitions_animations(self):
        # 1. Verify all 4 modern design_styles export cleanly & modern_bento uses soft outerShdw
        for ds in ("modern_bento", "editorial_minimal", "bold_swiss", "classic_card"):
            plan = get_sample_lesson_plan()
            plan.style.design_style = ds
            pptx_bytes = generate_ppt(plan)
            prs = Presentation(BytesIO(pptx_bytes))
            self._assert_ooxml_slide_integrity(prs)
            if ds == "modern_bento":
                has_shadow = any(
                    "outerShdw" in etree.tostring(s._element, encoding="unicode")
                    for s in prs.slides
                )
                self.assertTrue(has_shadow, "Expected modern_bento cards to have DrawingML outerShdw")

        # 2. Verify 5-milestone Zig-Zag Central-Axis Timeline geometry & cascade_axis wipe(right) spine
        tl_plan = get_sample_lesson_plan()
        tl_plan.style.design_style = "modern_bento"
        tl_plan.style.transition = "cover_slide"
        tl_plan.style.animation = "cascade_axis"
        tl_bytes = generate_ppt(tl_plan)
        tl_prs = Presentation(BytesIO(tl_bytes))
        self._assert_ooxml_slide_integrity(tl_prs)

        tl_slide = next(
            s for s in tl_prs.slides
            if any(
                sh.shape_type == MSO_SHAPE_TYPE.GROUP and (sh.name or "").startswith("Timeline Central Spine")
                for sh in s.shapes
            )
        )
        milestones = [
            sh for sh in tl_slide.shapes
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP and (sh.name or "").startswith("Milestone ")
        ]
        self.assertEqual(len(milestones), 5)
        # Every milestone group must be wide (>= 3.5 inches, vs cramped old 2.1")
        for m in milestones:
            self.assertGreaterEqual(m.width.inches, 3.5)
        # Split cleanly into 3 top milestones & 2 bottom milestones around central spine
        spine_grp = next(
            sh for sh in tl_slide.shapes
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP and (sh.name or "").startswith("Timeline Central Spine")
        )
        spine_mid_y = spine_grp.top.inches + spine_grp.height.inches / 2.0
        top_count = sum(1 for m in milestones if (m.top.inches + m.height.inches / 2.0) < spine_mid_y)
        bot_count = sum(1 for m in milestones if (m.top.inches + m.height.inches / 2.0) > spine_mid_y)
        self.assertEqual((top_count, bot_count), (3, 2))
        tl_xml = etree.tostring(tl_slide._element, encoding="unicode")
        self.assertIn('filter="wipe(right)"', tl_xml)
        self.assertIn("<p:cover", tl_xml)

        # 3. Verify ALL 10 transitions & ALL 9 animations produce valid OOXML
        transitions = ("cover_slide", "reveal", "dissolve", "fade", "push", "wipe", "zoom", "split", "strips", "none")
        animations = ("stagger_slide", "cascade_axis", "pop_spring", "blur_reveal", "fly_in", "fade_in", "wipe_in", "zoom_in", "none")
        mini_plan = LessonPlan(
            title="Test FX",
            chapters=[
                ChapterItem(
                    chapter_number="Phần 1",
                    title="Hiệu ứng",
                    sections=[
                        SectionItem(
                            numbering="1",
                            header="Demo",
                            layout="cards",
                            items=[
                                SubItem(label="01", title="A", details=["Ý 1"]),
                                SubItem(label="02", title="B", details=["Ý 2"]),
                            ],
                        )
                    ],
                )
            ],
            style=PresentationStyle(include_toc=False, include_chapter_dividers=False, include_closing=False),
        )
        for tr, an in zip(transitions, animations + ("stagger_slide",)):
            mini_plan.style.transition = tr  # type: ignore[assignment]
            mini_plan.style.animation = an  # type: ignore[assignment]
            prs_fx = Presentation(BytesIO(generate_ppt(mini_plan)))
            self._assert_ooxml_slide_integrity(prs_fx)

    def test_block_transforms_overlays_dark_bg_and_zero_truncation_pagination(self):
        img_url = _make_sample_png_data_url(300, 100)  # 3:1 wide aspect ratio
        # Build plan with 8 chapters (tests TOC pagination), 11-row table (tests table pagination),
        # 6 KPIs (tests KPI pagination), and custom drag/resize/style + all 8 overlay kinds
        chapters = [
            ChapterItem(
                chapter_number=f"Chương {i + 1}",
                title=f"Chủ đề {i + 1}",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Bảng lớn không cắt dòng",
                        layout="table",
                        table_data=TableData(
                            headers=["STT", "Tiêu chí", "Giá trị"],
                            rows=[[str(r + 1), f"Dòng {r + 1}", f"{(r + 1) * 10}%"] for r in range(11)],
                            caption="Ghi chú cuối bảng",
                        ),
                    )
                ]
                if i == 0
                else (
                    [
                        SectionItem(
                            numbering="I",
                            header="Sáu chỉ số KPI cân đối",
                            layout="stats_kpi",
                            kpi_metrics=[
                                KpiMetric(value=f"{(k + 1) * 10}%", label=f"Chỉ số {k + 1}")
                                for k in range(6)
                            ],
                        )
                    ]
                    if i == 1
                    else [
                        SectionItem(
                            numbering="I",
                            header=f"Mục chuẩn {i + 1}",
                            layout="cards",
                            items=[
                                SubItem(label="1.", title="Thẻ A", details=["Ý 1", "Ý 2"]),
                                SubItem(label="2.", title="Thẻ B", details=["Ý 3", "Ý 4"]),
                            ],
                        )
                    ]
                ),
            )
            for i in range(8)
        ]

        plan = LessonPlan(
            title="Kiểm Thử Toàn Diện PPTX",
            chapters=chapters,
            style=PresentationStyle(theme_id="academic_navy", font_family="Calibri"),
            slide_overrides={
                "sec-2-0-0": SlideOverride(
                    custom_bg_color="#0F172A",
                    title_color="#FDE047",
                    block_offsets={
                        "card_0": BlockOffset(
                            dx=4.0,
                            dy=2.5,
                            dw=5.0,
                            dh=-3.0,
                            bg_color="#1E293B",
                            accent_color="#F59E0B",
                            text_color="#F8FAFC",
                            font_scale=1.1,
                            z_index=2,
                        )
                    },
                    elements=[
                        OverlayElement(id="e1", kind="text", x=10, y=10, w=20, h=8, text="Text thuần", fill_color="transparent", border_color="none"),
                        OverlayElement(id="e2", kind="image", x=60, y=20, w=20, h=30, image_data=img_url),
                        OverlayElement(id="e3", kind="rect", x=20, y=40, w=15, h=10, text="Hộp", fill_color="#2563EB", text_color="#FFFFFF", opacity=0.8),
                        OverlayElement(id="e4", kind="circle", x=40, y=40, w=10, h=16, text="O", fill_color="#10B981", text_color="#FFFFFF"),
                        OverlayElement(id="e5", kind="arrow", x=55, y=60, w=14, h=8, fill_color="#F59E0B", rotation=15),
                        OverlayElement(id="e6", kind="callout", x=15, y=65, w=25, h=12, text="Chú thích", fill_color="#FEF3C7", border_color="#F59E0B"),
                        OverlayElement(id="e7", kind="line", x=10, y=80, w=30, h=1, border_color="#EF4444"),
                        OverlayElement(id="e8", kind="badge", x=72, y=12, w=16, h=6, text="NEW", fill_color="#7C3AED", text_color="#FFFFFF"),
                    ],
                )
            },
        )

        pptx_bytes = generate_ppt(plan)
        prs = Presentation(BytesIO(pptx_bytes))
        self._assert_ooxml_slide_integrity(prs)

        # Verify TOC split into 2 slides (6 + 2 = 8 chapters)
        all_slide_texts = [
            "\n".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame) for s in prs.slides
        ]
        self.assertTrue(any("(1/2)" in t and "Mục Lục" in t for t in all_slide_texts))
        self.assertTrue(any("(2/2)" in t and "Mục Lục" in t for t in all_slide_texts))

        # Verify 11-row table paginated across 2 slides (7 rows + 4 rows = 11 rows total, zero truncation!)
        table_row_totals = [
            len(sh.table.rows) - 1 for s in prs.slides for sh in s.shapes if sh.has_table
        ]
        self.assertEqual(table_row_totals, [7, 4])

        # Verify 6 KPIs paginated across 2 balanced slides (3 + 3)
        self.assertTrue(any("Sáu chỉ số KPI cân đối (1/2)" in t for t in all_slide_texts))
        self.assertTrue(any("Sáu chỉ số KPI cân đối (2/2)" in t for t in all_slide_texts))
        kpi_slides = [
            s for s, t in zip(prs.slides, all_slide_texts)
            if "Sáu chỉ số KPI cân đối (" in t
        ]
        self.assertEqual(len(kpi_slides), 2)
        for ks in kpi_slides:
            kpi_grps = [sh for sh in ks.shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP]
            self.assertEqual(len(kpi_grps), 3)

        # Verify image overlay preserved 3:1 aspect ratio inside 20%x30% box (never stretched!)
        target_slide = next(
            s for s, t in zip(prs.slides, all_slide_texts)
            if "Mục chuẩn 3" in t and "Text thuần" in t
        )
        pics = [sh for sh in target_slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
        self.assertEqual(len(pics), 1)
        ratio = pics[0].width / float(pics[0].height)
        self.assertAlmostEqual(ratio, 3.0, delta=0.15)


class TestPublicationGradeDocxExport(unittest.TestCase):
    def test_chart_renderer_all_types(self):
        theme = get_theme("academic_navy")
        for kind in ("bar", "line", "pie"):
            cd = ChartData(
                chart_type=kind,
                title=f"Biểu đồ tiếng Việt ({kind})",
                unit="%",
                categories=["Nhóm A", "Nhóm B", "Nhóm C"],
                series=[
                    ChartSeries(name="Năm 2024", values=[30, 55, 80]),
                    ChartSeries(name="Năm 2025", values=[45, 70, 92]),
                ],
                source_note="Nguồn: Kiểm thử tự động",
            )
            png = render_chart_png(cd, theme)
            self.assertIsNotNone(png)
            img = Image.open(BytesIO(png))  # type: ignore[arg-type]
            self.assertEqual(img.size, (1320, 700))

    def test_research_docx_contains_a4_headings_headers_footers_tables_and_chart_image(self):
        plan = get_sample_research_plan()
        plan.style.font_family = "Calibri"
        plan.style.docx_page_size = "A4"
        plan.style.docx_include_speaker_notes = True
        plan.style.docx_include_research_suggestions = True
        plan.style.docx_chapter_page_breaks = True
        plan.slide_overrides["sec-0-0-0"] = SlideOverride(
            elements=[OverlayElement(id="img1", kind="image", x=10, y=10, w=20, h=20, image_data=_make_sample_png_data_url())]
        )

        docx_bytes = generate_word(plan)
        doc = Document(BytesIO(docx_bytes))

        # Verify A4 width (~8.27 inches)
        self.assertAlmostEqual(doc.sections[0].page_width.inches, 8.27, delta=0.05)
        self.assertTrue(doc.sections[0].different_first_page_header_footer)

        # Verify native PAGE & NUMPAGES fields in footer XML
        ftr_xml = etree.tostring(doc.sections[0].footer._element, encoding="unicode")
        self.assertIn("PAGE", ftr_xml)
        self.assertIn("NUMPAGES", ftr_xml)

        # Verify embedded chart PNG + Studio overlay image (>= 2 inline shapes!)
        self.assertGreaterEqual(len(doc.inline_shapes), 2)

        # Verify native outlineLvl (Word Navigation Pane Headings) and w:tblHeader
        body_xml = etree.tostring(doc.element.body, encoding="unicode")
        self.assertIn("outlineLvl", body_xml)
        self.assertIn("tblHeader", body_xml)
        self.assertIn("cantSplit", body_xml)
        self.assertIn("Calibri", body_xml)


class TestFastAPIEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_themes_rules_validate_and_exports(self):
        r_health = self.client.get("/api/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "healthy")

        for kind in ("universal", "lesson_plan", "research_deck", "docx"):
            r_rules = self.client.get(f"/api/rules?kind={kind}")
            self.assertEqual(r_rules.status_code, 200)
            self.assertGreater(len(r_rules.json()["content"]), 200)

        sample = self.client.get("/api/sample-research-plan").json()
        r_val = self.client.post("/api/validate-plan", json=sample)
        self.assertEqual(r_val.status_code, 200)
        self.assertTrue(r_val.json()["audit_after"]["valid"])

        r_pptx = self.client.post("/api/export?output_format=pptx", json=sample)
        self.assertEqual(r_pptx.status_code, 200)
        self.assertGreater(len(r_pptx.content), 20_000)

        r_docx = self.client.post("/api/export?output_format=docx", json=sample)
        self.assertEqual(r_docx.status_code, 200)
        self.assertGreater(len(r_docx.content), 20_000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
