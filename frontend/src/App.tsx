import React, { useState } from 'react';
import { Toaster, toast } from 'sonner';
import { Sparkles, Loader2, Palette, Layers, Play, FileCheck2 } from 'lucide-react';

import { Header } from './components/Header';
import { FileUploader } from './components/FileUploader';
import { LessonEditor } from './components/LessonEditor';
import {
  exportDocument,
  fetchSamplePlan,
  optimizeLessonLayout,
  scanLessonPlan,
} from './services/api';
import { LessonPlan, OutputFormat, UploadFileWithPreview } from './types';

export const App: React.FC = () => {
  const [files, setFiles] = useState<UploadFileWithPreview[]>([]);
  const [expandAbbreviations, setExpandAbbreviations] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [isLoadingSample, setIsLoadingSample] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [isOptimizing, setIsOptimizing] = useState(false);
  const [scannedPlan, setScannedPlan] = useState<LessonPlan | null>(null);

  const handleScan = async () => {
    if (files.length === 0) {
      toast.error('Vui lòng tải lên ít nhất 1 ảnh giáo án viết tay.');
      return;
    }

    setIsScanning(true);
    try {
      const plan = await scanLessonPlan(files, expandAbbreviations);
      setScannedPlan(plan);
      toast.success(
        `Đã phân tích thành công ${plan.chapters.length} chương & tạo bố cục thuyết trình!`
      );
    } catch (err: any) {
      console.error('Scanning error:', err);
      toast.error(err?.message || 'Không thể nhận diện nội dung từ ảnh. Vui lòng thử lại.');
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

    setIsExporting(true);
    try {
      const blob = await exportDocument(scannedPlan, format);

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      const cleanTitle = scannedPlan.title
        ? scannedPlan.title.replace(/[^\w\s-]/gi, '_').replace(/\s+/g, '_')
        : 'so_hoa';
      a.download = `Giao_an_${cleanTitle}.${format}`;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);

      toast.success(
        format === 'pptx'
          ? 'Đã xuất file PowerPoint (.pptx) kèm nền HD & hiệu ứng thành công!'
          : 'Đã xuất file Word (.docx) theo cấu trúc Chương – Mục thành công!'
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
  };

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 font-sans text-slate-800">
      <Toaster position="top-right" richColors />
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
              <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
                <div className="space-y-1.5">
                  <div className="inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full bg-blue-50 text-blue-700 text-xs font-bold">
                    <Sparkles className="w-3.5 h-3.5" />
                    <span>Bước 1: Tải ảnh ghi chú / giáo án viết tay</span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900">
                    Biến giáo án viết tay thành bài thuyết trình PowerPoint chuẩn chỉ
                  </h2>
                  <p className="text-slate-500 text-xs sm:text-sm max-w-2xl">
                    AI tự động phân tách theo <strong>Chương → Mục lớn → Ý chi tiết</strong>, đề xuất bố cục slide đẹp mắt, cho phép chọn <strong>8 mẫu nền HD</strong> và gắn đầy đủ <strong>hiệu ứng chuyển slide &amp; xuất hiện nội dung</strong>.
                  </p>
                </div>

                <button
                  type="button"
                  onClick={handleLoadSample}
                  disabled={isLoadingSample || isScanning}
                  className="inline-flex items-center justify-center space-x-1.5 px-4 py-2.5 rounded-xl border border-indigo-200 bg-indigo-50/70 hover:bg-indigo-100 text-indigo-700 font-bold text-xs sm:text-sm transition-all flex-shrink-0"
                >
                  {isLoadingSample ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <FileCheck2 className="w-4 h-4" />
                  )}
                  <span>Xem thử với giáo án mẫu</span>
                </button>
              </div>

              <FileUploader files={files} onFilesChange={setFiles} disabled={isScanning} />

              {/* AI Scan Option */}
              <label className="flex items-start space-x-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer hover:bg-slate-100/70 transition-colors">
                <input
                  type="checkbox"
                  checked={expandAbbreviations}
                  onChange={(e) => setExpandAbbreviations(e.target.checked)}
                  disabled={isScanning}
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                <div className="space-y-0.5">
                  <div className="text-xs sm:text-sm font-bold text-slate-800">
                    Tự động chuẩn hóa chữ viết tắt tiếng Việt bằng AI (Khuyên dùng)
                  </div>
                  <p className="text-xs text-slate-500">
                    Ví dụ: chuyển <code className="bg-white px-1 rounded border">n²</code> → <em>ngôn ngữ</em>,{' '}
                    <code className="bg-white px-1 rounded border">qtrình</code> → <em>quá trình</em>,{' '}
                    <code className="bg-white px-1 rounded border">đvị</code> → <em>đơn vị</em>,{' '}
                    <code className="bg-white px-1 rounded border">mqh</code> → <em>mối quan hệ</em> nhưng vẫn giữ trọn nội dung gốc.
                  </p>
                </div>
              </label>

              <button
                type="button"
                onClick={handleScan}
                disabled={isScanning || files.length === 0}
                className={`w-full py-3.5 px-6 rounded-xl font-bold text-base flex items-center justify-center space-x-2 transition-all shadow-md ${
                  isScanning || files.length === 0
                    ? 'bg-slate-200 text-slate-400 cursor-not-allowed shadow-none'
                    : 'bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 active:scale-[0.99] text-white shadow-blue-500/25'
                }`}
              >
                {isScanning ? (
                  <>
                    <Loader2 className="w-5 h-5 animate-spin text-white" />
                    <span>AI đang đọc chữ viết tay &amp; thiết kế bố cục Chương/Mục...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="w-5 h-5" />
                    <span>Quét ảnh &amp; Tự động chia bố cục bằng AI</span>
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
