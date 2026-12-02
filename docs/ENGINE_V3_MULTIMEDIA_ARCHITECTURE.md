# Autonomous Studio Pro — Engine v3 Multimedia Documentary Architecture

Tài liệu kỹ thuật tổng hợp quá trình giải mã kỹ thuật kể chuyện, nâng cấp năng lực cốt lõi của **Autonomous Studio Pro Engine v3**, và mô thức inject AI chi phí thấp (**Hydrogen / `flash_lite`**) chạy tự động từ đầu đến cuối trong engine.

---

## 1. Kiến trúc tổng thể (Zero-Token Deterministic Engine + Low-Cost AI Director)

Nguyên tắc thiết kế: **AI giá rẻ chỉ xuất JSON khai báo (`DirectorBrief`) và duyệt 1 ảnh Contact Sheet; toàn bộ phần nặng chạy xác định trong Studio Engine.**

```
[Hydrogen / Low-Cost AI Director]
       │
       ├── 1. Viết DirectorBrief JSON (editorial-documentary / sketch-economics-essay)
       ├── 2. studio_agent_cli.py validate-brief   (kiểm tra schema + ngân sách ký tự TTS)
       ├── 3. studio_agent_cli.py hunt-assets      (săn ảnh thật + tạo ảnh AI + tải model 3D .glb)
       ├── 4. studio_agent_cli.py probe-brief      (xuất 1 ảnh contact_sheet.jpg -> QA 1 lần gọi vision)
       └── 5. studio_agent_cli.py render-brief     (ElevenLabs /with-timestamps + SFX + BGM + FFmpeg rawvideo)
```

---

## 2. Các pipeline tài nguyên mới được tích hợp vào Engine

### A. Săn ảnh thật & tư liệu đa nguồn (`services/ai-sidecar/pipelines/asset_hunter.py`)
- **Wikipedia PageImages API** (`en.wikipedia.org`): Truy xuất ảnh chuẩn theo thực thể/nhân vật/công nghệ (`entity`), độ phân giải cao.
- **Openverse API** (`api.openverse.org/v1/images/`): Tìm kiếm 700M+ ảnh Creative Commons thật (Flickr, Rawpixel, Museums), lọc tỉ lệ khung hình ngang và độ phân giải.
- **Wikimedia Commons API** (`commons.wikimedia.org`): Tìm ảnh lịch sử, thiết bị khoa học, phòng sạch, bằng sáng chế và tự trích xuất nguồn tác giả/giấy phép từ `extmetadata`.
- **Kiểm định thực tế**: Mọi ảnh tải về `cache/assets/` đều qua `PIL.Image.open().load()`, loại bỏ HTML/SVG/logo/ảnh dưới 420px, và lưu kèm `.meta.json` chứa trích dẫn nguồn thật (`Ảnh: Wikipedia...`, `Ảnh: Wikimedia Commons...`, `Ảnh: Rawpixel (CC)`).

### B. Tạo ảnh AI miễn phí (`services/ai-sidecar/pipelines/ai_image_gen.py`)
- **Pollinations.ai Flux** (mặc định, 0 API key, `1024×576`, tự cắt sạch góc watermark dưới, cache tại `cache/ai_images/`).
- **Perchance Adapter**: Hỗ trợ gọi local OpenAI-compatible bridge qua biến môi trường `PERCHANCE_API_URL` (không vượt CAPTCHA/anti-bot; tự fallback an toàn sang Pollinations/AI Horde khi chưa chạy bridge).
- **AI Horde** (`stablehorde.net`, anonymous key `0000000000`) làm tầng dự phòng.

### C. API mô hình 3D miễn phí & Renderer 3D `.glb` (`model3d_hunter.py` + `scripts/model3d_renderer.py`)
- **Khronos glTF-Sample-Assets**: Tải trực tiếp file `.glb` công khai (`AntiqueCamera.glb`, `ChronographWatch.glb`, `DamagedHelmet.glb`, ...).
- **Poly Haven Public REST API** (`api.polyhaven.com/assets?t=models`): 522+ mô hình 3D CC0 miễn phí (0 API key).
- **Procedural `trimesh` fallback**: Dựng mesh 3D (`wafer`, `optics`, `globe`) khi truy vấn chuyên ngành không có `.glb` CC0 phù hợp.
- **3D Software Turntable Renderer**: Dùng `trimesh` + NumPy perspective projection + Painter depth-sort + ánh sáng studio 3 điểm (key, warm fill, colored rim) + đổ bóng mềm, render trực tiếp 30fps vào khung hình video.

