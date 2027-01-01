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

## Playback 05.11 product audit

**Decision.** Use the pilot on copies for workflow testing. Keep an independent backup and verify a real edit before depending on this build for production. The main playback risk observed here was frame loss under overlapping video.

### Test scope

| Area | Evidence | Still needs a workstation |
|---|---|---|
| Storage and organization | Regression suite, disposable purge fixtures, repeat ingest, archive and restore | External drive loss, physical disk independence and the user's actual folder rules |
| Media processing | Metadata, previews, proxy verification and reuse, waveform extraction and grouping | Same-event multi-camera sync with a slate, unsupported companion audio and channel mapping |
| Editing and delivery | Restored sources, linked split, overlay, undo and redo, two saved revisions, full MP4 decode and sampled picture comparison | Interactive editing, subjective review, audio monitoring and color-managed HDR delivery |
| Interchange | XML and FCPXML parsing with original references and proxy links in FCPXML | Actual import and relinking in an external editor |
| Performance | Timed Qt paints on CPU and separate OpenGL smoke tests | Physical GPU paths, display scanout, sustained playback and thermals |
| Other tools | Synthetic production tests include dialogue, short-form editing, branding and scheduling | Live speech models, creative quality and publishing remain unverified |

### Real media

Linux x86-64 with PyAV 16.1.0. The pilot used disposable folders and a test adapter for the Windows-only rename operation. The adapter refused an existing destination before a local rename. This does not exercise Windows locking or cross-drive semantics. No footage, local paths or media hashes were published.

The first set included a 31.32 s H.264 camera recording at 568 × 320, one landscape 1080p export and two silent portrait exports. The pilot reused all four proxies, detected two readable waveforms and kept four groups. The original phone clip contained an extra unsupported audio stream. The stereo track was usable. All four restored files matched the originals. The three-second render decoded to 90 pictures and 144,384 stereo sample frames including 384 samples of AAC padding. The original file signatures and hashes were checked again after delivery.

The second set used two separate 1920 × 1080 HEVC takes (14.608 s and 22.180 s) with BT.2020 primaries and HLG transfer. Each had a readable stereo track and one unsupported audio stream. Both proxies were reused, both files restored with matching hashes and both Tracks revisions reopened. The delivered sample also decoded to 90 pictures and 144,384 stereo sample frames. Neither run created additional copies on repeat import. The six groups produced 12 parsed XML and FCPXML exports in total. The runs used different takes and provide no evidence of true multi-camera synchronization.

The rehearsal compares downsampled frames at the start, midpoint and end with the same compositor used to render. It rejects a mean absolute difference above 12 levels in any channel. This detects gross mismatches but can miss errors shared by the preview and renderer. Continuous audio timestamps do not establish audible sync, correct content or channel fidelity. The current RGB conversion and H.264 delivery path has no validated HDR tone mapping. Keep the camera originals.

### Playback under load

A local test harness used the Tracks player, production source lookup, CPU decoding, software drawing and shared views in offscreen Qt. Each run played eight seconds at a fixed preview quality in a 640 × 360 viewer with audio disabled. The single layer used the phone recording. The three-layer edit added both portrait exports at 88% scale and 65% opacity. Runs were sequential on a shared host, so compare the counts as observations rather than a controlled speedup.

| Layers | Preview | Painted of 720 | Missed per run | Median fps | Worst gap | Smooth trials |
|---|---|---:|---|---:|---:|---:|
| 1 | 540p | 720 | 0, 0, 0 | 29.99 | 90.9 ms | 3/3 |
| 3 | 540p | 698 | 1, 9, 12 | 28.87 | 126.3 ms | 0/3 |
| 3 | 360p | 719 | 0, 0, 1 | 29.99 | 106.5 ms | 2/3 |

**Next priority.** Repeat the same edit at 540p and 360p with the actual Windows GPU and audio enabled for subjective review. Use Tracks → Benchmark for separate video-only timings. Check the observed decoder and transport. Lower preview resolution helped here, but one 360p trial still exceeded the 100 ms gap threshold. Measure time to first paint and stalls separately before changing the adaptive policy.

