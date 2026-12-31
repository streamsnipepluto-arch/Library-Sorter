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

## Playback 05.06 comparison

Fresh baseline and candidate runs used the same eight-second, three-layer sample described above. Each run used 540p, CPU decoding, CPU drawing and a fresh worker. The benchmark holds resolution fixed, so it measures cache and UI changes without automatic quality switching.

| Version | Trial | FPS | Missed of 240 | P95 gap (ms) | Max gap (ms) | First paint (ms) |
|---|---|---|---|---|---|---|
| 05.05 | 1 | 29.85 | 1 | 40.3 | 88.8 | 657.7 |
| 05.05 | 2 | 29.99 | 0 | 40.5 | 52.2 | 239.7 |
| 05.05 | 3 | 29.00 | 8 | 44.3 | 180.0 | 699.5 |
| Playback 05.06 | 1 | 29.74 | 2 | 40.8 | 139.4 | 450.9 |
| Playback 05.06 | 2 | 29.87 | 1 | 40.6 | 93.0 | 315.8 |
| Playback 05.06 | 3 | 29.75 | 2 | 46.8 | 135.0 | 275.3 |

Misses dropped from 9 to 5 out of 720. Median fps fell from 29.85 to 29.75. The peak cache stayed at 46.4 MiB. One baseline run accounts for eight misses, and two candidate runs had gaps over 100 ms. These short trials do not establish a consistent speedup.

A separate live playback check introduced a 160 ms event-loop stall. Auto stepped from 540p to 360p and then 270p before returning to 360p. The manual 540p control stayed at 540p. This exercises recovery behavior under load. Windows GPU performance and full-resolution media still need on-device measurements.

## Playback 05.07 frame transfer

The local Linux offscreen test used the same three-layer eight-second sample at 540p. All three runs used CPU decoding and drawing. The local fixture loader bypasses Windows file identity checks. Windows automation exercises the normal reader separately.

| Requested path | Observed transport | Painted of 240 | FPS | Longest gap (ms) |
|---|---|---|---|---|
| Standard | Shared view | 238 | 29.72 | 122.7 |
| Forced pipe | Pipe | 192 | 23.99 | 155.5 |
| CUDA without NVIDIA hardware or optional packages | Shared view | 238 | 29.74 | 133.3 |

These single runs compare the transport options under variable host load. They do not establish a speedup against 05.06. All three runs had gaps longer than 100 ms.

A separate forced fallback test with the optional PyAV 19.1.0 and CuPy 14.3.0 packages loaded, but no GPU, painted 164 of 240 frames (20.50 fps). It used CPU and shared views. The normal CUDA launcher stops if the probe fails. Return to Start.cmd if the optional worker falls back or playback degrades.

A separate CPU comparison rendered 90 three-layer frames across 540p, 360p and 270p. All 90 shared views matched the pixel output from copied images, including checks on earlier images retained through cache turnover. The OpenGL job also sampled a shared RGB surface under Mesa.

NVRTC compiled the preview kernel for compute 7.5. A CPU harness checked the conversion math on limited-range BT.709 black, white, red, green and blue. The NVIDIA execution path still needs real hardware. Use [the CUDA launcher](README.md#playback-0507) and confirm the actual transport on camera footage. The probe tests a known synthetic sample and cannot establish driver stability, display timing or real-world throughput.

## Playback 05.08 native textures

The hardware probe uses an in-memory BT.709 red frame and a blue overlay on the right half. Three framebuffer samples verify overlay opacity changes and texture reuse. The probe rejects incorrect colors and unavailable OpenGL. A passing local probe confirms this synthetic path on that machine. In Tracks the transport field separately records successful texture draws on the user's own footage.

| Check | Observation |
|---|---|
| OpenGL under software Mesa | The right half sampled #7f0080, #ff0000 and #7f0080. Placement and vertical orientation checks passed. |
| CUDA source | NVRTC compiled both RGB and RGBA kernels for compute 7.5. A CPU harness checked limited-range BT.709 black, white, red, green, blue and opaque alpha. |
| Simulated driver errors | Unit tests exercised device mismatch and CUDA unmap after a failed copy. |
| Three layers, eight seconds, 540p | The standard CPU path painted 240/240 frames. A forced fallback painted 237/240 and recorded both Texture fallback and Shared view. These Linux offscreen trials used a test file locator. |
| Physical NVIDIA execution | Pending. No NVIDIA device was available on the build host. No native FPS or speedup claim is supported yet. |

For a workstation comparison, record the renderer, CUDA device, GPU driver and Windows version. Run the [native launcher](README.md#playback-0508) and save three benchmark reports at the same fixed quality and playhead. Repeat with Start.cmd. Compare transports, missed frames and worst gaps. Include both a continuous single camera shot and overlapping layers. Keep mixed fallback results separate from fully native runs.

## Playback 05.09 GPU diagnostics

The offscreen Linux check verified the CPU H.264 sample, rejected unavailable OpenGL and CUDA, and skipped the Windows-only and unavailable optional paths. Automatic mode selected CPU decoding and software drawing. Saving a report and attempting to reuse the same filename preserved the original file. Tests also exercised timeout, cancellation, manual override, hardware priority and fresh-session behavior.

The separate OpenGL job verified the framebuffer on Mesa llvmpipe and reported OpenGL 4.5. This is a software renderer. The automated tests cannot establish playback speed or verify the NVIDIA driver on a specific workstation. Use the [diagnostics window](README.md#playback-0509) on that machine, keep the JSON report and run a fixed-quality Tracks benchmark on real footage. The requested profile and observed backends can differ. For example, native preview may fall back for an unsupported layer even if the synthetic sample passed.

## Playback 05.10 hardware benchmark

Linux x86-64, offscreen Qt, PyAV 16.1.0. The automatic comparison used the production file locator and decoder worker with one temporary H.264 clip on two video layers. Only CPU with software drawing qualified on this host. All trials reported CPU decoding, CPU composition and shared views.

| Trial | Painted | FPS | First paint (ms) | P95 gap (ms) | Longest gap (ms) |
|---|---|---|---|---|---|
| 1 | 60/60 | 29.99 | 542.0 | 41.1 | 46.6 |
| 2 | 60/60 | 29.99 | 571.5 | 40.4 | 41.4 |
| 3 | 60/60 | 29.99 | 400.8 | 40.5 | 41.8 |

The test covers a moving stripe at 1080p, a 540p preview and a 640 × 360 viewer. The 30 fps clock caps throughput. Paint completion excludes display scanout and audio. Short runs may miss sustained thermal throttling. No comparison with a physical GPU was possible here.

For workstation validation, save the diagnostics report, then open a fresh Tracks editor with the recommended settings. Compare three runs on the same playhead and fixed quality against three runs with the standard launcher and automatic mode disabled. Check the observed decoder, compositor and transport on each run. Repeat on your highest-resolution camera footage. If no profile qualifies, verify that media preview dependencies are installed, keep the sample visible and retry from a clean shell.

Additional offscreen checks forced OpenGL and CUDA requests on the CPU host. Both were rejected when the observed backend differed. Canceling an active sample discarded the incomplete results and removed its temporary directory. On Windows the sample uses a temporary folder under the user profile because the production reader rejects hidden ancestors such as AppData. The reader's existing file and folder checks remain in force.