---

## 3. Hai Genre Kit mới trong Studio Engine

1. **`editorial-documentary`** ([scripts/editorial_doc_renderer.py](../scripts/editorial_doc_renderer.py)) — Động cơ phim tài liệu đa phương tiện tổng quát cho mọi chủ đề:
   - 8 bố cục: `hero-hook`, `photo-cutin`, `split-evidence`, `model3d-showcase`, `data-chart` (`bar` / `stacked` / `kpi-cards`), `story-flow`, `full-broll-overlay`, `quote-thesis`.
   - 4 chủ đề màu: `obsidian`, `navy`, `paper`, `sepia`.
2. **`sketch-economics-essay`** ([scripts/sketch_essay_renderer.py](../scripts/sketch_essay_renderer.py)) — Phong cách tiểu luận vẽ tay trên giấy kem (`#F4EFE0`) với nét mực wobbly 6fps, nhân vật chibi 2x SSAA và 10 mẫu cảnh đồ họa.

---

## 4. Hệ thống Âm thanh & Tiết kiệm Credit ElevenLabs (`scripts/studio_render_engine.py`)

- **Nạp bí mật an toàn**: Tự đọc `.env` (gitignored) cho `ELEVENLABS_API_KEY`; tuyệt đối không lưu key trong code hay JSON brief.
- **Tiết kiệm tối đa Free Tier**:
  - Mặc định dùng **`eleven_flash_v2_5`** (chỉ tốn **0.5 credit/ký tự**, hỗ trợ tiếng Việt `language_code: "vi"`).
  - Gọi endpoint `/with-timestamps` để lấy mốc thời gian khớp từng chữ cho phụ đề.
  - Cache vĩnh viễn MP3 + word-timings tại `cache/tts/` (render lại tốn **0 credit**).
  - Tự động fallback khi gặp `HTTP 402` (voice thư viện cộng đồng bị chặn API trên gói Free) sang voice kể chuyện premade **`George` (`JBFqnCBsd6RMkjVDRZzb`)**.
  - Đồng bộ thời lượng từng phân cảnh theo đúng độ dài giọng đọc thật (`syncDurationToVoice: true`), trộn SFX (`shutter`, `whoosh`, `pop`, `stamp`, `ding`, `hit`) + nhạc nền tự động duck `-14 dB` và master chuẩn EBU R128 `-14.0 LUFS`.
- **Hiệu năng render**: `ProcessPoolExecutor` đa nhân + pipe `rgb24` thẳng vào `ffmpeg` (không ghi hàng nghìn ảnh JPG tạm ra đĩa).

---

## 5. Kết quả kiểm chứng thực tế với Hydrogen (`flash_lite`)

- **Chủ đề độc lập**: *"Cỗ Máy 380 Triệu Đô: Bí Mật Đằng Sau Mọi Con Chip AI Trên Trái Đất"* (ASML & Quang khắc EUV)
- **Brief JSON**: [`examples/briefs/hydrogen_asml_euv_2min.json`](../examples/briefs/hydrogen_asml_euv_2min.json)
- **QA Contact Sheet (20/20 cảnh)**: [`exports/probe_hydrogen_asml/contact_sheet.jpg`](../exports/probe_hydrogen_asml/contact_sheet.jpg)
- **Thông số bản xuất Master (`exports/hydrogen_asml_euv_2min.mp4`)**:
  - Thời lượng: `01:53.26` (`113.27s`, 20 cảnh, 3.398 frames @ 30fps, `1280×720 H.264 + AAC 44.1 kHz`)
  - Tư liệu tự săn: `9` Wikipedia + `2` Wikimedia Commons + `3` Openverse + `1` Pollinations Flux AI + `2` Khronos `.glb` 3D + `1` Procedural 3D Wafer
  - Tiêu hao ElevenLabs: **967 credits** cho toàn bộ 20 cảnh (cache sẵn 20/20 MP3).
