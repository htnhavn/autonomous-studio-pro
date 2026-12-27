# Handoff: Nâng cấp `v18.1` → `v19.0` (High-End Satirical Documentary & Cognitive Pacing)

- **Ngày tạo:** 2026-12-21
- **Dự án:** `AI Video Editor` (`/Users/will/Documents/Codes/AI Video Editor`)
- **Episode hiện tại:** `projects/v17_ai_saas_margin_act1/project.json` (`schemaVersion: "18.0.0"`, backup tại `project.v17.bak.json`)
- **Bản draft gần nhất đã pass gates:** `exports/v17_ai_saas_margin_act1/v17_ai_saas_margin_act1_v10_draft.mp4` (`155.65s`, 720p24 lossless PNG, `-14.7 LUFS`, audio giữ nguyên `--skip-audio`)
- **Audio đã khóa (KHÔNG tạo lại nếu chưa được duyệt tốn TTS):** `projects/v17_ai_saas_margin_act1/audio/master_en.wav` + `radio_cut.json`

---

## 1. Những gì ĐÃ TỐT ở `v18.1` (PHẢI GIỮ NGUYÊN)

1. **Voiceover, âm thanh, SFX & nhịp cắt hiệu ứng:** Được user đánh giá rất cao — giữ nguyên `master_en.wav`, mix 4-bus (`-14.7 LUFS`), SFX & transition impacts.
2. **Chất lượng render sắc nét không giật chữ:**
   - Giữ `imageFormat: 'png'` trong `packages/video-v5/scripts/render_framework_shot.mjs`.
   - Giữ nguyên tắc tách lớp typography cố định 1:1 ra khỏi CSS `scale()` zoom/pan.
   - Giữ kiểu **chữ có viền tối (`paintOrder="stroke"` / crisp dark outline)** — **CẤM TUYỆT ĐỐI** khung hộp vuông đục đè lên nội dung.
3. **Các stage editorial chất lượng cao đang hoạt động tốt:**
   - `evidence_cutout_stage` (báo WSJ, trích dẫn xác thực)
   - `tilted_document_spotlight` (paper PDF thật)
   - `clean_device_3d` (3D iPhone / trình duyệt SaaS sạch)
   - `shiki_code_diff_stage` (code thật highlight sắc nét)
   - `data_story_chart` (biểu đồ rõ nét, không giật chữ)
   - `flow_ledger_stage` (dòng tiền phân rã)
   - `kinetic_beat_montage` & `smooth_still_stage` (ảnh tài liệu / báo chí / đời thực sắc nét)
4. **Hard gate chống slide rỗng:** Giữ `GATE_ARCH_GEOMETRY` trong `scripts/studio_quality_gates.py` (không bao giờ tái diễn lỗi slide đen rỗng kiểu `S11` cũ).

---

## 2. Yêu cầu SỬA BẮT BUỘC từ User cho phiên `v19.0`

### A. Loại bỏ hoàn toàn SVG mặt người lắc lư & con robot (`skeletal_rig_stage`)
- **Phản hồi user:** Các SVG nhân vật hiện tại (Open Peeps mặt người lắc lắc, Bottts robot) **rẻ tiền, không phù hợp với đẳng cấp documentary châm biếm cao cấp** (kiểu Vox / Johnny Harris / ColdFusion / Bloomberg Originals / Adam McKay editorial collage) và **bị lặp đi lặp lại** (xuất hiện tới 5 lần).
- **Hành động ở phiên sau:**
  - **Trong Episode `v17_ai_saas_margin_act1`:** Thay toàn bộ **5 shot `skeletal_rig_stage`** bằng ngôn ngữ hình ảnh documentary châm biếm cao cấp (ảnh editorial/báo chí thật có biểu cảm mạnh, ảnh tài liệu thực tế, cắt dán báo chí / hóa đơn / terminal / UI thật, kết hợp typography viền tối sắc sảo — KHÔNG dùng avatar vector hoạt hình).
  - **Trong Engine & Gates (`scripts/studio_quality_gates.py`, `presets/genres/tech-teardown.json`, `SKILL.md`):**
    - Gỡ yêu cầu bắt buộc `skeletal_rig_stage` khỏi `GATE_CHARACTER_STORYTELLING` đối với preset `tech-teardown` / high-end documentary (đổi thành **Human/Editorial Presence Gate**: ưu tiên ảnh người thật biểu cảm / ảnh tư liệu / editorial cutout thay vì ép nhồi avatar SVG lắc lư).
    - Giữ `skeletal_rig_stage` chỉ cho các niche hoạt hình/stickman thuần (`economics-stickman`, `lore-chronicle`), **cấm/không mặc định dùng** trong `tech-teardown` documentary cao cấp.

