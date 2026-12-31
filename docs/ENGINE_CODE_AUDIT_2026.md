# Engine Code Audit & Fast Render Playbook (2026-12-30)

> **Phạm vi đọc:** Chỉ đọc trực tiếp mã nguồn engine (`packages/video-v5`, `packages/core-schema`, `packages/stage-engine`, `packages/motion-engine`, `packages/shader-library`, `scripts/studio_framework_cli.py`, `scripts/studio_batch_cli.py`, `scripts/studio_sound_engine.py`, `scripts/chapter_audio_engine.py`, `scripts/studio_quality_gates.py`, `scripts/parallel_batch_render.py`, `scripts/studio_common.py`, `scripts/native_stage_renderer.py`, `scripts/native_mp4_encoder.swift`, `scripts/core/**`, các script asset/media sourcing). Không đọc docs/vault.
>
> **Kiểm tra tĩnh thực tế:**
> - `packages/video-v5`: `tsc --noEmit` -> **PASS (exit 0)**.
> - Python engine scripts: `ruff check` -> **293 cảnh báo** (`43` blind `except Exception`, `15` `try-except-pass`, `30` hàm quá nhiều nhánh `PLR0912`, `28` hàm quá dài `PLR0915`, `15` `zip` thiếu `strict`, `1` `F821` undefined name gây crash).
> - TS packages khác: `14` vị trí `as any` / `eslint-disable` (chủ yếu ở `packages/core-schema`).
> - Máy hiện tại (đo trực tiếp): **8 CPU cores, 8 GB RAM**, `/Users/will/.local/bin/ffmpeg` **có sẵn `h264_videotoolbox` & `hevc_videotoolbox`**, thư mục cache bundle `packages/video-v5/.remotion-bundle-v7` đang chiếm **1.5 GB** (`6428.bundle.js` = **7.7 MB/bản**).

---

## PHẦN 1: CÁC VẤN ĐỀ CẦN CẢI THIỆN TRONG CODE ENGINE

### A. P0 — Lỗi nghiêm trọng (Crash, Sai kết quả, Regression, Mất tính năng)

1. **`NameError` crash chắc chắn khi dùng Custom SFX**
   - **Vị trí:** `scripts/studio_sound_engine.py:1465`
   - **Hiện trạng:** Nhánh `custom_path` trong `_stamp_sfx()` gọi `[FFMPEG_BIN, "-y", ...]` nhưng `FFMPEG_BIN` chưa từng được khai báo/import trong file (cùng file ở dòng `1365` dùng `find_ffmpeg()`).
   - **Cách sửa:** Đổi `FFMPEG_BIN` -> `find_ffmpeg()`.

2. **Bản vá guard sáng nay làm gãy 100% `parallel_batch_render.py`, đồng thời bị `studio_agent_cli.py` lách hoàn toàn**
   - **Vị trí:** `scripts/studio_framework_cli.py:1477-1524`, `scripts/parallel_batch_render.py:69,93`, `scripts/studio_agent_cli.py:1330,1387`
   - **Hiện trạng:**
     - `_guard_direct_invocation()` chỉ nằm trong `main()` và chặn `build-audio`/`render` (exit `2`) nếu thiếu `STUDIO_BATCH_RUNNER=1` hoặc `--unsafe-direct`.
     - `parallel_batch_render.py` gọi `studio_framework_cli.py build-audio` và `render` qua `subprocess.run` không truyền env/flag -> **chết ngay lập tức**.
     - Ngược lại, `studio_agent_cli.py` import trực tiếp `render_project` in-process -> **đi qua guard dễ dàng** mà không có kiểm soát ngân sách TTS hay checksum.
   - **Cách sửa:** Đưa kiểm tra batch/budget lock vào hàm `render_project()` & `build_framework_audio()` (hoặc yêu cầu explicit `caller="batch_runner" | "unsafe_direct"`), và cho `parallel_batch_render.py` chạy thông qua `studio_batch_cli.py` hoặc thiết lập hợp đồng budget rõ ràng.

