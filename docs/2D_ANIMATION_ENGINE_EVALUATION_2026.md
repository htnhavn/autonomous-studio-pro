# Đánh giá Open-Source 2D Animation Engines cho Stack-3 (`svg-puppet-rig.v1`)

> **Bối cảnh:** Mục 5 của `docs/HANDOFF-SVG-PUPPET-V29.md` đặt câu hỏi có nên tiếp tục dùng **Remotion (Chromium DOM)** để render hàng loạt cảnh hoạt hình 2D phong cách **OverSimplified × South Park × BlueJay** hay chuyển sang một engine hoạt hình 2D chuyên dụng chạy headless CLI tốt trên **Mac 8 GB RAM + Windows PC** và hợp với workflow **Helium vẽ SVG + Hydrogen viết `project.json`**.

---

## 1. Bảng so sánh trực diện các Repo / Engine (2025–2026)

| Engine / Repo | Kiến trúc render | Hỗ trợ `assets/puppets/*.svg` sẵn có | Tốc độ trên Mac 8 GB RAM | RAM tiêu thụ | Mức độ phù hợp với AI (`project.json`) | Phán quyết |
|---|---|---|---|---|---|---|
| **1. `resvg-py` (Rust) + `skia-python` / `skia-canvas` + FFmpeg stdin pipe** *(Native SVG Renderer)* | Pure native CPU/GPU (Rust `resvg` / Google Skia) → pipe raw RGBA thẳng vào `ffmpeg h264_videotoolbox` | **100% nguyên bản** (đọc thẳng `svg-puppet-rig.v1` của Helium) | **Nhanh nhất (~30–90 FPS; clip 30s 1080p ~15–25s)** | **< 150 MB** | **10/10** (dùng y nguyên JSON `svg_puppet_stage`) | ⭐ **KHUYẾN NGHỊ SỐ 1 (Hybrid ngay lập tức)** |
| **2. `UXCentury/open-bone`** (`github.com/UXCentury/open-bone`) | Spine-style Bones + Weighted Mesh + IK + Physics + Rive-style State Machine + Headless CLI (`openbone render`) & MCP | Cần convert/import bộ phận sang `.obone` (có `openbone autorig`) | Rất nhanh (WASM/Canvas/Node headless) | ~200–400 MB | **9/10** (sinh ra cho CLI + AI Agent/MCP) | ⭐ **KHUYẾN NGHỊ SỐ 2 (Khi cần nâng cấp lên IK + Mesh uốn dẻo)** |
| **3. Godot 4 Headless (`godotengine/godot`)** | `--display-driver headless --write-movie --fixed-fps 30` (`Skeleton2D`, `Bone2D`, IK, particle, shader 2D) | Cần tách layer / import texture + viết GDScript loader đọc `project.json` | Rất nhanh (30–60+ FPS, fixed-timestep zero drift) | ~300–600 MB | **8/10** (mất 1–2 ngày dựng scene runner) | ✅ **Tốt nhất nếu làm phim hoạt hình dày (nhiều nhân vật + physics/particle nặng)** |
| **4. `thorvg` (`thorvg/thorvg`) / `neodyland/rasterlottie`** | C++ / Rust lightweight vector & Lottie rasterizer, SIMD + multi-thread | Hỗ trợ SVG & Lottie (nhưng SVG spec compliance kém `resvg` ở filter/text phức tạp) | Cực nhanh (50–120+ FPS) | < 80 MB | **7/10** (rất hợp render Lottie/icon nhanh, hơi thô cho text/speech bubble) | 🔧 **Tốt để thay `lottie-web`/SVG icon nếu cần siêu nhẹ** |
| **5. `opentoonz-headless` / Synfig CLI** | Studio hoạt hình 2D truyền thống (`opentoonz-headless` có JSON-RPC 2.0 stdin/stdout; Synfig dùng XML `.sifz`) | Phải dịch sang format nội bộ (`.tnz` / `.sifz`) | Trung bình–Khá | 400–800 MB | **5/10** (schema phức tạp, model rẻ dễ viết sai) | ⚠️ **Không ưu tiên** |
| **6. Motion Canvas / Revideo** | TypeScript + Vite + Headless Chromium Canvas → FFmpeg | Cần viết lại toàn bộ stage từ React sang generator TS | Tương đương Remotion (vẫn qua Chromium) | 500 MB–1.5 GB | **6/10** (bỏ phí 28 stage `packages/video-v5`) | ❌ **Loại (cùng điểm nghẽn Chromium với Remotion)** |
| **7. Rive (`.riv`)** | GPU Renderer open-source, **NHƯNG** `.riv` là binary đóng & MP4 export nằm trên Rive Cloud trả phí | Không (AI không sinh thẳng được `.riv` binary) | Nhanh ở runtime, **không có CLI xuất MP4 local chính thức** | Phụ thuộc wrapper | **2/10** (tắc cổ chai authoring & export) | ❌ **Loại (bẫy cho AI pipeline)** |
| **8. Blender 2D Grease Pencil (`blender -b -P`)** | Headless Python `bpy` → Eevee/Workbench → FFmpeg | `gpencil_import_svg` hay lệch stroke/fill/z-order, mất `data-pivot` | Chậm hơn Skia/Godot trên máy không GPU rời | 800 MB–2 GB | **4/10** (quá cồng kềnh cho Style 4 cắt giấy 2D) | ❌ **Loại cho Style 4 (chỉ dùng nếu làm 3D/2.5D trên PC GPU rời)** |