### B. Xóa bỏ hoàn toàn animation "bit chạy qua màn" & "3D mấy cục bơm nhau"
- **Phản hồi user:** Xóa hẳn khỏi video và không dùng lại — *"nó tào lao, chất lượng kém và khó hiểu"*.
- **Ánh xạ chính xác trong engine:**
  1. `systems_simulation_stage` (Canvas2D hạt/bit bay qua lại: `queue_bottleneck`, `unit_economics_flow`, `memory_allocation`) — **3 shot phải xóa/thay**.
  2. `three_hardware_topology_stage` (Three.js mấy khối hộp 3D bơm/nhấp nhô) — **1 shot phải xóa/thay**.
- **Hành động ở phiên sau:**
  - Thay toàn bộ **4 shot** trên trong `project.json` bằng visual editorial dễ hiểu ngay trong 1 giây (ảnh phần cứng H100/server/die chip thật có callout chỉ mũi tên chính xác, `data_story_chart` tối giản, `flow_ledger_stage` dòng tiền rõ ràng, `clean_device_3d` hoặc `visual_explainer_stage` với ảnh/sơ đồ báo chí trực quan).
  - Loại `systems_simulation_stage` và `three_hardware_topology_stage` khỏi `allowedShotKinds` của `presets/genres/tech-teardown.json` (và gắn nhãn deprecated/banned cho satirical documentary trong `SKILL.md` + `studio_quality_gates.py`) để agent tương lai không tự ý gọi lại.

### C. Sửa luôn lỗi ảnh nhỏ còn tồn đọng
- `S02_BANKRUPT` Beat 1 (`ws_market`): đang là tranh biếm họa Wall Street cũ → thay bằng ảnh thật hiện đại đồng bộ phong cách editorial.

### D. Thiết kế lại Nhịp Độ Phân Phối theo Khoa Học Não Bộ (Cognitive Pacing Architecture)
- **Phản hồi user:** Nhịp độ phân phối hiện chưa phù hợp. Khúc nào hơi khó hiểu phải **chậm lại có chủ đích** để người xem đi vào trạng thái tập trung xem; tốc độ vẫn **đủ hơi nhanh ở ngưỡng muốn tua lại 1–2 lần nếu chưa kịp ngấm**, nhưng tuyệt đối **không rối/khó hiểu quá tới mức người xem tắt video**.

#### Khung nghiên cứu não bộ cần áp dụng (cho cả bản sửa `v19.0` & đưa vào Engine/Skill):
1. **Cognitive Load Theory (Sweller) & Working Memory Limit (Cowan: 3–4 chunks):**
   - Não chỉ giữ tối đa **3–4 mẩu thông tin mới cùng lúc** và tốn **~300–500ms (Attentional Blink)** để định hướng lại mỗi lần cắt cảnh sang bối cảnh thị giác mới hoàn toàn.
   - Nếu một đoạn đang giảng cơ chế khó (`O(n²)`, `KV-cache`, `12% GPU utilization`) mà cắt nhảy stage liên tục mỗi 3–4s + đổi hoàn toàn layout, **Extraneous Load (tải nhiễu)** nuốt sạch **Germane Load (tải hiểu)** → người xem drop-off (tắt video).
2. **Dual-Coding Synchronization (Paivio) — "1 Beat = 1 Visual Delta":**
   - Ở đoạn kỹ thuật khó, **không đổi phông nền hay sân khấu liên tục**. Giữ chung một *Persistent Visual Anchor* (ví dụ: cùng 1 đồ thị / cùng 1 mặt cắt chip / cùng 1 dòng code) và chỉ cho **1 biến đổi duy nhất xuất hiện đúng lúc voiceover nhắc tới nó** (progressive step reveal).