3. **Chế độ render `transparent` (Alpha Overlay) xuất JPEG nên mất sạch kênh Alpha**
   - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:330-355`
   - **Hiện trạng:** Comment ghi `RGBA PNG sequence` và FFmpeg nén `-c:v qtrle -pix_fmt argb`, nhưng `renderFrames()` lại truyền `imageFormat: 'jpeg'`! JPEG không có kênh alpha -> toàn bộ shot hybrid footage overlay bị đục màu nền.
   - **Cách sửa:** Đổi sang `imageFormat: 'png'` (bỏ `jpegQuality`) trong nhánh `if (transparent)`.

4. **`scale` và `transparent` bị rơi mất ở nhiều nhánh render -> sai độ phân giải giữa các OS và khi trộn footage**
   - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:436-449,570-581`, `scripts/studio_framework_cli.py:638,1216-1220`
   - **Hiện trạng:**
     - Nhánh `renderMedia()` (macOS 15+, Linux, Windows) **không truyền `scale`** -> `--draft` trên các OS này vẫn render 1080p full thay vì 720p/540p.
     - Nhánh single-shot CLI (`render_framework_shot.mjs:570`) không truyền `scale` và `transparent` xuống `renderOneShot()`.
     - Trên Mac <=8.5 GB RAM, `studio_framework_cli.py:1216` đặt `draft_scale = 0.5` (**960x540**) cho shot Remotion nhưng lại đặt `out_w/out_h = 1280x720` cho shot hybrid footage, trong khi `_splice_chunk()` dòng `638` không có bộ lọc `scale=W:H` đồng bộ -> ghép 2 loại shot bị lệch kích thước/lỗi concat.
   - **Cách sửa:** Truyền `scale` vào `renderMedia()` (hoặc truyền `width`/`height` đã scale vào `inputProps`), truyền đủ `scale`/`transparent` ở single-shot, và đồng bộ `out_w/out_h` với `draft_scale` + thêm normalize `scale` trong `_splice_chunk`.

5. **Đổi tên SVG `[id]` trong `SvgPuppetStage` làm gãy toàn bộ `url(#...)` / `href="#..."` (gradient, clipPath, mask)**
   - **Vị trí:** `packages/video-v5/src/framework/SvgPuppetStage.tsx:317-331`
   - **Hiện trạng:** Vòng lặp `doc.querySelectorAll('[id]')` đổi `id="x"` thành `id="actor_1__x"` nhưng **không cập nhật** các tham chiếu `fill="url(#x)"`, `clip-path="url(#x)"`, `mask="url(#x)"`, `href="#x"`. Bất kỳ puppet SVG nào dùng gradient/clipPath đều mất hiệu ứng âm thầm. Ngoài ra dòng `323` dùng `el.setAttribute('transform', ...)` ghi đè luôn `transform` gốc nếu `<g>` có sẵn transform.
   - **Cách sửa:** Khi scope ID, rewrite toàn bộ `url(#oldId)` và `href="#oldId"`/`xlink:href="#oldId"`; khi xoay khớp, nối (`compose`) vào transform gốc thay vì ghi đè.

6. **Render đúp `<TransitionOverlay>` trên các stage nhận `payload` trực tiếp**
   - **Vị trí:** `packages/video-v5/src/framework/FrameworkShotComposition.tsx:97` + `SvgPuppetStage.tsx:664`, `PaperCutoutPuppetStage.tsx:1597`, `VisualExplainerStage.tsx:727` (cùng 15 stage khác chứa `<TransitionOverlay>` dead code).
   - **Hiện trạng:** `FrameworkShotComposition` đã mount `<TransitionOverlay kind={transition} />` ở wrapper ngoài cùng, nhưng 3 stage trên lại mount thêm 1 `<TransitionOverlay>` nữa từ `payload.transitionFx` -> hiệu ứng chuyển cảnh chạy đúp 2 lớp.
   - **Cách sửa:** Xóa `<TransitionOverlay>` bên trong toàn bộ stage con (chỉ giữ duy nhất ở `FrameworkShotComposition`, trừ `KineticBeatMontageStage` cho chuyển cảnh nội bộ giữa các beat).

7. **Post-render gate crash thô hoặc Fail-Open âm thầm khi FFmpeg/ffprobe lỗi**
   - **Vị trí:** `scripts/studio_quality_gates.py:1672-1675,1719-1735`
   - **Hiện trạng:**
     - `ffprobe` chạy với `check=False` rồi lập tức `json.loads(p.stdout)` -> nếu `ffprobe` lỗi sẽ crash `JSONDecodeError` thay vì trả gate error.
     - `ebur128` chạy với `check=False`; nếu fail hoặc regex không khớp thì `loudness_range_lu = None` và `true_peak_dbtp = None`, khiến cả hai gate LRA và True Peak **bị bỏ qua âm thầm (fail-open)**.
   - **Cách sửa:** Kiểm tra `returncode != 0` và báo `GATE_PROBE_FAILED` / `GATE_EBUR128_FAILED` (fail-closed).

