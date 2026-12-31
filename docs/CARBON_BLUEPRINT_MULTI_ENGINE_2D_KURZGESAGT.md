# Carbon Engineering Blueprint — Unified 3-Engine 2D Animation Machine (Kurzgesagt-Tier Speed & Quality)

> **Mục tiêu:** Xây dựng bộ máy hoạt hình 2D đa-làn (**Hybrid Multi-Engine**) cắm thẳng vào `studio_framework_cli.py` & `studio_batch_cli.py` hiện có, cho phép **cân mọi kèo từ giải thích vector tốc độ bàn thờ → nhân vật IK/Mesh uốn dẻo → đại cảnh hạt/ánh sáng/vật lý chuẩn Kurzgesagt** trên cả **Mac 8 GB RAM** lẫn **Windows PC**, mà **Hydrogen** vẫn chỉ cần viết `project.json` thuần data và **Helium** vẫn vẽ `.svg`.

---

## 1. Giải phẫu DNA "Chất lượng Kurzgesagt" (5 quy luật kỹ thuật phải có trong Engine)

Kurzgesagt không phải 3D nặng — cảm giác điện ảnh đắt tiền của nó đến từ **5 yếu tố kỹ thuật xác định**:

1. **Flat Geometric Vector + Rim-Light & Gradients (không outline lởm chởm):** Hình khối bo tròn gọn gàng, phối màu tương phản cao (nền midnight navy `#0B1026` + điểm nhấn cyan/vàng/san hô), gradient mềm tạo khối, kèm grain giấy/phim tinh tế.
2. **Đa lớp chiều sâu 2.5D Parallax (5–7 mặt phẳng):** Sky/Nebula → Far Silhouette → Midground → Hero Actors → Foreground Bokeh/Framing, trượt theo hệ số parallax riêng khi camera pan/zoom.
3. **Đường cong chuyển động có "lực" (Snappy Motion Design):**
   - Mọi vật thể xuất hiện bằng **Overshoot Spring** (`cubic-bezier(0.22, 1.25, 0.36, 1)`), có Anticipation (co nhẹ trước khi bật) và Follow-through (nhún nhẹ khi đáp).
   - Micro-life liên tục có kiểm soát: chớp mắt ngẫu nhiên xác định (seeded blink mỗi 2.8–4.5s), đồng tử liếc theo đối tượng nói, bóng tiếp đất co giãn theo độ cao nhảy.
4. **Biến dạng hữu cơ (Weighted Mesh + 2-Bone IK + Secondary Physics):** Cánh chim vỗ uốn cong, chân bước bám chặt sàn (IK), áo choàng/tóc/đuôi lắc theo quán tính (thay vì khớp cắt giấy cứng nhắc).
5. **Khí quyển, Hạt & Phát sáng 2D (Particles + Volumetric Glow/Bloom):** Bụi sao trôi, sóng xung kích (shockwave), vụ nổ, đàn hàng trăm nhân vật/tế bào (`MultiMesh`), ánh sáng 2D + bloom nhẹ quanh nguồn sáng.

---

## 2. Kiến trúc 4-Làn thống nhất (Unified `ShotRendererBackend` Router)

Mọi engine đều chỉ phải thỏa mãn **1 hợp đồng Python duy nhất** trong `scripts/engines/base.py`:

```python
class ShotRendererBackend(Protocol):
    name: str
    def supports(self, shot_kind: str, payload: dict[str, Any]) -> bool: ...
    def revision_hash(self) -> str: ...
    def render_shot(
        self,
        shot: dict[str, Any],
        timeline: dict[str, Any],
        out_mp4: Path,
        *,
        fps: int,
        width: int,
        height: int,
        draft: bool,
    ) -> dict[str, Any]: ...
```

Tất cả các làn đều xuất `out_mp4` chuẩn **CFR `yuv420p` `bt709` đúng số frame tuyệt đối** → `studio_framework_cli.py` tái sử dụng toàn bộ `shots_cache/`, `studio_batch_cli.py` budget/checksum, 4-bus audio, quality gates, và ghép cuối bằng **FFmpeg `-c:v copy` (< 1 giây)**!

