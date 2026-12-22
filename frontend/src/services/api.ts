import axios from 'axios';
import { LessonPlan, OutputFormat, PresentationMode, ThemeSpec } from '../types';
import { DEFAULT_STYLE } from '../data/themes';

const RAW_API_BASE =
  import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || '';
const API_BASE_URL = RAW_API_BASE.replace(/\/+$/, '');

/** Silently wakes up Render Free Tier backend when the user opens the app. */
export const wakeUpBackend = (): void => {
  axios.get(`${API_BASE_URL}/api/health`, { timeout: 65_000 }).catch(() => {
    // Silent best-effort warm-up; real errors are surfaced when the user triggers an action.
  });
};

const normalizePlan = (plan: LessonPlan): LessonPlan => ({
  ...plan,
  mode: plan.mode || 'lesson_plan',
  chapters: plan.chapters || [],
  style: {
    ...DEFAULT_STYLE,
    ...(plan.style || {}),
  },
  slide_overrides: plan.slide_overrides || {},
});

export const getThemePreviewUrl = (
  themeId: string,
  variant: 'cover' | 'divider' | 'content' | 'closing' = 'cover'
): string => {
  return `${API_BASE_URL}/api/themes/${themeId}/preview/${variant}`;
};

export const fetchThemes = async (): Promise<ThemeSpec[]> => {
  const response = await axios.get(`${API_BASE_URL}/api/themes`);
  return response.data.themes || [];
};

export const fetchSamplePlan = async (): Promise<LessonPlan> => {
  try {
    const response = await axios.get(`${API_BASE_URL}/api/sample-plan`);
    return normalizePlan(response.data);
  } catch (error: any) {
    throw new Error(error?.response?.data?.detail || 'Không thể tải giáo án mẫu từ máy chủ.');
  }
};

export const fetchSampleResearchPlan = async (): Promise<LessonPlan> => {
  try {
    const response = await axios.get(`${API_BASE_URL}/api/sample-research-plan`);
    return normalizePlan(response.data);
  } catch (error: any) {
    throw new Error(
      error?.response?.data?.detail || 'Không thể tải bài thuyết trình nghiên cứu mẫu từ máy chủ.'
    );
  }
};

export const scanLessonPlan = async (
  files: File[],
  expandAbbreviations = true,
  mode: PresentationMode = 'lesson_plan',
  pageRange?: string
): Promise<LessonPlan> => {
  const formData = new FormData();
  files.forEach((file) => {
    formData.append('files', file);
  });
  formData.append('expand_abbreviations', String(expandAbbreviations));
  formData.append('mode', mode);
  if (pageRange && pageRange.trim()) {
    formData.append('page_range', pageRange.trim());
  }

  try {
    const response = await axios.post(`${API_BASE_URL}/api/scan`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      timeout: 180_000,
    });
    return normalizePlan(response.data);
  } catch (error: any) {
    if (error.response?.data?.detail) {
      throw new Error(error.response.data.detail);
    }
    if (error.code === 'ECONNABORTED') {
      throw new Error('Máy chủ đang khởi động hoặc xử lý lâu hơn dự kiến. Vui lòng thử lại sau ít giây.');
    }
    throw new Error('Không thể kết nối máy chủ AI. Nếu server đang ngủ đông (Render Free), hãy đợi 20–30 giây rồi bấm lại.');
  }
};

export const optimizeLessonLayout = async (plan: LessonPlan): Promise<LessonPlan> => {
  try {
    const response = await axios.post(
      `${API_BASE_URL}/api/optimize-layout`,
      { plan },
      { headers: { 'Content-Type': 'application/json' } }
    );
    return normalizePlan(response.data);
  } catch (error: any) {
    if (error.response?.data?.detail) {
      throw new Error(error.response.data.detail);
    }
    throw new Error('Không thể tối ưu bố cục bằng AI lúc này.');
  }
};

export const exportDocument = async (
  plan: LessonPlan,
  outputFormat: OutputFormat
): Promise<Blob> => {
  try {
    const response = await axios.post(
      `${API_BASE_URL}/api/export?output_format=${outputFormat}`,
      plan,
      {
        headers: {
          'Content-Type': 'application/json',
        },
        responseType: 'blob',
      }
    );
    return response.data;
  } catch (error: any) {
    if (error.response?.data instanceof Blob) {
      const errorText = await error.response.data.text();
      try {
        const errorJson = JSON.parse(errorText);
        throw new Error(errorJson.detail || 'Lỗi xuất tài liệu từ máy chủ.');
      } catch {
        throw new Error(errorText || 'Không thể xuất tài liệu.');
      }
    }
    throw new Error(error?.message || 'Không thể kết nối đến máy chủ để xuất file.');
  }
};

export const checkHealth = async (): Promise<{
  status: string;
  gemini_api_key_configured: boolean;
}> => {
  const response = await axios.get(`${API_BASE_URL}/api/health`);
  return response.data;
};
