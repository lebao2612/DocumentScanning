import React, { useEffect, useState } from 'react';
import { Toaster, toast } from 'sonner';
import {
  BarChart3,
  BookOpen,
  Clock,
  FileCheck2,
  Layers,
  Loader2,
  Palette,
  PenTool,
  Play,
  Sparkles,
} from 'lucide-react';

import { Header } from './components/Header';
import { FileUploader } from './components/FileUploader';
import { LessonEditor } from './components/LessonEditor';
import { MascotEarthLoader } from './components/MascotEarthLoader';
import {
  exportDocument,
  fetchSamplePlan,
  fetchSampleResearchPlan,
  optimizeLessonLayout,
  scanLessonPlan,
  wakeUpBackend,
} from './services/api';
import { LessonPlan, OutputFormat, PresentationMode, UploadFileWithPreview } from './types';

export const App: React.FC = () => {
  const [files, setFiles] = useState<UploadFileWithPreview[]>([]);
  const [mode, setMode] = useState<PresentationMode>('lesson_plan');
  const [pageRange, setPageRange] = useState('');
  const [expandAbbreviations, setExpandAbbreviations] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [isLoadingSample, setIsLoadingSample] = useState(false);
  const [isLoadingResearchSample, setIsLoadingResearchSample] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [exportFormat, setExportFormat] = useState<OutputFormat>('pptx');
  const [isOptimizing, setIsOptimizing] = useState(false);
  const [scannedPlan, setScannedPlan] = useState<LessonPlan | null>(null);
  const [scanElapsedMs, setScanElapsedMs] = useState(0);
  const [exportElapsedMs, setExportElapsedMs] = useState(0);
  const [optimizeElapsedMs, setOptimizeElapsedMs] = useState(0);

  // Best-effort silent warm-up ping so Render Free backend wakes up while user selects files
  useEffect(() => {
    wakeUpBackend();
  }, []);

  useEffect(() => {
    if (!isScanning) return;
    const start = performance.now();
    setScanElapsedMs(0);
    const id = window.setInterval(() => {
      setScanElapsedMs(performance.now() - start);
    }, 100);
    return () => window.clearInterval(id);
  }, [isScanning]);

  useEffect(() => {
    if (!isOptimizing) return;
    const start = performance.now();
    setOptimizeElapsedMs(0);
    const id = window.setInterval(() => {
      setOptimizeElapsedMs(performance.now() - start);
    }, 100);
    return () => window.clearInterval(id);
  }, [isOptimizing]);

  useEffect(() => {
    if (!isExporting) return;
    const start = performance.now();
    setExportElapsedMs(0);
    const id = window.setInterval(() => {
      setExportElapsedMs(performance.now() - start);
    }, 100);
    return () => window.clearInterval(id);
  }, [isExporting]);

  const formatElapsed = (ms: number): string => {
    const totalSec = ms / 1000;
    if (totalSec < 60) return `${totalSec.toFixed(1)}s`;
    const mins = Math.floor(totalSec / 60);
    const remSec = (totalSec % 60).toFixed(0).padStart(2, '0');
    return `${mins}p ${remSec}s`;
  };

  const getScanningStageLabel = (ms: number): string => {
    const sec = ms / 1000;
    if (sec < 3) return 'Đang đọc & trích xuất nội dung file...';
    if (sec < 14) {
      return mode === 'research_deck'
        ? 'AI đang phân tích chương sách & thiết kế biểu đồ/bảng/KPI...'
        : 'AI đang đọc nội dung & phân cấp Chương – Mục...';
    }
    return 'AI đang hoàn thiện bố cục slide & kiểm tra định dạng...';
  };

  const hasPdfFile = files.some(
    (f) => f.name.toLowerCase().endsWith('.pdf') || f.type === 'application/pdf'
  );

  const handleScan = async () => {
    if (files.length === 0) {
      toast.error(
        mode === 'research_deck'
          ? 'Vui lòng tải lên ít nhất 1 file (PDF, Word .docx hoặc ảnh trang sách).'
          : 'Vui lòng tải lên ít nhất 1 file (Ảnh viết tay, PDF hoặc Word .docx).'
      );
      return;
    }

    const startedAt = performance.now();
    setIsScanning(true);
    try {
      const plan = await scanLessonPlan(files, expandAbbreviations, mode, pageRange);
      const durationSec = (performance.now() - startedAt) / 1000;
      setScannedPlan(plan);
      const placeholderCount = plan.chapters.reduce(
        (acc, ch) => acc + ch.sections.filter((s) => s.is_data_placeholder).length,
        0
      );
      toast.success(
        mode === 'research_deck'
          ? `Hoàn tất bài thuyết trình nghiên cứu trong ${durationSec.toFixed(1)}s (${plan.chapters.length} phần${
              placeholderCount > 0 ? `, ${placeholderCount} slide mẫu gợi ý số liệu` : ''
            })!`
          : `Đã chuyển đổi xong ${plan.chapters.length} chương thành slide trong ${durationSec.toFixed(1)}s!`
      );
    } catch (err: any) {
      console.error('Scanning error:', err);
      toast.error(err?.message || 'Không thể nhận diện nội dung từ tài liệu. Vui lòng thử lại.');
    } finally {
      setIsScanning(false);
    }
  };

  const handleLoadSample = async () => {
    setIsLoadingSample(true);
    try {
      const sample = await fetchSamplePlan();
      setScannedPlan(sample);
      toast.success('Đã mở bộ giáo án mẫu (Chương 2, 3, 4) — bạn có thể chọn nền, hiệu ứng và xuất thử!');
    } catch (err: any) {
      toast.error(err?.message || 'Không thể tải giáo án mẫu.');
    } finally {
      setIsLoadingSample(false);
    }
  };

  const handleLoadResearchSample = async () => {
    setIsLoadingResearchSample(true);
    try {
      const sample = await fetchSampleResearchPlan();
      setScannedPlan(sample);
      toast.success(
        'Đã mở bài Thuyết trình Nghiên cứu mẫu (có Biểu đồ, Bảng, KPI, Timeline & Slide gợi ý tìm số liệu)!'
      );
    } catch (err: any) {
      toast.error(err?.message || 'Không thể tải bài thuyết trình nghiên cứu mẫu.');
    } finally {
      setIsLoadingResearchSample(false);
    }
  };

  const handleOptimizeLayout = async () => {
    if (!scannedPlan) return;
    setIsOptimizing(true);
    try {
      const optimized = await optimizeLessonLayout(scannedPlan);
      setScannedPlan(optimized);
      toast.success('AI đã tối ưu lại bố cục slide, đánh số và tóm tắt!');
    } catch (err: any) {
      toast.error(err?.message || 'Không thể tối ưu bố cục bằng AI.');
    } finally {
      setIsOptimizing(false);
    }
  };

  const handleExport = async (format: OutputFormat) => {
    if (!scannedPlan) return;

    const startedAt = performance.now();
    setExportFormat(format);
    setIsExporting(true);
    try {
      const blob = await exportDocument(scannedPlan, format);
      const durationSec = (performance.now() - startedAt) / 1000;

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const cleanTitle = scannedPlan.title
        ? scannedPlan.title
            .replace(/đ/g, 'd')
            .replace(/Đ/g, 'D')
            .normalize('NFKD')
            .replace(/[\u0300-\u036f]/g, '')
            .replace(/[^a-zA-Z0-9\s-]/g, '_')
            .replace(/\s+/g, '_')
            .replace(/_+/g, '_')
            .replace(/^_+|_+$/g, '') || 'so_hoa'
        : 'so_hoa';
      a.download = `Giao_an_${cleanTitle}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);

      toast.success(
        format === 'pptx'
          ? `Đã xuất file PowerPoint (.pptx) trong ${durationSec.toFixed(1)}s!`
          : `Đã xuất file Word (.docx) trong ${durationSec.toFixed(1)}s!`
      );
    } catch (err: any) {
      console.error('Export error:', err);
      toast.error(err?.message || 'Có lỗi khi xuất file tài liệu.');
    } finally {
      setIsExporting(false);
    }
  };

  const handleReset = () => {
    setScannedPlan(null);
    setFiles([]);
    setPageRange('');
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 font-sans text-slate-800">
      <Toaster position="top-right" richColors />
      <MascotEarthLoader
        visible={isScanning || isOptimizing || isExporting}
        stageLabel={
          isExporting
            ? exportFormat === 'pptx'
              ? 'Đang đóng gói file PowerPoint (.pptx) kèm hiệu ứng & nền...'
              : 'Đang đóng gói file Word (.docx) chuẩn chỉnh...'
            : isOptimizing
            ? 'AI đang sắp xếp lại bố cục & tối ưu bài thuyết trình...'
            : getScanningStageLabel(scanElapsedMs)
        }
        elapsedText={formatElapsed(
          isExporting ? exportElapsedMs : isOptimizing ? optimizeElapsedMs : scanElapsedMs
        )}
        subtitle={
          isExporting
            ? 'Đang đồng bộ bố cục, biểu đồ, bảng biểu và hiệu ứng chuyển slide 1:1...'
            : isOptimizing
            ? 'Đang cân đối mật độ chữ, đánh số liền mạch và đa dạng hóa layout slide.'
            : mode === 'research_deck'
            ? 'Chú linh vật đang gom kiến thức, vẽ biểu đồ/bảng và chuẩn bị gợi ý nguồn số liệu cho bạn!'
            : 'Chú linh vật đang đọc tài liệu, phân chia Chương – Mục và dựng slide chuẩn đẹp cho bạn!'
        }
      />
      <Header />

      <main
        className={`flex-1 w-full mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-6 ${
          scannedPlan ? 'max-w-[1480px]' : 'max-w-7xl'
        }`}
      >
        {!scannedPlan ? (
          <div className="space-y-6">
            {/* Step 1: Upload & Scan Card */}
            <div className="bg-white rounded-2xl p-5 sm:p-7 border border-slate-200 shadow-sm space-y-5">
              <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
                <div className="space-y-1.5 flex-1 min-w-0">
                  <div className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 text-xs font-bold">
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Bước 1: Chọn chế độ &amp; tải ảnh tài liệu</span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900 leading-snug">
                    {mode === 'research_deck'
                      ? 'Biến trang sách thành Bài Thuyết Trình Nghiên Cứu'
                      : 'Biến giáo án viết tay thành PowerPoint chuẩn chỉ'}
                  </h2>
                  <p className="text-slate-500 text-xs sm:text-sm max-w-2xl leading-relaxed sm:min-h-[2.75rem]">
                    {mode === 'research_deck' ? (
                      <>
                        Tổng hợp nhiều trang sách thành deck trực quan với <strong>Biểu đồ, Bảng, KPI, Timeline</strong>, tự viết <strong>Speaker Notes</strong> và tạo <strong>Slide mẫu gợi ý nguồn số liệu</strong> còn thiếu.
                      </>
                    ) : (
                      <>
                        AI tự động phân tách theo <strong>Chương → Mục lớn → Ý chi tiết</strong>, đề xuất bố cục cân đối, cho phép chọn <strong>8 mẫu nền HD</strong> và gắn đầy đủ <strong>hiệu ứng PowerPoint</strong>.
                      </>
                    )}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
                  <button
                    type="button"
                    onClick={handleLoadSample}
                    disabled={isLoadingSample || isLoadingResearchSample || isScanning}
                    className="inline-flex items-center justify-center space-x-1.5 px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 font-bold text-xs sm:text-sm transition-all"
                  >
                    {isLoadingSample ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <FileCheck2 className="w-4 h-4 text-blue-600" />
                    )}
                    <span>Giáo án mẫu</span>
                  </button>
                  <button
                    type="button"
                    onClick={handleLoadResearchSample}
                    disabled={isLoadingSample || isLoadingResearchSample || isScanning}
                    className="inline-flex items-center justify-center space-x-1.5 px-3.5 py-2.5 rounded-xl border border-indigo-200 bg-indigo-50/80 hover:bg-indigo-100 text-indigo-700 font-bold text-xs sm:text-sm transition-all"
                  >
                    {isLoadingResearchSample ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <BarChart3 className="w-4 h-4 text-indigo-600" />
                    )}
                    <span>Thuyết trình Nghiên cứu mẫu</span>
                  </button>
                </div>
              </div>

              {/* Mode Selector Cards */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <button
                  type="button"
                  disabled={isScanning}
                  onClick={() => setMode('lesson_plan')}
                  className={`text-left p-4 rounded-2xl border-2 transition-all flex items-start space-x-3.5 outline-none focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40 ${
                    mode === 'lesson_plan'
                      ? 'border-blue-600 bg-blue-50/50 ring-2 ring-blue-500/15'
                      : 'border-slate-200 hover:border-slate-300 bg-white'
                  }`}
                >
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${
                      mode === 'lesson_plan'
                        ? 'bg-blue-600 text-white'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    <PenTool className="w-5 h-5" />
                  </div>
                  <div className="space-y-1">
                    <div className="flex items-center space-x-2">
                      <span className="text-sm font-extrabold text-slate-900">
                        Số hóa Ghi chú / Giáo án viết tay
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 leading-relaxed">
                      Giữ trung thực toàn bộ ý trong vở ghi, tự giải mã chữ viết tắt và chia bố cục Chương – Mục rõ ràng.
                    </p>
                  </div>
                </button>

                <button
                  type="button"
                  disabled={isScanning}
                  onClick={() => setMode('research_deck')}
                  className={`text-left p-4 rounded-2xl border-2 transition-all flex items-start space-x-3.5 outline-none focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40 ${
                    mode === 'research_deck'
                      ? 'border-indigo-600 bg-indigo-50/50 ring-2 ring-indigo-500/15'
                      : 'border-slate-200 hover:border-slate-300 bg-white'
                  }`}
                >
                  <div
                    className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${
                      mode === 'research_deck'
                        ? 'bg-indigo-600 text-white'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    <BookOpen className="w-5 h-5" />
                  </div>
                  <div className="space-y-1">
                    <div className="flex items-center space-x-2">
                      <span className="text-sm font-extrabold text-slate-900">
                        Thuyết trình Nghiên cứu từ Trang sách
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-indigo-600 text-white text-[10px] font-extrabold uppercase">
                        Mới
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 leading-relaxed">
                      Tổng hợp nhiều trang sách thành deck trực quan (Biểu đồ, Bảng, KPI, Timeline) &amp; gợi ý nguồn tìm số liệu còn thiếu.
                    </p>
                  </div>
                </button>
              </div>

              <FileUploader files={files} onFilesChange={setFiles} disabled={isScanning} mode={mode} />

              {/* Optional PDF Page Range Selector (appears automatically when a PDF is uploaded) */}
              {hasPdfFile && (
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 px-4 py-3 rounded-xl bg-rose-50/70 border border-rose-200">
                  <div className="space-y-0.5">
                    <div className="text-xs font-bold text-rose-900">
                      Khoảng trang PDF muốn chuyển sang Slide (tùy chọn)
                    </div>
                    <p className="text-[11px] text-rose-800/80">
                      Để trống để đọc toàn bộ file PDF (tối đa 80 trang chữ / 20 trang ảnh scan), hoặc nhập ví dụ: <code className="bg-white px-1 rounded border border-rose-200">1-20</code> hay <code className="bg-white px-1 rounded border border-rose-200">5, 10-18</code>.
                    </p>
                  </div>
                  <input
                    type="text"
                    value={pageRange}
                    onChange={(e) => setPageRange(e.target.value)}
                    disabled={isScanning}
                    placeholder="VD: 1-20 (mặc định: toàn bộ)"
                    className="sm:w-56 px-3 py-1.5 rounded-lg border border-rose-300 bg-white text-xs font-semibold text-slate-800 outline-none focus:border-rose-500 focus:ring-2 focus:ring-rose-200"
                  />
                </div>
              )}

              {/* AI Scan Option (Fixed consistent height across modes to prevent layout shift) */}
              {mode === 'lesson_plan' ? (
                <label className="min-h-[74px] flex items-center space-x-3 px-4 py-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer hover:bg-slate-100/70 transition-colors">
                  <input
                    type="checkbox"
                    checked={expandAbbreviations}
                    onChange={(e) => setExpandAbbreviations(e.target.checked)}
                    disabled={isScanning}
                    className="h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 flex-shrink-0"
                  />
                  <div className="space-y-0.5">
                    <div className="text-xs sm:text-sm font-bold text-slate-800 leading-snug">
                      Tự động chuẩn hóa chữ viết tắt tiếng Việt bằng AI (Khuyên dùng)
                    </div>
                    <p className="text-xs text-slate-500 leading-relaxed">
                      Chuyển các chữ viết tắt phổ biến sang đầy đủ rõ nghĩa trong văn bản nhưng vẫn bảo toàn công thức khoa học &amp; nội dung gốc.
                    </p>
                  </div>
                </label>
              ) : (
                <div className="min-h-[74px] flex items-center space-x-3 px-4 py-3 rounded-xl bg-indigo-50/70 border border-indigo-200">
                  <BarChart3 className="w-4 h-4 text-indigo-600 flex-shrink-0" />
                  <div className="space-y-0.5">
                    <div className="text-xs sm:text-sm font-bold text-indigo-950 leading-snug">
                      Chế độ Tổng hợp Nghiên cứu Chuyên sâu ({files.length} file đã chọn)
                    </div>
                    <p className="text-xs text-indigo-900/80 leading-relaxed">
                      {hasPdfFile
                        ? 'PDF có chữ sẵn sẽ được trích xuất trực tiếp siêu nhanh; trang PDF dạng ảnh scan tự động chuyển qua Gemini Vision đọc & tổng hợp.'
                        : files.length > 8
                        ? 'Bạn đã tải trên 8 trang — AI tự động chia lô 8 trang (Flash Lite hạn mức cao) rồi tổng hợp toàn chương bằng model Flash cao cấp.'
                        : 'AI tự lọc ý cốt lõi, trực quan hóa bằng Biểu đồ / Bảng / KPI / Timeline và gắn sẵn Slide mẫu + nguồn tra cứu cho số liệu còn thiếu.'}
                    </p>
                  </div>
                </div>
              )}

              <button
                type="button"
                onClick={handleScan}
                disabled={isScanning || files.length === 0}
                className={`w-full py-3.5 px-6 rounded-xl font-bold text-base flex items-center justify-center space-x-2.5 transition-all shadow-md ${
                  files.length === 0
                    ? 'bg-slate-200 text-slate-400 cursor-not-allowed shadow-none'
                    : isScanning
                    ? mode === 'research_deck'
                      ? 'bg-gradient-to-r from-indigo-600 to-violet-600 text-white cursor-wait opacity-95'
                      : 'bg-gradient-to-r from-blue-600 to-indigo-600 text-white cursor-wait opacity-95'
                    : mode === 'research_deck'
                    ? 'bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-700 hover:to-violet-700 active:scale-[0.99] text-white shadow-indigo-500/25'
                    : 'bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 active:scale-[0.99] text-white shadow-blue-500/25'
                }`}
              >
                {isScanning ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin text-white flex-shrink-0" />
                    <span className="truncate">{getScanningStageLabel(scanElapsedMs)}</span>
                    <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full bg-white/20 text-white text-xs font-mono font-bold flex-shrink-0">
                      <Clock className="w-3.5 h-3.5" />
                      <span>{formatElapsed(scanElapsedMs)}</span>
                    </span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-5 h-5" />
                    <span>
                      {mode === 'research_deck'
                        ? 'Tổng hợp Tài liệu → Bài Thuyết Trình Nghiên Cứu'
                        : 'Chuyển tài liệu & Tự động chia bố cục bằng AI'}
                    </span>
                  </>
                )}
              </button>
            </div>

            {/* Feature Highlights Strip */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="bg-white rounded-2xl p-4 border border-slate-200 flex items-start space-x-3">
                <div className="w-9 h-9 rounded-xl bg-blue-50 text-blue-600 flex items-center justify-center flex-shrink-0">
                  <Layers className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Phân cấp Chương &amp; Mục thông minh</h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Tự tạo Slide Mục lục, Slide chuyển Chương, đánh số I, II, 1, 2 và chọn layout thẻ/cột/quy trình phù hợp.
                  </p>
                </div>
              </div>
              <div className="bg-white rounded-2xl p-4 border border-slate-200 flex items-start space-x-3">
                <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center flex-shrink-0">
                  <Palette className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">8 Bộ Background Mẫu HD</h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Chọn từ Học thuật Navy, Bảng xanh, Aurora, Dark Pro, Giấy cổ điển... hiển thị chuẩn 1:1 trên PowerPoint.
                  </p>
                </div>
              </div>
              <div className="bg-white rounded-2xl p-4 border border-slate-200 flex items-start space-x-3">
                <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center flex-shrink-0">
                  <Play className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Hiệu ứng Thuyết trình Chuẩn PPTX</h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Đầy đủ hiệu ứng chuyển Slide (Fade, Push, Wipe, Zoom, Split) &amp; hiệu ứng xuất hiện từng khối nội dung.
                  </p>
                </div>
              </div>
            </div>
          </div>
        ) : (
          <LessonEditor
            plan={scannedPlan}
            onPlanChange={setScannedPlan}
            onExport={handleExport}
            onOptimizeLayout={handleOptimizeLayout}
            isExporting={isExporting}
            exportElapsedSec={exportElapsedMs / 1000}
            isOptimizing={isOptimizing}
            onReset={handleReset}
          />
        )}
      </main>

      <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-400">
        <p>© 2026 Handwritten Lesson Plan AI Studio • Powered by Gemini AI Vision &amp; OOXML Presentation Engine</p>
      </footer>
    </div>
  );
};

export default App;
