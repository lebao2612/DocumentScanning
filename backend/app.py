"""
Hugging Face Spaces (Gradio SDK Free / ZeroGPU) entrypoint for SlideScan AI Studio Backend.
Mounts a lightweight status UI on /ui while exposing all FastAPI routes (/api/health, /api/scan,
/api/optimize-layout, /api/export, /api/themes, /api/sample-plan, /api/sample-research-plan)
directly on port 7860.
"""

import os

import gradio as gr
import uvicorn

from main import app as fastapi_app

with gr.Blocks(title="SlideScan AI Studio Backend") as status_ui:
    gr.Markdown(
        "# SlideScan AI Studio — Backend API\n"
        "Trạng thái: **Đang hoạt động (Running)**\n\n"
        "- Health check: `/api/health`\n"
        "- Scan tài liệu (Ảnh / PDF / Word): `POST /api/scan`\n"
        "- Xuất PowerPoint / Word: `POST /api/export`\n"
    )

app = gr.mount_gradio_app(fastapi_app, status_ui, path="/ui")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)