3. **Biểu đồ Nhịp Độ Tập Trung (Dynamic Pacing Curve — 3 Chế Độ):**
   | Chế độ (Beat Mode) | Loại nội dung | Nhịp cắt & Mật độ hình ảnh | Mục tiêu não bộ |
   |---|---|---|---|
   | **1. Fast Satire / Hook** | Mở bài, châm biếm, phản ứng cảm xúc, ví dụ đời thường | Nhanh, sắc (`2.0–3.5s` / beat), pattern interrupt mạnh, ảnh thật biểu cảm + punchline typography | Kéo dopamine & tò mò, phá buồn ngủ |
   | **2. Deep-Focus Glide (Desirable Difficulty)** | Cơ chế kỹ thuật khó (`O(n²)`, `messages=history`, `KV-cache`, `12% H100`, `Margin inversion`) | **Chậm lại có chủ đích** (`5.0–9.0s` trên cùng 1 visual anchor, chỉ reveal từng lớp mỗi `2.0–3.0s`, tối đa 1 con số/công thức trọng tâm/bước, giảm chuyển động nền về gần tĩnh) | Đưa não vào trạng thái tập trung sâu (flow); đủ gọn và hơi nhanh ở điểm chốt để người xem muốn **tua lại 1–2 lần** xem lại chi tiết chứ không bị ngợp bỏ xem |
   | **3. Release / Payoff Breath** | Câu chốt châm biếm / kết luận số liệu sau đoạn khó | Khoảng thở thị giác (`0.5–1.0s` hold trên kết quả chốt) rồi cắt sang cú punchline nhẹ | Xả áp lực working memory (consolidation) trước khi qua ý mới |
4. **Ràng buộc thực tế với Audio hiện tại vs. Engine tương lai:**
   - **Tầng 1 (Tập `v17_ai_saas_margin_act1` — giữ `--skip-audio`, 0 TTS cost):** Không đổi file WAV, nhưng tái cấu trúc **Visual Continuity & Information Density** ở các cụm khó (`S15–S23`, `S27–S29`) — gom/liên kết visual anchor thay vì đổi kiểu sân khấu hỗn loạn ở mỗi shot `3–4s`; đơn giản hóa thông điệp thị giác trên màn hình để mắt đọc kịp với giọng nói.
   - **Tầng 2 (Nâng cấp Engine & Skill `youtube-doc-screenwriter` + `studio_quality_gates.py`):**
     - Thêm trường `cognitiveLoad: "low" | "medium" | "high"` cho từng beat/shot trong schema `v19.0`.
     - Gate nhịp độ động (`GATE_COGNITIVE_PACING`): **không áp cứng** luật cắt nhanh (`<= 4s`) cho shot `cognitiveLoad: "high"` (cho phép `5.5–10s` với progressive reveal mượt); chỉ áp nhịp cắt nhanh cho `low` (hook/satire).
     - Khi viết kịch bản/TTS cho tập mới: tự động chèn **micro-pause (0.35–0.70s)** sau khái niệm kỹ thuật khó và điều chỉnh tốc độ đọc (nhanh 165–185 WPM ở Hook/Satire → chậm 135–150 WPM ở Deep-Focus Explain).

---

## 3. Bản đồ Phẫu thuật Chính xác 30 Shot Hiện Tại (`projects/v17_ai_saas_margin_act1`)

Tổng thời lượng: **155.67s** (30 shots). Các dòng có dấu **❌ PHẢI THAY** là các shot dính trực tiếp vào lỗi user báo; các dòng **⏱️ NHỊP ĐỘ** cần chỉnh độ mật độ/liên kết thị giác cho não dễ tập trung:

