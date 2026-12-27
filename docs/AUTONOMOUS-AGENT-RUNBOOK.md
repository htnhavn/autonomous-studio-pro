# Bounded autonomous studio production

The same project-data contract works with Hermes Agent, Antigravity, and Codex. Keep the production agent focused on a finite batch and let the Python/Remotion engine perform deterministic work. The budgeted runner owns the job journal. A separate engineering task owns engine changes.

## One job, four commands

1. Author the declared episode directories. Each contains `project.json` (`schemaVersion: "18.0.0"` for new productions) with narrative paragraphs, fact ledger, cue anchors, `script.voice.provider: "gemini-tts"`, an explicit Gemini `modelId`, and `requestMode: "single_request"` for chapterless samples. Author script-driven visuals using the engine's full storytelling mix: animated SVG characters via `characterRigAutoHydrate` (`open-peeps`, `bottts`, `animal-cat`/`animal-fox`/`animal-fish`) on `skeletal_rig_stage` (`>= 2` shots, `>= 12%` runtime), real-world reaction & documentary photos via `entityAutoHydrate` (`preferVideo: false`, Openverse/Wikimedia) across `>= 4` photographic/footage cuts (`>= 20%` runtime), and capped plain `visual_explainer_stage` (`<= 35%` runtime, max 2 consecutive). Choose one sample before locking. The continuous request preserves paragraph timing estimates and allows the same recording to be reused.
2. Create `projects/<batch>/batch.json` with `batchId`, `projects` (repo-relative directories), `sampleProject` (one of those directories), `maxTtsRequests`, `maxRenderAttempts`, `targetDurationSec`, `durationToleranceSec`, and `concurrency` (1–3). For seven recordings and one sample, use seven initial TTS requests and at most two render attempts. Preflight validates the scripts, voice and sound cues. Revisions are allowed until the first external TTS reservation or completed audio, when the approved plan becomes immutable. Author or repair visuals after audio using the measured radio-cut duration.
3. Run these commands with the manifest. Do not invoke unrestricted TTS or render commands for a job that has been locked.

```sh
python scripts/studio_batch_cli.py preflight --manifest projects/<batch>/batch.json
python scripts/studio_batch_cli.py audio --manifest projects/<batch>/batch.json
python scripts/studio_batch_cli.py render-sample --manifest projects/<batch>/batch.json
python scripts/studio_batch_cli.py status --manifest projects/<batch>/batch.json
```

Use `services/ai-sidecar/.venv/bin/python` on the current macOS host. The journal is `<batch>.state.json`, protected by an OS file lock for mutations. `status` reads its atomic snapshot while audio or rendering runs. Request reservations are saved before Gemini network calls. Completed audio files and radio cuts are SHA-256 checked before rendering. A failed request consumes its reservation, and a failed render consumes its attempt. Resuming reuses completed recordings and the TTS cache. The sample must be within the declared duration tolerance. An exhausted budget or changed script requires a new explicitly authorized job. A completed render returns its existing artifact.

4. Before consuming a render attempt, the runner measures the sample master. A flat mix below 4.5 LU can receive at most two deterministic gain-automation passes on a separate `master_sample_render.wav`. It records the original and derived checksums and measured dynamics. Narration, radio cut and original master stay frozen, and visual retries reuse the approved derived master without TTS. If the TTS budget is exhausted and only some episodes have audio, the runner may render the declared sample if its audio is complete and all completed recordings pass checksum verification. The status reports the incomplete audio count and provider error; it must never be reported as a completed audio batch. Review the actual watchback for evidence relevance, caption legibility, impact and sound alignment, pacing, and narrative clarity. If a defect remains, edit only the affected visual shot data and use the remaining render attempt. The review artifact has `publish_ready=false` pending semantic and rights review.

This is a production contract, not a general OS sandbox. Restrict a deployed worker's write access to the job directories and generated caches, and expose the runner as the execution tool. Keep credentials in the execution environment. Do not expose keys to the directing model, enable automatic uploads, or grant access to unrelated repos for this pilot.

## Cheap-model execution settings

**DeepSeek** — route planning, structured JSON, and ordinary tool calls to `deepseek-flash` with non-thinking mode for routine steps. Use a stable small system prompt so prefix caching works. Give the model the job manifest, script gates, the relevant genre preset and the returned errors. A 1M-token context is unnecessary for one script or one correction. Reserve a stronger model for genuinely ambiguous research or final review. See [DeepSeek models and pricing](https://api-docs.deepseek.com/quick_start/pricing/), [context caching](https://api-docs.deepseek.com/guides/kv_cache/) and [tool calls](https://api-docs.deepseek.com/guides/tool_calls/).

**Hermes Agent** — start from this repository so it discovers `AGENTS.md` and the project-local skills. A dedicated production profile can use a direct DeepSeek provider with `deepseek-flash`. Bound agent turns and delegation separately, keep provider retries small, and cap tool output. Example starting values in a dedicated Hermes profile, to be tuned after the pilot rather than applied to the user's global profile:

```yaml
agent:
  max_turns: 35
  budget_warning_ratio: 0.75
  api_max_retries: 1
  auto_recovery_cycles: 0
  disabled_toolsets: [memory]
delegation:
  max_iterations: 15
  max_concurrent_children: 1
tool_output:
  max_bytes: 12000
  max_lines: 250
  max_line_length: 1000
```

Start a fresh turn for script authoring, audio batch, and visual review. `status` supplies progress without replaying media logs. Configure the terminal timeout to accommodate long foreground rendering, or resume the same running job instead of issuing duplicate renders. Restrict toolsets to files, targeted research, terminal runner and media review. Use the project rules as persistent instructions and skills only when required. See [Hermes configuration](https://hermesagent.com/docs/user-guide/configuration) and [project skills](https://hermesagent.com/docs/user-guide/features/skills).

**Antigravity** — use repository context rules and a focused workflow or specialized agent with one phase per run. Read the existing genre preset and data examples, then issue runner commands. Inspect concise error reports instead of scanning source or project history. Use native workspace rules and tool permissions for constraints, and deterministic hooks if deploying a dedicated worker with enforced command permissions. See [agent skills](https://antigravity.google/docs/skills/), [agent patterns](https://antigravity.google/docs/learn/choosing-an-agent-pattern/) and [hooks](https://antigravity.google/docs/hooks/).

**Gemini TTS** — single-request narration is opt-in. The audio engine sends exactly one request per uncached, chapterless episode, with paragraph-specific acting instructions. Cached output is reused and no paid provider is chosen automatically. Word timings remain estimates from the generated speech, so the independent reviewer should check actual synchronization. See [Gemini TTS generation](https://ai.google.dev/gemini-api/docs/speech-generation).