8. **Hardcoded đường dẫn máy cá nhân `/Users/will/...`**
   - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:112-113`, `packages/video-v5/scripts/render_chapter.mjs:63-64`, `scripts/evidence_harvester.py:28-29`
   - **Hiện trạng:** Gán cứng `/Users/will/Library/Caches/ms-playwright/...` -> hỏng trên máy Windows hoặc macOS user khác.
   - **Cách sửa:** Dùng `os.homedir()` (Node) và `Path.home()` (Python) + biến môi trường `PLAYWRIGHT_BROWSERS_PATH`.

---

### B. P1 — Hiệu năng, Độ tin cậy, Dữ liệu & Kiến trúc

9. **Nút thắt hiệu năng nghiêm trọng ở `SvgPuppetStage.tsx` (DOMParser + XMLSerializer + innerHTML MỖI FRAME)**
   - **Vị trí:** `packages/video-v5/src/framework/SvgPuppetStage.tsx:271-334,488-503`
   - **Hiện trạng:** `useMemo(..., [actors, svgMarkups, sec, captionWords])` phụ thuộc vào `sec` (đổi ở mọi frame!). Mỗi frame đều `new DOMParser().parseFromString(...)`, duyệt toàn bộ `[id]`, `new XMLSerializer().serializeToString(...)` rồi đẩy vào `dangerouslySetInnerHTML` — phá hủy và dựng lại toàn bộ cây SVG DOM + tính lại `filter: drop-shadow(...)` kể cả trong 60–80% frame đứng yên (pose hold).
   - **Cách sửa:** Parse & scope SVG **1 lần duy nhất** theo `svgKey`, sau đó: (a) key memo theo chuỗi trạng thái đã lượng tử hóa `(poseKey, expr, mouthOpen, roundedJoints)` để frame hold tái dùng 100%, hoặc tốt hơn (b) mount `<svg>` 1 lần và cập nhật `transform`/`display` trực tiếp trên các `<g>` ref trong `useLayoutEffect`.

10. **Batch render Remotion mở-đóng Chromium 2 lần CHO MỖI SHOT**
    - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:532-558`
    - **Hiện trạng:** `stillBrowser = await openBrowser(...)` chỉ được bật khi TẤT CẢ job là `mode === 'still'` (`--animatic`). Khi render video (`--draft` / master), mỗi shot gọi `selectComposition()` (khởi động + tắt Chromium) rồi `renderFrames()`/`renderMedia()` (khởi động + tắt Chromium lần 2). Tập 15 shot = **30 lần cold-start Chromium**.
    - **Cách sửa:** Mở 1 `puppeteerInstance` dùng chung cho toàn bộ batch video (truyền qua `puppeteerInstance` vào `selectComposition` + `renderFrames`/`renderMedia`), và bỏ gọi `selectComposition` thừa khi metadata (`fps`, `width`, `height`, `durationInFrames`) đã xác định rõ từ `inputProps`.

11. **Bundle Webpack phình 7.7 MB + rác ổ đĩa 1.5 GB không bao giờ tự dọn**
    - **Vị trí:** `packages/video-v5/src/Root.tsx:1-170`, `FrameworkShotComposition.tsx:12-63`, `render_framework_shot.mjs:27-57,478-503`
    - **Hiện trạng:**
      - `Root.tsx` import tĩnh cả `EpisodeChapterComposition` (8 engine v5 cũ), `AlmaStageShowComposition`, và `FrameworkShotComposition` (import tĩnh đủ 28 stage gồm `three`, `@react-three/fiber`, `shiki` + 10 grammar, `d3-geo`, `world-atlas`, `topojson-client`). Kết quả `6428.bundle.js` nặng **7.7 MB**, tải lại vào Chromium cho mọi shot kể cả shot chỉ vẽ 1 nhân vật SVG.
      - `.remotion-bundle-v7/<sha256>` không bao giờ xóa bản cũ -> hiện đã chiếm **1.5 GB**.
      - `rendererRevision()` đọc đồng bộ toàn bộ byte trong `src/` + `public/` + lockfiles **2 lần** mỗi khi bundle, kèm `latestSourceMtime()` thừa.
    - **Cách sửa:** Dùng `React.lazy` + `Suspense` cho các stage nặng (`ThreeHardwareTopologyStage`, `ShikiCodeDiffStage`, `AnimatedMapStage`); tách entrypoint `FrameworkShot` riêng khỏi legacy `EpisodeChapter`/`AlmaStageShow`; tự động giữ lại tối đa 2–3 bundle mới nhất; bỏ `latestSourceMtime()` và hash `public/` bằng `(path, size, mtimeMs)`.