| # | Shot ID | Stage hiện tại | Timecode (Duration) | Trạng thái & Hướng xử lý `v19.0` |
|---|---|---|---|---|
| 01 | `S01_CUSTOMERS` | `skeletal_rig_stage` | `0.00–3.08s` (`3.08s`) | **❌ PHẢI THAY** — Đổi sang ảnh documentary/editorial châm biếm thật (vd. dòng người/khách hàng đổ vào + headline viền tối punchy) |
| 02 | `S02_BANKRUPT` | `kinetic_beat_montage` | `3.08–7.58s` (`4.50s`) | **🔧 SỬA BEAT 1** — Thay `ws_market` (tranh biếm họa cũ) bằng ảnh thật hiện đại; giữ `man_stressed_work.jpg` |
| 03 | `S03_WSJ_EVIDENCE` | `evidence_cutout_stage` | `7.58–11.25s` (`3.67s`) | ✅ Giữ (chỉnh nhẹ pacing nếu cần) |
| 04 | `S03B_COPILOT_PLAN` | `skeletal_rig_stage` | `11.25–14.46s` (`3.21s`) | **❌ PHẢI THAY** — Đổi sang `clean_device_3d` (màn hình giá `$10/mo` thật) hoặc `kinetic_beat_montage` editorial |
| 05 | `S04_AVG_LOSS` | `skeletal_rig_stage` | `14.46–19.08s` (`4.62s`) | **❌ PHẢI THAY** — Đổi sang ảnh thật tài chính/bốc hơi tiền hoặc `flow_ledger_stage` / editorial collage `$10 vào -> $30 ra` |
| 06 | `S05_COPILOT_COST_CHART` | `data_story_chart` | `19.08–23.96s` (`4.88s`) | ✅ Giữ |
| 07 | `S06_TOUCH_GRASS` | `clean_device_3d` | `23.96–31.25s` (`7.29s`) | **⏱️ NHỊP ĐỘ** — Đoạn châm biếm nhẹ nhưng đang hơi dài `7.29s`; tăng nhịp tương tác/notification punch trong máy 3D để gọn và duyên hơn |
| 08 | `S07_GO_OUTSIDE` | `smooth_still_stage` | `31.25–34.58s` (`3.33s`) | ✅ Giữ (ảnh cỏ thật `green_grass_real` châm biếm rất hợp) |
| 09 | `S08_OLD_MARGIN` | `flow_ledger_stage` | `34.58–41.96s` (`7.38s`) | ✅ Giữ (Deep-Focus tốt) |
| 10 | `S09_MARGIN_CRASH_CHART` | `data_story_chart` | `41.96–51.25s` (`9.29s`) | ✅ Giữ (kiểm tra nhịp reveal từng cột cho khớp giọng) |
| 11 | `S10_WHERE_MONEY` | `smooth_still_stage` | `51.25–54.38s` (`3.12s`) | ✅ Giữ (câu hỏi chuyển ý — nhịp thở tốt) |
| 12 | `S11_CLASSIC_ARCH` | `clean_device_3d` | `54.38–63.00s` (`8.62s`) | ✅ Giữ (đã thay thế hoàn toàn slide rỗng cũ) |
| 13 | `S12_MILLIONTH_USER` | `visual_explainer_stage` | `63.00–66.83s` (`3.83s`) | ✅ Giữ (rà soát mật độ chữ) |
| 14 | `S13_AI_DATACENTER_MONTAGE` | `kinetic_beat_montage` | `66.83–76.12s` (`9.29s`) | ✅ Giữ (chỉnh nhịp cut mượt theo nhạc/SFX) |
| 15 | `S14_POWER_PLANT` | `kinetic_beat_montage` | `76.12–82.12s` (`6.00s`) | ✅ Giữ |
| 16 | `S15_AMNESIA` | `skeletal_rig_stage` | `82.12–88.92s` (`6.79s`) | **❌ PHẢI THAY + ⏱️ NHỊP ĐỘ** — Bỏ robot/avatar! Mở đầu cụm **Deep-Focus** về cơ chế LLM mất trí nhớ: dùng `clean_device_3d` (khung chat đang gửi lại toàn bộ lịch sử) hoặc editorial photo/metaphor sang trọng nối thẳng sang `S16` |
| 17 | `S16_RESEND_CHAT` | `shiki_code_diff_stage` | `88.92–92.96s` (`4.04s`) | **⏱️ NHỊP ĐỘ (KHÓ)** — Giảm tối đa dòng code nhiễu, highlight đúng 1–2 dòng `messages=history` để mắt đọc kịp trong `4.04s` |
| 18 | `S17_QUADRATIC_BILL` | `data_story_chart` | `92.96–96.38s` (`3.42s`) | **⏱️ NHỊP ĐỘ (KHÓ)** — `3.42s` rất ngắn cho `O(n²)` → tối giản cực độ còn 3 cột rõ (`1x → 15x → 55x`), zero clutter, giữ màu/hệ trục liên mạch với `S16` |
| 19 | `S18_MEMORY_WALL` | `systems_simulation_stage` | `96.38–100.50s` (`4.12s`) | **❌ PHẢI XÓA/THAY + ⏱️ NHỊP ĐỘ (KHÓ)** — Xóa animation bit bay! Thay bằng visual cực trực quan (ví dụ thanh đo băng thông / biểu đồ tỉ lệ HBM vs Compute siêu gọn hoặc `visual_explainer_stage` tối giản chỉ 1 thanh nghẽn cổ chai đọc hiểu trong 1.5s) |
| 20 | `S19_H100_CHIP_MONTAGE` | `kinetic_beat_montage` | `100.50–106.38s` (`5.88s`) | ✅ Giữ (ảnh chip H100 thật làm nhịp thở thị giác rất tốt) |
| 21 | `S20_CORES_DARK` | `three_hardware_topology_stage` | `106.38–113.50s` (`7.12s`) | **❌ PHẢI XÓA/THAY + ⏱️ NHỊP ĐỘ (KHÓ)** — Xóa hẳn 3D mấy cục bơm nhau! Thay bằng ảnh/bản đồ mặt cắt chip thật (hoặc grid 100 ô tối giản tuyệt đẹp kiểu New York Times: **88 ô tối đen, chỉ 12 ô sáng rực** — người xem nhìn 0.5s hiểu ngay 88% lõi đang ngồi chơi!) |
| 22 | `S21_SUPERCOMPUTER` | `smooth_still_stage` | `113.50–116.83s` (`3.33s`) | ✅ Giữ |
| 23 | `S22_ELEVEN_PCT` | `skeletal_rig_stage` | `116.83–120.17s` (`3.33s`) | **❌ PHẢI THAY + ⏱️ NHỊP ĐỘ** — Bỏ avatar lắc lư! Nối mạch từ `S20/S21` bằng ảnh/editorial visual đắt tiền đứng không (vd. siêu xe/máy bay/nhà máy đứng im) hoặc đồng hồ/tỉ lệ `11–12%` siêu tối giản |
| 24 | `S23_HUNDRED_M` | `systems_simulation_stage` | `120.17–123.96s` (`3.79s`) | **❌ PHẢI XÓA/THAY** — Xóa animation bit bay! Thay bằng `flow_ledger_stage` hoặc ảnh thật tiền mặt/server farm với con số `$100M` viền tối nổi bật |
| 25 | `S24_HALF_GONE_CHART` | `data_story_chart` | `123.96–131.96s` (`8.00s`) | ✅ Giữ (nhịp Deep-Focus tốt) |
| 26 | `S25_UTILITY` | `kinetic_beat_montage` | `131.96–139.12s` (`7.17s`) | ✅ Giữ |
| 27 | `S26_BLEED_CASH` | `smooth_still_stage` | `139.12–142.62s` (`3.50s`) | ✅ Giữ |
| 28 | `S27_MARGIN_75` | `systems_simulation_stage` | `142.62–149.79s` (`7.17s`) | **❌ PHẢI XÓA/THAY + ⏱️ NHỊP ĐỘ** — Xóa animation bit bay! Thay bằng `data_story_chart` hoặc `flow_ledger_stage` so sánh đối đầu cực rõ: `Old SaaS 75%` vs `AI SaaS` |
| 29 | `S28_NOT_CHEAPER_GPU` | `visual_explainer_stage` | `149.79–151.58s` (`1.79s`) | **⏱️ NHỊP ĐỘ** — Chỉ `1.79s`, phải cực tối giản (1 cụm chữ lớn viền tối trên nền ảnh GPU mờ, tuyệt đối không nhồi subline dài) |
| 30 | `S29_KV_PAGE_TABLE_PDF` | `tilted_document_spotlight` | `151.58–155.67s` (`4.08s`) | ✅ Giữ (kết mở cliffhanger giấy học thuật sang trọng) |

