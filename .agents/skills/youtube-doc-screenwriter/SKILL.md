---
name: youtube-doc-screenwriter
description: Write, revise, or audit evidence-led YouTube documentary scripts in English or Vietnamese. Use for full 10–20 minute films, two-minute opening samples, narration timing, dry wit, chapter structure, and picture or sound direction before TTS.
---

# Write the cut

Write one sentence privately before drafting. Who notices what, what would normally happen, and what happens instead? If the answer starts with an industry, find the person holding the evidence.

## Proportional Time-Slice Law

Lock the format first. **Never cram a three-chapter documentary into two minutes.** A sample is the actual first two minutes of the ten-minute film. Cut it into the master without replacing a word. If the viewer knows the ending, delete the ending.

### A · Full film, 10–20 minutes

Use this exact 10:30 reference cut. For another runtime T in seconds, lock the first 35 seconds, then map each later boundary b to `35 + round((b - 35) × (T - 35) / 595)`. Round boundaries once. Give extra time to witnesses, evidence and consequences.

| Section | In–out | Seconds | Exit condition |
|---|---|---:|---|
| Cold Open | 0:00–0:35 | 35 | A named human encounters an anomaly before 0:30. |
| Act I | 0:35–3:00 | 145 | Demonstrate the ordinary process. Break one link. |
| Act II | 3:00–6:30 | 210 | Test the obvious explanation against a primary record. Let it fail on camera if the evidence warrants it. |
| Act III | 6:30–9:00 | 150 | Trace the decisive choice to the person who bore its cost. |
| Resolution | 9:00–10:30 | 90 | Reconcile the ledger, state remaining uncertainty, return to the opening object. |

### B · Two-minute vertical slice

Use this opening instead of scaling A down. Keep the rest of the master off the page.

| In–out | Direction |
|---|---|
| 0:00–0:18 | Cold open. Person, physical task, wrong result. Let us hear the room. |
| 0:18–0:24 | Show a redacted piece of later evidence for 4–5 seconds. Spend the balance on a match cut or breath. No promise, challenge, progress bar or locked reward. |
| 0:24–1:46 | ONE breathing Chapter 1. Maximum one chapter card, over action. Human anchor by 0:29. Show one mechanism, its failure and its immediate cost. Return to the opening object. |
| 1:46–2:02 | Act I cliffhanger. Reveal the next clue, withhold how it works. Finish VO by 2:00. The final two seconds are optional edit handles. Cut before the Chapter 2 card. |

Honor explicit cut points such as a 1:45 handoff by taking that second from Chapter 1. Never add another act to fill a gap.

## Voice pass

- **Underplay the consequence.** Establish the scale once. Shrink the language. “The bank had a fairly expensive Friday.” Leave 0.35s after the dry line. Cut any explanation of the joke.
- **High against low.** Put an institutional noun beside a familiar inconvenience. “The central bank was now waiting for someone to pick up the phone.” Prefer an actual inconvenience from the record.
- **Three beats.** Establish a category twice, break it on the third. “They’d accounted for the clocks. They’d accounted for the staff. Then came the spelling.” Give the turn its own shot. Stop joking when harm lands.
- **Read aloud.** One register per scene. Translate the social temperature. A Vietnamese line should sound natural spoken to one listener. Strike slang that calls attention to the narrator.

| Register | English that lands | Vietnamese that lands | Cut in both languages |
|---|---|---|---|
| Investigative Dry Wit | “On paper, it checked out. Shame about the paper.” | “Hồ sơ thì đẹp đấy. Có điều, giấy tờ lại là đồ giả.” | “A game-changing plot twist!” / “Cú twist đỉnh của chóp!” |
| Internet Historian Deadpan | “The printer had one job.” | “Mỗi việc in thôi mà.” | “Bro was cooked, no cap.” / “Máy in báo quá trời, anh em ơi!” |
| Financial Thriller | “By lunch, the money was gone.” | “Chưa đến trưa, tiền đã đi hết rồi.” | “Funds went full send.” / “Dòng tiền bay màu cực cháy!” |

Examples illustrate cadence only. Source every factual premise before use.

**Hard blacklist** — “In a world where...”, “Little did they know...”, “Stay until Part 3 to unlock”, “Wait until the end”, “Let’s dive right in”, “It wasn’t just X — it was Y” as a stock pivot, and textbook date-first openings. Ban translated equivalents. Put dates on evidence. Replace suspense advertising with the detail the viewer can almost read.

## Emotional waveform, adrenaline hook & punch-and-breathe pacing (v24.0)

NEVER sound like an IELTS/BBC listening exam OR a breathless AI wall of run-on text. Human YouTube storytellers spike adrenaline on sentence 1 (`<= 20` words, sharp stakes/conflict/disruption), deliver a biting punchline, and **LEAVE A CRISP `0.32–0.50s` BREATH PAUSE** (`pauseAfterSec`) so the viewer absorbs the line, reads the illustration, and hears the score + foley bloom in the gap!