| Làn | Engine | Phụ trách loại cảnh (`shotKind`) | Điểm mạnh cốt lõi | Mục tiêu tốc độ (Mac 8GB) |
|---|---|---|---|---|
| **Làn A (Workhorse 60–70%)** | **Native Vector Engine** (`resvg-py` / `skia-python` + FFmpeg `h264_videotoolbox` stdin pipe) | `svg_puppet_stage`, `kurz_vector_stage` (explainer phẳng, 5-layer parallax, pop-in diagram, nhân vật SVG FK, lip-flap, chớp mắt, speech bubble, kinetic captions) | **0 Chromium**, `<150 MB RAM`, 100% tương thích SVG Helium, pose-hold cache (frame đứng yên = 0ms) | **30–90 FPS** (30s `1080p30` xong trong **15–25 giây**) |
| **Làn B (Hero Acting 15–25%)** | **`UXCentury/open-bone`** (Headless CLI + WASM/Node + MCP) | `openbone_rig_stage` (nhân vật chính uốn dẻo weighted mesh, 2-bone IK chân bám sàn, cánh/áo choàng vật lý, state machine `idle→walk→panic→celebrate`) | Chuyển động hữu cơ cỡ Spine/Rive, 100% open-source, có `openbone autorig` + `openbone render` | **20–60 FPS** (`~250 MB RAM`) |
| **Làn C (Spectacle & World 10–20%)** | **Godot 4 Headless** (`--display-driver headless --write-movie --fixed-fps`) | `godot_world_stage` (đại cảnh Kurzgesagt: `MultiMesh` hàng trăm nhân vật/tế bào, `GPUParticles2D` nổ/mưa/sao/shockwave, `PointLight2D` + Glow bloom, 2D physics rơi/sụp đổ, `Camera2D` bay mượt) | Render hàng trăm đối tượng + particle + bloom + physics ở fixed-timestep không drop frame | **30–60 FPS** (`~400 MB RAM`) |
| **Làn D (Editorial & Proof)** | **Remotion `video-v5`** (đã tối ưu v29.2: shared Chromium + VideoToolbox) | `cutting_mat_evidence_stage`, `editorial_line_chart_stage`, `shiki_code_diff_stage`, `animated_map_stage`, `tilted_document_spotlight` | Tận dụng 100% 28 stage biểu đồ, PDF, bản đồ `d3-geo`, code diff sẵn có | Đã chạy nhanh (3x–5x sau v29.2) |

> **Quy tắc tách vai không đổi:**
> - **Hydrogen (`flash`):** Chỉ viết `project.json` khai báo `shotKind` + `payload` (không cần biết bên dưới chạy Rust, OpenBone, Godot hay Remotion!).
> - **Helium (`Gemini Helium High`):** Vẽ nhân vật/prop chuẩn `svg-puppet-rig.v1` (và art bible Kurzgesagt flat-vector mới `presets/art-bibles/kurzgesagt_flat_dna.json`).

---

## 3. Lộ trình triển khai 3 Milestone cho Carbon (Tuyệt đối không làm dồn 1 cục)

Mỗi Milestone phải **chạy được end-to-end, có benchmark đo thời gian thật, có visual self-watch, và pass full pytest** trước khi sang Milestone tiếp theo.

### Milestone 1 — Làn A: Native Vector Engine (`resvg-py` + `skia-python` + FFmpeg stdin pipe)
- **Mục tiêu:** Thay thế Chromium cho `svg_puppet_stage` + thêm `kurz_vector_stage` (5-layer parallax + overshoot spring + seeded eye blink + soft glow/bloom + grain tile).
- **Files cần tạo/sửa:**
  - `scripts/engines/base.py` — định nghĩa `ShotRendererBackend` & registry router.
  - `scripts/engines/native_vector_engine.py` — đọc thẳng `assets/puppets/*.svg`, parse XML 1 lần (lxml/xml.etree), nội suy Pose-to-Pose + overshoot spring + walk cycle + lip-flap + blink, **cache RGBA bitmap theo quantized pose key** (hold frames tái dùng buffer 0ms!), composite lên canvas Skia/NumPy cùng backdrop parallax + contact shadow + speech bubble + kinetic captions, **pipe raw `rgba` thẳng qua `stdin` vào `ffmpeg -f rawvideo -pix_fmt rgba -i - -c:v h264_videotoolbox`** (fallback `libx264`).
  - `scripts/studio_framework_cli.py` — tự động route `svg_puppet_stage` / `kurz_vector_stage` sang Làn A (có cờ fallback `--force-remotion` để đối chiếu A/B).
  - `presets/art-bibles/kurzgesagt_flat_dna.json` — Art Bible Kurzgesagt (bảng màu deep space/neon/pastel, bo góc mềm, không viền đen gắt, quy tắc rim-light & 5-layer depth).
- **Tiêu chí nghiệm thu (Hard Gate):**
  - Render lại `projects/v29_gate3_emperor/` (32 giây): **1080p30 master hoàn thành dưới 25 giây** (nhanh hơn cả `--draft` 2m42s của Remotion!).
  - Mở `watchback_proxy` đối chiếu chất lượng hình ảnh, lip-flap, độ sắc nét chữ & không lỗi gradient/clipPath.
  - Thêm unit tests trong `services/ai-sidecar/tests/test_v30_native_vector_engine.py`.

