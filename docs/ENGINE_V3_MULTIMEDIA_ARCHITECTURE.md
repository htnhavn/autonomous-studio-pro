# Autonomous Studio Pro — Engine v3.5 Multimedia Documentary Architecture

Tài liệu kỹ thuật tổng hợp kiến trúc **Autonomous Studio Pro Engine v3.5** — động cơ dựng phim tài liệu & tiểu luận thị giác tự hành đa nền tảng (macOS / Windows / Linux), 0% hardcode chủ đề, tối ưu cho cả AI Director chi phí thấp (**Hydrogen**) lẫn biên tập viên chuyên sâu.

---

## 1. Kiến trúc tổng thể (Zero-Token Deterministic Engine + Low-Cost AI Director)

Nguyên tắc thiết kế: **AI chỉ viết JSON khai báo (`DirectorBrief`), kiểm tra báo cáo cấu trúc (`validate-brief`) và duyệt 1 ảnh Contact Sheet; toàn bộ phần nặng (săn media, 3D SSAA, subpixel Ken Burns, chuyển cảnh, đồng bộ giọng đọc & phụ đề) chạy xác định trong Studio Engine.**

```
[AI Director (Hydrogen / Neon / Claude)]
       │
       ├── 1. Viết DirectorBrief JSON (editorial-documentary / sketch-economics-essay)
       ├── 2. studio_agent_cli.py validate-brief   (schema + linter chất lượng cấu trúc)
       ├── 3. studio_agent_cli.py hunt-assets      (ảnh thật + video B-Roll + AI art + 3D .glb; đường dẫn tương đối đa OS)
       ├── 4. studio_agent_cli.py probe-brief      (xuất 1 ảnh contact_sheet.jpg -> QA 1 lần gọi vision)
       └── 5. studio_agent_cli.py render-brief     (audioGroup TTS liên mạch + WordBoundary + transitions + FFmpeg)
```

---

## 2. Các nâng cấp cốt lõi ở Engine v3.5

### A. Tiện ích dùng chung đa nền tảng ([`scripts/studio_common.py`](../scripts/studio_common.py))
- **Font chữ Unicode tiếng Việt đa OS**: Tự ưu tiên biến môi trường `STUDIO_FONT_<STYLE>` / `STUDIO_FONT_DIR`, sau đó tự phát hiện font cài sẵn trên **macOS**, **Windows**, và **Linux** (không bao giờ rơi xuống bitmap font lỗi dấu).
- **Đường dẫn tương đối di động (`to_portable_path` / `resolve_portable_path`)**: Brief luôn lưu `cache/...` chuẩn POSIX và tự cứu các đường dẫn tuyệt đối cũ khi kéo git giữa Windows và macOS.
- **Phụ đề ngắt theo mệnh đề (`select_caption_chunk`)**: Tách cụm 4–7 từ theo dấu câu & khoảng nghỉ tự nhiên (không chặt ngang cụm từ), đo chính xác độ rộng từng từ bold/regular để không bao giờ tràn viền pill.
- **Subpixel Affine Ken Burns (`ken_burns_affine`)**: Dùng `Image.Transform.AFFINE` + `BICUBIC` theo tọa độ dấu phẩy động thay cho `int` crop, loại bỏ hoàn toàn rung giật micro-jitter ở 30fps.
- **Bộ đệm khung hình Video B-Roll (`load_video_broll_frame`)**: Tách frame một lần qua FFmpeg vào `cache/video_frames/` để mọi layout (`hero-hook`, `full-broll-overlay`, `photo-cutin`, `split-evidence`, `quote-thesis`) phát video MP4/WebM thật mượt mà trong chế độ render đa tiến trình.

### B. Săn tài nguyên có chấm điểm ngữ nghĩa & Video B-Roll ([`asset_hunter.py`](../services/ai-sidecar/pipelines/asset_hunter.py) & [`model3d_hunter.py`](../services/ai-sidecar/pipelines/model3d_hunter.py))
- **Semantic Relevance Ranking (`score_candidate_relevance`)**: Chấm điểm độ khớp từ khóa trên tiêu đề/mô tả/tags trước khi cộng điểm nguồn; tự động trừ điểm mạnh các ảnh bảng chữ, biển hiệu, logo, sơ đồ trừ khi query yêu cầu; trả về `relevanceScore` + top-3 `alternateCandidates`.
- **Săn Video B-Roll thật (`source: "video"`)**: Hỗ trợ Pexels Video (`PEXELS_API_KEY`), Pixabay Video (`PIXABAY_API_KEY`), và **Wikimedia Commons `filetype:video`** (0 API key), tự chuẩn hóa 720p H.264 vào `cache/videos/`.
- **Săn mô hình 3D chuẩn ngữ nghĩa**: Nâng ngưỡng khớp nghiêm ngặt trên Poly Haven CC0 (522+ model) và Khronos glTF; loại bỏ tag gây khớp nhầm — không bao giờ ép vật thể lệch chủ đề vào cảnh.

### C. Renderer 3D 2× SSAA & Khung hình sống động ([`model3d_renderer.py`](../scripts/model3d_renderer.py), [`editorial_doc_renderer.py`](../scripts/editorial_doc_renderer.py), [`sketch_essay_renderer.py`](../scripts/sketch_essay_renderer.py))
- **Giảm mặt đa giác bảo toàn bề mặt (`_cluster_simplify_mesh`)**: Thay thế `faces[::step]` bằng spatial vertex-clustering (không còn thủng lỗ đa giác), giữ màu texture PBR qua `visual.to_color()`, khử răng cưa **2× SSAA**, hỗ trợ dựng hình 3D tham số khai báo (`docScene.geometry`) không hardcode chủ đề.
- **Xóa dead-time**: Thêm ánh sáng/hình học nền chuyển động chậm, đếm số mượt tổng quát (`animate_numeric_label`), tiêu điểm tuần tự trên từng thẻ KPI/bullet/timeline, nhãn đơn vị `unit` trên biểu đồ, và chuyển con dấu (`stamp`) về góc trên phải để không che chủ thể.

### D. Audio liên mạch theo Beat (`audioGroup`), Chuyển cảnh & Edge WordBoundary ([`studio_render_engine.py`](../scripts/studio_render_engine.py))
- **Tách nhịp Audio khỏi nhịp Visual (`audioGroup`)**: Các cảnh liên tiếp cùng `audioGroup` được tổng hợp trong **1 lần gọi TTS duy nhất** rồi cắt hình chính xác theo mốc từng từ (0ms khựng giữa các cú cắt nhanh).
- **Edge-TTS `WordBoundary` miễn phí (0 credit)**: Tự trích xuất mốc từng chữ trực tiếp từ Microsoft Neural Voices (`vi-VN-NamMinhNeural`, `en-US-AndrewMultilingualNeural`, ...) và cache `.words.json`.
- **Chuyển cảnh điện ảnh mặc định**: Hỗ trợ `crossfade`, `dip-to-black` (tự kích hoạt khi chuyển đổi giữa theme sáng và tối), `slide-left`, `slide-up`, `wipe-left`, `zoom-through`, `flash`.
- **Nhạc nền & SFX tiết chế**: Hỗ trợ file BGM thật (`sourcePath` hoặc biến môi trường `STUDIO_BGM_PATH`), nâng cấp nhạc nền thủ tục với bộ lọc làm ấm low-pass + động lực 3 hồi, và chế độ `autoSfx: "restrained"` mặc định để tránh lặp `whoosh/shutter` gây mệt tai.