[Automated checks for the audited code](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52935097851) use synthetic data. To repeat the local workflow on your workstation, follow the [product audit instructions](README.md#playback-0511).

## Playback 05.12 adaptive layers

The three-layer test used eight seconds of the same 568 × 320 phone recording with two 1080 × 1920 portrait exports at 88% size and 65% opacity. Linux, offscreen Qt, CPU decode and software drawing with shared views. Audio was disabled. No physical GPU, audio device or display timing is represented.

Each row covers three fresh starts with a target of 240 distinct frames per trial. The fixed-quality rows use the built-in paint audit. Auto rows use normal Play with a local harness recording the frame index and resolution after each distinct Qt paint, alternating builds. For the stress condition only, the harness delayed each 540p frame request in the worker by 40 ms during the first 60 timeline frames. The artificial delay was absent from the other runs and is absent from the application.

| Test | Missed per trial | Missed of 720 | Median first paint (ms) | Longest gap (ms) |
|---|---|---:|---:|---:|
| 540p fixed · 05.11 | 0, 0, 3 | 3 | 624.8 | 110.3 |
| 540p fixed · 05.12 | 1, 0, 0 | 1 | 677.5 | 99.2 |
| Auto with delay · 05.11 | 24, 25, 21 | 70 | 693 | 351 |
| Auto with delay · 05.12 | 4, 2, 3 | 9 | 805 | 113 |
| Auto · 05.11 | 0, 14, 0 | 14 | 576 | 240 |
| Auto · 05.12 | 0, 0, 0 | 0 | 565 | 69 |

Under the injected delay the first 360p picture appeared at frame indices 15, 14 and 17 on 05.12, compared with 31, 30 and 30 on 05.11. One new run recovered to 540p, one ended at 360p and one ended at 270p. Earlier adaptation can trade detail for continuity. The layered buffer also increased median startup time by about 53 ms in fixed-quality trials and 112 ms with injected delay.

With ordinary Auto playback all three new trials stayed at 540p. The older build lost all 14 frames in a single run. These short trials on a shared host show substantial run-to-run variance. They give no guaranteed frame rate or GPU speedup. A separate experiment overlapping CPU color conversion and decoding missed three frames and worsened the longest gap from 110.3 to 119.2 ms at fixed quality. That change was discarded.

**Workstation check.** Start with three visible layers and use normal Play in Auto mode. Observe the resolution, seek, pause, step and resume. Repeat with audio enabled to check lip sync. Compare fixed quality with Tracks → Benchmark at the same playhead. Check first paint and gaps separately. Benchmark with Auto selected still uses 540p. Use the [Windows test run](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52937714868) for regression results.

## Playback 05.13 audio clock

**Scope.** Tests used Linux, offscreen Qt, CPU decoding, software drawing and the miniaudio 1.73 null backend. This runs the audio callback without speakers. A local harness selected that backend in an isolated worker and bypassed the setup prompt. Production code still requires an output device. All media stayed local.

- The clock tests cover invalid timestamps, obsolete worker messages, duplicates, backward reports, clipping warnings, callback ordering, incomplete stereo data and device stalls. A simulated 12-hour timeline sampled frame arithmetic every 7,919 ms and checked the final index. It was not a 12-hour device run.
- The eight-second player test used one phone recording with stereo audio and two silent portrait overlays. Playback paused at 720 ms, resumed, then sought back from 1,410 ms to 333 ms. A deliberate 240 ms GUI delay after 2,013 ms produced a single jump to 2,253 ms. The measured peak difference reached seven frames. The clock finished at 8,000 ms, with the slider at its last valid position of 7,999 ms.
- The sustained run placed the first 30 seconds of that camera clip six times in sequence. The first harness reached 180 seconds but its independent paint counter failed during summary. The rerun counted distinct painted indices through the player's cadence callback. It recorded 5,975 advancing audio messages, 5,382 distinct painted frames out of 5,400 and final frame index 5,399. Eighteen target frames were missed (0.33%). At each 30-second boundary the audio target was one frame ahead of the last painted picture. Median and 95th percentile sampled lag were one frame in each segment. The largest sample was three frames. The final clock value was exactly 180,000 ms.

**Interpretation.** The difference is sampled before advancing the viewer to the incoming audio position. One frame between a new clock report and the preceding paint is expected during normal scheduling. No accumulating offset was observed at the cut boundaries. This test cannot establish physical lip sync, output latency, HDR quality or continuous performance over hours. On Windows, check a visible clap through the intended output device near the start, after a seek and at the end. Check wired and wireless paths separately.

[Windows and OpenGL validation](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52939335013) covered 189 desktop, 363 production and 467 regression tests in overlapping suites. The separate speech job was skipped.

## Playback 05.14 timeline navigation

The local Linux run used offscreen Qt, CPU decoding and shared memory. An eight-second sequence combined a phone recording on V1 with a scaled portrait video on V2.

- Simulated pointer input dragged the ruler and slider, then released each at a different position. Auto displayed a 270p thumbnail preview and settled at 540p. J, K, repeated L, a reversal, Home, End and single-frame steps left the serialized edit unchanged.
- A separate run issued 12 intermediate scrub targets before each of 40 releases. The targets included the first and last frames, backward steps and seeded random seeks. At all 40 stops, the two viewer layers matched fresh decodes from newly opened readers, including RGB images and placement. This checks stale-frame handling against the same decoder, not independent source timestamp accuracy.
- Fixed 360p stayed selected at both ends of both drag controls. Forward and reverse playback stopped at the respective boundaries. Grid tests sampled every 31st frame across ten hours of timeline arithmetic.

[Windows and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52941514016) include the real Qt transport test and a separate texture probe. This run did not measure physical GPU seek latency, sound output or sustained 4× throughput. To check your workstation, drag rapidly across a cut, reverse and release. Step one frame in each direction and compare the return frame. Press L three times, then J and K. Check the settled picture before resuming normal playback with Space.

## Playback 05.15 timeline editing

The local Linux test used offscreen Qt and an eight-second sequence with a phone recording, linked audio and a second video layer. Wheel zoom preserved the pointer position. Shift + wheel panned the timeline. At 2× zoom a dragged edge snapped to the second layer at 3,500 ms. With Shift held a nearby drag landed on the 3,534 ms frame boundary. The saved layer version was read back and the head restored to its original range. A tail trim followed by a move aligned the end to the other layer and moved both linked clips together.

Model tests covered the master audio offset, undo and redo, restoration after a split, insufficient length, out-of-range extensions, collisions and a locked audio partner. The Qt transport test also exercises zoom, magnetic edge dragging and inclusive Trim out.

A separate local export shortened a three-second phone clip to the middle two seconds. The 640 × 360 MP4 decoded to 90 frames with a 48 kHz audio stream. With zero-based numbering, frames 14 and 75 were black and frames 15 and 74 contained picture. The stereo PCM before encoding was silent in both half-second gaps and contained audio in the middle. These checks do not measure physical Windows display scaling, trackpad behavior or hardware decode speed.

[Windows and OpenGL validation](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52945183139)

## Playback 05.16 ripple, roll, slip and slide

The Linux offscreen Qt trial used three linked two-second shots from one phone recording. The source in points were 1, 3 and 5 seconds with one second available on either side. Each tool started from the original six-second sequence. A mouse drag requested a 500 ms change on the middle shot. Undo restored the original timeline between edits. The ripple deletion was saved and read back before undo.

| Edit | Observed result | Decoded frames at 30 fps |
| --- | --- | ---: |
| Roll out | Last cut moved from 4 to 4.5 seconds | 180 |
| Slip | Middle source started at 3.5 seconds | 180 |
| Slide | Middle shot moved to 2.5–4.5 seconds with the same source | 180 |
| Ripple out | Last shot shifted right by 0.5 seconds and the edit grew to 6.5 seconds | 195 |
| Ripple delete | First and last shots joined in a four-second edit | 120 |

A separate export trial used the same recording and five independently specified lists of expected source ranges. All five pre-encode stereo PCM streams matched those references byte for byte. Each 320 × 180 MP4 contained 48 kHz audio. At the endpoints and around each cut, the largest per-channel mean absolute difference between decoded and reference images was below 3.1 levels on a 0–255 scale. The references used the same renderer. This checks edit decisions and export timing. It does not establish GPU performance or physical audio latency.

[Windows desktop, regression, production and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53049240649)

## Playback 05.17 timeline artwork

Local offscreen Qt testing used the phone recording in three linked two-second shots. All six visible clips received artwork. A 500 ms slip changed the middle source offset from 3,000 to 3,500 ms. The test exercised undo, 2× zoom, 40 scrollbar assignments, compact mode, reopening previews and playback. A separate 12-lane pass scrolled from V4 to A8 and checked the visible clip set and bottom-row hit testing.

Two controlled media tests checked source timing. The same thumbnail position returned blue and then gray after a one-second source trim change in a synthetic clip. A right-channel-only pulse at 1,500 ms in a stereo WAV peaked at column 50 in a one-second, 100-column view with the master origin at 1,000 ms. Moving the origin to 1,250 ms moved the peak to column 25. Reducing gain by 6 dB reduced the peak from 16,000 to approximately 8,019.

The reusable image cache is limited to 256 entries and an estimated 24 MiB of pixels. Currently visible images can remain referenced outside that budget. Requests use at most six thumbnails or 15 seconds of audio. The worker is separate from playback and stops on close. These tests do not measure long-form decode throughput, GPU acceleration or physical Windows display scaling.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53054711128)