12. **Không tận dụng Apple Hardware Encoder (`h264_videotoolbox`) & FFmpeg `polishPass` bị bó cổ chai 2 CPU threads**
    - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:405-419`, `scripts/studio_framework_cli.py:652-668,860-897,1152-1169`
    - **Hiện trạng:** Máy đã có `h264_videotoolbox`, nhưng mọi lệnh FFmpeg đều mã hóa bằng CPU `libx264 -threads 2`. Riêng `polishPass` trên master chạy `split -> lutrgb -> gblur(sigma=8) -> blend -> noise` bằng CPU 2 luồng trên toàn bộ tập phim và re-encode toàn bộ lần 2.
    - **Cách sửa:** Dùng `h264_videotoolbox -q:v 65` (hoặc `-b:v`) cho bước draft/proxy/hybrid trên macOS; cho phép tắt/giảm tải `polishPass` hoặc chỉ chạy trên các shot không có sẵn `DualFpsCrumpleOverlay`.

13. **Hash cache không ổn định & phạm vi invalidation quá rộng**
    - **Vị trí:** `scripts/studio_sound_engine.py:1462`, `scripts/studio_framework_cli.py:1244`, `packages/video-v5/scripts/render_framework_shot.mjs:247,252`
    - **Hiện trạng:**
      - `studio_sound_engine.py:1462`: dùng Python `hash(str(local_p))` (bị random hóa theo `PYTHONHASHSEED` mỗi lần chạy) -> custom SFX không bao giờ hit cache và sinh file rác `_custom_sfx_*.wav`.
      - `studio_framework_cli.py:1244`: đưa SHA-256 toàn bộ file `studio_framework_cli.py` vào `cache_revision` -> sửa 1 dòng CLI guard hay marketing handoff làm mất toàn bộ `shots_cache/` của mọi project.
      - `render_framework_shot.mjs:247,252`: tạo media ID bằng 16 ký tự cuối base64 của absolute path -> 2 file cùng đuôi tên dễ đè nhau trong `fileTable`.
    - **Cách sửa:** Dùng `hashlib.sha256` (Python) và `createHash('sha256').slice(0, 16)` (Node); tách phần render/mux ra module nhỏ riêng để tính `cache_revision`.

14. **Lỗi xử lý Exception & Toán âm thanh trong `studio_batch_cli.py` và `chapter_audio_engine.py`**
    - **Vị trí:** `scripts/studio_batch_cli.py:121,329`, `scripts/chapter_audio_engine.py:746,768-794`, `scripts/studio_sound_engine.py:1039`
    - **Hiện trạng:**
      - `studio_batch_cli.py:329`: `except (ValueError, RuntimeError, OSError)` bỏ lọt `subprocess.CalledProcessError` và `subprocess.TimeoutExpired` (kế thừa `SubprocessError`, không phải `OSError`) từ `_master_dynamics(check=True)` -> crash không ghi `lastError`.
      - `studio_batch_cli.py:121`: `half_ramp = min(0.6, (at - times[-1]) / 3)` có thể âm khi 2 beat sát/chồng nhau -> mảng `times` truyền vào `np.interp` mất thứ tự tăng dần, sai envelope âm thầm.
      - `chapter_audio_engine.py:746,768`: gọi Gemini TTS không có retry/backoff khi gặp 429/503 (mất oan 1 slot trong `maxTtsRequests`), và ghi `wav_path` trực tiếp không atomic (đứt giữa chừng để lại file cache hỏng).
      - `studio_sound_engine.py:1039`: `_continuous_gemini_voice` fallback `model_id` về `DEFAULT_ELEVENLABS_MODEL` (`eleven_multilingual_v2`) thay vì `DEFAULT_GEMINI_TTS_MODEL`!
    - **Cách sửa:** Bắt thêm `subprocess.SubprocessError`; clamp `half_ramp = max(0.0, ...)`; retry 2 lần cho lỗi 5xx/429 trước khi tính là fail + ghi cache qua temp file rồi `replace()`; đổi default model thành `DEFAULT_GEMINI_TTS_MODEL`.

15. **Lỗi Logic / False Positive / Crash tiềm ẩn trong `studio_quality_gates.py`**
    - **Vị trí:** `scripts/studio_quality_gates.py:73-78,323-325,678-693,761-764,900-942`
    - **Hiện trạng:**
      - `ALLEGORY_FORBIDDEN_ECON_TERMS` dùng so chuỗi con (`term in low`) -> `"rates"` bắt nhầm `"pirates"`, `"corporates"`, `"celebrates"`; `"bonds"` bắt nhầm `"vagabonds"`.
      - `_shot_duration()` gọi `float(shot.get("startSec", 0.0))` -> nếu `startSec` là `None` sẽ crash `TypeError`.
      - Nếu `allegoryEndLineId` bị gõ sai (không khớp line nào), gate âm thầm quét toàn bộ kịch bản thay vì báo lỗi ID không tồn tại.
      - `validate_master_mp4_post_render` chạy tới **5 subprocess FFmpeg tuần tự** (`ffprobe`, `signalstats`, `volumedetect`, `ebur128`, `silencedetect`), trong khi `volumedetect` và `ebur128` gộp được trong 1 pass `-af volumedetect,ebur128=peak=true`.
    - **Cách sửa:** Đổi kiểm tra từ cấm sang regex `\b...\b`; dùng `float(shot.get("startSec") or 0.0)`; validate tồn tại của `allegoryEndLineId`; gộp filter audio trong post-render gate.

16. **Rủi ro HTTP Range & Stream trong Media Server của `render_framework_shot.mjs`**
    - **Vị trí:** `packages/video-v5/scripts/render_framework_shot.mjs:136-175`
    - **Hiện trạng:** Không kiểm tra `start >= total` hoặc `start > end` (có thể trả HTTP 206 với `Content-Length` âm), và `fs.createReadStream(...).pipe(res)` không bắt event `error` -> file bị xóa/hỏng giữa chừng sẽ đánh sập toàn bộ Node batch server.
    - **Cách sửa:** Trả `416 Range Not Satisfiable` khi range không hợp lệ và gắn `.on('error', ...)` trên read stream.

17. **God-files & Logic trùng lặp nặng trên toàn engine**
    - **Hiện trạng:**
      - `studio_quality_gates.py` (**2,028 dòng**), `studio_sound_engine.py` (**1,616 dòng**), `PaperCutoutPuppetStage.tsx` (**1,602 dòng**), `studio_framework_cli.py` (**1,580 dòng**), `chapter_audio_engine.py` (**1,252 dòng**), `FrameworkShotComposition.tsx` (**807 dòng** if-chain 28 nhánh).
      - `resolve_time()` trong `studio_sound_engine.py:1224-1261` trùng lặp với `scripts/core/timeline_anchors.py` (và hành xử lỗi khác nhau khi không tìm thấy `word:`).
      - Thang `if/elif` 39 dòng cho `schema_ver` (`studio_framework_cli.py:424-462`) bỏ sót `27.`/`28.` và fallback `"remotion-v9"` cho `30.+`.
      - `find_ffmpeg` tồn tại 4 bản khác nhau (`audio_asset_hunter.py`, `studio_common.py`, `core/media_sourcing/entity_hunter.py`, `render_framework_shot.mjs`).
      - `43` khối blind `except Exception` và `15` khối `try-except-pass` (chủ yếu ở `free_asset_hunter.py`, `audio_asset_hunter.py`, `perchance_hunter.py`) che giấu nguyên nhân lỗi mạng/API.
    - **Cách sửa:** Tách module theo trách nhiệm (gates: script / timeline / post-render / critic; CLI: compile / cache / splice / handoff); dùng chung `make_anchor_resolver` và `find_ffmpeg`; thay `if/elif` schemaVersion bằng regex `^(\d+)\.`.

---

### C. P2 — Kiến trúc rời rạc, Dead Code & Type Safety

18. **Split-brain giữa 4 TS packages phụ và `packages/video-v5`**
    - **Hiện trạng:**
      - `packages/motion-engine`: **100% dead code** (0 nơi import trên toàn repo).
      - `packages/core-schema`, `packages/stage-engine`, `packages/shader-library`: không có `package.json` riêng ở `core-schema`/`stage-engine`, **không được `packages/video-v5` hay Python dùng** (chỉ `apps/desktop` qua alias `@packages` và `packages/mcp-bridge` dùng). Schema định nghĩa bị nhân 3 bản (Python dicts vs `video-v5/src/framework/types.ts` vs `core-schema`).
      - `packages/core-schema/src/rational-time.ts:39-44`: `Math.round(rate)` làm tròn `29.97` -> `30` (trái ngược comment hỗ trợ NTSC) và không chặn `NaN`/`Infinity`.
      - `packages/core-schema/src/command-gateway.ts` & `interchange-adapters.ts`: chứa `12` ép kiểu `as any`.
    - **Cách sửa:** Xóa hoặc archive `packages/motion-engine`; sinh JSON Schema chung từ 1 nguồn (Zod/Pydantic) cho `project.json` để cả Python lẫn `FrameworkShotComposition` validate thay vì ép kiểu `as unknown as`.

19. **Các module native / script cũ không còn ai gọi (Orphaned code)**
    - **Hiện trạng:** `scripts/native_stage_renderer.py` (501 dòng), `scripts/native_mp4_encoder.swift` (120 dòng — còn lỗi sort tên file không zero-pad, bỏ qua giá trị trả về `adaptor.append`, busy-wait `Thread.sleep(0.002)`, hardcode bitrate 6 Mbps), `scripts/extract_frames.swift` (54 dòng), `packages/video-v5/src/engines/*` (8 file v5 cũ), `render_chapter.mjs`.
    - **Cách sửa:** Chuyển vào `scripts/legacy/` (hoặc tái sử dụng `AVAssetWriter` của Swift/VideoToolbox một cách chuẩn chỉnh vào luồng encode chính).

20. **Các lỗi nhỏ khác đã xác nhận**
    - `studio_quality_gates.py:1659`: tham số `intentional_silences` được truyền vào `validate_master_mp4_post_render` nhưng **không hề sử dụng**.
    - `studio_quality_gates.py:761-764`: comment ghi `±2 words` nhưng code kiểm tra `<= 1` và `max(win3) <= 10`.
    - `parallel_batch_render.py:30,56`: `_run_step` thiếu `timeout`, `ThreadPoolExecutor(max_workers=len(projects))` không giới hạn upper bound, hardcode đường dẫn `.venv`.
    - `studio_batch_cli.py:181-183`: hardcode chỉ cho phép Gemini `single_request` và cấm `chapters`, cứng nhắc cho tập dài >5 phút có chương.

---

## PHẦN 2: BÍ KÍP CHẠY NHANH RA CLIP & RENDER "TỐC ĐỘ BÀN THỜ"

### 1. Giải mã: Tại sao sáng nay Sonnet dựng xong clip 32s chỉ trong ~3 phút?

Đọc thẳng từ code engine (`studio_framework_cli.py`, `chapter_audio_engine.py`, `render_framework_shot.mjs`), tốc độ của Sonnet đến từ **5 đòn bẩy đã có sẵn trong engine** (chứ không phải phép màu):

| Yếu tố | Cơ chế thực tế trong code engine | Hệ số tăng tốc |
|---|---|---|
| **1. Pure-data, tái sử dụng asset sẵn** | Không viết React, không tạo/tìm ảnh hay SVG mới — chỉ viết `project.json` trỏ tới `assets/puppets/royal_tailor.svg` & `assets/references/style4/*.jpg` | Tiết kiệm **10–30 phút** dev/sourcing |
| **2. Single-request Gemini TTS + Cache** | `requestMode: "single_request"` gửi cả kịch bản trong **1 HTTP call** (47s cho 32s audio), sau đó cache theo hash script (`cache/tts/`). Sửa hình dùng `--skip-audio` = **0 giây TTS** | Nhanh hơn **3–5x** so với gọi từng câu |
| **3. `--draft` trên máy 8 GB RAM thực chất là `960×540 @ 15 FPS`** | `studio_framework_cli.py:1216-1217`: máy <=8.5 GB tự hạ `scale = 0.5` (giảm 4x số pixel) + `render_fps = 15` (giảm 2x số frame) -> **ít hơn 8x tổng lượng pixel** so với master `1080p30`! *(Lưu ý: SKILL.md sáng nay Sonnet ghi nhầm là 720p24, thực tế code đang chạy 540p15 trên máy 8GB!)* | Nhanh hơn **~6–8x** so với master |
| **4. Bỏ qua `polishPass` -> Concat `-c:v copy` tức thì** | `studio_framework_cli.py:608,795`: `draft=True` tắt `polishPass`, nếu toàn bộ cut là hard-cut thì FFmpeg ghép bằng `-c:v copy` không re-encode | Ghép video mất **<1 giây** (thay vì 1–3 phút CPU `gblur`) |
| **5. Shot thuần nhẹ (`SvgPuppetStage` không có WebGL/Shiki/Video)** | Không chạy Three.js, không chạy `ensureChromiumWebm` (transcode VP8 `libvpx`), không chạy hybrid FFmpeg blur | Tránh hoàn toàn các stage tốn 10–30s/shot |

---

### 2. Quy trình dựng & render NHANH NHẤT NGAY BÂY GIỜ (không cần sửa code)

Dùng **thang 4 nấc** đúng thứ tự — tuyệt đối không nhảy thẳng lên Master hay Draft khi chưa qua nấc trước:

1. **Nấc 0 — Validate data (< 2 giây, 0 đồng, không bị guard chặn):**
   ```bash
   services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py validate --project projects/<slug>
   ```
   Sửa sạch mọi lỗi gate (`GATE_DANCE_PIVOTS`, `GATE_HOOK_ADRENALINE`, `GATE_PUPPET_AUDIO_WORLD`, v.v.) **trước khi** đụng TTS hay Remotion.

2. **Nấc 1 — Build audio ĐÚNG 1 LẦN qua `studio_batch_cli.py`:**
   - Luôn dùng `"provider": "gemini-tts"`, `"requestMode": "single_request"`.
   - Khóa kịch bản xong chạy `preflight` -> `audio`. Từ bước này trở đi **không bao giờ sửa text kịch bản** trừ khi thật sự bắt buộc -> mọi vòng lặp hình ảnh sau đó đều dùng `--skip-audio` (0s TTS).

3. **Nấc 2 — Kiểm tra bố cục & nhịp cắt bằng `--animatic` (~15–25 giây cho cả clip!):**
   - Trong `studio_framework_cli.py:1322-1362` có sẵn chế độ `--animatic`: chỉ render **1 frame PNG đại diện/shot** trên **1 trình duyệt Chromium dùng chung (`stillBrowser`)**, rồi FFmpeg bọc thành MP4 có đầy đủ giọng đọc + nhạc + SFX.
   - Cho tốc độ kiểm tra layout/nhịp cắt nhanh hơn `--draft` thêm **5x–10x**!

4. **Nấc 3 — Draft chuyển động & Sửa lẻ từng shot (`--draft` + `--rerender-shot`):**
   - Sau khi animatic ổn, chạy `--draft` (`render-sample` trong `studio_batch_cli.py`).
   - Giữ tất cả chuyển cảnh ở `transitionIn: "cut"` trong giai đoạn draft để ăn đường **lossless `-c:v copy`** (ghép < 1 giây).
   - Khi cần sửa 1 shot (sai pose, lệch chữ, đổi backdrop), dùng `--skip-audio --rerender-shot <shot_id>` — nhờ `shots_cache/` theo hash từng shot, chỉ 1 shot đó render lại (mất ~15–30s).
   - **Tốc độ Agent (tại sao Neon chậm hơn Sonnet):** Đừng dùng model nặng (Neon/Opus) để gõ JSON thuần và đọc đi đọc lại nhiều file lớn. Khoanh rõ: **1 template `project.json` chuẩn + model nhẹ (`Flash`/`Hydrogen`) chỉ điền pure-data** + gộp lệnh bằng `&&` + không đụng code engine trong phiên sản xuất.

---

### 3. Roadmap 7 bản vá Engine để đẩy tốc độ render nhanh hơn thêm **3x – 10x**

Sắp theo thứ tự **tỉ lệ Lợi ích / Công sửa cao nhất**:

| # | Cải tiến kỹ thuật | Vị trí code | Ước lượng tăng tốc | Độ khó |
|---|---|---|---|---|
| **1** | **Dùng chung 1 Chromium `puppeteerInstance` cho cả batch video** (hiện chỉ dùng cho `still`) + bỏ gọi `selectComposition()` lặp lại khi đã biết `fps/w/h/frames` | `packages/video-v5/scripts/render_framework_shot.mjs:311,532-558` | **-40% đến -60%** tổng thời gian batch (tiết kiệm ~5–8s/shot) | Thấp (15 dòng) |
| **2** | **Chặn `SvgPuppetStage` re-parse & re-mount SVG ở mọi frame:** cache SVG đã scope 1 lần, skip `DOMParser`/`XMLSerializer` khi pose/mouth không đổi (hold frames) hoặc mutate `<g>` transform qua ref | `packages/video-v5/src/framework/SvgPuppetStage.tsx:271-334,488-503` | **3x – 8x** tốc độ render cho mọi shot `svg_puppet_stage` | Trung bình |
| **3** | **Bật Apple `h264_videotoolbox` trên macOS** thay cho CPU `libx264 -threads 2` (ở bước encode frame sequence, hybrid footage, watchback proxy, và splice) | `render_framework_shot.mjs:405-419`, `studio_framework_cli.py:663,877,1161` | **3x – 5x** tốc độ bước encode/splice/proxy, giảm nóng máy & RAM | Thấp |
| **4** | **Tách & Lazy-load Webpack bundle:** `React.lazy()` các stage nặng (`ThreeHardwareTopologyStage`, `ShikiCodeDiffStage`, `AnimatedMapStage`) + tách `EpisodeChapter`/`AlmaStageShow` khỏi `FrameworkShot` | `packages/video-v5/src/Root.tsx`, `FrameworkShotComposition.tsx` | Giảm bundle từ **7.7 MB -> <1 MB**, giảm RAM Chromium trên máy 8 GB (giảm swap!) | Trung bình |
| **5** | **Tắt/nhẹ hóa FFmpeg `polishPass` trên Master** (hoặc chuyển `gblur` 2-thread CPU sang GPU/CSS nhẹ) + cho phép `--fast-master` dùng `-c:v copy` khi toàn hard-cut | `scripts/studio_framework_cli.py:652-668,795` | Cắt bỏ **1–4 phút** re-encode CPU ở cuối mỗi tập Master | Thấp |
| **6** | **Gộp 5 pass FFmpeg trong `validate_master_mp4_post_render` thành 2 pass** (`volumedetect,ebur128=peak=true` chung 1 lệnh) + song song hóa `_build_watchback_proxy`, `contact_sheet`, `thumbnail` | `scripts/studio_quality_gates.py:1699-1743`, `studio_framework_cli.py:1438-1452` | Tiết kiệm **10–30 giây** hậu kỳ mỗi lần render | Thấp |
| **7** | **Sửa `parallel_batch_render.py` tương thích guard + pre-bundle 1 lần trước khi fan-out** + auto-prune `.remotion-bundle-v7` (giữ 2 bản mới nhất) | `scripts/parallel_batch_render.py`, `render_framework_shot.mjs:478` | Render song song nhiều tập trên 8 GB RAM + thu hồi ngay **~1.4 GB** ổ đĩa | Thấp |

---

### 4. Thứ tự triển khai khuyến nghị (3 đợt ngắn)

- **Đợt 1 (Sửa lỗi gãy ngay — ~30 phút):** Fix `FFMPEG_BIN` (`studio_sound_engine.py:1465`), fix `imageFormat: 'png'` cho nhánh `transparent` + truyền `scale` vào `renderMedia` (`render_framework_shot.mjs`), fix `parallel_batch_render.py` tương thích guard, fix `SvgPuppetStage` double `<TransitionOverlay>` & rewrite `url(#...)` khi scope ID, fix `ffprobe`/`ebur128` fail-open trong `studio_quality_gates.py`.
- **Đợt 2 (Tăng tốc render x3–x5 — ~1 giờ):** Reuse 1 Chromium instance trong batch `render_framework_shot.mjs`, tối ưu `SvgPuppetStage` tránh `DOMParser` mỗi frame, bật `h264_videotoolbox` trên macOS, dọn `.remotion-bundle-v7` (1.5 GB) và tách `cache_revision` khỏi toàn bộ `studio_framework_cli.py`.
- **Đợt 3 (Dọn kiến trúc dài hạn):** Lazy-load stage trong `FrameworkShotComposition.tsx`, hợp nhất `resolve_time` & `find_ffmpeg`, sửa `studio_batch_cli.py` (catch `SubprocessError`, clamp `half_ramp`, retry TTS + atomic cache), xóa/archive `packages/motion-engine` và `scripts/native_stage_renderer.py`.
