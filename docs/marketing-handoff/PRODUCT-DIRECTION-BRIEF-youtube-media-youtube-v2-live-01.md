# PRODUCT DIRECTION BRIEF — `youtube-media` (`youtube-v2-live-01`)

> **Nguồn phát hành:** Willway Business & Marketing HQ (`willway-automark`)
> **Ngày phát hành:** `2026-12-10 09:52 UTC` | **Ngành:** `media_youtube`
> **Quy tắc tách bạch:** File này CHỈ truyền đạt **yêu cầu kinh doanh, khoảng trống đối thủ và tiêu chuẩn sản phẩm cần đạt để bán/giữ chân khách hàng**. Đội/Repo sản phẩm tự thiết kế kỹ thuật và thi công.

---

## 1. Định vị cạnh tranh & Khách hàng mục tiêu (ICP)
- **Khách hàng mục tiêu:** English-first faceless documentary creators and small studio operators (1-3 person teams, 10k-250k subs) in high-RPM editorial niches (economics, supply-chain, science paradox) who already publish longform but are losing viewers in the first 30 seconds and fear 2026 reused-content demonetization; secondary: Vietnam-based faceless channel operators targeting global English audiences who need a repeatable, non-slop production system rather than another idea-finder tool.
- **Sự thật ngầm hiểu (Core Insight):** The market is saturated with idea-finders and title/thumbnail optimizers (1of10, TubeBuddy, vidIQ) but the binding constraint our own data exposes is first-30s retention (46.5% vs 62% benchmark) and demonetization risk from reused/AI-slop content — neither of which any competitor in the matrix addresses. The wedge is a retention-first, demonetization-safe documentary production system, not another packaging tool.
- **Tuyên ngôn định vị (Positioning):** For faceless documentary creators who are bleeding viewers in the first 30 seconds and terrified of 2026 reused-content strikes, Willway is the retention-engineered documentary system that opens with a physical paradox in 5 seconds and ships 8 unique scene layouts per video — unlike 1of10/TubeBuddy/vidIQ, which optimize titles and thumbnails but leave the retention cliff and demonetization exposure untouched.
- **Giai đoạn được phép chạy:** `PHASE_1_BUILD_PUBLIC`

## 2. Phản biện giả định ban đầu (Thị trường thực sự đòi hỏi gì)
The intake assumes a 'high-RPM English + Vietnamese documentary network' can be scaled on the strength of [E001] EN median outlier ratio 23.07x — but that figure rests on n=8 videos, and [E002] VI sits at 1.82x on n=6. Both are directional signals, not a validated format thesis, and the past-memory run already failed its only live retention test (46.5% vs 62% benchmark at first_30s_retention). The founder's 'zero AI-slop' claim is also unproven against the 2026 reused-content regime: counter-evidence C003 and C005 show keyword-triggered demonetization and channel-level income destruction are live, real risks, and C001/C004 flag mobile UX and playback friction that directly attack the 30s retention we are already losing. VoC compounds this: viewers explicitly reject AI-generated content ('if you can't take the time to actually MAKE the video, you don't deserve the money') and reject face-cam padding ('FACE CHANNELS have become annoying... I boycott them'). The intake's implicit bet — that packaging alone (title/thumbnail) fixes retention — is contradicted by the observed 46.5% 30s drop. We must treat the format as unvalidated and gate on retention before any packaging scale.

## 3. Khoảng trống đối thủ đã kiểm chứng ngoài đời thật
| Đối thủ | Minh bạch giá | Giá công khai | Điểm yếu / Ma sát bị phát hiện |
|---|---|---|---|
| **1of10** | `transparent_self_serve` | \$15, \$19, \$48, \$69, \$89, \$180, \$240, \$414 | Chưa phát hiện ma sát giá rõ |
| **TubeBuddy** | `transparent_self_serve` | \$23.19, \$28.99, \$43.2, \$49, \$49.99, \$89, \$240, \$252 | Chưa phát hiện ma sát giá rõ |
| **vidIQ** | `unclear` | Ẩn giá (Demo-gated) | No self-serve free trial detected on pricing page |

## 4. Tiếng nói khách hàng thật (VoC — Lý do khách rời bỏ đối thủ)
- **[youtube_comments]** *""She uses an inexpensive camera" proceeds to show a camera that is like 4 tonnes minimum wage for a month in my country"* — https://www.youtube.com/watch?v=YwbPVcGQT5s&lc=UgzClhUJS5XxvXcuD_F4AaABAg
- **[youtube_comments]** *"seven days, huh? what kind of results are you expecting?"* — https://www.youtube.com/watch?v=JxzHTUfVEJY&lc=UgzSxfn6HoX35X8bqqd4AaABAg
- **[youtube_comments]** *"The FACE CHANNELS have become annoying now... all these people thinking 1/2, 1/3, 1/4 of the screen requires their faces while providing visual content is ridiculous! I boycott them now! Way too overdone - like an epidemic!"* — https://www.youtube.com/watch?v=JxzHTUfVEJY&lc=UgyrSDQzj8w6vuaQCnp4AaABAg
- **[youtube_comments]** *"I want to go faceless because I hate my face, and voice. PS, I am worse than new to this."* — https://www.youtube.com/watch?v=JxzHTUfVEJY&lc=UgyZRr3-khl_BofWWEt4AaABAg
- **[youtube_comments]** *"Which niches we select is big problem"* — https://www.youtube.com/watch?v=JxzHTUfVEJY&lc=UgxoIHi004trdaWHyaN4AaABAg
- **[youtube_comments]** *"1% is near to 300-500 Millions of channels. So the probability is much more less maybe 0.1%"* — https://www.youtube.com/watch?v=JxzHTUfVEJY&lc=UgwZpMRgVTURUmf7vtt4AaABAg