## Playback 05.18 workspace

A Linux offscreen Qt run used three linked two-second sections of the phone recording. The three presets changed the space available to the monitor and timeline. Dragging V1 from 66 to 126 logical pixels left the A1 hit test aligned with the intended clip. A right-arrow event in the floating timeline advanced the zero-based playhead from 84 to 85. Playback continued with both panels detached. Reopening at a different editor size restored the 126-pixel lane and scaled the saved divider widths from 813 / 598 to 669 / 492.

A second trial applied an unsaved 300 ms slip, then detached and returned both panels ten times, alternating the Dock button and window close. The playhead stayed at index 110, the same edited timeline remained active and one undo restored the original sequence. Both resizing limits, a double-click reset and fallback from malformed layout data passed.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53056157987) include a Qt workspace exercise and a separate texture probe. Physical multi-monitor behavior and mixed display scaling remain unverified. On Windows, move the timeline between displays with different scaling during playback. Pause, step a frame, dock and check that the same frame and selected clip remain. Disconnect the secondary display and use Reset workspace if needed.

## Playback 05.19 dual monitors and three-point editing

In offscreen Qt on Linux, a phone recording opened in Source alongside a three-shot Program timeline. I and O marked zero-based frames 60 through 119 inclusive. Inserting at Program frame 133 extended six seconds to eight. The first inserted viewer layer matched the decoded Source image at frame 60. Undo restored the original edit. Overwriting at the same position extended the sequence to 6,433 ms. Starting Program paused Source.

