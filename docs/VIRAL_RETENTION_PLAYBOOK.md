# Viral 8-Minute Documentary Retention Playbook (Autonomous Studio Pro v4.0)

Kiến trúc giữ chân khán giả (Audience Retention Engineering) đúc kết từ phân tích các kênh giải thích/tài liệu giữ chân tốt nhất (Veritasium, Johnny Harris, Fern, Vox) và chuẩn hóa trực tiếp thành các tham số điều khiển trong **Studio Engine v4.0**.

## 1. Bản đồ giữ chân 8 phút (và tỷ lệ cho clip 90–150 giây)

| Giai đoạn (8 phút) | Tỷ lệ (~2 phút) | Mục tiêu tâm lý | Tham số Engine v4.0 |
|---|---|---|---|
| **0:00 – 0:30 · Cold Open & Master Open Loop** | `0:00 – 0:15` | Chặt đứt drop-off 5s đầu bằng nghịch lý trực diện + câu hỏi lớn chưa giải ngay | `chapter-rehook` / `hero-hook`, `pacingMode: "hook-punch"`, `openLoop`, SFX `boom`, Narrator `excited-hook` |
| **0:30 – 2:30 · Act I: Visual Anchor** | `0:15 – 0:40` | *Trải nghiệm vật lý trước, giải thích sau* (Johnny Harris Anchor) | `narrator-stage` + `model3d-showcase` + `split-evidence`, `audioGroup` 2–3 cảnh |
| **2:30 – 5:00 · Act II: Anchor–Bridge & Open Loop Chain** | `0:40 – 1:15` | Xen bằng chứng ↔ cơ chế; trong 10s sau mỗi mini-payoff phải gieo ngay câu hỏi mới (tránh Payoff Void) | `fast-escalate` ↔ `deep-explain`, `data-chart` (có `unit`), `video` B-roll |
| **5:00 – 6:45 · Act III: Mid-Video Re-Hook & Twist Drop** | `1:15 – 1:40` | Phá mệt mỏi giữa video bằng cú lật + **cắt nhạc đột ngột `-24dB`** | `chapter-rehook`, `pacingMode: "twist-drop"`, `musicDrop: true`, `riser` → `boom`, Narrator `panic-head-grab` |
| **6:45 – 8:00 · Act IV: Payoff & Forward Loop** | `1:40 – 2:00` | Đóng Master Open Loop bằng 1 câu mở hướng tương lai (CẤM *"Tóm lại..."* / outro dài) | `quote-thesis` nền video/ảnh mờ + Narrator `eureka-lightbulb` |

## 2. 4 Tầng Nhịp Độ (`pacingMode`) & AI Narrator Auto-Rig

- **`hook-punch`**: Tăng tốc giọng ElevenLabs (`speed × 1.06`, `style >= 0.42`), pause ngắn (`0.14s`), zoom-punch + `boom`.
- **`fast-escalate`**: Gộp 2–3 cú cắt ngắn (`2–4s`) trong 1 `audioGroup`, `speed × 1.05`, `pause 0.12s`.
- **`deep-explain`**: Nhịp vững chãi (`speed 1.0`), giải phẫu 3D / biểu đồ / Narrator chỉ bảng (`point-at-chart-high`).
- **`twist-drop`**: Chậm lại nhấn trọng âm (`speed × 0.96`), `musicDrop: true` tụt nhạc nền `-24dB` + `riser` → `boom`.
- **AI Narrator (`character_rig_engine.py`)**: Dùng bộ nhiều dáng riêng (`narrator.poses`: `explain`, `point`, `think`, `shock`, `idle`), `cartoonFps: 12`, chuyển đúng **1–2 nhịp `poseBeats` dứt khoát** đồng bộ với `annotations` (`circle`, `arrow`, `callout`, `crossout`). Xuất hiện 35–50% cảnh (`narrator-stage` và overlay góc).
- **Chuyển cảnh điện ảnh**: Dùng `whip-pan-left`, `whip-pan-right`, `whip-pan-up` (motion blur), `iris-circle`, `split-shutter`, `zoom-punch-cut`, `glitch-flash`, `dip-to-black` — không lặp 2 chuyển cảnh giống nhau liên tiếp.
- **Giọng đọc Native**: Với tiếng Việt, dùng `edge-tts` `vi-VN-NamMinhNeural` / `vi-VN-HoaiMyNeural` (chuẩn người Việt 100%, không dùng voice ngoại quốc đọc tiếng Việt bị đớt khi ElevenLabs Free Tier khóa library voices `402`).