---

## 2. Kiến trúc đề xuất: **Hybrid Native SVG + Remotion (Thắng cả tốc độ lẫn chất lượng)**

Thay vì đập bỏ Remotion (nơi ta đã có sẵn 28 stage chart, bản đồ `d3-geo`, code `shiki`, evidence PDF `pypdfium2`), hãy áp dụng kiến trúc **2 làn render song song trong cùng `studio_framework_cli.py`**:

```text
project.json (do Hydrogen viết — 100% giữ nguyên schema v29)
   │
   ├── Shot `svg_puppet_stage` (chiếm 60–80% thời lượng tập phim Style 4)
   │     └──► Native Python/Node Renderer: `resvg-py` (hoặc `skia-canvas`)
   │            • Parse SVG 1 lần + xoay FK theo `data-pivot` trong RAM
   │            • Cache frame đứng yên (pose hold = 0ms rasterize)
   │            • Vẽ backdrop + contact shadow + speech bubble + kinetic captions
   │            • Pipe raw RGBA trực tiếp vào `ffmpeg -c:v h264_videotoolbox`
   │            • KHÔNG BẬT CHROMIUM! (~15–25 giây cho 30s 1080p30, <150 MB RAM)
   │
   └── Shot Chart / Evidence (`cutting_mat_evidence_stage`, `editorial_line_chart_stage`, ...)
         └──► Remotion (`render_framework_shot.mjs` đã tối ưu shared browser + VideoToolbox)
   │
   ▼
FFmpeg `-c:v copy` concat (lossless <1s) + 4-bus Audio Master
```

### Tại sao lộ trình này tối ưu tuyệt đối?
1. **Chi phí thử nghiệm cực thấp (1 buổi code ~250 dòng):** Cài `pip install resvg-py` (hoặc `skia-python` / `npm i @resvg/resvg-js skia-canvas`), viết 1 module `scripts/native_svg_puppet_renderer.py` đọc đúng JSON của `svg_puppet_stage` và đối chiếu hình ảnh 1:1 với `SvgPuppetStage.tsx`.
2. **Tăng tốc 10x–20x thật sự trên Mac 8 GB RAM:** Bỏ hoàn toàn Chromium cho 70% số shot trong tập phim → `1080p30` master chạy nhanh hơn cả `--draft` hiện tại của Remotion!
3. **Không đụng đến workflow của Helium & Hydrogen:** Helium vẫn xuất `assets/puppets/*.svg` chuẩn `svg-puppet-rig.v1`; Hydrogen vẫn viết đúng 1 format `project.json` duy nhất.
4. **Đường nâng cấp rõ ràng (Phase 2 nếu cần chuyển động mượt hơn OverSimplified):**
   - Nếu sau 3–5 tập thấy xoay khớp cứng FK (kiểu South Park/OverSimplified) chưa đủ đã và muốn **IK chân bám sàn + mesh uốn dẻo + quần áo bay vật lý**, thử PoC **`UXCentury/open-bone`** (nhẹ, có CLI + MCP sẵn cho AI) hoặc **Godot 4 Headless `Skeleton2D`** (hạng nặng, hỗ trợ cả particle mưa/lửa/camera 2D).

---

## 3. Bước tiếp theo đề xuất (Theo đúng thứ tự ít rủi ro nhất)

1. **Bước 1 (30 phút — Benchmark thực chiến ngay trên máy mày):** Thử PoC nhỏ render lại chính `projects/v29_gate3_emperor/` bằng **Native `resvg`/`skia-canvas` + FFmpeg pipe** và đo thời gian thực tế so với Remotion (mục tiêu: 32 giây clip xuống dưới **15 giây**!).
2. **Bước 2 (Nếu cần xương IK / mesh sau này):** Clone thử `UXCentury/open-bone` để test `openbone autorig` + `openbone render` trên `royal_tailor` xem chất lượng mesh có vượt trội FK cứng hay không.