### Milestone 2 — Làn B: Skeletal IK + Mesh + State Machine (`UXCentury/open-bone`)
- **Mục tiêu:** Cho phép nhân vật uốn dẻo hữu cơ (cánh chim, tay không khớp rời, IK chân bám đất, secondary physics áo/tóc).
- **Files cần tạo/sửa:**
  - `scripts/engines/svg_to_obone.py` — bộ chuyển đổi xác định từ SVG nhiều layer của Helium (`svg-puppet-rig.v1`) → gói `.obone` (bone hierarchy, auto-mesh weights, 2-bone IK legs, state machine chuẩn `idle`, `walk`, `talk`, `panic`, `celebrate`).
  - `scripts/engines/openbone_engine.py` — gọi headless CLI (`openbone render` / Node worker `@openbone/export`) xuất RGBA frame stream → composite backdrop/captions → pipe FFmpeg.
  - `shotKind: "openbone_rig_stage"` đăng ký vào `studio_quality_gates.py`, `presets.py`, `studio_framework_cli.py`.
- **Tiêu chí nghiệm thu (Hard Gate):**
  - 1 nhân vật phong cách Kurzgesagt (ví dụ: chú chim / nhân vật biểu tượng) chạy đủ 4 state (`idle` → `walk` có IK bám sàn → `talk` vỗ cánh uốn mesh → `panic`), render 10s `1080p30` dưới 20 giây, không hở khớp/rách mesh.

### Milestone 3 — Làn C: Godot 4 Headless Spectacle & World Engine (`godot-2d-stage`)
- **Mục tiêu:** Xử lý đại cảnh Kurzgesagt mà browser/2D canvas không gánh nổi: trăm nhân vật/tế bào, vụ nổ hạt, sóng xung kích, ánh sáng phát sáng 2D, mô phỏng vật lý 2D.
- **Cấu trúc module:**
  - `engines/godot-2d-stage/` (Godot 4.x project gọn nhẹ < 5 MB):
    - `MainDirector.gd`: đọc `--shot-json /path/to/payload.json`, dựng scene hoàn toàn từ data thuần, tự động `get_tree().quit()` đúng frame cuối.
    - `Presets/Particles/`: thư viện hiệu ứng dựng sẵn (`stardust`, `explosion_burst`, `shockwave_ring`, `rain_storm`, `money_rain`, `crowd_swarm_multimesh`).
    - `Presets/Lighting/`: `WorldEnvironment` (2D HDR Glow/Bloom tinh tế chuẩn Kurzgesagt) + `PointLight2D` + `ParallaxBackground` 5 lớp + `Camera2D` spring rig.
    - `Presets/Physics/`: `RigidBody2D` spawning (đồng xu đổ xuống, khối nợ sụp đổ, quỹ đạo hành tinh).
  - `scripts/engines/godot_engine.py` — tự tìm binary `godot` (macOS/Windows/Linux, báo hướng dẫn cài rõ nếu thiếu), chạy `godot --path engines/godot-2d-stage --display-driver headless --audio-driver Dummy --write-movie <tmp.avi> --fixed-fps <fps> --resolution <WxH> -- --shot-json <json>`, transcode ngay bằng `h264_videotoolbox` / `libx264` sang `out_mp4` chuẩn CFR, xóa `.avi` tạm.
  - `shotKind: "godot_world_stage"` đăng ký vào `studio_quality_gates.py`, `studio_framework_cli.py`.
- **Tiêu chí nghiệm thu (Hard Gate):**
  - 1 đại cảnh 10 giây `1080p30` gồm: 5-layer parallax + 200 hạt stardust + 1 vụ nổ shockwave bloom + 30 đối tượng `MultiMesh` di chuyển đồng bộ theo anchor giọng đọc, render dưới 25 giây trên Mac 8 GB, A/V drift = `0.00s`.

---

## 4. Quy tắc an toàn cho Carbon khi code chiều nay

1. **Không phá bất kỳ test hay stage nào đang chạy:** Toàn bộ **134/134** test hiện có + `tsc --noEmit` phải giữ nguyên xanh sau từng Milestone.
2. **Mọi backend mới phải tự khai báo khả dụng (`is_available()`):** Nếu máy nào chưa cài Godot hoặc OpenBone, `validate` báo rõ thiếu binary nào + lệnh cài 1 dòng, tuyệt đối không crash ẩn hay fail-open.
3. **Chạy benchmark thật trên `projects/v29_gate3_emperor` + 1 mẫu Kurzgesagt 30s** và tự mở `watchback_proxy` (`read_file` cả `frames` + `audio`) trước khi chốt từng Milestone.
4. **Handoff Prompt copy-paste cho Carbon chiều nay:**
   > Đọc `docs/CARBON_BLUEPRINT_MULTI_ENGINE_2D_KURZGESAGT.md` và `CURRENT-STATE.md`. Bắt đầu với **Milestone 1 (Làn A: Native Vector Engine dùng `resvg-py`/`skia-python` + FFmpeg `h264_videotoolbox` stdin pipe + Kurzgesagt motion primitives)**, benchmark trực tiếp trên `projects/v29_gate3_emperor` (mục tiêu < 25s cho 32s 1080p30), chạy full pytest + `gpi update`, rồi báo cáo kết quả trước khi qua Milestone 2 (`open-bone`) và Milestone 3 (`Godot 4 Headless`).