## 5. Yêu cầu thay đổi & Tiêu chuẩn chấp nhận sản phẩm (Acceptance Criteria)
1. **[H01]** A 5-second physical-paradox cold open (no face, no AI-voice slop framing) lifts first_30s_retention above the 62% benchmark on English documentary longform.
   - *Chỉ số sản phẩm/thị trường phải đạt:* `first_30s_retention_pct` → **>=62% average across test videos** (`n >= 1000`)
   - *Điều kiện loại bỏ:* If average first_30s_retention stays below 55% across the test set, the paradox cold-open thesis is falsified.
2. **[H02]** Eight unique scene layouts per video (vs templated reuse) keeps the channel clear of 2026 reused-content demonetization flags on neutral-topic documentaries.
   - *Chỉ số sản phẩm/thị trường phải đạt:* `demonetization_flag_rate` → **0 flags across published test set** (`n >= 10`)
   - *Điều kiện loại bỏ:* Any single reused-content or limited-ads flag on a neutral-topic test video falsifies the layout-diversity defense.
3. **[H03]** English documentary format materially outperforms Vietnamese on outlier ratio, justifying English-first resource allocation.
   - *Chỉ số sản phẩm/thị trường phải đạt:* `median_outlier_ratio` → **EN median outlier ratio >=3x and >=2x the VI ratio on matched sample** (`n >= 50`)
   - *Điều kiện loại bỏ:* If EN median outlier ratio falls below 3x or the EN/VI gap narrows below 2x on a larger matched sample, the English-first allocation is falsified.
4. **[H04]** A 9:16 Shorts feeder drives qualified longform traffic without cannibalizing longform watch time or triggering policy friction.
   - *Chỉ số sản phẩm/thị trường phải đạt:* `shorts_to_longform_clickthrough_rate` → **>=2% Shorts-to-longform CTR with no net longform watch-time decline** (`n >= 1000`)
   - *Điều kiện loại bỏ:* If Shorts-to-longform CTR is below 1% or longform average view duration declines, the Shorts feeder thesis is falsified.

## 6. Rủi ro & Điều kiện dừng (Từ CFO Red-Team Audit)
- **Kill-Gate:** Kill the paradox cold-open format if first_30s_retention stays below 55% after n>=1000 impressions per video across the test set.
- **Kill-Gate:** Kill the layout-diversity demonetization defense on the first reused-content or limited-ads flag on a neutral-topic video.
- **Kill-Gate:** Kill English-first allocation if EN median outlier ratio drops below 3x or the EN/VI gap narrows below 2x on n>=50 matched videos.
- **Kill-Gate:** Kill the Shorts feeder if Shorts-to-longform CTR is below 1% or longform average view duration declines.
- **Kill-Gate:** Halt all scale activity if any paid spend is proposed before the 72h cooling window closes and n>=1000 retention sample is met.
- **CFO Cảnh báo:** H01 (the core thesis) is supported only by E001 (n=8) and E003 (VoC docs), neither of which measures first_30s_retention. The only observed retention datapoint in the brief is the past-memory failure (46.5% vs 62%), which directly contradicts the hypothesis. Prior confidence 0.55 is unjustified by observed evidence.
- **CFO Cảnh báo:** E001 (EN 23.07x, n=8) and E002 (VI 1.82x, n=6) have no confidence intervals and are far below the H03 min_sample_n=50. H03's success threshold (EN>=3x, gap>=2x) is not decidable on current data, yet the brief already commits to 'English-first resource allocation' — allocation precedes validation.
- **CFO Cảnh báo:** Counter-evidence C001-C005 are not addressed with any mitigation or measurement. C003 (keyword-triggered demonetization) and C005 (channel-level income destruction) directly attack H02's 'layout-diversity defense' — layout diversity does not neutralize keyword/policy triggers. C001/C004 (mobile UX/playback friction) attack the 30s retention thesis but no playback-friction guardrail metric exists.
- **CFO Cảnh báo:** H02's success threshold '0 flags across published test set' with min_sample_n=10 is a near-unfalsifiable pass condition (absence of a rare event on n=10 is not evidence of safety) and its falsification ('any single flag') is a coin-flip kill — asymmetric and statistically weak in both directions.
- **CFO Cảnh báo:** Kill criteria for H01 require n>=1000 impressions per video but the media plan has $0 budget and organic-only distribution; there is no stated plan to reach 1000 impressions/video within a bounded time, so the kill/scale gate may never resolve — an unbounded holding cost.