A separate run took seconds 9–13 of that recording and placed them at second 1 in a six-second sequence. Both edits survived a layer version round trip. The 320 × 180 MP4 exports decoded to 300 frames for Insert and 180 for Overwrite with 48 kHz audio. Pre-encode PCM matched independently specified reference ranges byte for byte. The largest mean absolute per-channel image difference at endpoints and around the cuts was under 2.9 levels out of 255. The reference used the same renderer.

A WAV-only check covered recalling both marks, placing audio on A2, undo and refusal after the file changed. Model tests cover linked fragments, master audio offsets, protected track rejection, unrelated overlays and one-frame placement. These checks do not measure speaker latency, sustained dual high-resolution decoding or GPU performance.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53059740054)

## Playback 05.20 project bins and timeline drops

In offscreen Qt on Linux, two disposable folders with a 31.32-second MOV and four MP4 files produced five references. Source opened the MOV through the probe worker. With source frames 30–59 marked, a simulated local-file drop at second 1 on V2 extended a six-second sequence to seven seconds. A simulated browser Shift-drop at that location overwrote without extending the sequence. Undo restored the previous version. A second editor loaded the saved timeline and all five references after the bin was renamed. Renaming the original test copy blocked placement.

A separate synthetic recording exercised search, duplicate imports, linked V2/A2 placement, refusal with A2 locked, audio-only overwrite and undo. The checks simulate drop events. Physical dragging from Windows Explorer, multi-monitor DPI behavior and large-bin rendering performance still need hands-on testing.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53065768906)

