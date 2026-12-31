# Playback performance audit · 05.05

The local trial used Linux x86-64, offscreen Qt, CPU decoding, CPU drawing and shared memory. The harness used a test file locator in place of Windows file identity checks. The worker decoded actual media. The phone recording was H.264 at 568 × 320. This sample cannot predict full-resolution camera playback or performance on a particular Windows GPU.

A single 10-second phone clip at 540p painted 297 of 300 frames. Its average was 29.69 fps with a 40.5 ms 95th percentile gap and a 105.4 ms worst gap.

## Overlapping video

Each trial used the same eight seconds of the phone recording with two studio demo overlays at 88% scale. All three layers were visible throughout. Each resolution ran once per round, in descending order. Each run had a target of 240 frames.

| Round | Preview | Painted | Missed | FPS | First paint (ms) | P95 gap (ms) | Max gap (ms) | Cache peak (MiB) |
|---|---|---|---|---|---|---|---|---|
| 1 | 540p | 225 | 15 | 28.12 | 397.0 | 54.1 | 92.2 | 46.4 |
| 1 | 360p | 239 | 1 | 29.85 | 248.3 | 40.5 | 119.1 | 31.5 |
| 1 | 270p | 239 | 1 | 29.87 | 336.4 | 40.8 | 71.1 | 17.7 |
| 2 | 540p | 240 | 0 | 29.98 | 316.1 | 41.0 | 53.5 | 46.4 |
| 2 | 360p | 240 | 0 | 29.99 | 288.8 | 40.3 | 55.1 | 31.5 |
| 2 | 270p | 239 | 1 | 29.87 | 453.9 | 40.5 | 77.8 | 17.7 |
| 3 | 540p | 239 | 1 | 29.85 | 340.5 | 40.8 | 97.4 | 46.4 |
| 3 | 360p | 239 | 1 | 29.87 | 329.5 | 41.1 | 111.3 | 31.5 |
| 3 | 270p | 240 | 0 | 30.0 | 274.0 | 40.3 | 55.4 | 17.7 |

- 540p reached a median of 29.85 fps and missed 16 of 720 frames.
- 360p reached a median of 29.87 fps and missed 2 of 720 frames.
- 270p reached a median of 29.87 fps and missed 2 of 720 frames.

Use the [desktop benchmark](README.md#benchmark-your-footage) with original source media to choose a preview size. Test a continuous single-camera shot and a layered section separately. For GPU comparisons, record driver and device details alongside the saved reports. Check audio sync by ear on the intended output device in normal playback. The benchmark runs silently.