**Tổng số shot cần thay/xóa:** **9 shot** (`5 skeletal_rig_stage` + `3 systems_simulation_stage` + `1 three_hardware_topology_stage`) + **1 beat nhỏ** (`S02` Beat 1) + **tối ưu mật độ/nhịp đọc** trên các shot khó (`S15–S22`, `S28`).

---

## 4. Quy trình Tiếp tục ở Phiên Mới (Tiết kiệm Quota & Không Lặp Lỗi)

1. **Đọc tối thiểu:** Chỉ đọc file handoff này + `CURRENT-STATE.md` (không quét lại toàn repo).
2. **Bước 1 — Nâng cấp Engine & Gates (`v19.0`):**
   - Cập nhật `presets/genres/tech-teardown.json` và `scripts/studio_quality_gates.py`:
     - Cấm/gỡ `skeletal_rig_stage`, `systems_simulation_stage`, `three_hardware_topology_stage` khỏi preset documentary cao cấp (`tech-teardown`).
     - Cập nhật `GATE_CHARACTER_STORYTELLING` → `GATE_EDITORIAL_HUMAN_PRESENCE` (chấp nhận ảnh thật biểu cảm/tài liệu thay vì ép dùng avatar SVG).
     - Thêm `cognitiveLoad` (`low` | `medium` | `high`) & `GATE_COGNITIVE_PACING` (nới trần hold time có progressive reveal cho đoạn khó, chặn nhồi nhét text/nhảy stage loạn xạ ở shot `< 4.5s`).
   - (Tùy chọn nếu cần hình hóa cực đẹp cho `S20_CORES_DARK`) Thêm 1 biến thể `waffle-grid` / `utilization-matrix` siêu tối giản chuẩn NYT/Vox vào `DataStoryChartStage.tsx` (100 ô phẳng crisp, 12 ô sáng, 88 ô tối — zero 3D slop).
   - Cập nhật `.agents/skills/studio-framework-v7/SKILL.md` và `.agents/skills/youtube-doc-screenwriter/SKILL.md` với **Cognitive Pacing Spec** (khoa học não bộ về nhịp tập trung).