## Playback 05.21 visual browser and hover scrubbing

Offscreen Qt on Linux displayed five previews from a phone MOV and four MP4 renders. Skimming the MOV showed a later frame while Source and Program stayed on their edit frames. A simulated Shift-drop from the grid placed the marked range, and undo and save/reopen still worked.

The synthetic transport test requests the first and last thumbnail samples and verifies both player positions, marks and sequence data. It checks filtering, shared selection and worker shutdown on switching to List. A separate bin of 250 one-second WAV fixtures and an invalid MP4 initially requested four visible cards. The bad recording showed as unavailable. After scrolling, the preview cache contained 192 entries. This checks request scope and eviction. It does not establish a decoding speed for a large 4K shoot or physical high-DPI mouse behavior.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53067024281)

## Playback 05.22 ratings, metadata and smart bins

Offscreen Qt on Linux imported one MOV and four MP4s from two disposable folders. The metadata worker returned five records. The MOV reported Apple iPhone 16 Pro, H.264, 30000/1001 fps, 31.320 seconds and 48 kHz stereo. The four MP4 renders reported 30 fps without embedded camera names. Two recordings were marked as favorites. A custom filter created in the dialog requiring favorites, at least four stars and at least 20 seconds selected only the MOV. The rule, rating and favorite survived saving and reopening the project. A simulated Shift-drop from Grid, undo and reopen also passed.

An Unused bin went from four recordings to three after insertion and back to four after undo. A two-recording selection retained its batch rating when switching views. Making one disposable recording unavailable and refreshing metadata preserved its earlier facts and rating.

The synthetic transport check exercises a live bin losing its only member when the favorite flag clears. Database tests cover project separation, same-path replacement, rating bounds, unknown metadata, fractional rates, inclusive duration limits, duplicate filter names, edits and deletion. These checks do not establish metadata coverage across camera brands, variable-rate accuracy or throughput on large external drives.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53070433929)

## Playback 05.23 clip logging and Source markers

Offscreen Qt on Linux opened a 31.32-second MOV alongside four MP4 renders. Pressing M on Source frame 120 saved a named marker. The browser found the recording by a phrase in its marker note. A jump returned Source to four seconds and left Program at the start. The original edit was unchanged.

A separate run applied a shared green label and keywords to three recordings. Duplicate keyword spellings collapsed while the original clip notes, rating and favorite remained available. A smart bin combining Green, Dust and Has markers matched one recording. The marker editor moved the marker to frame 90. Canceling removal kept it. In a second editor, Save and jump reopened the recording and displayed Source frame 90 while Program remained on frame zero. Saving the removal emptied that smart bin.

Database tests cover stale writes and transaction rollback, stable marker IDs, project isolation and replacement files. These tests exercise the editor’s 30 fps grid. They do not validate native camera timecode, interchange exports or keyboard behavior on every Windows layout.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53075512022)

## Playback 05.24 subclips and stringout assembly

Offscreen Qt on Linux saved four named ranges from a phone MOV. Three checked ranges (60, 45 and 90 frames) extended a two-second timeline to 8.5 seconds. One undo restored the original edit. Inserting at second one split the existing material. Reopening retained the layer version and ordered checklist. Renaming a disposable fourth recording caused preflight to refuse the entire batch without changing the timeline.

Separate append and insert renders to 320 × 180 MP4 each decoded to 255 frames with a 48 kHz audio stream. At the first and last frames of all three takes, the largest mean absolute difference in any color channel was under 3.01 levels out of 255 compared with direct source positions through the same renderer. This checks take order and boundaries on this footage. It does not independently validate native camera timecode, audio sample accuracy or long-form 4K playback.

Model checks cover 90 consecutive single-frame selections, linked placement, undo and redo, locked tracks, mixed audio-only and silent-video takes, project isolation and stale list updates. The Qt transport test covers recalling marks, reordering, excluding a take, canceling verification and undoing an append.

[Windows desktop, production, regression and OpenGL checks](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/53211100222)