- **Pure Fable-to-Reality Cold Open Law (`GATE_ALLEGORY_PURE_OPEN`):** When opening with a fable/allegory (`allegoryEndLineId`), keep the ENTIRE fable section **100% pure story** — ZERO financial/economic jargon (`leverage`, `Fed`, `rates`, `bonds`, `Wall Street`, `margin call`, `debt`, etc.) in narration OR on-screen titles/badges. Make the viewer feel the fable effortlessly first, then drop the jaw-dropping **Reveal Pivot** into real-world economics!
- **Default Expressive Voice:** Use deep, sardonic male voice **`Charon`** (or **`Fenrir`** for faster energetic explainers) in `gemini-tts` `"requestMode": "single_request"` — NEVER flat/mild voices like `Puck`. The engine automatically splices `pauseAfterSec` breaths (`_insert_beat_breaths`) without breaking single-request voice consistency.
- **Audible Music & Foley Law:** Start driving music at `00:00.0` (`musicDuckDb: -7.5`), layer RMS-normalized environmental ambience + physical foley so M&E stays rich and unmistakable (`musicToVoiceDeltaDb >= -14.5 dB`).

Follow ADRENALINE HOOK → PURE IMMERSION / BITING SARCASM → PUNCH + 0.35s BREATH → ESCALATION → REVEAL PIVOT → CLIFFHANGER.

| State | deliveryMode | pauseAfterSec | hardSilenceDrops | musicCues |
|---|---|---:|---|---|
| ADRENALINE HOOK | hyped-hook | 0.36 | none | Start score at `00:00.0` matched to era/genre (`satire-scheme` / `noir-jazz-cool` / `detective-covert`; `dark-synth-pulse` ONLY for cyber/modern-tech) |
| BITING SARCASM | sarcastic-punch | 0.42 | none | Tight rhythmic pulse blooms cleanly in the 0.42s soak-in beat |
| INTRIGUE | curious-probe | 0.32 | none | Evolving investigative groove (`detective-investigations` / `noir-detective-lounge`) |
| ESCALATION | urgent-escalation | 0.22 | none | Switch/lift into `kai-engel-cinema` or `epic-incredulity` |
| ABSURD DISBELIEF | disbelief-escalation | 0.35 | none | Let real foley crash/shatter breathe cleanly in the gap |
| REVEAL PIVOT | dramatic-whisper | 0.45 | optional `0.45s` music dip ONLY (keep ambience/SFX alive!) | Snap into modern score immediately on the pivot line |
| CLIFFHANGER | sarcastic-punch or dramatic-whisper | 0.40 | release VO first | Score swells to cut — never fade to dead air! |

Use `calm-setup` sparingly. Never use sleepy audiobook voices or sluggish `110–135 WPM` dips. Speak sentences briskly at **160–175 WPM**, and create viewer comprehension through **crisp `0.32–0.50s` beat pauses between punchy sentences** + uncluttered visuals (intro-only labels that fade out after `2.2s`). Expand numbers as spoken.

## Evidence and handoff

1. Build a `factLedger` with ID, exact claim, source URL and locator, event date and timezone, `asOfDate`, confidence, and permitted causal wording. Mark disputed details. Omit unsupported motives, quotes, thoughts and precision.
2. Check every number against the original record where available. Reconcile subtotals, units and dates. Separate requested, executed, held, reversed and recovered amounts. Capability alone cannot prove causation. Use “could” until a source connects action to outcome.
3. Pick the shot before the words. A printer tray shows absence. A wire slip shows an instruction. Paired clocks show overlap. A 3D globe route shows geography. Label reconstructions and schematic paths. Reject generic server racks, skyline filler and invented archival evidence.
4. Deliver each window with `line_id`, `deliveryMode`, `pauseAfterSec`, clean spoken `text`, evidence IDs, visual action, `musicCues`, SFX and any `hardSilenceDrops`. Keep directions out of speech. If a label gives the amount, narrate its consequence. Never read the label back.
5. **Organic Foley & Mood Tagging:** Tag every `musicCues` item with `mood` matching the scene, and choose sparse physical foley (`typewriter-key`, `low-thump`, `paper-rustle`, `camera-shutter`, `film-splice`) at `<= -13.5 dB` (`climaxImpact: true` only at peak reveals) — avoid dense 8-bit/glitch spam or hot `> -11.5 dB` AI-template hits.

## Pre-render gate

Mark each PASS or FAIL. One FAIL blocks the first TTS credit. Rewrite the failing window and check again.

1. Does the cut match the requested format, time boundaries and chapter count?
2. Can we name a person and see their problem before 0:30?
3. Does the opening work without a date lecture, teaser copy or channel intro?
4. Does every spoken line have a specific shot and traceable evidence?
5. Are all numbers reconciled, dates scoped and causal claims supported?
6. Does every line add something the picture and labels leave unsaid?
7. Does the voice survive a read aloud without forced slang, canned pivots or explained jokes?
8. Do expanded words, breaths, pauses and silent frames fit each window at a natural pace?
9. Can the mixer locate every cue change and full silence without guessing?
10. Does the sample end on a concrete unanswered clue, or the full film on a verified consequence?