3. **Bước 2 — Cập nhật `projects/v17_ai_saas_margin_act1/project.json`:**
   - Thay 9 shot bị đánh dấu ❌ + Beat 1 của `S02` + áp dụng Cognitive Pacing (1 visual delta/beat cho đoạn khó).
   - Tải & kiểm tra trực quan (mắt thường) mọi ảnh mới trước khi render (không dùng clipart/tranh biếm họa cũ).
4. **Bước 3 — Render Surgical (Tiết kiệm tối đa thời gian & quota):**
   - Giữ `--skip-audio` (0 TTS cost).
   - Chỉ render lại các shot thay đổi bằng `--rerender-shot <IDS>` hoặc render draft full 1 lần:
     ```bash
     services/ai-sidecar/.venv/bin/python scripts/studio_framework_cli.py render \
       --project projects/v17_ai_saas_margin_act1 \
       --skip-audio --draft --concurrency 3
     ```
5. **Bước 4 — Kiểm chứng 1 lần duy nhất (Single Final Gate):**
   - `npx tsc --noEmit` (trong `packages/video-v5`)
   - `services/ai-sidecar/.venv/bin/pytest services/ai-sidecar/tests/ -q`
   - Kiểm tra trực quan `cut_contact_sheet_draft.png` (+ blind review bằng contact sheets 2s nếu cần).
   - Chạy `gpi update "/Users/will/Documents/Codes/AI Video Editor"` và cập nhật `/Users/will/Global-Project-Intelligence/Projects/ai-video-editor/CURRENT-STATE.md`.

---

## 5. Luật Cứng Của User (KHÔNG BAO GIỜ VI PHẠM)

- ❌ **KHÔNG** vẽ slide đen rỗng chữ góc trái (`GATE_ARCH_GEOMETRY`).
- ❌ **KHÔNG** dùng khung hộp vuông đục đè lên nội dung — chỉ dùng **outline chữ sắc nét**.
- ❌ **KHÔNG** để rung/giật/bể nét chữ khi zoom & pan (`imageFormat: 'png'` + không CSS `scale()` lên text).
- ❌ **KHÔNG** dùng SVG mặt người lắc lư / robot hoạt hình / emoji thú cho documentary châm biếm cao cấp.
- ❌ **KHÔNG** dùng `systems_simulation_stage` (bit chạy qua màn) hay `three_hardware_topology_stage` (3D mấy cục bơm nhau).
- ✅ **PHẢI** điều phối nhịp độ theo tải nhận thức của não: nhanh/sắc ở châm biếm, **chậm có kiểm soát + trực quan tối giản** ở đoạn kỹ thuật khó (đủ để tập trung & muốn tua lại 1–2 lần, tuyệt đối không rối đến mức tắt video).
- ✅ **PHẢI** bám chặt kỷ luật tiết kiệm quota (batch song song, `--skip-audio`, local supportware `code-outline`/`rtk`/`gpi`, 1 lần final gate).
