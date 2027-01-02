<img src="berserk-studios.png" width="96" alt="Berserk Studios skull">

# Berserk Studios · Library Sorter

Version 05.24 · [Berserk Studios](BRANDING.md) Qt desktop for Windows.

A local Windows 11 desktop app for organizing documents, standalone media and creative projects. Prepare a weekly batch, review uncertain matches and approve the checked files. Individual files stay on their original local drive. Whole folders can be copied or moved to another drive. Recognized projects are copy-only. File analysis runs locally. First-time Qt setup downloads dependencies, and optional updates contact GitHub.

**Start with disposable files.** The included school and business names are examples. Review the [folder layout](folders.txt) before creating all 186 folders on each drive.

**For integrations** · [Berserk Storage API v1](docs/storage-api.md) provides local asset references, integrity checks and archive or restore previews. [Storage roadmap](ROADMAP.md)

## 04.00–05.24 · Qt desktop

**Already using Git?** Keep the current checkout. Close the app and tests, update from PowerShell below and run **Start.cmd**. On first use, approve downloading PySide6 Essentials 6.10.3 and its dependencies into a private virtual environment under `.venv`. Use 64-bit Python 3.10–3.14 with Tk, pip and venv. Decline to run Classic. **Classic.cmd** always starts the previous interface without Qt. Both interfaces use the same local data. Run one at a time.

| Milestone | Where to start |
|---|---|
| 04.00 · Desktop | The monochrome sidebar keeps the studio mark visible. Ctrl+0 opens home, Ctrl+1 through Ctrl+9 open the workspaces. |
| 04.01 · Storage | Choose **Scan all drives** for a metadata snapshot. Select a volume and drag to orbit, scroll to zoom, click a folder to descend, or click the center to go up. Each page shows up to 60 items. Sphere radius uses square-root scaling relative to the largest item on the page. Offline records stay searchable. |
| 04.02 · Command center | Check live capacity, staged sources, interrupted jobs and receipts. Open a drive from the map, or go to Reclaim for saved duplicate estimates. Capacity and indexed logical size measure different things. |
| 04.03 · Weekly | Set sources, pipelines and Copy or Move in Organize. **Build weekly plan** checks saved sources in one click. Review checked paths and approve separately. Events use named folders and capture days. Phone exports use months. Live Photo pairs must stay together. Recovery uses the same verified journal as Classic. |
| 04.04 · Installation | Use Git as below or the Windows installer. Automatic updates start off. Enable them from the command center to fetch and run new code from GitHub main on the next normal startup. |
| 04.05 · Native Qt tools | Select a source in **Organize** to edit subfolders or mappings. Specialist tools are now in their own workspaces. **Classic.cmd** remains available as a fallback. |
| 04.06 · Interface polish | Start with **Add your first folder**, **Build weekly plan** or **Continue preview** on the command center. The available action depends on your saved sources and current session. |
| 04.07 · Performance | The preview displays up to 200 rows at a time. Storage reports unchanged entries, and duplicate scans show grouping, rechecking and saving progress. |
| 04.08 · Persistent background operations | Start **Storage → Scan all drives** or **Duplicates → Compare indexed**. Browse the previous results while the scan runs. After a stop or restart, open **Command center → Resume scan**. |
| 04.09 · Scan scheduling | Open **Scan schedule** in the sidebar to set a daily or weekly inventory. Optional file comparisons reuse matching fingerprints. |
| 04.10 · Windows system tray | Choose **System tray → Hide in tray**. Right-click the studio skull in the Windows notification area for controls, or open **Start.cmd** again to restore the window. |
| 04.11 · Live filesystem monitoring | Choose **Smart Inbox → Start monitoring** for new and modified files in your weekly sources. Review changes before approving any copy or move. |
| 04.12 · Persistent Smart Inbox | Keep pending imports across restarts, group them by source or event, and review one filtered batch across pages. |
| 04.13 · Intelligent import recognition | Open **Import sessions** from a preview to inspect devices and shooting times, copy an event name or filter to a session. |
| 04.14 · Visual media browser | Choose **Media browser** from a preview. Browse filtered photos and video frames in capture order without changing any checks. |
| 04.15 · Visual culling and ratings | Pin a reference, rate shots and review rejected files before deciding whether to quarantine them. |
| 04.16 · Intelligent shoot organization | Create a verified, copy-only editing folder from an import session or the filtered media browser. |
| 04.17 · Custom production pipeline templates | Select a production layout or save a custom naming and folder pattern. |
| 04.18 · Camera and SD card import | Detect mounted cards, align camera clocks and verify incremental copies to one or two volumes. |
| 04.19 · Intelligent media catalog | Browse cached media offline, assign events and tags, and search across drives. |
| 04.20 · Visual similarity and smart stacking | Compare possible bursts, resized images and alternate exports using cached photo thumbnails. |
| 04.21 · Automated quality assessment | Inspect edge detail, directional softness and exposure estimates in each stack. |
| 04.22 · Full-resolution quality analysis | Inspect linked original pixels, local edge definition, RGB histograms and highlight clipping. |
| 04.23 · RAW photography | Compare a RAW rendering with a companion JPEG or a fixed default rendering. Adjust exposure, white balance and highlight reconstruction in memory. |
| 04.24 · Intelligent photo culling | Review capture bursts, compare a suggested keeper with alternatives and jump to close calls. |
| 04.25 · Face detection and eye focus | Compare portrait bursts, flag possible blinks and inspect corresponding eyes at 100%. |
| 04.26 · Professional contact sheets | Rate a shoot, compare any two frames and copy an explicit shortlist for editing. |
| 04.27 · Creative application integration | Check selected originals and nearby dependencies before dragging files to an editor or copying their paths. Save editor layouts for future shoots. |
| 04.28 · Intelligent video analysis | Browse estimated scenes, compare motion and exposure, find related footage and copy scene timings. |
| 04.29 · Cinematic footage browser | Skim video, compare two takes on one clock and save favorite segments without changing the source. |
| 04.30 · Audio intelligence and waveform analysis | Listen to either take, compare audio levels and jump to quiet sections and potential clipping. |
| 04.31 · Multi-camera audio synchronization | Match a second camera or external WAV to the reference video, audition the overlap and copy the timing for an editor. |
| 04.32 · Multi-camera production timeline | Group up to eight recordings by shared audio and preview camera angles and WAV tracks on a common timeline. |
| 04.33 · Persistent production projects | Save named revisions with track labels, sync groups, timing, waveforms, favorites and the current viewing position. |
| 04.34 · Professional NLE timeline export | Export a synchronized group as editable stacked tracks in legacy XML or FCPXML with favorite markers. |
| 04.35 · Intelligent proxy generation | Generate verified ProRes Proxy MOVs for the browser or active production group, compare against originals and reuse existing copies. |
| 04.36 · Intelligent media cache manager | Review proxy storage across drives, protect active projects and reclaim verified generated files after explicit approval. |
| 04.37 · Production archival & consolidation | Package a revision and its originals, verify it offline and restore a new working copy. |
| 04.38 · Production integrity & missing media recovery | Check recording hashes, search indexed copies and save verified links in a new revision. |
| 04.39 · Production backup intelligence & redundancy | Track verified archive locations, check disk coverage and copy a complete package to another drive. |
| 04.40 · Unified production management dashboard | Search revisions, inspect media and proxy links, review backup gaps and open the relevant tools. |
| 04.41 · Full production workflow audit & stress testing | Rehearse a shoot from camera import through offline recovery. Check the entire staged archive before publication. |
| 04.42 · Real-world production testing | Rehearse a shoot with selected MOV or MP4 files. Use a readable mix when an unsupported audio track precedes it. |
| 04.43 · Hardware acceleration & performance | Try hardware video decoding in footage review, multicam and proxy creation. Compare with CPU on your own system. |
| 04.44 · Adaptive performance manager | Adjust background drive scans, duplicate comparison and proxy generation while editing. |
| 04.45 · Intelligent workload scheduling | Wait for Windows inactivity and spare capacity, pause on input and resume automatically. |
| 04.46 · Persistent workload queue | Save and reorder jobs in Operations. Resume interrupted work after reopening the app. |
| 04.47 · Visual Operations Command Center | Monitor live system load, disk throughput, measured phase progress and queue attempts. |
| 04.48 · Intelligent workflow automation | Review once to organize camera media, verify primary and backup copies and prepare editing proxies. |
| 04.49 · Automatic camera & drive detection | Open **Devices** to review mounted cards, estimate new media and remember settings by volume. |
| 04.50 · Intelligent Ingest Command Center | Open **Ingest center** from Command center or Organize to plan a multi-camera shoot, check each destination and follow verification. |
| 04.51 · Intelligent media offloading and card readiness | Use **Ingest center → Check cards** after copying. Review coverage across all card folders and inspect the evidence for each file. |
| 04.52 · Intelligent Backup Repair | From **Check cards**, preview missing copies, review space per volume and restore approved files from the original card. |
| 04.53 · Persistent Media Identity & Global Deduplication | **Ingest center → Media identity** compares incoming media by content and offers optional skips for verified standalone files. |
| 04.54 · Unified Media Asset Library | Open **Asset library** from Command center or Archives to search media, inspect saved revisions and verify copies. |
| 04.55 · Intelligent Media Search & Smart Collections | Combine metadata filters, exclude matches and save reusable searches in **Asset library**. |
| 04.56 · Visual Media Intelligence & Automatic Tagging | Run local recognition on cached previews and search or hide the suggestions. |
| 04.57 · Multi-Frame Video Intelligence & Scene Recognition | Open a video in **Asset library** to scan multiple frames, find scene tags and review timestamps offline. |
| 04.58 · Semantic Video Search & Natural Language Retrieval | Describe a shot in **Find footage** and open its closest sampled frames across scanned videos. |
| 04.59 · Intelligent Batch Media Indexing | Index a video folder in the background, reuse completed scene scans and resume on the original drive. |
| 04.60 · Intelligent Media Indexing Dashboard | Check search coverage by drive and follow the active batch from any workspace. |
| 04.61 · Intelligent Background Indexing | Watch a video folder for new and changed clips while the PC is idle. |
| 04.62 · Multi-Folder Background Indexing | Give each watched folder its own priority, interval and pause control. |
| 04.63 · Real-Time File System Monitoring | Queue stable video arrivals from Windows notifications between scheduled scans. |
| 04.64 · Intelligent Media Ingest Automation | Group watched videos by shoot, time and camera, then review a scoped copy plan. |
| 04.65 · Cross-Camera Shoot Intelligence | Compare recorded intervals across cameras and review one verified ingest plan. |
| 04.66 · Intelligent Camera Clock Calibration | Estimate a clock correction from shared sound and review it before ingest. |
| 04.67 · Intelligent Camera Clock Drift Compensation | Review how the time difference changes and apply a correction to each clip start within one shoot. |
| 04.68 · Intelligent Multi-Camera Timeline Alignment | Arrange checked groups on one timeline and inspect gaps and overlapping angles before ingest. |
| 04.69 · Intelligent Camera Angle Selection | Compare picture and audio samples, override camera suggestions and export local angle decisions. |
| 04.70 · Intelligent Rough Cut Assembly | Build a sequential cut from angle decisions, review continuity and export trimmed XML or FCPXML. |
| 04.71 · Persistent Rough Cut Projects | Save unfinished cuts, continue offline and restore earlier revisions without losing newer edits. |
| 04.72 · Rough Cut Playback & Visual Preview | Watch the assembly, jump between shots and listen to the selected camera before export. |
| 04.73 · Continuous Master Audio & Audio Mixing | Keep one WAV running through camera changes, save its alignment and export a stereo mix. |
| 04.74 · Intelligent Master Audio Synchronization | Match camera sound to an external WAV and review a proposed offset and linear clock correction. |
| 04.75 · Audio Enhancement & Dialogue Processing | Reduce rumble and steady noise, level the master and compare it with the original mix. |
| 04.76 · Speech Recognition & Automatic Transcription | Search a local transcript, jump to dialogue and export timestamped SRT or WebVTT captions. |
| 04.77 · Persistent Transcript Library & Dialogue Search | Find dialogue across saved cuts, label speakers and restore earlier captions offline. |
| 04.78 · Intelligent Speaker Diarization & Voice Profiles | Group lines by voice, review speaker labels and optionally save local voice profiles. |
| 04.79 · Intelligent Dialogue-Based Editing | Select spoken lines, reorder them and preview or export a separate sequence. |
| 04.80 · Intelligent Silence & Filler Word Removal | Compare quiet gaps, fillers and repeated speech before cutting checked intervals from a saved rough cut. |
| 04.81 · Intelligent Jump Cut Smoothing & Audio Crossfades | Compare joins, smooth audio and optionally cover a jump with a synchronized second camera. |
| 04.82 · Intelligent B-Roll Selection & Automatic Placement | Match dialogue to indexed shots and place approved inserts over the original soundtrack. |
| 04.83 · Intelligent Story Assembly & Narrative Sequencing | Draft a sequence from a saved transcript. Review grouped questions, demonstrations and results before using the draft. |
| 04.84 · Intelligent Short-Form Content Generation | Find distinct excerpts, save multiple drafts and export a vertical MP4 with the reviewed audio mix. |
| 04.85 · Intelligent Subject Tracking & Automatic Vertical Reframing | Follow a face or moving subject in a 9:16 crop and review uncertain framing before export. |
| 04.86 · Intelligent Dynamic Captions & Automated Subtitle Styling | Preview timed monochrome subtitles, highlight the current word or show one word at a time. Burn the selected style into a vertical MP4. |
| 04.87 · Intelligent Short-Form Pacing & Audience Retention Optimization | Compare a short with a tighter revision and decide which dialogue to keep. |
| 04.88 · Intelligent Hook Generation & Alternative Opening Variants | Compare up to five alternate openings from the selected draft and save separate versions. |
| 04.89 · Intelligent Short-Form Batch Production & Multi-Platform Export | Render checked shorts and alternate openings for multiple destinations. Share matching videos and review the delivery receipt. |
| 04.90 · Intelligent Content Calendar & Automated Publishing Preparation | Plan two shorts per day and prepare a local posting checklist and calendar for reviewed clips. |
| 04.91 · Intelligent Title, Description & Hashtag Generation | Draft and review post copy from a selected short’s caption file, working title and production notes. |
| 04.92 · Intelligent Thumbnail Generation & Automatic Cover Frame Selection | Compare frames from a delivered video and attach a portrait or square JPEG to the matching publishing rows. |
| 04.93 · Intelligent Brand Kit & Reusable Content Templates | Save shared defaults for JPEG covers, burned captions and publishing drafts. |
| 04.94 · Intelligent Watermarking & Automated Brand Overlays | Preview a logo, studio name or both and apply them to individual and batch portrait MP4s. |
| 04.95 · Intelligent Intro, Outro & Animated Brand Sequences | Preview silent title cards, reserve room for them and align audio and subtitles with the edit. |
| 04.96 · Intelligent Music Integration & Automatic Beat Synchronization | Compare music beats with shot starts, adjust gain and lower music during dialogue. |
| 04.97 · Intelligent Beat-Driven Video Editing & Dynamic Montage Generation | Cut picture to the music grid, compare three takes and restore the original picture at any time. |
| 04.98 · Intelligent Cinematic Transitions & Automated Visual Effects | Preview transitions, adjust the look and apply effects to portrait exports. |
| 04.99 · Intelligent Color Correction & Cinematic Color Grading | Correct from a reference frame, compare before and after, and reuse fixed grades across short exports. |
| 05.00 · Unified Cinematic Production Studio | Browse revision timelines, jump to spoken lines and launch shorts from a matched transcript. |
| 05.01 · Integrated Cinematic Timeline & Visual Editing Workspace | Switch camera ranges, monitor the cut, inspect mix peaks and save a revision in one window. |
| 05.02 · Professional Nonlinear Editing Engine | Split, move, trim and ripple-delete linked picture and sound. Save separate sequence versions and export XML and WAV. |
| 05.03 · Professional Multi-Track Timeline & Layer-Based Editing | Composite V1–V4, mix A1–A8, and render the selected layer version to MP4. |
| 05.04 · Real-Time Playback Engine & Hardware-Accelerated Compositing | Play the layered timeline in the editor with optional audio, OpenGL blending and adaptive preview resolution. |
| 05.05 · Real-World Playback Benchmark & Performance Audit | Measure painted frames and stalls on a chosen section of your timeline. Save a local JSON report. |
| Playback 05.06 · Adaptive Playback Optimization & Intelligent Frame Caching | Respond to paint stalls and keep nearby frames ready within the preview cache budget. |
| Playback 05.07 · GPU-Accelerated Video Decoding & Zero-Copy Frame Transfer | Share preview frames with Qt and optionally test NVIDIA mapped output with **Playback-CUDA.cmd**. |
| Playback 05.08 · Native GPU Texture Sharing & Hardware Validation | Run **Playback-Textures.cmd** to check the actual NVDEC → CUDA → OpenGL path before using it in Tracks. |
| Playback 05.09 · GPU Diagnostics & Automatic Hardware Configuration | Run **Playback-Auto.cmd** or open **Performance → GPU diagnostics** to test and select a playback path. |
| Playback 05.10 · Intelligent Hardware Benchmarking & Performance-Based Configuration | Compare verified Tracks playback paths on this computer and apply the measured winner to new editors. |
| Playback 05.11 · Full Product Audit & Real-World Production Testing | Run **Product-Audit.cmd** for three automated suites and an optional rehearsal using restored media. |
| Playback 05.12 · Adaptive Playback & Multi-Layer Performance Optimization | Leave Tracks on Auto for layered edits. The player buffers overlapping frames and adjusts quality under load. |
| Playback 05.13 · Audio-Video Synchronization & Playback Stability | Enable **Audio** in Tracks and use Play to watch the audio clock and peak video lag. |
| Playback 05.14 · Intelligent Scrubbing & Frame-Accurate Timeline Navigation | Drag the ruler in **Tracks** to preview a cut. Use J, K and L to search in either direction. |
| Playback 05.15 · Interactive Timeline Zoom, Magnetic Snapping & Precision Trimming | In **Tracks**, zoom into a cut, align it with another track and adjust the first or last frame. |
| Playback 05.16 · Ripple Editing, Rolling Edits, Slip & Slide Tools | Choose a tool beside **Add media** in Tracks. Drag a clip or nudge the edit by one frame. |
| Playback 05.17 · Visual Timeline Thumbnails, Audio Waveforms & Filmstrip Rendering | **Previews** in Tracks shows the source pictures and audio peaks inside each clip. |
| Playback 05.18 · Professional Timeline Workspace, Resizable Tracks & Detachable Panels | In **Tracks**, use **Workspace** for layouts, drag lane dividers and detach the timeline or inspector. |
| Playback 05.19 · Source Monitor, Program Monitor & Three-Point Editing | **Open source** in Tracks, mark a range, then insert or overwrite at the Program playhead. |
| Playback 05.20 · Media Bins, Project Browser & Drag-and-Drop Editing | Browse shoot recordings, make local bins and drop a marked take onto a track. |
| Playback 05.21 · Visual Media Browser, Thumbnail Grids & Hover Scrubbing | Skim visible takes silently, then open or drag the one you want. |
| Playback 05.22 · Media Metadata, Clip Ratings, Favorites & Smart Bins | Rate takes, read recording details and save live project filters. |
| Playback 05.23 · Clip Logging, Color Labels, Keywords & Markers | Log takes, batch tag selections and return to named moments in Source. |
| Playback 05.24 · Subclips, Selects & Stringout Assembly | Turn Source marks into named takes and assemble the checked ranges in one edit. |

### Playback 05.24

Open **Production studio → Sequence editor → Tracks**. A subclip is a named range in an original recording. A stringout places the checked ranges back to back in your current timeline.

1. Open a recording in **Source**. Use **I** and **O** to mark the first and last frames you want. Both are included. Choose **+ Subclip**, name the take and repeat for other moments or recordings. The default range is the entire recording.
2. In **Selects**, check the takes to include. Highlight a row and use **Up** or **Down** to arrange the order. The summary counts checked takes and frames. Timecode is hours, minutes, seconds and frames on the editor’s 30 fps grid. For example, 00:00:06:15 means 6.5 seconds.
3. Double-click a row to load its original and restore the saved marks. To revise the range, adjust the marks and choose **Manage → Replace from Source marks** on that row. Manage also offers rename, remove, check all, clear checks and reload.
4. Choose destination tracks. Each recording contributes its enabled streams. Video with sound creates a linked pair when both tracks are enabled. Use Video off or Audio off for a single stream. Assembly stops if any checked take has no enabled stream.
5. Choose **Append** to begin at the first program frame at or beyond the sequence end. Choose **Insert here** to split at the Program playhead and shift later material across tracks. Click **Assemble**. The editor checks the original recordings first. A canceled check, changed source, missing recording or affected locked track leaves the timeline unchanged.
6. Review Program. **Undo** reverses the entire placement. **Save layers** keeps the new timeline version.

Each project has one local Selects list in `media-bins.sqlite3`. Changes to subclips, their order and their checks save immediately and independently of timeline undo. Existing placements keep their names and ranges after a subclip changes or is removed. If another window saved changes first, choose **Manage → Reload selects**. Keep the originals available for playback, assembly and export. No media is duplicated when saving a subclip.

### Playback 05.23

Open **Production studio → Sequence editor → Tracks → Project media**. Select a recording and choose **Log**. Pick a color, enter comma-separated keywords and write production notes. **Save** keeps these in the local project database. **Cancel** discards the draft, including pending marker removals. Select several recordings to add keywords together and optionally set or clear a shared label. Batch logging preserves individual notes, markers and existing keywords. To remove keywords, edit one recording.

Double-click a recording to load Source. Use the following controls while Source is open.

| Control | Result |
| --- | --- |
| **M** or **+ Marker** | Pause at the current Source frame. Name the marker, optionally add a note or change its frame, and save. |
| **Shift+M** | Jump to the next marked Source frame. |
| **Ctrl+Shift+M** | Jump to the previous marked Source frame. |
| **Log** in Source | View the active recording’s markers in time order. Add, edit or remove them, then save. |
| **Save and jump** or double-click a marker | Save the log and open the marked frame in Source. The original recording must be available for the jump. |

Marker positions count from zero on the editor’s 30 fps Source grid. For example, frame 120 is four seconds in, even on a 29.97 fps recording. The time column displays milliseconds. Marks belong to the full recording across bins and edits. Navigating the active source leaves In and Out intact. Loading a different source follows the usual full-range behavior. Logging leaves Program and the edit history unchanged. A log can be edited offline, but adding or repositioning markers requires that recording in Source.

**Search clips and logs** matches paths, label names, keywords, production notes, marker names and marker notes within the current bin. **+ Smart bin** can require a specific label, a whole keyword or at least one marker alongside existing rating and media filters. For example, combine Green, the keyword Ranger and Has markers to collect reviewed shots with named moments. Grid shows the label stripe and marker count. List includes text columns for labels, keywords, marker counts and notes.

Logs use the same project and stamped recording identity as ratings. Replacement files with a new stamp start with an empty log. If another window saved a conflicting edit, refresh bins before editing again. Saving logs writes only local project data and does not embed metadata into recordings or exported videos.

### Playback 05.22

Open **Production studio → Sequence editor → Tracks → Project media**.

1. Select one or more recordings in Grid or List. Set one to five stars, choose **Unrated** to clear, or use **+ Fav**. Clicking **✓ Fav** clears the flag when all selected clips are favorites. With a mixed selection, the first click favorites all of them.
2. Select one recording and choose **Details** to read its technical information. For a shoot, choose **Manage → Read missing project metadata**. This checks the entire open project, including clips outside the current bin. Cancel before completion to discard the pending scan. The status line reports unreadable recordings. Reconnect a drive and use **Manage → Refresh selected metadata** to retry. Earlier facts remain available on a failed refresh.
3. Open the bin selector for **Favorites**, **Top picks** (four or five stars), **Unrated** or **Unused**. Choose **+ Smart bin** to save your own filter. Every condition must match. For example, set Favorites only, Video, minimum four stars and Timeline = Unused to see strong takes still available for your edit. Inserting one removes it from this view. Undo brings it back.
4. Choose a custom smart bin and open **Manage** to edit or delete its filter. Use a regular bin to curate a fixed selection. Importing while viewing a smart bin puts references in Imports. The smart bin displays only matching recordings.

Technical filters use the cached media type, camera, codec, encoded width and height, fps and duration. Read missing metadata before relying on them. Camera and codec use case-insensitive substring matching. Camera comes from embedded make/model when present, with the project camera label as fallback. Unknown fields cannot satisfy a filter requiring that value. Frame rate is the decoder’s reported or estimated rate rounded to three decimal places for filtering. Duration comparisons include both endpoints. Width and height precede display rotation. Details includes the exact reported frame-rate fraction, rotation, audio and available creation tag. A creation tag may reflect a transcode.

Decisions, saved rules and cached facts live in the local project database alongside manual bins. They save independently of timeline undo. A recording shares its rating across bins in one project. Ratings use the volume, relative path and saved file stamp. A replacement with a different stamp starts unrated. Smart bins evaluate the recordings currently in the project and never copy, move or write the original media.

### Playback 05.21

Open **Production studio → Sequence editor → Tracks → Project media**. The browser opens in Grid view. Detach the panel or make it wider to see more takes side by side.

- Move left to right across a video thumbnail to skim the recording silently. The white line and elapsed time follow the returned preview. Leave the tile to restore its poster frame, sampled one fifth of the way in. **Used** identifies recordings in the current edit. WAV tiles show **Audio** and duration.
- Click **List** for filenames, folders and sortable columns. Click **Grid** to return. Both views share the active bin, selection and search.
- Double-click to open Source or drag a single tile to the timeline. Hovering leaves both playheads, marks and the timeline unchanged. Use Source to set precise In and Out points. A drop uses the active recording’s marks or the full recording, regardless of hover position.

Previews sample 101 positions across each clip. A local background process decodes one request at a time and defers new requests during playback. Long, heavily compressed recordings can take time to seek. The in-memory cache keeps up to 192 results, including unavailable recordings. Choose **Manage → Refresh bins** after reconnecting a drive to clear cached previews. Opening or placing a clip still verifies the original file.

### Playback 05.20

Open **Production studio → Sequence editor → Tracks → Project media** beside Inspector. Detach the panel to keep it on a second screen.

1. **Browse the shoot.** All project media includes unused camera takes, the base and current edit, and your saved bins. Search by filename or folder, sort by column or hover to see the volume and relative path. Used indicates whether that path appears in the current edit.
2. **Build bins.** Choose **Manage → New bin** or select several rows and use **Manage → Add selection to**. Add files or a folder recursively through Manage, or drop local files and folders onto the browser. Imports from All project media go into a bin called Imports. Other imports go into the selected bin. Supported extensions are MOV, MP4, MKV, AVI and WAV. Stream availability is checked on opening. Cancel the scan to leave the bin unchanged.
3. **Preview.** Double-click a take. Use **I** and **O** in Source to mark the first and last included frames. Dragging that recording uses those marks. Opening a different take starts with its full duration. Clear the marks to use the full recording again.
4. **Edit.** Drag one row or one local file onto a timeline lane. The guide shows the edit, track and time on the 30 fps program grid. Drop to insert and shift later material across tracks. Hold **Shift** to overwrite the target range. Dropping on V2 also targets A2 if audio is present. Dropping on A2 takes audio alone. Use the Source buttons for video alone or custom track pairs. Locked tracks and incompatible streams can block an edit.
5. **Undo** reverses a placement. **Save layers** keeps a new timeline version. Bin changes save immediately in the local reports directory in `media-bins.sqlite3`, shared across versions of this project. Removing a reference or deleting a bin leaves media and existing edits intact.

The browser stores references. Keep originals connected and in place. It checks the saved volume, folder identity and file stamp on use. A renamed, replaced or unavailable file may need to be restored or imported again. Importing a replacement does not relink existing edits. Large folders can take time to display, so choose individual shoot folders.

### Playback 05.19

Open **Production studio → Sequence editor → Tracks → Open source**. Choose a local MP4, MOV, MKV, AVI or WAV recording. Source appears on the left. Program shows the edited timeline on the right. Detach the inspector for larger monitors.

1. Use the Source slider, Play and frame buttons to find the first picture you want. Press **I** or click **Mark In**.
2. Find the last picture you want and press **O** or click **Mark Out**. Both marked frames are included. The white bar below the slider shows the selection. **Shift+I** and **Shift+O** return to the two marks. **Clear** selects the full recording.
3. Scrub the timeline ruler or step the Program playhead to the destination. Select the video and audio tracks beside **Insert**. Choose **Video off** or **Audio off** to place a single stream. The Audio checkbox controls listening only.
4. Pick the edit below. Check Program, then choose **Save layers** to keep a local version. **Undo** reverses the whole placement.

| Edit | What happens at the Program playhead |
| --- | --- |
| Insert | Splits clips crossing that point and shifts subsequent material on every track, including muted lanes, to make room. The timeline grows by the marked range. |
| Overwrite | Replaces only the chosen lanes over the marked interval. Other tracks and later clips keep their positions. A range extending past the end lengthens the timeline. |

Targeting both streams creates a linked pair. Overwrite stops if the selected destinations would remove only one side of an existing link. Target both partners or deliberately unlink first. Locked tracks block edits that would change them. The editor checks the source file and folder identity again before placement.

Source and Program keep separate playheads. Starting one player pauses the other. **Space**, **J/K/L** and the arrow keys still operate Program. Marks use the 30 fps editing grid and saved cuts use whole milliseconds. Source marks last until you clear them, load another recording or close Source. Closing Source releases its worker and leaves completed edits intact. Inserted clips reference their original recordings, so keep those files available.

### Playback 05.18

Open **Production studio → Sequence editor → Tracks**. For a dialogue pass, choose **Workspace → Audio** and drag the short line under A1 to enlarge its waveform. For a picture review, choose **Picture** to give the monitor more space. **Balanced** returns both panels to their default positions and removes custom track heights.

| Task | How |
| --- | --- |
| Resize the workspace | Drag the vertical divider between the monitor and inspector, or the horizontal divider above the timeline. |
| Resize one track | With **Previews** checked, drag the lower edge of its name area. Heights range from 21 to 200 logical pixels. Double-click that edge to restore the default for that lane. |
| See more tracks | Scroll over the track names or drag the vertical scrollbar. Turning off **Previews** temporarily makes every track compact. Turn it back on to recover the custom heights. |
| Use a second screen | Choose **Detach** in the inspector or timeline. Move the window to the other screen. Choose **Dock** or close that window to return it. The monitor and playback controls stay in the main editor. |
| Recover a missing window | Use the corresponding toggle in **Workspace** or choose **Reset workspace** to bring both panels back and restore Balanced. |

Filmstrips adjust their sampling to the lane height. Thumbnails keep their proportions and may crop at the edges. Below 36 pixels a lane shows only its label and edit grips. Use the main monitor to judge framing.

Closing Tracks stores the docked divider proportions and lane heights locally in `tracks-layout.ini` in the application data directory. These preferences apply across projects. Panels reopen docked so that a disconnected monitor cannot strand controls. Choosing a preset replaces custom sizes. Layout changes leave the layer version and undo history alone. Use **Save layers** for edits to the actual sequence.

### Playback 05.17

Open **Production studio → Sequence editor → Tracks**. **Previews** starts enabled. Occupied lanes expand for pictures and waveforms. Use the wheel over the time area to zoom into a detail. Shift + wheel pans. When more lanes are available, scroll over their names or use the vertical scrollbar. Uncheck **Previews** to return to compact rows and stop the preview worker.

- **Video.** Each thumbnail samples the middle of its visible time slice from the original recording, including orientation and source trim. Effects, transforms and other video layers appear in the main monitor. Check the monitor and step with the arrows for the exact cut frame.
- **Audio.** The waveform shows the larger absolute peak of the two channels on a fixed logarithmic scale from −72 dBFS to full scale. Clip gain and master audio mapping apply. Each lane shows its own signal before summing with other lanes. Muted or excluded lanes dim. A **Sampled** label means a column spans more than 15 seconds and shows only a central 15-second sample. Zoom in before ruling out a quiet sound or transient.
- **Editing.** Slip changes the source range inside the same slot. Trims, rolls and slides update the affected time slices. Zoom in for clips narrower than eight pixels. The preview controls never write to the source media or change export settings.

A separate local process reads visible clips after the view settles. New decode jobs wait during playback, benchmarking and scrubbing. A running job can finish. Dark strips indicate pending previews. **Unavailable** or a dash indicates a failed decode. Check the recording and drive, then toggle Previews off and back on to retry. This also clears cached pictures and peaks. Existing previews are a guide and cannot establish that a drive is still connected.

### Playback 05.16

Open **Production studio → Sequence editor → Tracks**. Select a clip, then open **Move / trim** in the bottom bar. Use the edit buttons **−1 frame** and **+1 frame** to change the cut. The separate **−1f** and **+1f** transport buttons only move the playhead.

| Tool | What happens when you drag right |
| --- | --- |
| Ripple | Drag the out edge to extend the clip and shift later clips on every track later. Drag the in edge to skip more source material, keep the clip anchored and bring later clips forward. Sequence length changes. |
| Roll | Move a shared cut later, extending the left clip and shortening the right. The pair keeps its outer boundaries. |
| Slip | Use later source frames inside the same timeline slot. Other clips stay in place. |
| Slide | Move the selected clip later with its source frames intact. Its left neighbor grows and its right neighbor shrinks. |
| Move / trim | Return to ordinary moves and trims that leave other clips where they are. |

For Ripple or Roll, drag the edge directly or choose **In** or **Out** before dragging the body or nudging. **Trim in** and **Trim out** apply the selected edge tool at the playhead. For Slip and Slide use the clip body. The readout above the tracks previews the proposed timing. Hold Shift to bypass magnetic snapping. A rejected edit leaves the previous version intact.

**Ripple delete** removes the selected clip and any linked partner from the edit and closes that time range across all tracks. A clip crossing the ripple range can block the operation. Inspect that layer and split or move it first. Locked tracks are protected. Roll and Slide require touching neighbors on each affected lane and compatible links. Linked audio follows picture, including its master recording offset.

**Try it safely.** Split a six-second shot at two and four seconds. Select the middle section, choose Slide and click **+1 frame**. Its neighbors should adjust while the total remains six seconds. Undo, choose Ripple and shorten the Out edge. The last shot should come forward. **Undo** and **Redo** each cover the complete operation. **Save layers** writes a local layer version. The source sequence and recordings stay intact.

Edits can only expose known source material. New splits retain both sides of the original available range. New imports use the measured recording length. A fresh layer timeline can also recover material trimmed within the original shot in Sequence editor. Older layer versions retain their saved limits. Where media runs out, shorten a clip first to create room. See [validation notes](PLAYBACK-AUDIT.md).

### Playback 05.15

Open **Production studio → Sequence editor → Tracks**. To line up a camera angle with the start of a second shot, point at the cut and roll the mouse wheel. Drag the first clip’s edge until the vertical guide and **SNAP** appear. Check the proposed start, end and length above the tracks before releasing. Undo reverses the entire edit, including linked audio.

| Goal | Control |
| --- | --- |
| See more detail | Wheel over the time area to zoom around the pointer. **+** and **−** zoom around the playhead when visible. The smallest window is 200 ms or the whole sequence if shorter. |
| Navigate | Shift + wheel or drag the scrollbar. **Fit** shows the entire sequence. Zoom and pan are temporary view settings. |
| Move a clip | Drag its center. Either edge can snap within eight screen pixels of the playhead, sequence limits or another clip boundary. The linked partner is excluded from snap targets. |
| Trim by dragging | Drag the left or right grip. Zoom in if the clip is narrower than 16 pixels. Hold Shift to bypass magnets for one drag, or uncheck **Snap**. Free trims use the 30 fps frame grid within the permitted range. A magnetic target may be an exact millisecond between frames. |
| Choose the first or last frame | Select the clip, scrub the ruler and step with Left or Right. **Trim in** starts at that frame. **Trim out** keeps that frame and cuts at the following boundary. |

Trims leave gaps and keep other clips in place. A clip must retain at least 34 ms. Drag an edge outward to restore material previously trimmed from that side in Tracks. The original placed range limits restoration, including for older saved versions. In 05.15 a split created hard inner boundaries. From 05.16, new splits retain available source material on both sides.

Linked picture and audio trim together, including any master audio offset. A locked partner, collision or invalid range blocks the edit. Use **Save layers** to retain the edit and restoration limits in a local version. Source recordings stay untouched. See [validation notes](PLAYBACK-AUDIT.md).

### Playback 05.14

Open **Production studio → Sequence editor → Tracks**. Drag the ruler above V4 or the slider below the viewer. The thumbnail shows the frame number of the picture it has decoded. On a slow seek that picture can trail the pointer. Release to settle on the target, then check the frame number under the viewer. Dragging a clip inside a track still moves the edit.

| Control | Action |
| --- | --- |
| J or L | Search backward or forward at 1×. Repeat the same key for 2× and 4×. Switching direction restarts at 1×. |
| K | Stop at the playhead. |
| Left or Right | Step one timeline frame, including across cuts. |
| Home or End | Go to the first or last frame. |
| Space | Stop searching or toggle normal playback. Enable Audio for normal playback with sound. |

Scrubbing and J/L playback are silent. Auto temporarily uses 270p for navigation and returns to the prior preview level when you stop. A fixed quality stays fixed. During a drag, only the latest target is requested after pending work finishes. After release the cache favors the direction you traveled. Reverse search can skip intermediate pictures when decoding is slow. Use the arrows for precision.

Frame 1 starts at zero. The sequence uses a **30 fps** grid even with variable-rate footage. The time display rounds each frame start up to a whole millisecond within the sequence. On a long sequence one screen pixel can span several frames. Navigation leaves source files, clip positions and export settings unchanged. See [playback tests](PLAYBACK-AUDIT.md).

### Playback 05.13

In **Production studio → Sequence editor → Tracks**, enable **Audio** before pressing **Play**. Choose a section with an obvious sound and picture cue such as a clap. Watch it at the start, after several cuts and near the end. Pause and resume, then scrub backward and play again. Scrubbing pauses playback. Use the arrow keys to step along the 30 fps grid. The **Benchmark** button continues to measure video only.

**Peak video lag** shows the largest difference in frames between the latest reported audio position and the last distinct Qt paint sampled by Tracks. A one-frame gap can occur during normal scheduling. A brief stall can raise the peak for the rest of that play session. This figure measures software timing and cannot measure speaker, Bluetooth or monitor latency. Compare the actual sound and picture together. Restart playback to reset the peak.

Tracks takes its playhead from cumulative stereo samples acknowledged at the next output callback. Empty device padding during starvation does not count as media. If updates arrive together, the player uses the newest valid position, ignores backward movement within that session and preserves clipping warnings. Pause retains the reported millisecond position. Scrubbing or editing retires the previous audio worker. The end signal follows a short drain interval and device closure.

If the clock stops, check the selected output device, reconnect media and press Play. The worker checks for five seconds without progress. Tracks also allows 30 seconds to start and six seconds between advancing reports before stopping an unresponsive worker. Audio errors stop playback so the video cannot continue on a separate clock. The changes affect preview only. See [05.13 tests and limitations](PLAYBACK-AUDIT.md#playback-0513-audio-clock).

### Playback 05.12

Choose **Production studio → Sequence editor → Tracks → Auto**. Start in a section with two or more visible layers. The status line shows the resolution of the picture actually on screen. A brief delay before the first frame lets the player queue two to four upcoming frames, limited by the timeline and cache. This also applies to fixed-quality playback and timing trials. Single-layer starts and native texture sharing skip the extra buffer.

Auto can respond to a stall after 350 ms in a sampling window. Two missed paints or a gap of at least 100 ms trigger a step down. When two or more layers average at least 30 ms to decode and transfer, one missed paint or a 75 ms gap is enough. Sustained delivery below 27 fps still triggers a step down at the regular one-second check. The player displays frames already queued at the old resolution while it requests new ones at the new size.

Four consecutive clean samples allow a step up. Each needs at least 29 fps, no missing paints and gaps under 60 ms. With overlapping layers, measured decode and transfer time must also be under 20 ms. If you prefer a consistent resolution, select **540p**, **360p** or **270p**.

**Benchmark** holds its quality fixed, including 540p when Auto is selected. Compare first paint and missed frames separately. Use normal Play to observe adaptive changes. The MP4 export remains 1080p30. See [05.12 measurements](PLAYBACK-AUDIT.md#playback-0512-adaptive-layers).

### Playback 05.11

**Run everything.** Close Library Sorter including the system tray instance. Run **Product-Audit.cmd** in the checkout. It uses the private Qt environment and saves separate reports for storage, desktop and production under Open reports. Allow several minutes and at least 2 GiB free for the automated suites. The suites overlap. Read each summary separately. A skipped test leaves that suite incomplete. If a module is missing, check the missing import in the report and install the corresponding optional media tools in Library Sorter before retrying.

**Test a shoot.** After all three suites pass, the launcher offers a file picker for a disposable rehearsal. You can also run **Production-Pilot.cmd** directly. Choose two to eight trusted local MOV or MP4 files including at least two clips 100 ms or longer. Include a clip with camera audio to exercise mixing. See [space requirements and stages](#rehearse-a-shoot-with-your-own-clips). No user clips enter CI.

**Read the evidence.** The three suites use disposable fixtures. Only a passing pilot report confirms the selected media completed the rehearsal. A passed pilot leaves the originals in place and removes the temporary project, archive and render. It cannot replace an independent verified backup. Review reports for local paths before sharing. See [05.11 results and open issues](PLAYBACK-AUDIT.md#playback-0511-product-audit).

### Playback 05.10

1. Close Library Sorter and run `Playback-Auto.cmd` for one session. For a comparison without enabling automatic mode, start normally and select **Performance → GPU diagnostics → Run checks**.
2. Keep the sample visible and close other heavy workloads. After the compatibility checks, each candidate runs three two-second trials plus setup. A fully equipped machine can test six candidates. **Cancel checks** discards the partial comparison. Closing the dialog leaves the checks running.
3. The highest-ranked profile appears first. **Recommended** is the measured choice. **Next editor** shows what will actually be used. Select **Use automatic** to remember the preference. Each automatic startup measures again. Open a new Tracks editor after the results appear. **Use standard** turns the preference off.
4. Choose **Save report…** for individual trials, observed backends, summary metrics, ranking and driver information. Use **Tracks → Benchmark** on your own footage at a fixed quality to verify the choice. A moving test pattern cannot represent every codec, resolution or effect.

On Windows the test creates a disposable folder under your user profile. It decodes a temporary 1080p H.264 pattern twice on overlapping tracks, with a scaled, partly transparent second layer. Preview is fixed at 540p and 30 fps. CPU with software drawing is the reference. If OpenGL passes, CPU with OpenGL is also tested. Passing CUDA, Direct3D 11 and mapped decoders use OpenGL when available and software drawing otherwise. Native textures require OpenGL. The sample uses the Tracks cache, decoder and viewer. It does not read project footage or change export settings.

Each ranked profile must complete all three trials with the requested decoder, compositor and transfer family. Shared memory and pipe delivery are both allowed for conventional paths. Timing uses Qt paint completion. Lowest median missed frames wins, followed by the worst gap across runs in 10 ms bands, median P95 gap in 5 ms bands and median first paint in 25 ms bands. Equal scores preserve test order, starting with software CPU. FPS is the median across runs. A winner can still be uneven. Check [the audit](PLAYBACK-AUDIT.md#playback-0510-hardware-benchmark) for limitations.

### Playback 05.09

**Try it once.** Close the app and run `.\Playback-Auto.cmd`. It starts the normal app with automatic selection enabled for this session. Open **Performance → GPU diagnostics** to see progress, renderer details and results. No optional GPU packages are installed by this check. On a fresh installation set up media preview tools first if the CPU reference reports missing packages.

**Keep it enabled.** In **Start.cmd**, open **Performance → GPU diagnostics → Run checks** and then choose **Use automatic**. The app remembers this preference locally and retests at startup. **Use standard** removes the preference and restores normal playback for newly opened editors. The existing CUDA and texture launchers and explicit decoder, drawing or transfer environment settings take priority. Use a fresh shell for automatic selection.

**Read the results.** Each check runs in a separate process. Small test windows may appear. The CPU reference and standard hardware decoders read an in-memory red H.264 frame and verify timing, dimensions and pixels. The OpenGL check draws a known color, reads the framebuffer and reports the renderer and version. The optional checks reuse the mapped output and native texture probes. Absent optional dependencies are skipped. A check that crashes, times out or returns malformed output cannot pass.

Playback 05.10 uses the measured comparison above after the CPU reference passes. While checks are pending, canceled or without a valid result, automatic mode requests CPU decoding with software drawing. If media dependencies are missing, setup may still be required. Existing Tracks windows keep their original settings. Open a new editor after retesting. Automatic selection changes Tracks preview only.

**Check real media.** Choose **Save report…** for a new JSON file containing the check time, results, recommended mode and next editor settings. The report can include GPU and driver details. Review before sharing. Select **Tracks → Benchmark** on a representative clip and compare the saved automatic profile with the actual decoder, compositor and transport. Formats other than the test sample can fall back. See [validation notes](PLAYBACK-AUDIT.md#playback-0509-gpu-diagnostics).

### Playback 05.08

**Start.cmd** remains the default. Native textures are experimental and opt-in. Close the application and use the normal launcher once to create the private Python environment. For the native test, use an NVIDIA GPU with NVDEC on device 0, the CUDA 12 Toolkit with NVRTC, and an OpenGL display on the same GPU.

1. From the checkout run `.\Playback-Textures.cmd`. The launcher reuses the optional packages from Playback 05.07 or offers to install them. It needs PyAV 19.1.0, CuPy CUDA 12.x 14.3.0 and the CUDA driver bindings installed with CuPy. A small window briefly shows a synthetic test pattern.
2. Look for **PASS** following the renderer and GPU details. The test decodes a known H.264 sample on NVDEC, runs the conversion kernel, writes registered textures and checks pixels from the OpenGL framebuffer through three draws. A failed check stops this launcher. Keep the console output for troubleshooting. Use **Start.cmd** to return to standard playback.
3. After a pass, open **Production studio → Sequence editor → Tracks…** and click **Benchmark** on a section with video. Look for **CUDA → GL texture** in the transport list. **Texture fallback** means the editor switched to the standard worker. The report may show both if the path changed mid-run. Compare the same footage and quality across launches before drawing conclusions about performance.

**What stays on the GPU.** After an initial software reference check, supported NVDEC frames remain on the device. A decoder thread converts NV12 to scaled RGBA in device memory. The viewer copies the result on the GPU into a registered OpenGL texture for each layer. CUDA unmaps before OpenGL samples the texture. Textures are reused for matching sizes. The startup probe reads pixels back for validation. Ordinary native preview avoids a host pixel round trip, but still performs a device-to-device copy.

**Limits.** The native path uses the 05.07 format restrictions. It runs the optional decoder in the desktop process, so driver faults can affect the application. Software-only decoding, unsupported clips, unavailable contexts and interop errors may prevent or end native playback. A recoverable failure switches the current editor to the standard preview worker. Close Tracks and reopen it to retry. The frame cache limit counts RGBA pixels, excluding extra graphics textures, CUDA allocations and decoder surfaces. The benchmark measures paint submission and does not measure physical presentation. Audio and master export retain their existing paths.

[Playback 05.08 validation notes](PLAYBACK-AUDIT.md#playback-0508-native-textures)

### Playback 05.07

**Start.cmd** uses the standard preview worker. It tries supported hardware decoders and can fall back to CPU. In Tracks, **Shared view** means Qt reads the worker's RGB buffer directly. The standard worker still converts the frame and writes it into the shared region. Cached and displayed images keep their regions reserved. Rotation can allocate a transformed image. If a contiguous region is unavailable, the worker can send pixels over a pipe. The reserved shared area is 60 MiB per editor. Frame cache accounting still limits cached image data to 48 MiB.

**Optional NVIDIA test on Windows**

1. Close the app. Use the normal launcher at least once to create its private environment. For the experimental path use a supported NVIDIA GPU with NVDEC, a compatible driver and the CUDA 12 Toolkit including NVRTC. Use 64-bit Python with wheels for both optional packages.
2. From the checkout run `Playback-CUDA.cmd`. On first use it offers to install PyAV 19.1.0 and CuPy CUDA 12.x 14.3.0 and dependencies in a separate playback-cuda directory in the app environment. The standard media environment keeps PyAV 16.1.0. The launcher tests an in-memory H.264 sample through NVDEC, CUDA conversion and a second Qt mapping. On failure it prints a reason and exits. **Start.cmd** remains available.
3. After a pass, go to **Production studio → Sequence editor → Tracks… → Benchmark**. Check the transport in the report for your actual footage. Only **CUDA mapped** confirms this path. A CUDA decoder with **Shared view** uses standard conversion. For a comparison, close the app, launch **Start.cmd** and repeat at the same playhead and quality. To test the pipe, set `$env:LIBRARY_SORTER_TRANSFER="pipe"` before launching from a temporary PowerShell session.

The mapped path takes device-resident NV12 planes through DLPack. A CUDA kernel scales and converts into the same mapped host buffer that Qt reads. This avoids a separate software frame download and Qt image copy. Pixel data still crosses to host memory, and drawing with OpenGL may upload it again. The zero-copy handoff ends at Qt. The renderer does not share a GPU texture with the decoder. The worker checks the original clip with an initial software frame. The fast path targets progressive, unrotated, even-sized, limited-range 8-bit NV12 with supported color metadata. Unsupported formats, mixed unsupported layers or mapping errors can switch the worker to standard conversion for the rest of the session. Audio and final export are unchanged.

See [Playback 05.07 test results](PLAYBACK-AUDIT.md#playback-0507-frame-transfer).

### Playback 05.06

The original Auto controls below were refined in [Playback 05.12](#playback-0512). The player checks roughly once a second. A gap of at least 100 ms between distinct paints, two or more missed frames in a sample, or a delivery rate below 27 fps lowers preview resolution one step. Four consecutive samples at 29 fps or better with no missed frames and gaps below 60 ms allow one step back up. Manual quality and benchmark runs stay fixed.

The player reads up to 12 frames ahead according to decode and transfer time and the largest frame at the selected resolution. Paused previews request up to two future frames. The cache holds up to 32 frames or 48 MiB of frame data, whichever comes first. It evicts other resolutions and past frames before nearby upcoming frames. Editing the layer data clears the cache. These settings affect only preview.

See the [playback comparison](PLAYBACK-AUDIT.md#playback-0506-comparison). Use the workstream and number together in branch names and reports when milestones overlap, for example `feature/playback-0506-adaptive-cache`.

### Benchmark your footage

1. Open **Command center → Production studio → Sequence editor → Tracks…**. Choose a representative section with continuous video. Leave at least a second before the end. Select 540p, 360p or 270p. Auto tests a fixed 540p to keep results comparable.
2. Click **Benchmark**. Keep the editor visible and avoid other work for up to ten seconds. Each trial starts a fresh video worker and clears the preview cache. Operating system caches can stay warm. Playback runs silently even if Audio is selected. Pause, scrub or click Cancel to abandon the measurement.
3. Choose **Save report…** for a new local JSON file. It includes the starting frame, preview size, platform, decoder and drawing backends, transfer method, frame-cache peak and visible layer counts. It excludes media paths, project names, images and sound. Use a new name for each trial.
4. Return to the same starting frame. Repeat each setting three times. Compare the worst gap and missed frame count alongside fps. If 540p struggles, try 360p and then 270p. To isolate hardware behavior, change only one [playback setting](#play-the-multitrack-timeline) per launch.

The regular counter counts queued updates. The audit counts each timeline frame once after Qt draws it, including black gaps, and counts unpainted frames through the end as missed. First paint includes decoder startup. Frame gaps include the edges of the playback interval. A 95th percentile of 45 ms means at least 95% of measured intervals were 45 ms or shorter. The cache peak excludes decoder, driver and other application memory.

The smooth rating requires at least 30 painted frames with video on every painted frame, at least 29 fps, at most 2% missed, a 95th percentile gap up to 50 ms and no gap over 100 ms. These are review thresholds. Qt paint completion cannot verify physical display timing, GPU completion or audio synchronization. See [05.05 trial results](PLAYBACK-AUDIT.md).

### Play the multitrack timeline

Open **Command center → Production studio → Sequence editor → Tracks…**. Press **Play** or Space to play and pause. Scrubbing or editing pauses playback. Use the left and right arrows to step one frame on the 30 fps output grid. For sound, enable **Audio** before playing. Playback follows the audio clock when sound is active.

**Auto** adjusts preview resolution as playback speed changes. Select 540p, 360p or 270p to hold it steady. Watch the fps and skipped frames while playing overlapping clips. The decoder and compositor are reported separately. Hardware support depends on the source, drivers and graphics context. The final MP4 stays at 1080p30 regardless of preview quality.

For troubleshooting, close the application and set `$env:LIBRARY_SORTER_SOFTWARE="1"` in PowerShell to use software drawing or `$env:LIBRARY_SORTER_DECODE="cpu"` for software decoding. Run `.\Start.cmd` from the installation folder in that shell. Relaunch from a fresh shell to return to automatic selection.

### Edit layers and deliver a master

1. Open **Command center → Production studio → Sequence editor → Tracks…**. Resolve any undecided camera windows first. Save pending sequence changes when prompted. Each sequence version has its own layer history. The original rough cut uses sequence version zero.
2. The sequence sets the duration. V1 carries its picture and A1 carries its camera audio or master mix. For B-roll, select V2, click the ruler and choose **Add media…**. Select a local video, source start and duration. To use its sound, place the same recording separately on an audio track. WAV files go on audio tracks. A placement must fit inside the sequence and avoid other clips on its track.
3. Select a clip and drag it or set its destination track and start in milliseconds and click **Move**. Linked partners move in time together. **Split** divides both at the playhead and **Remove** leaves a gap. **Unlink** separates them. **Link** pairs one video and one audio clip with identical start and length.
4. Higher video tracks appear in front. Set opacity, size and X/Y then **Apply**. X/Y position the image within the available space, with 50 centered. Set a selected audio clip’s gain in dB and **Apply**. L locks clip edits, H hides a video track, M mutes an audio track, S solos audio. Several tracks can play solo together. Mute takes priority. These settings affect the render.
5. Scrub to inspect the frame. **Preview 5 s** opens a temporary 960 × 540 MP4 in the system player from the playhead to at most five seconds later. Close the player before leaving the editor. Check timing, audio and any peak warnings. Muting a missing audio track excludes it from the mix.
6. Ctrl+Z and Ctrl+Y navigate up to 50 session changes. Ctrl+S saves a new layer version in the local sequences database. **History** loads a version or returns to the original sequence at zero. Source media stays in place. Keep the referenced drives available.
7. **Export MP4** writes a new 1920 × 1080, 30 fps H.264 file with stereo 48 kHz AAC. Uncovered picture is black. The sequence editor’s XML and WAV commands still export the underlying sequence only. Layer editing does not retime transcript or short-form projects.

### Cut a sequence

1. In **Command center → Production studio**, select a saved rough-cut revision and open **Sequence editor**. The latest sequence for that exact revision opens automatically. Use **Visual timeline** to change camera angles before building a sequence. Save a new rough-cut revision to start a separate sequence history.
2. Click a clip or scrub the ruler. Press **Ctrl+B** or **Split** inside a clip. Use **+** and **−** to zoom. Drag either row to insert the linked clip at the white drop marker. **Snap** attracts the marker to edit points within ten pixels. Dropping inside another clip splits it. The duration stays the same.
3. Select a clip, set **In** and **Out** in milliseconds from the start of the original shot, then choose **Trim**. Out is exclusive. You can extend back to the original shot boundaries, including material used by another split segment. **Ripple delete** removes the selected segment. Both actions shift later clips to close the space. New pieces must span at least one project frame. XML export also checks native frame limits.
4. **Ctrl+Z** and **Ctrl+Y** undo and redo up to 80 changes in this session. **Ctrl+S** saves an additional version in the local reports directory in `sequences.sqlite3`. Select an older version or **Original rough cut** and click **Load** to start from that state. Loading clears session undo. Saving from a previous version keeps later versions.
5. Click **Waveform** to analyze the current audio. Camera sound moves with the picture. If the revision has a master WAV, the editor maps the matching audio ranges through each edit with its original offset and drift. Review missing audio and gaps before delivery.
6. **Export timeline** uses the selected revision’s XML or FCPXML format and camera audio. Resolve or remove Review windows first. For the mixed soundtrack choose **Export WAV**, place it at time zero in the destination editor and mute the XML camera audio. Use new filenames. Inspect a split and the last shot after import to check frame rounding and sync.

This version has one linked storyline. There is no independent track layering, audio slip, or automatic retiming of captions and short drafts. Existing source files and rough-cut revisions stay unchanged.

### Edit in the visual timeline

1. Select a saved cut in **Command center → Production studio → Visual timeline**. For a new rough cut choose **Preview cut**. Reconnect original media for playback. The app may offer local decoder installation.
2. Press Space to play or pause. Click a camera lane to seek, drag on the ruler to scrub and use **+** or **−** to zoom around the playhead. Scroll over the lanes to see additional cameras. Bright blocks indicate the active angle. The inspector shows the current decision, window duration and recording.
3. Drag from a recording onto another camera lane. The destination camera takes the entire range of touched windows, including both ends. If any window has missing or ambiguous coverage, the whole change is rejected. For one window choose a recording or **Leave gap** and click **Apply**. **Reset** removes that window’s manual override. Automatic continuity may adjust nearby suggestions.
4. **Undo** and **Redo** (Ctrl+Z and Ctrl+Y) cover up to 80 camera changes during this preview session. **Mixer** exposes master WAV controls. **Waveform** reads the full export mix on demand, even when preview processing is bypassed. Missing camera audio may appear as silence. Cancel long scans with **Cancel scan**. Recalculate after editing. The waveform is a peak overview, with no audio written to disk by the analysis.
5. **Save** (Ctrl+S) creates a revision with the camera decisions and current mix. **Back to cut** keeps changes in the open editor. Use its export commands for interchange. Source timing is fixed. Dragging selects synchronized angles and cannot reorder clips, ripple trim, or move audio independently.

### Use the cinematic production studio

Open **Command center → Production studio** or **Production dashboard → Rough cuts**.

1. For a new shoot, choose **Ingest center** to copy media or **Incoming shoots → Compare cameras → Align timeline → Compare angles → Rough cut** to edit indexed footage. Save a revision and return to the studio. **Timelines and backups** opens the separate production dashboard. These three tools leave the studio. Production timelines and rough cuts have separate histories.
2. Search by rough-cut name or ID. Choose a revision and click a segment of its timeline. **Open revision** starts at that window. Changing the selection leaves the saved edit untouched. **Restore as new revision** copies the saved state, including its original selection.
3. Check unresolved shots and time without picture. **Visual timeline** opens the preview through the editor. **Transcript** lets you transcribe the cut. Close playback and the editor to refresh the studio. Double-click a saved line to preview its timestamp. A matching transcript requires the same project, playback sequence and audio mix. A transcript with missing audio needs review.
4. Choose **Edit by text** or **Create shorts** when dialogue is available. Use **Preview short → Effects → Color grading** for a single draft or **Batch export** for checked drafts. Open **Content calendar** to import a delivery receipt. Nothing posts automatically.

The studio reads saved decisions and transcript metadata. Confirm that original media is connected before preview or delivery. For a first check, use disposable footage, switch between two revisions, and verify shot timing, audio and captions in the exported file.

### Correct and grade a short

1. Pause **Preview short** on a representative frame with midtones and some neutral detail. Choose **Effects… → Color grading…**. The app may offer to install Pillow. Check the reference label. **Paused frame** uses the source preview before vertical framing. **Studio sample** appears if no frame is available, including in Batch export. Choose **Reference still…** to use a local JPEG or PNG up to 64 megapixels instead.
2. Select **Auto correct** for a starting point based on the displayed reference. It samples the brightness distribution, adjusts exposure by at most 0.9 EV and estimates white balance only when enough nearly neutral pixels are present. Avoid black frames, strong intentional color casts and transitions. Auto uses one fixed set of controls for the whole short or batch, so changes in lighting may need separate exports.
3. Alternatively, choose **Teal & amber**, **Soft film**, **Cool steel** or **Silver print**. Choosing a preset, Auto or Reset replaces all eight controls. Fine-tune exposure, contrast, shadows, highlights, warmth, tint, saturation and split tone. Positive split tone cools shadows and warms highlights. Negative values reverse the effect.
4. Drag the divider to compare the original on the left and graded image on the right. The histogram and endpoint percentages describe the graded reference at preview resolution. They show luma, so also check individual colors by eye. These controls work on decoded 8-bit SDR RGB. They do not convert camera log or HDR, recover clipped detail or perform calibrated color management.
5. Choose **Use grade**, then **Apply to short**. Review the vertical crop and other shots. The grade runs before the existing color treatment, transitions, captions and watermarks. Choose **Natural** in Effects to avoid stacking a second color treatment. Intro and outro cards remain unchanged. **Reset → Use grade** removes grading alone. **Clear effects** removes the full effect stack.
6. Use **Save grade…** to write a new JSON preset. It contains the eight controls only. In **Batch export → Effects… → Color grading…**, choose **Load grade… → Use grade → Apply to batch**. Every selected delivery uses those settings. Check the **Color grade** field in Deliveries.csv. The original footage and reference still stay unchanged.

### Style a short

1. Open **Preview short → Effects…**. The sample uses two studio graphics. Play it, scrub through the transition, or choose **At cut** to inspect the midpoint. The transition count reflects your edit. A single shot can still use color, edge darkening and a slow push-in.
2. Choose **Auto** or pick a transition manually. **Dip to black** fades out and back in. **Shutter** closes the picture from the top and bottom. **Zoom** briefly enlarges the center by up to 20%. Choose **Cut** for the original timing without a transition.
3. Auto checks the shorter shot at each cut. Below 600 ms it leaves a hard cut. It uses Zoom for jumps within the same recording or shots below 1 second, Shutter for different sources below 2.2 seconds, and Dip to black for longer source changes. This is based on timing and source identity. It does not analyze the action in the picture.
4. Set a maximum duration from 150 to 900 ms. The effect spans both sides of the cut and uses at most 30% of the shorter shot on each side. Even manual transitions skip shots shorter than 240 ms, gaps and consecutive ranges that play straight through the same recording.
5. Choose Natural, Monochrome, Warm or Cool. Adjust edge darkening and the slow push-in (up to 12% per shot). **Apply to short** returns to the vertical preview. Review the crop, especially with subject tracking or a zoom transition. Rebuilding a montage recalculates transition placement. **Effects ✓ → Clear effects** removes styling.
6. **Batch export → Effects…** has separate settings. Deliveries.csv records the chosen transition, maximum duration, count applied, look, vignette and push-in. Effects are local to the current window and baked into new MP4s. They run after portrait framing and before watermarks and captions. Intro and outro cards, audio, subtitles, shot lengths and source files stay unchanged.

### Build a beat-driven montage

1. Open **Preview short → Music…**, select a track with a steady pulse and choose **Picture editing**. **Original picture** is the default. For a product reveal, try **Build · 4 → 2 → 1**. It targets four beats per shot in the opening third, two in the middle and one in the finish. The other choices target one, two or four beats throughout. Available footage and the last partial bar can shorten holds.
2. Compare **Take A**, **Take B** and **Take C**. These are repeatable variations in source order and in-points. The planner favors changing sources and using less-used footage. It draws only from the selected edit and can reuse footage. On a single shot, Take A reverses the order of the slices while keeping motion forward within each slice. Very short or similar sources may yield identical takes.
3. Check the first 15 seconds in the chart. The upper ticks are estimated beats. The lower blocks are the proposed shots, numbered by original position. Change the music start or pace if needed. A missing pulse, gaps or insufficient footage can prevent assembly.
4. Choose **Apply to short**, enable **Listen to mix** and play the full edit. Check for unwanted repeats and lip sync. Camera audio, master mixes and captions follow the original edit, so use this for B-roll and product shots. Re-run subject tracking for the new picture. If the track ends early the original picture resumes. MP4 cuts follow the 30 fps frame grid.
5. Export the MP4 or choose **Montage ✓ → Original picture → Apply to short** to restore the original picture and tracking while keeping the music. **Remove music** restores the original picture as well. Closing the preview discards the selection.
6. **Batch export → Music…** has independent settings. Each short is assembled separately before tracking and encoding. Review **Picture mode**, **Take** and **Shots** in Deliveries.csv. An unsuitable short stops the batch. Previously completed deliveries remain available.

### Add music to a short

1. Open **Preview short → Music… → Choose audio…**. Select a local WAV, MP3, FLAC, M4A, AAC or OGG track you have permission to use. The app may offer to install PyAV and NumPy. It reads the first audio stream and analyzes up to 92 seconds from the start. Choose at least one second of audible material.
2. Compare estimated beats above the line with shot starts below. The chart shows up to the first 15 seconds. **Align beats to cuts** shifts the track start within one beat to favor matches across the edit. A weak pulse falls back to zero offset. For irregular music, tempo changes or a different downbeat, uncheck alignment and set **Track start** in milliseconds. With Original picture selected, picture, speech and subtitle times stay fixed. Music plays at its original speed.
3. Start at −18 dB. Leave dialogue lowering on to reduce music by about 12 dB around timed captions. The app uses the edit's cue times, so gaps or inaccurate cues can affect the result. Choose **Apply to short**, enable **Listen to mix**, then play. Lower the gain if the mix peaks. Export MP4 includes the selection even with monitoring off.
4. Music fades in and out within the edit and ends without looping. Intro and outro cards remain silent. Reopen **Music ✓ → Remove music** for a clean version. Changes to the decoded music invalidate the selection. Reselect it if the file changes.
5. **Batch export → Music…** has its own selection. It calculates the offset for each edit separately. Check **Deliveries.csv** for tempo when detected, start, gain, ducking and music duration. The track selection lasts only for the open preview or batch. It does not affect standalone WAV exports or saved projects.

### Add an intro or outro

1. In **Content calendar → Brand kit…**, choose the template, studio name, font and logo. Open **Brand sequences…** (the button shows timings once enabled). Both cards default to Off.
2. Set each card independently. Fixed durations run from 0.5 to 2 seconds. Auto allows half a second per five full seconds of footage, capped at 1 second for the intro and 1.5 seconds for the outro. It reserves fixed durations first, then fits the automatic outro before the automatic intro. A short under five seconds gets no automatic cards. If fixed durations push a delivery over 90 seconds, reduce them or disable sequences. No footage is trimmed.
3. Choose **Focus** for a slow zoom, **Rise** for vertical motion or **Curtain** for a center reveal. Add an optional closing line up to 64 characters. Check longer lines for truncation. Scrub or play the cards back to back. The editor uses a 15-second example for Auto timing.
4. Select **Apply to template**, enter a new template name and **Save and activate**. Reopen Preview short or Batch export. The short player shows the underlying edit. Its export checkbox shows resolved card lengths. Clear it to omit both cards. The batch checkbox controls sequences independently of the watermark.
5. The new portrait MP4 includes silent cards around the original edit. Audio, tracking, burned captions and watermarks stay on the edit. Batch SRT and VTT files shift by the actual intro length. Check **Deliveries.csv** for total duration, intro and outro milliseconds and animation. Existing source files stay untouched.

### Watermark a short

1. Open **Content calendar → Brand kit…**. Under **Video watermark**, choose **Logo**, **Studio name** or **Logo + name**. Built-in and older templates start with video watermarking off. Use **Choose PNG…** for a custom logo or **Studio logo** for the Berserk mark.
2. Choose **Video overlay** in the sample menu. Adjust opacity (10–100%) and size (6–18% of frame width for the logo, with text scaled to match). Long names may be shortened. The separate **Cover logo** checkbox controls the JPEG layer.
3. **Auto** uses the top left unless enabled captions are set to Upper. Then it uses the bottom left. The corner stays fixed across the video. This rule uses caption settings only. Review the actual footage for subject overlap and platform controls, or choose a specific corner.
4. Give the template a new name, **Save and activate**, then reopen **Preview short** in a vertical framing mode or **Batch export**. Clear **Watermark** for a clean export. Each batch profile resolves Auto independently. Check the watermark mode, corner, opacity and size in `Deliveries.csv`.
5. The overlay is permanent in the new MP4. Keep the source and export again with Watermark unchecked to make a clean version. A cover extracted from a branded video already contains the visible overlay if it falls within the crop. Disable the extra cover logo to avoid doubling it.

### Set up a brand kit

1. Open **Content calendar → Brand kit…**. Try entering “360 helmet reveal” in the calendar title first. **Try Product reveal** uses keywords from that field. The suggestion is optional and runs locally. Workshop build and Interview are also available. The default Berserk Studios template keeps burned captions off.
2. Choose a preset and review the sample cover and caption strip. Adjust the font, cover shape, headline position, capitalization, logo, caption style and placement. **Choose PNG…** embeds a resized copy of a PNG up to 16 megapixels. The same image is available for covers and optional video watermarks. The application keeps its studio branding.
3. Set the studio name for the Studio title variation. Enter space-separated hashtags and an optional description footer of up to 1,000 characters. These are included when generating new copy. Review the draft before using it.
4. Give edits a new name and choose **Save and activate**. Reopen Cover frames, Generate copy, Preview short or batch export to pick up these defaults. Check captions in the actual vertical preview before exporting. An enabled style burns text into the MP4. Existing files, drafts and open tools stay as they were.
5. To switch back, select **Berserk Studios** and activate it. Removing the active custom template also restores this default. Built-ins are permanent. Back up `brand-kit.sqlite3` in the reports directory with the app closed to keep custom settings and embedded logos.

### Select a cover

1. Open **Content calendar…**, select a short and save any edits. A published entry must be returned to Draft and saved first. Choose **Cover frames…**. Select the video by its destination list. Platforms sharing an MP4 also share its cover.
2. Choose **Find frames**. The local decoder samples the exported 1080 × 1920, 30 fps video and selects up to six distinct frames. The first suggestion ranks highest for a combination of central detail, contrast and brightness. Static videos can produce a single suggestion. The ranking cannot judge facial expressions, story value or click-through rate.
3. Click a suggestion to preview it, or enter a frame number starting at zero and choose **Load frame**. Review the actual picture for closed eyes, cut transitions and burned captions. The timestamp refers to the finished short.
4. Choose **9:16 portrait** (1080 × 1920) or **1:1 square** (1080 × 1080 center crop). Edit or clear the optional headline, initially the first 70 characters of the saved title. The Berserk Studios logo starts enabled. Check that the text and logo do not cover important details.
5. **Save cover** immediately writes a new JPEG to the batch folder and links it to this render. Other videos for the same post can have their own covers. Replacing or detaching a cover leaves the old file in place. Either change returns the entry to Draft. Cover files are independent of the MP4 and are never uploaded automatically.
6. Mark the entry Ready and save after review. **Export ready week…** adds the cover path and zero-based frame number to the matching rows in **Publishing.csv**. If an attached cover goes missing or its size or modification time changes, restore it, choose another cover or detach it before exporting. Empty cover fields are allowed.

### Draft a title, description and hashtags

1. In **Content calendar…**, select one short and choose **Generate copy…**. A published entry must first be saved as Draft. The subject starts with the current title, including unsaved edits.
2. Check the source. The tool reads one unchanged local SRT or VTT listed in the batch receipt. It compares file size and modification time and skips unavailable or oversized files. If the clip has no usable subtitle file, type what happens in the notes field. Include the exact names of props, people or events you want mentioned.
3. Edit the subject and notes, then choose **Regenerate**. This replaces the three suggestions. **Highlight** favors a short recorded line, **Studio** features the Berserk Studios name, and **Question** uses a recorded question when available. You can edit each version independently while switching rows. Suggestions use local English wording rules and a topic list. They do not analyze images or fetch trending keywords.
4. Check the title, description and space-separated hashtags. Leave **Keep existing description and links** selected to include the current text below the draft. Hashtags already present in the description are skipped when adding tags. Review repeated sentences, spelling and claims before approval. **Cancel** leaves the calendar fields alone.
5. **Use draft** puts the selected copy into the calendar fields as Draft. Click **Save changes** before switching rows. The calendar uses a single title and description across the short's platforms. Hashtags appear at the end of the description. Mark the entry Ready and save after review to include the new copy in the weekly export. No content is published automatically.

### Plan a publishing week

1. After exporting a batch, choose **Plan posts… → Add this batch**. To use an earlier batch, open **Content calendar…** from Next actions and choose **Import batch…**. Select its **Deliveries.csv**. Keep the receipt and all listed videos and subtitles together in the original folder.
2. Before importing, choose the first day and two increasing local times. The defaults are noon and 6 p.m. The date starts a seven-day view. Automatic planning fills open slots, skips days with two posts and continues into later weeks. Select **Week →** to see overflow. Changing the defaults only affects subsequent imports. Importing the same batch folder again skips short numbers already in the plan. A new export folder counts as a different batch.
3. Each short starts as **Draft**. Alternate renders for its platforms share one post. Different opening versions exported as distinct shorts have separate entries. Edit the filename-derived title, description, links, hashtags, date and time. Choose **Save changes** before switching rows or weeks. Manual scheduling can add another time on a busy day. Exact time conflicts are blocked.
4. Check the listed files and review audio peaks, estimated captions and uncertain tracking. Mark the entry **Ready** after reviewing all platforms. Missing files and changes in size or modification time block approval or export. This is a metadata check. Restore the original files or remove the affected entry and import the updated batch. **Remove entry** leaves the media untouched.
5. Choose **Export ready week…** to create a new folder. **Publishing.csv** has one row per platform with local file paths, post copy and review notes. **Publishing.ics** has one 15-minute calendar event per short, using local clock time in the importing calendar. Check the time zone when traveling. Neither file contains video. Review the CSV before sharing because paths may include personal information.
6. Publish manually and mark the post **Published** once all its platforms are complete. Published and Draft entries stay out of future exports. The plan lives in content-calendar.sqlite3 in the local reports directory. No platform credentials, network requests or automatic uploads are required.

### Export a batch of shorts

1. Check the **Save** column for the drafts in **Create shorts…** or versions in **Compare openings…**. Click **Batch export…** before leaving the selection. You can export without saving local edits.
2. Select YouTube Shorts, Instagram Reels or TikTok. Choose framing, burned captions and caption position for each. Framing starts from the short selector and captions start off. Batch settings are separate from individual previews. Check framing and caption placement in an individual preview before committing to a large batch.
3. Compare the video count with the delivery count. The batch renders each distinct line order and active settings once. For two shorts, shared clean YouTube and Instagram exports plus highlighted TikTok exports produce four MP4s covering six destinations. With captions off, position is ignored. All videos use 1080 × 1920 at 30 fps with H.264 and stereo AAC. Local destination labels do not validate platform requirements, sign in or upload anything.
4. Leave **Include editable SRT and VTT files** on to get both subtitle formats beside each video. Click **Export batch…** and choose a parent folder. Each run creates a new Shorts folder. The local worker renders sequentially and reuses tracking paths across settings for the same edit. Cancel stops the current job and leaves earlier completed deliveries in place. Errors stop the batch. A new run starts fresh, so select only what you still need.
5. Choose **Open batch folder** and check **Deliveries.csv** for filenames, destinations, duration, framing, subtitle files and review warnings. Check estimated caption times, audio peaks and uncertain tracking before publishing. Watch each version to catch framing and timing issues. Delete the generated folder to discard an export. Original recordings and saved edits are unchanged.

### Compare openings

1. In **Create shorts…**, select a draft. Apply any desired pacing changes first. Choose **Compare openings…** to see the current cut and up to five alternatives. For example, a helmet build might start with the finished helmet, a casting mistake or a demonstration.
2. Select an opening to inspect the full sequence below it. **Length** is the opening passage duration. **Source** refers to the original transcript and **Short time** shows the new position. Each version moves one intact passage to the front, preserving all remaining lines in their existing order. Removed lines stay out and total duration stays the same.
3. Compare **Preview current** and **Preview version** with sound. Check the return to the first scene, the order of instructions and whether the ending still works. Each preview plays the whole cut and supports vertical MP4 export.
4. Check the versions to keep, including Current if desired, then click **Save versions**. Reopen individual copies in **Saved edits…**. Saving stores the dialogue order and selected portrait framing. Export settings such as caption styling and tracking remain temporary. **Close** leaves the draft unchanged.
5. **Use opening** sends the selected version directly to the text editor and resets working B-roll and transitions. **Undo** restores the previous edit. Save any other versions before leaving the comparison.

The planner ranks recorded passages using English wording and duration, with a preference for varied approaches. Questions stay with linked replies. It skips common continuation phrases and incomplete alternatives. Single-passage drafts may have no alternatives. Try a longer draft or restore sections in pacing review. The planner generates edits without synthesizing speech or measuring viewer retention.

### Review short-form pacing

1. Open **Create shorts…**, select a draft and choose **Review pacing…**. The first review proposes a Balanced cut. The four comparisons show original and proposed dialogue duration, average words per minute, first detected hook and first result. Times are relative to the assembled short. A dash means the English phrase rules found no matching cue.
2. **Balanced** considers greetings and similar wording from the same speaker. **Tight** also considers general dialogue lasting at least three seconds below 95 words per minute. Choose a mode and click **Suggest cuts** to replace the current checkmarks. Suggestions keep at least 70% or 55% of the original length respectively, with a three-second minimum. A valuable slow reveal can be worth keeping.
3. Select a row to read its source time and text. Toggle **Keep** to override the proposal. Linked sentences and question-answer pairs stay together. **Preview original** and **Preview revision** let you compare the sound and picture. Check that any correction, setup or essential step still makes sense. The review flags late or missing hooks, missing payoffs and fast speech. A shorter cut can have a lower average speaking rate.
4. **Cancel** leaves the draft unchanged. **Apply to draft** updates the selected short in memory. To undo it, reopen the review, choose **Restore original** and apply. Use **Save checked** to keep a separate edit before changing the draft count or duration limit. Those controls regenerate all drafts. **Use selected** sends the revision to the dialogue editor.

These suggestions use transcript wording and edited durations. They cannot measure viewer retention, identify a visual reveal without dialogue or predict performance on a platform. Compare the published short against your audience analytics. Pacing review never changes the original recording, accelerates speech or posts content.

### Style captions for shorts

1. Open **Create shorts… → Preview short** or **Edit by text… → Preview edit** with dialogue up to 90 seconds long. **Burn into MP4** starts at **Off**. Selecting a style switches Original framing to **9:16 fit**. You can also use center crop or subject tracking.
2. Choose **Subtitles** for a steady phrase, **Highlight** for a white marker behind the active word, or **One word** for a single large word at a time. The renderer balances up to two lines, starts a fresh page after long pauses and reduces the size of unusually wide words.
3. Choose **Lower**, **Middle** or **Upper** and check the text against the action. Placement stays fixed. Play with sound and review the timing message. Matching saved word times follow the edited sequence. If times are missing or the words differ, the whole affected line uses estimates based on word length. Correct transcription errors before making the edit. Check long words and languages without spaces especially carefully.
4. **Export MP4…** permanently draws the visible captions into the new video. The original recording and transcript stay intact. For editable captions, choose **Off** and export **SRT** or **VTT** from the Transcript panel. Those files keep the dialogue lines and timings without visual styling. Style and placement last for the open preview only.

### Track a subject

1. Choose **Create shorts… → Preview short** or open a dialogue edit with **Preview edit**. Use a sequence up to 90 seconds long. Resolve any missing shots first.
2. Click **Track subject** in the header. The first run may offer to install OpenCV and video dependencies. Processing runs locally in a separate process. Cancel keeps the previous framing.
3. Scrub or play **9:16 follow subject**. **Face** favors a frontal face near the previous subject. **Motion** follows a moving region when face detection misses. **Multiple** means there are competing candidates. **Hold** keeps the last position during brief losses. **Center** returns toward the middle. The status message gives the first uncertain sample time when available.
4. Compare the tracked crop with **9:16 fit** and **9:16 center crop**. Review cuts, fast movement, people crossing paths and objects near the edges. Select **Export MP4…** while follow mode is active to use the same path for rendering.

Tracking samples original footage every 200 ms per shot and interpolates crop positions between samples. It resets at edit boundaries and large visual changes. It uses local face rectangles and pixel differences, so a pan, background movement or another person may pull the crop away. It cannot identify a person or recognize a specific product. If keeping everything visible matters, choose fit. The path stays in the open preview only. Run tracking again after reopening a saved draft. No face profiles or tracking files are created.

### Create shorts

1. Open **Production studio → Edit by text… → Create shorts…** with a saved transcript. The planner uses the full transcript even when you have filtered the editor or selected a subset of lines.
2. Start with two drafts up to 30 seconds each. You can request 1–10 drafts with a maximum of 15, 30, 60 or 90 seconds. Changing the length or count rebuilds the selection and checks every draft. The planner may find fewer excerpts. It keeps groups intact, skips excerpts shorter than three seconds and counts selected dialogue time with gaps removed.
3. Select a row and check the opening, reply and ending. **Source** shows where the line came from and **Short time** shows its position in the draft. **Preview short** opens the player. Enable sound and check the cuts. Choose **9:16 fit** to keep the full frame with black padding or **9:16 center crop** to fill the screen. Check faces, hands and text near the edges. Use **Track subject** for a moving crop.
4. **Save checked** keeps separate local dialogue edits with the framing chosen in Create shorts. Reopen them through **Saved edits…**. **Use selected** replaces the working line order and resets B-roll and transition choices. **Undo** restores the prior edit. Review any new B-roll or smoothing before export.
5. In the preview, select a portrait mode and **Export MP4…**. Pick a fresh filename for each short. The local encoder writes 1080 × 1920 H.264 at 30 fps with stereo AAC at 48 kHz. A final frame may extend beyond the audio by less than one frame. Resolve gaps and missing recordings before exporting. Cancel discards the staged render. Existing files and source recordings are preserved. Export SRT or VTT separately for captions.

The planner scores recorded openings using English phrases, question and reply groups, punctuation and result cues. It selects a set of drafts without reusing transcript lines. Similar ideas may still recur and a quote may lose context. Review each excerpt before sharing. No dialogue is synthesized and nothing is posted.

### Assemble a story

1. Open **Production studio → Edit by text… → Assemble story…**. Start from a saved transcript. The draft considers the entire transcript, including lines hidden by search or speaker filters.
2. Choose **Story order** to bring openings and setup forward, keep the middle in source order and move results and closing lines toward the end. Choose **Source order** for interviews and time-sensitive sequences. Set **Target** to zero for full length or enter seconds for a shorter draft. Choose **Rebuild draft** to reset the proposal. The target measures selected caption time with gaps omitted.
3. Select a section to inspect the wording and the reason for its initial selection. Possible slates, standalone hesitations, repeated wording by the same speaker and questions without a clear reply may start unchecked. Check any section to restore it. Use **Move up** and **Move down** to reorder sections. Manual choices can exceed the target.
4. Choose **Preview story** and enable sound. Check for missing context, mismatched replies and steps in the wrong order. **Cancel** keeps the current edit. **Use draft** replaces its working order. A changed order clears the working B-roll and transition settings to avoid moving them to unrelated lines. **Undo** in Edit by text restores the prior order and settings.
5. Adjust individual lines in Edit by text, then review smoothing and B-roll. Choose **Save edit…** to store a named version. **Saved edits…** reopens the chosen line sequence, not the temporary planning controls. Existing source media, transcript history and saved plans are preserved.

The planner uses local English phrase rules, punctuation, speaker labels and recurring words. It can group sentence fragments and a question with a nearby reply. A short draft prioritizes substantive material, then tries to fit an opening, result and closing. No section is split to fit the target. The planner cannot verify meaning or chronology. It never generates dialogue or downloads a model.

### Add B-roll to dialogue

1. In **Command center → Asset library**, select a connected video and run **Scan scenes**. Use **Batch index** for a folder. Choose separate B-roll recordings. The matcher excludes recordings from the current camera bundle. A normal file index alone is insufficient.
2. Open **Preview cut → Transcript**. Assemble lines in **Edit by text…** or check removals in **Clean up dialogue…**. Apply any **Smooth cuts…** decisions first. Choose **B-roll…**.
3. Review the suggested placements. For example, “We poured silicone into the mold” might match a shot named silicone-pour.mov. The table shows the dialogue, matching words or visual similarity, and proposed edit times. Select a row to see the source in-point and a cached frame when available. **Preview inserts** plays the edit with the checked shots. Uncheck any weak matches. The suggestions start checked for review.
4. Choose **Apply B-roll**, then **Save edit…** or **Save cleanup…**. This stores references alongside the plan without copying or changing recordings. **Cancel** leaves prior choices intact. To remove all inserts, choose **B-roll… → Clear checks → Apply B-roll** and save another version. Review again after changing the dialogue, timing or camera decisions. Reconnect missing drives or refresh changed files before previewing or exporting.
5. Export XML or FCPXML for picture, then **Export WAV…** from the edited preview for audio. Place the WAV at zero and mute linked clip audio in your video editor. This preserves the dialogue and crossfades even when an insert carries its own sound.

**How it chooses.** Matching uses the connected scene catalog, visible scene tags, manual tags and filenames. When the local visual model and compatible saved frame vectors are available, the matcher also compares dialogue with sampled images. It does not download a model during placement. Similarity is a ranking signal, not a probability. Confirm the subject, framing, privacy and continuity before sharing an edit.

The planner favors short shots near the spoken line, shifts them to cover nearby jumps when possible, leaves at least 400 ms between inserts and uses each file at most once. Existing cutaways and unresolved camera windows are protected. The sampled frame cannot guarantee that the whole insert stays within one scene. Review the full motion before approving.

### Smooth cuts

1. Open **Preview cut → Transcript**. In **Clean up dialogue…** check the intervals to remove, or in **Edit by text…** add lines. Choose **Smooth cuts…**. Only jumps in source time appear. Continuous caption boundaries and ordinary angle changes are left alone.
2. Select a join. Compare **Hard cut** with **Preview transitions**. Each preview starts up to one second before that join. Enable audio and press Play. Listen for clicks, doubled consonants and room tone changes. The crossfade setting applies to all joins.
3. **Auto** uses 8 ms, shortened to 4 ms when the nearest edit edge is less than 250 ms away. Choose **Off**, **4 ms**, **8 ms** or **16 ms** to override. Each side is capped at half the available span so nearby fades cannot overlap. A cosine crossfade uses reflected samples from the retained stereo edges. It preserves the edit duration and uses no samples from discarded words. Try a shorter fade or Off if a transient sounds softened.
4. Check **Use** only for angles you want. The app looks for another aligned camera after a same-camera jump, keeping the original microphone selection. Suggestions require at least 600 ms of coverage and last up to 1.4 seconds. Where scores are available, the strongest qualifying angle wins. **Coverage only** means there was no saved comparison for that window. Check framing, sync and continuity yourself. A dash means no suitable alternative.
5. Choose **Apply transitions** and then **Save cleanup…** or **Save edit…**. Cancel discards the pending transition changes. Earlier plans open without transitions. Review again after changing the selected lines or intervals.
6. **Export WAV…** from the edited preview is available for camera audio and master mixes. **XML and FCPXML carry picture decisions.** To hear the crossfades and keep the planned microphones in your editor, place the exported stereo WAV at zero and mute the timeline’s linked camera audio. Reconnect source drives before exporting and check for missing audio warnings. No original media is changed.

### Clean up dialogue

Open a saved rough cut revision and choose **Preview cut → Transcript → Clean up dialogue…**. This starts with the whole saved timeline, including the original lead-in, uncaptioned footage and tail. Use **Edit by text…** separately to rearrange lines.

1. Select a suggestion and choose **Original**. Enable sound and press Play. Playback starts about one second before the proposed cut. The brackets indicate the speech that would be removed.
2. Check individual cuts or use **Check silence** to add just the quiet gaps to your selection. Nothing starts checked. **Clear checks** resets the selection. The header shows the combined time to be removed.
3. Choose **Preview cleanup** to review the same spot with all checked cuts applied. Listen for clipped syllables and watch for jump cuts. Uncheck anything that weakens the performance. Use the preview to export retimed SRT, VTT or a separate master WAV when configured.
4. **Save cleanup…** adds a named plan without altering media, the rough cut or captions. Use **Saved cleanups…** on the same cut, mix and matching transcript to reopen it. After changing text or speakers, restore the corresponding transcript from **History…** first. Save before closing. **Export XML…** or **Export FCPXML…** writes an editor timeline using the saved revision’s settings. For a mixed WAV, align it at zero and mute the timeline’s camera audio.

**Detection limits.** Quiet gaps must fall between captions and stay below −42 dBFS RMS on both channels for at least 800 ms, measured in 20 ms blocks. Cleanup keeps 160 ms on each side. Speech suggestions use recognized word timestamps for English fillers such as “um” and “uh”, immediate repeats of one to five words, and interrupted prefixes such as “ca- cast”. They require matching caption text and timing. Recognition may omit hesitations or misplace a boundary. Intentional repetition can be flagged. Cuts stay hard until you apply transitions.

**Local data.** New transcriptions store original recognized words, timings and quiet intervals in rough-cuts.sqlite3, even if you later correct the displayed captions. Keep the database private. Older transcripts can run a local analysis after confirmation. Saving a cleanup stores those timings with the plan. If transcription reported missing audio, reconnect the recordings and transcribe again.

### Build a dialogue edit

Open a saved rough cut revision, choose **Preview cut → Transcript** and transcribe it if needed. Select **Edit by text…**. The edit starts empty.

1. Search for a phrase, choose a speaker or combine both filters. Double-click a line to append it. **Add results** appends all matching lines in source order, skipping lines already included. To start with everything, add all results before filtering.
2. Select a line under **Playback order** to move or remove it. **Undo** reverses up to 50 changes during this session. Compare the source and new start times. Each selection uses the full caption interval once. Pauses between captions are omitted. Pauses and picture gaps inside a caption remain.
3. Choose **Preview edit** and enable sound. Check the first and last syllables of each line, especially after reordering. Camera switches remain within each selection. The external WAV follows the original recording times with the saved delay and drift settings.
4. **Save edit…** appends a named selection to the local rough-cuts.sqlite3 database. Save before closing. Return to **Edit by text… → Saved edits…** on the same cut and mix. The selection follows current wording and labels at the same time boundaries. If transcription changed those boundaries, use transcript **History…** to restore the earlier version. The original project, media and transcript remain untouched.
5. **Export XML…** or **Export FCPXML…** uses the source revision’s timeline format and frame rate. Reconnect the recordings and resolve any Review windows first. The timeline references source recordings. For a separate mixed soundtrack, use **Preview edit → Export WAV…**, place the file at zero and mute camera sound in the editor. Use the preview transcript to export retimed SRT or VTT captions.

This is caption-level editing. Review the hard cuts and make finer trims in your video editor before publishing. A selection cannot isolate two voices speaking at once.

### Review speaker groups

1. Open a saved rough cut revision and choose **Preview cut → Transcript**. Transcribe the cut if needed. Choose **Group speakers…** and approve the first-time model download. Audio analysis runs on this computer using the preview mix.
2. Select a line and choose **Listen**. Check several lines before using **Name group…** and **Check group**. Uncheck any mistakes. **Apply checked labels** saves a new transcript version, preserving existing names and timing. Use **History…** to undo or **Edit line…** to correct an individual label.
3. To reuse a voice with the speaker’s permission, check at least two clear, consistent lines from the same group and choose **Save voice profile…** before leaving review. Saving a profile is independent of applying labels. Future analyses can suggest the name across projects. Verify every hint by ear.

Each caption gets at most one speaker. Lines shorter than 1.2 seconds or with too little audible signal are skipped. Noise, overlapping voices, music and microphone changes can split one speaker or merge different people. A match cannot prove identity.

**Voice profiles… → Remove profile…** removes a reference from the local library. Existing labels, exports and backups remain. Protect the reports folder. Its unencrypted `voice-profiles.sqlite3` contains names, model identifiers and numeric voice features, without audio clips. Exclude it when sharing reports.

The optional [WeSpeaker VoxCeleb ResNet34-LM ONNX model](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM) by WeSpeaker is downloaded unmodified under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The app checks its SHA-256 digest before use.

### Find a spoken line across projects

Open **Command center → Production studio → Search dialogue…**. Leave both fields empty and press **Search** to see one row per transcribed edit. Type a phrase such as “finish the helmet” and optionally add a speaker. Press **Search** or Enter. Select **Open at time** or double-click a result to open the matching revision at the start of the caption. Text and timestamps are available offline. Reconnect recordings for playback.

- Search covers saved rough-cut transcripts, including older edits. Files that have never been transcribed are outside this search. A literal phrase can span consecutive captions. Search ignores case and extra whitespace. Punctuation matters. The speaker filter checks the first matching caption.
- In the preview, select a line and choose **Edit line…**. Correct the text and enter an optional speaker name. Approved and manually entered labels appear in SRT and VTT exports. Timing stays fixed. Select **History…** to restore an earlier transcript as a new version. Search uses the current version.
- **Transcribe** asks you to save a revision first if needed. Cancelling recognition leaves that cut revision in place. A successful result is saved locally. A failed save displays a warning so you can export captions before closing.
- Matching edit timelines and mix settings within one project share a transcript and its corrections. Changing shots, trims, source versions or mix settings selects a separate transcript. Returning to matching settings brings the earlier transcript back. **Transcribe again** saves another version. A separate project has its own history.
- Back up `rough-cuts.sqlite3` in the local reports folder with the app closed. It includes readable dialogue, speaker names and previous versions. Protect this file when sharing reports. Session-only captions closed before 04.77 cannot be recovered from the database.


### Transcribe a rough cut

1. Open **Rough cut assembly → Preview cut… → Transcript**. For a saved project, start in **Command center → Production studio → Open revision**.
2. Choose the spoken language or leave **Auto detect** selected. Choose **Transcribe**. On first use, approve any missing media dependencies, the optional faster-whisper package from PyPI and Whisper Base model from Hugging Face (about 150 MB plus dependencies). Launch with Start.cmd to use the app environment. Model files stay under `speech-models/whisper-base` in the local reports folder.
3. The app runs recognition on the CPU in a separate process. It reads the entire current cut from time zero, including camera switches, gaps and timing corrections. With a master, it uses the export mix. Otherwise it uses camera audio. Listening, mute monitoring and preview bypass do not change transcription. The download step receives no cut audio. Subsequent recognition uses the local model offline. Cancel stops the worker.
4. Search for words in a caption. Click a result to pause and seek to its start. Clear the search to see everything. The list shows **cut time**. Review names, numbers, timing, language and any missing audio before delivery. Recognition can miss speech or invent words, especially over music or noise. Selecting a language explicitly can improve consistency.
5. **Export SRT** or **Export VTT** saves all captions as a new UTF-8 file, including cues hidden by search. Existing files are never overwritten. Use **Edit line…** for text corrections or a subtitle editor for timing changes.

### Enhance master dialogue

Open **Rough cut assembly → Master audio…** and select a WAV, or choose **Edit mix…** for an existing master. Under **Master dialogue**, start with **Natural**. Enabled profiles use NumPy locally. New mixes and older revisions start with processing off.

| Profile | Low cut | Maximum boost | When to use it |
|---|---:|---:|---|
| Off | None | None | Original mix or a WAV you have already processed |
| Natural | 75 Hz | 6 dB | Light cleanup, including deeper voices |
| Dialogue | 95 Hz | 10 dB | Uneven speech and steady room noise |
| Wind reduction | 150 Hz | 9 dB | Outdoor rumble, when a thinner voice is acceptable |

1. Enable **Listen to mix** and press **Play**. Toggle **Bypass in preview** during playback to hear the original mix from the current position. Switching restarts the audio worker and may briefly interrupt sound. Listen for pumping, thin voices and lost consonants. Lower the processing strength if necessary.
2. **Export WAV…** always uses the selected profile, even during bypass. Select **Off** to export the original mix. **Back to cut → Save revision** stores the profile. Bypass is temporary.
3. Review the exported WAV before delivery. Enabled profiles reduce steady background noise and adjust gain toward roughly −20 dBFS RMS in the speech band. The master fader follows processing. The camera track retains its own level. A linked stereo limiter caps the combined sample peaks at −1 dBFS. The limiter stays active even if the master is muted. Off and bypass omit that limiter.

This is signal processing. It cannot isolate speakers or repair clipped recordings. Wind reduction targets low frequencies. The gain target is approximate and does not guarantee integrated LUFS or true-peak compliance. Auto sync still analyzes the original recordings. No source media is rewritten.

### Sync an external microphone

1. Open **Rough cut assembly → Master audio…** and choose the continuous WAV. For an existing recording choose **Edit mix…**. Select **Auto sync…**. NumPy is required for matching and drift compensation. Camera sound can stay muted in the mix.
2. Review the number of matching windows, their time span, median correlation, offset and drift. Correlation measures waveform similarity. It is not a probability. Accept to replace the current timing or decline to leave it alone. A fixed-offset proposal clears any previous drift.
3. Turn on **Listen to mix**. Check a clap or speech at both ends of the cut. Positive drift adds delay as playback progresses. For example, +100 ppm adds 360 ms in an hour. **Clear drift** keeps the initial offset. **Back to cut → Save revision** preserves timing. Repeat the check if you change the chosen angles.
4. **Export WAV…** uses the same corrected timing as playback. The original files stay untouched. Import the mix separately at the start of your timeline.

**Matching limits.** The app samples up to 13 camera windows of 2.2 seconds each. It searches about 20 seconds either side of the current timing. If the recorder rolled much earlier, set a rough offset first. Silent, repeated or conflicting sounds can prevent a match. Try longer shots with distinctive shared audio. A single strong match can set an offset only for cuts up to six seconds long.

Drift requires at least four consistent matches spanning at least 30 seconds and half the cut, with at least 3 ms of measured change. Correction is linear and limited to ±500 ppm. A recorder stop, dropped section or changing clock rate may need separate cuts. Check the result before delivery.

### Mix a continuous recording

1. In **Rough cut assembly**, choose **Master audio…** and select a local WAV. To revisit the mix, choose **Edit mix…**. You can also open **Preview cut… → Choose WAV…**. Choosing a new WAV resets the offset and levels.
2. The recording starts at cut time zero, even if preview opens halfway through. Line up a clap using **Offset**. If the clap is at 2.300 seconds in the WAV and 2.100 seconds in the picture, enter **−200 ms**. A positive value delays the recording. Manual offset changes preserve any applied drift. Choose **Clear drift** for a fixed offset.
3. Enable **Listen to mix** and play. The master continues through camera changes and picture gaps. Its uncovered head and tail are silent. Camera sound follows the selected shot. Start with master at 0 dB and camera muted. Try −3 dB master and −18 dB camera for a little room sound. Reduce levels if peaks clip. Each control goes from −60 to +12 dB, with Mute below −60. Changes pause playback.
4. **Back to cut → Save revision** stores the file reference, offset and levels. Keep the original WAV available. Older revisions open with camera audio alone. **Remove** detaches the master without deleting the file.
5. **Export WAV…** writes the entire cut, independent of the playhead and listening checkbox. Choose a new filename. Output is 48 kHz, 16-bit stereo PCM within the standard WAV size limit (about 6 hours 12 minutes). The app reports clipping and unavailable camera audio. Check these warnings before delivery. A missing or changed active master blocks export.

**In Premiere, Resolve or Final Cut**, import the WAV separately, place it at the beginning of the exported timeline and mute the XML camera audio to avoid doubling it. XML does not embed the mix. Check sync near both ends on long shoots.

### Preview a rough cut

In **Rough cut assembly**, select a window and choose **Preview cut…**. For a saved edit, start in **Command center → Production studio → Open revision**. The preview includes unsaved choices. It follows the same shot boundaries and source trims used for XML export.

- Press **Space** to play or pause. Click a camera on the strip or use **Previous shot** and **Next shot** to check a transition. The underline follows the active shot.
- Drag the slider to pause and scrub. **Left** and **Right** step one second. **Home** returns to the start. The left clock shows cut time and the right clock shows position in the original clip.
- Enable **Camera audio** and press **Play** to hear the selected camera. Sound starts off. Audio switches with the picture. Gaps, unresolved choices and missing audio retain their duration in silence.
- Choose **Back to cut** to change an angle. Preview leaves the originals and revision history untouched.

Preview uses PyAV and Pillow. Camera audio also requires miniaudio. The app offers to install missing components. Preview reads the originals and may skip frames on slow drives. If footage is unavailable, check the source drive and recorded file version before reopening. A preview does not render a movie or validate an export.

### Save and reopen a rough cut

1. In **Rough cut assembly**, select **Save revision** or press **Ctrl+S**. Name the project on the first save. You can save with unresolved windows. Each save adds a revision. **Save as new project** creates an independent history and switches the editor to that copy.
2. Open **Command center → Production studio** or **Production dashboard → Rough cuts**. Search by project name or ID. Select a revision and choose **Open revision**. The editor restores the selected window, minimum shot length, timeline rate, XML format, camera timing, angle scores and decisions, manual choices and gaps. Unresolved windows remain available for manual review.
3. **Restore as new revision** copies the selected older revision to the top of the history. The **Based on** column identifies the source revision. For example, restoring #2 after #3 creates #4 based on #2. You can still open #3. Saving after opening an older revision also creates a new revision based on that version.
4. Save explicitly to keep the initial assembly or a changed selection. Closing with changed choices or settings prompts you to save, discard or cancel. Exporting XML and saving a project are separate actions.

**Local storage and offline work.** The app stores the project library in `rough-cuts.sqlite3` in the local reports directory. Back up that database with the app closed. It contains file paths, volume identities and recorded versions. Video, audio and thumbnail images stay outside the database. Opening and saving can work offline. Reconnect the originals before reopening for export so drive letters can be resolved by volume identity. Export checks selected source versions. A damaged revision can be skipped by opening an earlier one. This history is separate from the older stacked production timeline and its backup tools.

### Assemble a rough cut

1. Choose **Command center → Incoming shoots → Compare cameras → Align timeline → Compare angles**. Check camera clocks and analyze the overlapping windows. **Analyze remaining** covers any pages you skipped. Choose **Rough cut**.
2. Review the strip and click a shot to select its underlying window. The strip joins adjacent windows from the same recording. The table keeps each decision editable and shows timeline and source positions in minutes and seconds. The sequence starts at the first recording with a known duration. Unknown lengths are excluded. Gaps between usable recordings stay empty.
3. Set **Minimum shot** from 0 to 30 seconds (default 3). During automatic selection, the current recording stays on screen if the new angle leads by less than eight points, the current shot is shorter than the target or the proposed source ends too soon. These checks apply only while the current source is available. Source boundaries, manual picks and gaps take priority.
4. Choose **Next review** to find an unresolved window. Choose a recording or **Leave gap**, then **Apply choice**. **Reset window** restores the underlying decision, including a manual choice made in angle review. A single available source is included automatically. Unanalyzed and ambiguous overlaps require a decision before export. Choose **Save revision** to keep this cut, including any pending decisions.
5. Choose the editor and frame rate (default 30 fps), then **Export rough cut**. Select a new filename. The app checks the selected source versions and reads stream metadata before writing. Existing files are protected. A missing or changed source, unsupported audio layout or shot shorter than one frame can block export. Refresh changed media or revise the affected window.

**Editor handoff.** Legacy XML uses one video track and linked source audio channels. FCPXML places the trimmed shots and gaps on the primary storyline. Audio follows the chosen camera, so check for abrupt microphone changes. The first chosen camera determines sequence dimensions. Frame boundaries round to the chosen sequence rate and source trims to native rates. Check mixed rates, variable-rate footage, rotation, sync and relinking in the editor. The local paths in the XML refer to original media. Export creates an edit list without rendering video or moving originals. Use the separate stacked production export when you need all recordings on individual tracks.

### Choose angles before editing

1. Open **Command center → Incoming shoots → Compare cameras**. Check the groups, choose **Align timeline**, then **Compare angles**. The table opens near the selected time. You need at least two distinct cameras with overlapping known durations. Correct clock differences first.
2. **Analyze page** reads up to 12 windows. **Analyze remaining** processes all pending windows after confirmation. Approve optional PyAV and Pillow installation if prompted. Local analysis uses the indexed file versions. Stop discards the unfinished batch. Reanalyze a page to regenerate its thumbnails.
3. Select a window to compare scores and sampled frames. Select a camera row to see the source path and in point. **Use selected angle** overrides the suggested angle for that window. **Reset choice** restores the suggestion or review state. Reanalysis retains valid overrides. Closing the timeline clears the angle review session. To keep these choices in an editable cut, open **Rough cut** and select **Save revision**.
4. **Export analyzed** writes a new JSON file with local paths, scores, decisions and source in/out points in milliseconds. The end is exclusive. Timeline values use the displayed clock basis, so local wall times must not be treated as UTC. The report contains only analyzed overlaps. It omits thumbnails and pending windows. Review paths before sharing. Angle choices leave all footage, ingest selections and editing projects untouched.

**How the ranking works.** Clip boundaries split each overlap, followed by even windows of up to ten seconds. The decoder compares five frames and up to one second of sound around each midpoint. The visual score weights high-frequency detail at 40%, luminance exposure at 35% and frame stability at 25%. When every clip supplies audio, visual scores contribute 90% and audio contributes 10%. Audio checks for very low levels and near-clipping. Missing sound switches the comparison to visual only.

**When to review.** A suggestion needs all candidate clips to decode, a lead of at least five points and a score of 55 or higher out of 100. Short windows under half a second, unavailable sources, close scores and low scores require review. Scores are technical heuristics. They can favor texture or noise over a smooth subject, penalize intentional motion, and miss problems outside the sample. They cannot judge framing, story, dialogue quality or the best moment to cut. Check the footage before editing.

### Align selected cameras

1. Open **Command center → Incoming shoots**. Select the reference group, choose **Compare cameras**, and calibrate clocks if needed. Check one group per additional model and choose **Align timeline**.
2. Read the coverage strip above the camera tracks. The totals show minutes and seconds. **Overlap** counts time with at least two distinct cameras once, even if three or more are recording. **Single** counts one camera. **Gap** marks time between recordings with no coverage from the selected groups. Adjacent starts and ends leave no gap.
3. Click a bar to inspect the original path, adjusted start and correction. Click the strip to see which cameras were active. Filter the table by coverage type or choose **Clips**. Select a row and choose **Zoom to selection**, then **Fit all** to return. The table pages through 100 entries at a time.
4. Choose **Back to comparison** to change the selection or **Plan combined shoot** to preview ingest. Filters and zoom only affect the display. All clips in the checked groups and reference stay in the plan. Review the destinations before approving any copy.

**Unknown duration.** A tick indicates a known start with no usable duration. After the first such start, intervals with fewer than two confirmed angles are **Uncertain** because the clip might still be recording. Overlap remains a lower bound. The timeline ends at the latest known endpoint or marker.

**Clock basis.** The timeline places clip starts to the nearest millisecond using recorded times and any approved fixed or drift corrections. All-zoned footage uses UTC. Local comparisons use wall time. When mixed with UTC comparisons, the reference offset translates those UTC placements to the reference wall clock. Review the groups separately if that offset changes. Check local clocks and time zones against a known cue. The display precision does not guarantee frame accuracy. This review reads indexed metadata and leaves recordings untouched. Use the production timeline for audio sync and editor export.

### Compensate for drift across a shoot

Choose **Command center → Incoming shoots → Compare cameras → Calibrate clocks → Analyze audio**. Select the trusted reference in Incoming shoots and the target camera in calibration. With enough shared recordings the app checks whether the clock difference changes steadily.

- Read the correction at the first and last measured clips and its rate in seconds per hour. For example, a change from −17.0 to −18.5 seconds over 50 minutes means the target gains about 1.8 seconds per hour relative to the reference. Dots are audio measurements. The line is the proposed correction. Max error is the largest difference between the line and a measurement, not an accuracy guarantee.
- Choose **Apply to this shoot** to recalculate overlaps and tracks. Recheck the target group and choose **Plan combined shoot**. The clock field shows **Drift**. Preview the individual corrections in capture order before approving. Each clip keeps its duration. Folder dates and generated names follow the adjusted local start, including across midnight. Names display whole seconds.
- The adjustment replaces any saved offset for this group during comparison. **Undo session change** restores the saved setting. Closing the comparison discards the temporary adjustment. The app never projects a rate onto a future shoot or retimes audio, video or original metadata.

**Evidence limits.** The app needs at least five distinct target times spanning 30 minutes or more, with no gap over 40% of that span. It takes the median slope of pairs at least 20% of the span apart and the median intercept. The fitted change must reach 0.5 seconds, the rate must stay within ±3.6 seconds per hour and every measurement must be within both 200 ms and 15% of the total change. Earlier and later clips use the nearest endpoint correction. With five or more measurements spread by at least 0.5 seconds, a failed fit blocks automatic correction. Verify edits, resets and time-zone changes manually. A single continuous recording cannot establish this trend.

### Calibrate camera clocks

1. Open **Command center → Incoming shoots**. Pick the camera whose clock you trust, then **Compare cameras → Calibrate clocks**. Choose the other camera and check its folder and date. Even groups outside the two-minute matching window can be sampled. Use a matching event folder name if either camera lacks a time zone.
2. Choose **Analyze audio**. Approve the optional decoder and NumPy installation if prompted. Audio stays local. Listen for distinctive shared sounds when picking footage, such as a slate or speech. Reused music can produce misleading matches.
3. Read the signed correction. For example, if the target timestamp is 17 seconds ahead and the cameras started together, the correction is **−17 s**. **Use once** applies it to the selected group in this comparison. **Save correction** requires confirmation and reuses it for this ordered pair of models, watched folders, volumes and clock basis. **Undo session change** drops a temporary override. **Clear correction** removes a saved setting for the pair. Returning to comparison clears group checkboxes.
4. Check the adjusted tracks and select the groups again. The reference stays at zero. For fixed offsets, confirm the editable whole seconds in **Plan combined shoot**. The correction affects matching and local ingest names and folders. Original timestamps, camera hardware and media stay unchanged. A correction cannot establish a match without timing evidence.

**How to read the evidence.** The app samples up to eight pairs across the shoot, trying nearby and corresponding clips and using successful measurements to predict later matches. It compares up to the first 120 seconds of each recording with up to 60 seconds of audio lag. Shared time is the aligned analysis window. The score measures waveform correlation, not probability. The correction is reference start minus target start minus audio lag (target elapsed time minus reference elapsed time at the same sound). Both starts use UTC when possible and wall time otherwise. The fixed correction is the median rounded to seconds, limited to ±24 hours.

**Confidence and limits.** One accepted pair gives medium confidence. High confidence for a fixed correction requires at least two pairs using distinct recordings with scores of 0.55 or above and a total spread of at most one second. The drift checks above take priority for longer samples. Weak, silent or ambiguous audio cannot supply a measurement. Failed analysis leaves previous settings intact. Check for drift, changed time zones and duplicate exports. Use once if camera bodies share a model and folder. Profiles in local `camera-clocks.json` cannot identify serial numbers or track drift. Calibrate again after resetting either clock. For frame-level editing use the separate audio synchronization workflow.

### Combine footage from multiple cameras

1. In **Command center → Incoming shoots**, select one dated camera group as the reference. Choose **Compare cameras**. The app compares each candidate directly to that reference across the available watched folders. The previous-import filter still applies.
2. Select a row to compare the two recording tracks. Read the clock basis above the bars. Capture windows in the group labels use the original recorded times. The chart uses UTC when both groups have explicit offsets. Otherwise it compares recorded wall times and flags the clocks for review. A short tick can indicate an unknown duration.
3. Check the additional groups to include. Each starts unchecked. **All clips in the reference and checked groups** enter the plan, including clips outside the overlap. Choose **Plan combined shoot**. Edit the shared shoot name and layout, then check each camera label and clock correction.
4. Choose a primary destination and optional backup. **Preview shoot → Review & approve** lists paths and companions before you authorize copies. Each camera gets a separate folder within the same project, even when the sources share a watched root. Recovery uses the combined receipt.

**Timing evidence.** Library Sorter compares individual clip start times and indexed durations. It merges overlapping spans within each camera before totaling simultaneous recording time. Gaps between clips contribute nothing. For matching event names it also suggests starts within two minutes, including footage without a usable duration. A nearby start is weaker evidence than an overlap. If an event name is generic, both sides need explicit offsets and actual overlap. Conflicting named events are excluded.

**Limits.** Comparison uses capture metadata and any approved clock corrections. Audio analysis runs only on request. Manual clock corrections affect routing and names during preview. They do not rerun candidate matching. Camera identity uses model labels. Unknown models, undated groups and additional groups from the same model need separate review. Use **Plan selected shoot** when times disagree or a camera is missing.

### Review incoming shoots

1. In **Indexing dashboard → Watched folders**, add a folder or use **Check now** on an existing watch. Scheduled and live passes save capture details locally by video version. Existing watches need one pass with 04.64 to populate older footage.
2. Choose **Command center → Incoming shoots**. Select a group to inspect filenames, timestamp evidence and the proposed folder. Hover over a file to see its full path. The list shows 100 groups per page and previews up to 100 clips per group. The final review lists every planned copy.
3. Choose **Plan selected shoot**. Edit the shoot name, camera label, clock correction or layout if needed. Select a primary destination outside watched folders and optionally a backup on another volume. Use the regular Ingest center for unrestricted camera imports and proxy workflows.
4. Choose **Preview shoot**, then **Review & approve**. Check all paths, companions, capacity and notes. Only **Start verified ingest** approves copies. The app rechecks the watched root, source versions, protected project boundaries and destinations. Keep the originals for receipt-based undo in Recovery.

**How grouping works.** Each watch is separate. Suggestions use a folder name, embedded camera model and the camera's recorded calendar day. A gap of at least three hours starts another session. Two devices reporting the same camera model can end up together. Unknown cameras and undated clips stay separated by parent folder. Missing, conflicting or estimated dates appear as Undated. The app does not substitute file modification time. A clock correction changes routing during preview without regrouping the selection.

For example, footage under LA COMIC CON suggests the Convention layout with a folder such as `Event - LA COMIC CON/01_Event/2026-09-26/Video/Canon EOS R50`. Source subfolders may follow. Other groups default to Standard. Only selected videos and their supported same-stem companions enter the plan. A matching still can determine routing for a Live Photo. A different unselected video with the same stem requires manual review.

**Previous imports.** An exact source version with a completed camera copy receipt is hidden by default, even if only one destination received a copy. Use **Include previous imports** to plan another destination or recheck matches. A receipt records past work and does not establish that a backup still exists. Protected or unavailable footage can appear as a suggestion and fail preview. This feature organizes watched video groups. Standalone photo and audio imports remain available in Ingest center.

### Follow incoming footage

Existing watched folders start listening automatically while the Windows app is open. Open **Indexing dashboard → Watched folders** to see the Monitor column. Hover over a monitor cell to see how many changes are settling or queued. Close the manager to allow indexing. The dashboard button counts outstanding changes, including previous paths after a rename.

- **Live** means Windows directory notifications are active for this folder and its subfolders. Repeated writes to the same path restart the wait. Pause or remove a watch to stop listening.
- **Settling** means a new or modified clip needs two matching observations at least 20 seconds apart, a nonzero size and a successful Windows check for open writers. Interruptions between writes can still look like a completed file. For sensitive imports, finish copying outside the watched folder before moving footage in.
- **Queued** means a change can be checked at the next idle opportunity. After the first inventory, a live pass checks only the reported paths, including removals and renames. It rechecks the drive, folder and file version. Missing paths are marked in the catalog. Originals are never removed by the monitor. The normal folder schedule stays in place.
- **Scheduled** means live notifications were unavailable or interrupted. The app retries after 30 seconds. **Catch-up** indicates the 4,096-path queue limit was reached. Scheduled inventory covers gaps, including changes during downtime, dropped events and whole directories moved in. Pending events are held in memory. Saved scan results survive restart.

Detection and indexing run separately. The app checks Windows events about once per second and checks the idle queue every 30 seconds. Full scans that are already due take precedence. **Check now** runs a manual inventory if you need a completed import sooner.

### Watch multiple video folders

1. Open **Indexing dashboard → Watched folders** while the worker is idle. Your 04.61 watch carries over automatically. You can also open this list from **Batch index**.
2. Choose a priority and interval, then select **Add folder** and confirm the path. Repeat for each folder. Subfolders are included. Library Sorter rejects duplicate and overlapping watch roots on the same volume.
3. To change an existing schedule, select its row, change the settings and click **Save schedule**. Use **Check now** for an immediate manual scan, including first-time setup if needed.
4. Close the manager and leave Library Sorter open on Command center, Storage or Duplicates. The tray also works on these pages. Keep Windows awake and close modal dialogs.

A new folder is due at the first idle opportunity. Each interval starts when that folder finishes. The choices are 5, 15 or 30 minutes and 1, 3, 6, 12 or 24 hours. These are minimum intervals. The app processes one eligible folder at a time. For example, set a camera inbox to High every 5 minutes, phone imports to Normal hourly and an external archive to Low daily.

Each priority step gives a 15-minute advantage among due folders. A Low folder overdue by more than 30 minutes can go before a newly due High folder. Offline or ambiguous volumes wait without blocking other drives. The app rechecks the original folder identity even when drive letters change. Refresh the manager to see recent results. Hover over details for recorded issues.

**Pause watch** and **Resume watch** affect only the selected schedule. **Remove** leaves original media and search data in place. Starting a different manual batch keeps existing watches. The dashboard shortcut **Watch folder** still enables the current completed batch with a default 15-minute interval. Multiple schedules share one atomic checkpoint file. Older builds cannot read the multi-folder format.

The app checks eligibility every 30 seconds. Scheduled scans take priority. After five minutes without keyboard or mouse input, a low-priority worker checks for two quiet resource samples. A reported load of 85% or more delays startup by two minutes. Missing counters are ignored. The selected Performance mode controls pacing during the scan. Input returns the worker to you at a checkpoint. The next idle pass refreshes inventory and reuses finished clips. An interrupted clip may start over.

Each scheduled check reads the folder inventory, even if nothing changed. Only unscanned video versions need decoding. Files modified within two minutes are deferred to a later pass. This delay cannot guarantee that a copy has finished, especially when copying preserves older timestamps. Keep active transfers in a staging folder outside the watch when possible. Original files stay in place. Automatic passes use installed tools and local models only.

- **Check now** in Watched folders or **Check again** in Batch index runs a manual pass and retries previously failed versions. Automatic passes keep failures for review until the file changes or a manual retry succeeds.
- **Stop scan** suspends the watch until you choose **Resume watch** or resume the batch manually. **Stop watching** in the dashboard disables recurring checks when the worker is idle. Both preserve indexed clips.
- A disconnected drive can resume when the original volume and folder return. A changed folder identity or missing tools need manual attention.

### Check indexing progress

Open **Indexing dashboard** in the desktop header. You can close the dashboard while a batch runs. Use **Pause**, **Resume** or **Stop scan** to control the batch. When idle, open **Batch index** to scan a folder or **Find footage** to search.

**Drive coverage** counts cataloged video locations, including saved offline copies. Each path counts once, so a backup on another drive has its own progress. Files outside the catalog are excluded. Searchable means the saved scene data has matching search records for the cataloged version. This check uses local metadata without reopening the originals. An offline search hit still requires its drive for playback. Footage time adds the known durations of searchable clips. The frame count shows how many samples represent them.

- **To scan** counts supported videos without a usable scan.
- **To prepare** counts older previews that Find footage can prepare for search.
- **Review** includes unsupported formats and incomplete search data.

**Batch progress** includes new scans, reused results and failures. A finished batch can leave gaps in coverage. Coverage refreshes about every ten seconds during indexing and again on completion. Processing speed uses the latest twelve successful new scans at most, excluding clips interrupted by a pause. After three timed scans, estimated finish projects that pace over the remaining batch. It disappears while paused. Long clips, cache hits and drive speed can shift the estimate.

### Index a shoot overnight

1. Open **Command center → Batch index** or **Asset library → Batch index**. Leave automatic resume enabled for unattended runs. Choose a local data folder such as **LA COMIC CON**, check the path and confirm. A batch covers that folder and its eligible subfolders. One saved batch is supported at a time.
2. The app refreshes archive metadata for the folder and reads supported videos to build scene previews, timestamps and local visual search records. First use may require installing media tools and downloading the recognition model. It loads the model once per batch, only if a new supported video needs it. Original files stay in place. Use **Index media** separately for full duplicate fingerprints and photo previews.
3. Watch the clip counter and **Operations**. Leave the PC awake. You can minimize the app or hide it in the tray. **Pause** holds the active job. **Stop scan** keeps completed results and waits for **Resume batch**. Closing to the tray keeps the job running.
4. When finished, use **Asset library → Find footage**. Reopen **Batch index** for the most recent counts and up to 50 review items. **Check again** refreshes the inventory and retries failed clips. **Choose folder** starts a different batch after completion. **Forget batch** removes the job and its summary only. To stop an unfinished batch and change folders, stop the scan first, then forget it.
5. Reused clips already have a saved scene scan for that drive, relative path and file signature. Rechecking a folder does not reread unchanged videos for recognition. Renamed or moved files can require a new scan. Older scans without searchable vectors follow the migration steps below. Files added after inventory are picked up on the next check.

**Recovery.** A completed clip is the checkpoint. If interrupted, the app refreshes the inventory, skips finished versions and restarts the interrupted clip from its beginning. Counts describe the latest pass, so earlier completed clips appear under Reused. With automatic resume enabled, the app checks at launch and about every 30 seconds while idle on Command center, Storage or Duplicates, including in the tray. Reconnect the original drive. Its mount letter may change, but its volume and folder identities must match. A replacement folder or missing recognition tools require manual attention. Automatic resume never installs packages or downloads a model. This feature does not schedule recurring runs or wake a sleeping PC.

**Coverage.** Drive roots, system and synced folders, unsafe links and protected entries follow the archive scanner’s exclusions. Unreadable or unsupported videos are reported for review. Scene recognition samples up to 48 frames per clip. A completed batch cannot guarantee every shot is searchable.

### Search by description

1. In **Asset library**, select an indexed video and choose **Scan scenes**. For a whole folder, use **Batch index** instead. A normal file index or a single Auto-tag preview alone does not add a video to this search.
2. Choose **Find footage** and describe something visible, such as “a white helmet on a wooden workbench” or “a crowded convention hall with red lights”. Use short phrases. **Find shots** compares your description with sampled frames across all current scene scans, including disconnected drives. Library filters do not restrict this window. Use ordinary **Search** for exact names, dates, tags or camera filters.
3. Results show up to 50 matches ranked by cosine similarity, with the strongest frame per estimated scene. Select **Include adjacent frames** and run the query again to allow multiple samples from a scene. Choose **Copy time** or **View scene** to open the matching sample in Scene review.
4. Higher scores indicate closer visual matches. The scores are not probabilities. Even an unrelated query can return results. The model compares individual images, so it can miss a brief appearance or an action spanning multiple frames. It does not search dialogue. Hiding a suggested label changes tag search only.

**Offline coverage.** Searches use the local model installed by Scan scenes. Queries are not saved or uploaded. Each new scene scan stores a 512-value visual representation per sample (2 KiB per frame) in the local history database. The first search builds these records for older scans from available cached previews. Completed clips are kept if you stop. When older scans lack previews, the window reports how many scans it skipped. To rebuild one, reconnect its drive and use **View scenes → Remove scan**, then **Scan scenes**. Removing a scan also discards its frame corrections and search records. Clearing thumbnails alone leaves existing search records and timestamps usable. Reindex changed files to exclude obsolete versions.

### Find a moment inside a video

1. Open **Command center → Asset library**. Select a video and a connected, indexed location. Choose **Scan scenes**. This reads the entire selected video in an isolated decoder. Allow the same local model setup as Auto-tag and the video decoder dependencies if prompted. Nothing is uploaded. Long videos can take time.
2. **Scene review** shows estimated scene numbers, frame times and suggested labels. Select a row and choose **Copy time** for minutes, seconds and milliseconds. Uncheck an incorrect label on that frame and **Save changes**. Check it again to restore. Closing without saving discards pending corrections.
3. Search for `scene:workshop`, `scene:"3D printing"` or `scene:helmet camera:R50`. Use **Add filter → Video scene** to build a query and **Save as** to keep it. **View scenes** opens at the first matching sample for a scene label. Multiple scene terms may occur at different times within the same file version. General search and `visual:` include scene and preview results. Corrections in each view are independent. `tag:` still matches manual tags only.
4. Select **Scene scans** to find previously analyzed clips, including those without a strong match. Results persist in the local history database by drive, path and file version. **Remove scan** forgets that version’s scene results and corrections. You can then rescan it. Originals, manual annotations and Auto-tag results stay in place.

**Coverage and storage.** The decoder checks for cuts at up to four samples per second. Recognition uses up to 24 periodic samples and 24 scene representatives, with overlapping timestamps counted once. Long clips receive wider spacing. Brief appearances, gradual changes and very short cuts can be missed. Use the times as review cues. Failed or cancelled scans do not save partial results. Scene thumbnails share a 128 MiB limit across scans. If the cache fills, new scans still save labels and timestamps. Clearing thumbnails in Media catalog also clears scene images while keeping the searchable records. Review works offline. Scanning requires the source.

### Find footage by what is in the frame

1. In **Command center → Asset library**, select **Index media** and allow offline previews. If you already have previews, skip this step. Audio and items without a cached image cannot be classified.
2. Select **Auto-tag**. This opt-in action covers **all** eligible cached previews across drives, including offline drives, regardless of the current filters. Start with **Start.cmd** to allow installation into the app environment. First use requires internet access for missing packages from PyPI and roughly 156 MB of verified [CLIP model files](https://huggingface.co/Xenova/clip-vit-base-patch32/tree/6b7c523703ae26e39be4b03774966f8571c7f523) from Hugging Face. After setup, classification runs locally on the CPU. Damaged or missing model files require another download. Images and filenames stay local.
3. Select **With visual tags**, **Helmet shots** or **Workshop shots**. Try **Add filter → Visual suggestion** or type `visual:cosplay camera:R50`, `visual:"3D printing"` or `visual:outdoors -visual:crowd`. Use **Save as** for a recurring search. General search includes visible suggestions. The `tag:` filter still searches only manual tags.
4. Pick a tile and location, then **Review tags**. Uncheck a suggestion to hide it from search for that version. Recheck it to restore. Copies in other locations can still match. Automatic suggestions never change embedded metadata, manual annotations, file placement or cleanup decisions.
5. Run **Auto-tag** again after indexing more media. Completed previews are saved incrementally, including previews with no strong match. Unreadable previews can be retried. Stopping leaves completed results in place. Clearing thumbnails does not erase the saved suggestions.

**Auto-tag coverage.** The model ranks a fixed set of labels against one thumbnail per file version. Up to three labels can appear. A video thumbnail represents one frame and can miss most of the action. A suggestion is a search aid and may be wrong. Confirm important matches visually.

Supported labels include helmet, cosplay, workshop, painting, 3D printing, convention, stage, crowd, portrait, camera, vehicle, outdoors, forest, beach, city, flowers, architecture, animal, food, document and screen. The app stores predictions and hidden choices in the local history database. See `visual_tags.py` for the prompts, thresholds and pinned model checksums.

### Build a smart collection

1. Open **Command center → Asset library**. Start with **LA Comic Con**, **Canon R50**, **Berserk Studios productions**, **Footage outside projects**, **Backup review**, **Captured in the last 30 days**, **Picks** or **Offline archives**.
2. Use **Add filter** or type a search. Choose a media type and scope. Press Enter to see the matches.
3. Choose **Save as** to keep your search, type and scope in the local Reports directory (`smart-collections.sqlite3`). **Update** changes or renames a custom rule. **Clear** resets the view. **Remove** forgets only the custom rule. Built-ins stay available and no collection action moves or deletes media.
4. Index new folders to bring them into the library. Results recalculate when you select a collection, search or finish indexing here. While the view is idle, a detected drive change or new day also refreshes results. After editing metadata elsewhere, reopen the collection or press **Search**.

| Search | What it finds |
| --- | --- |
| `"LA Comic Con" camera:R50 -path:proxies` | R50 media matching the phrase, excluding any group with a path containing “proxies” |
| `event:"LA Comic Con" ext:mov from:2026-10-01 to:2026-10-31` | October clips by recorded capture date, including both endpoints |
| `tag:"Stage left" stars:4+ flag:pick` | Picks with at least four stars and the exact comma-separated tag |
| `project:"Helmet" drive:Studio -flag:reject` | Studio drive matches linked to a Helmet project, excluding groups with a rejected location |
| `last:7` | Captured today or during the preceding six calendar days |

Use `date:2026-10` for a partial capture date and `hash:` followed by part of a SHA-256 value to look up content. Search ignores case. Positive terms must match together at one location. A leading minus excludes the entire asset if any location matches. Matches show all known locations. Missing metadata can leave a file out of a filtered view.

**Footage outside projects** checks for a saved production link. It cannot tell whether a clip was edited elsewhere. **Backup review** flags fewer than two distinct indexed volumes currently online, including the original. Files with no hash can appear separately. Two volumes can share a physical disk. Always use **Verify copies** for live evidence before deciding what to keep.

### Find an asset and check its copies

1. Open **Asset library**. The gallery combines supported photos, video and audio from the archive catalog, import and transfer receipts, and saved production revisions. It reads local records without crawling your drives.
2. Choose **Index media** for each folder you want to fingerprint. This reads full files, updates the archive index and saves SHA-256 identities for the measured versions. Large folders can take hours. Optional thumbnails use the shared local catalog cache. The first preview setup may download media dependencies. You can decline and use file type tiles instead.
3. Search names, paths, dates, tags, events, camera details, drive names, revision names or SHA-256. Filter for multiple locations, production projects, online drives, offline-only assets or unmeasured files. A search match on one location brings up the whole group. A connected drive does not guarantee the file is still present.
4. Select a tile. Use the location selector to inspect each version and **Show folder** to open a connected, unchanged location. The inspector lists saved project revisions and up to 50 recent transfer records for the content, including recorded undo states. A revision reference can survive a move or replacement. Use **Media catalog** to edit tags, events or ratings.
5. **Verify copies** reads each available listed version again, checks hashes and counts distinct Windows-reported disks. The count includes the original. Two partitions on one disk count once. Unknown storage and disconnected drives do not add disk credit. Use **Ingest center → Check cards** before considering card reuse.

**Grouping.** Files with matching saved content hashes share a tile. Versions without a bound hash stay separate, even if names match. Use **Index media** to refresh older 04.53 folder fingerprints and moved media. Verifying an individual unmeasured file also saves its identity. Metadata, thumbnails and project links use the volume, relative path and recorded file signature. Grouping never deletes, rewrites or relinks media. Reindex after changes. A saved hash describes a past observation and verification can expose a subsequent mismatch.

### Compare media before ingest

1. If you moved files outside Library Sorter or have a separate archive, choose **Media identity → Index archive folder**. Select a data folder below the drive root. This refreshes archive metadata and reads supported photos, video, audio and sidecars to store SHA-256 identities locally. Reindex after moves or edits. Large libraries can take hours. An interrupted fingerprint pass keeps the previous fingerprints even if the metadata catalog has already refreshed.
2. Check the incoming camera folders, enter the shoot name and choose the workflow and destination folders. **Media identity → Compare selected media** reads the eligible incoming files. It searches available saved fingerprints from indexed folders, completed copy and move receipts, whole-folder transfers, production recovery and Whole PC duplicate scans. It does not automatically crawl all connected drives.
3. Select a row for the full content hash and matching locations. Search by incoming path or hash. A renamed clip or a clip on a different card can match. Editing metadata or re-encoding changes the bytes and creates a different identity.
4. Leave all skips unchecked to keep the usual import. To omit individual standalone files, check **Skip** and inspect **Selected skips** across all pages. **Preview with skips** applies those choices only to this preview. Review the omitted paths in the scan notes before approving. A normal **Preview shoot** starts over without skips.

| Status | What it means |
|---|---|
| Verified | At least one existing file was read again and matched. Skipping also requires a matching file under every chosen destination folder on volumes separate from the input sources. |
| Offline history | A stored identity points to an offline or ambiguous volume. Reconnect and compare again. |
| Unverified | Recorded locations could not be confirmed. Check the paths or reindex. |
| Incoming repeat | Multiple incoming paths contain identical bytes without a known external match. Each keeps its place in the shoot. |
| New | No matching location was found in the available records. Unindexed copies may exist. |

A skipped file is omitted from this shoot and proxy generation. Library Sorter rechecks the source and supporting matches during planning and workflow execution. Keep intentional variants and assets needed in another project even when the bytes match. Grouped companions and empty files cannot be skipped. No files are deleted, merged or relinked. An identity match creates no new copy receipt and grants no card readiness credit. Continue to use **Check cards** for backup verification.

### Repair missing camera copies

1. Connect the original cards and their destination drives. In **Ingest center**, check the relevant DCIM rows and choose **Check cards**.
2. If the result needs review, choose **Preview repairs**. The preview considers all unresolved files in the check, including those on other pages or hidden by filters. It reads local camera receipts and checks the original card bytes, destination folders and Windows disk identities. Exported reports cannot instruct the app to write files.
3. Review every source and destination, the total bytes and the free space per volume. Each destination must keep at least 1 GiB free. **Cancel** leaves files untouched. **Repair missing copies** rechecks the plan and creates only missing files in the original import folders. The app verifies each new copy with SHA-256 and then checks the cards again.
4. Inspect the new result. A successful repair can still leave unrelated review items. Keep originals. If interrupted, look for the CAMERA-REPAIR batch in **Recovery** and check the cards again. To undo that batch, keep the unchanged original card and destination connected. Undo retains verified copies in recovery storage.

**Scope.** The planner aims for two verified destination disks per file, separate from the cards. It prefers the newest eligible receipt per disk. If a primary file exists and its backup is missing, only the backup needs space. If both are missing, the original card can supply both. Extra historical replicas beyond two disks are outside this repair.

**When no repair is offered.** Existing files, including mismatches, are never overwritten. Investigate them separately. Reconnect offline drives. If the original destination folder is gone or replaced, or a file has no camera receipt, use the normal ingest preview with a suitable new destination. Unknown disk identities and partitions sharing one physical disk cannot establish independent coverage.

### Check a camera card after offloading

1. In **Ingest center**, preview and approve a shoot with a primary and a backup on separate physical disks. Keep the original cards, primary and backup connected. Stop recording and close apps that might change these files.
2. Check only the mounted root DCIM folders you want to audit. Choose **Check cards** and confirm the listed volumes. This inventories **every folder on those volumes**, including files outside DCIM. Use this on dedicated camera cards. Manual subfolders and MTP-only devices cannot establish whole-card coverage.
3. Allow time for full reads of imported originals and recorded copies. You can pause or stop at a checkpoint. A stopped check gives no new verdict. If files or mounts change, reconnect the drives and check again.
4. **Needs review** opens first when anything is unresolved. Select a row for paths, disk numbers and hash evidence where available. Use **All entries** to inspect verified files too. The local Reports folder keeps a dated JSON snapshot named `card-check-*.json`. These reports contain private paths, volume identities and hashes.

| Finding | Next action |
|---|---|
| No camera receipt | Review the file separately. Preview the original shoot for eligible files. Manual copies and files outside the import policy earn no automatic credit. |
| One disk only | Reconnect the backup or complete the same shoot with a separate backup destination. Two partitions on one disk count once. |
| No proven copy or disk identity unknown | Review the evidence. Reconnect missing disks and investigate mismatched copies without overwriting anything. Unknown and unsupported storage topologies cannot prove independence. |
| Cannot inventory, no readable files or source unavailable | Keep the card. Check protected, hidden, linked or inaccessible entries separately, including Windows system folders. An incomplete inventory cannot pass. |
| Verified | The current source and at least two matching completed camera-copy receipts passed SHA-256 checks on separate Windows-reported disks away from the selected cards. |

The check looks across recorded imports by volume and relative path. It can count any qualifying pair, regardless of which shoot or destination fields are currently displayed. Extra missing or stale copies can still appear in the evidence. The check cannot detect every shared hardware failure domain, guarantee that footage decodes, or predict later changes. Inspect the actual hardware and sample the media. No card formatting, erasure or automatic cleanup is included.

### Ingest a shoot

1. On the command center or in **Organize**, choose **Ingest center**. Check the camera folders for this shoot. Use **Add folder** for locally exported media. The card estimate comes from discovery and can include prior imports to unrelated folders.
2. Enter a shoot name such as LA COMIC CON. Give each camera a unique name and correct any clock offsets in seconds. A single detected card can suggest a saved or inferred workflow. With multiple cards, explicitly choose the workflow for the whole shoot. Standard copies only, with an optional second destination.
3. Pick primary and optional or required backup folders on different volumes. Different volumes can share one physical disk. For an independent backup, use separate hardware. Choose proxy storage for a workflow with video proxies. Proxy space varies and is excluded from copy totals.
4. Choose **Preview shoot**. The desk counts every new destination copy. One new clip going to two drives counts twice. Each destination shows how much space the new copies need and how much should remain. The plan reserves 1 GiB on volumes receiving copies. If the primary already exists by receipt and the backup is missing, only the backup needs new space. The workflow rechecks matching files against saved hashes.
5. Choose **Review & approve**. Inspect the actual paths, capture dates, scan notes and proxy settings. **Start verified ingest** authorizes the displayed plan. Changes require another preview. Keep drives connected until the workflow finishes. Pause and Stop take effect at checkpoints. Run now bypasses idle waiting for this job.
6. Progress measures verified new copies. Rechecks and proxy work can continue after the copy bar fills. **Recent shoots** lists the latest 25 readable workflow reports with their last recorded state. A stopped or failed run can leave verified copies. Inspect Recovery and the report before previewing again with the same settings. Keep originals until you have checked the results.

### Connect a camera or drive

1. Leave the Qt app open on Windows, including in the tray. Insert an SD card or connect a camera in USB storage mode. **Devices** shows the card count once discovery finishes. Tray alerts follow your notification preference.
2. Open **Devices** and select the drive. Check the path and camera name. A folder like 100CANON or a DJI_ filename is a hint. Video suggests Convention video or Shorts for DJI. Photos without recognized video suggest Photography. Choose another workflow or Standard import at any time.
3. For a dedicated card, enter a name such as R50 and adjust the clock in seconds. **Remember card** saves the name, offset and workflow name in Reports/camera-devices.json. The volume identity follows drive letter changes. Settings belong to the card, so check them if you reuse it in another camera. **Forget settings** clears that preference.
4. Choose **Review import…**, enter the shoot name, check the template and choose destinations. Add other cameras if needed. Preview the plan and approve only after checking the paths. Connecting a drive never starts a transfer, deletes media or approves a workflow.

Discovery checks mounted local fixed and removable drives about every four seconds when idle. It inventories only root DCIM folders on arrival. Large cards take longer. **Refresh devices** checks again after recording more files or if a drive was still mounting. For a different media folder use **Organize → Camera import → Add camera folder**. Phones and cameras shown only as portable devices (MTP/PTP) have no local drive letter. Use a card reader or export to a local folder first.

**New or changed** counts eligible files, including paired sidecars, without a completed camera copy receipt matching this volume, relative path and file metadata. A previous copy to any destination counts. This estimate cannot prove the contents or backup still exist. A missing or changed destination can change the actual plan. The preview checks selected destinations and includes scan notes. Keep originals until verified copies are safe.

**Hardware check.** Use a spare card with a photo and a short video. Check that insertion shows one card, cancel review and confirm the originals are untouched. Reconnect, approve a test copy to a disposable destination and refresh. Unchanged files should now be recorded. Add one clip, refresh and check that only the new clip and its eligible companions count as new. Disconnect only when idle.

### Automate a shoot

Open **Organize → Camera import → Workflow**. Select a preset or choose a folder template, backup requirement and proxy size. **Save as** stores these choices under a new name in the local Reports folder. The workflow references the template by name. Review its current layout each time. **Use workflow** applies your choices for this shoot. **Import only** returns to the original camera import controls.

| Preset | Template | Backup | ProRes Proxy long edge |
| --- | --- | --- | --- |
| Convention video | Convention | Required | 1280 px |
| Shorts | Shorts | Optional | 960 px |
| Photography | Photography | Required | Off |

1. Select mounted camera folders or add a local media folder. Name each camera and check any clock corrections. Enter the shoot name, for example **LA COMIC CON**.
2. Choose the primary parent and any backup parent. A required backup must be on another volume. For independent protection, use a different physical disk. Two partitions can share one disk.
3. Choose **Preview workflow**. If proxies are enabled, choose storage outside the card and shoot folders. Install optional media tools through Browse footage before a video run. Allow room for ProRes files.
4. Review the capture order, planned destinations, skipped items and proxy sources. **Run workflow** approves this plan once. Keep the camera and drives connected. Open **Operations** to monitor the work. Stop and pause take effect at checkpoints, which can be between large copies.
5. The importer checks the plan, verifies new copies against the source with SHA-256 and checks returning matches against their recorded digest. It keeps media companions together. After both requested destinations pass, only primary videos are used for proxy creation. Camera originals stay in place.

**Recovery.** Reports contains a local `workflow-*.json` summary and a separate camera receipt when new copies were made. A failed or stopped workflow keeps verified outputs. Check **Recovery** for uncertain entries before retrying. To continue, preview again with the same cards, labels, offsets, template, shoot name and folders. Matching copies are rechecked and existing valid proxies can be reused. The workflow requires fresh approval after a restart. It does not enqueue unattended file writes.

Use **Recovery** for a camera batch and **Media cache** for generated proxies. Keep originals for undo. A workflow creates organized media copies, including any requested backup. It does not create a production revision or a restore package. To attach proxies in a timeline, use the same size and storage folder in its proxy dialog.

### Read the Operations dashboard

Open **Operations** in the Qt footer. **Run queue** keeps this window open. **Close** returns to the desktop while work continues. Use **Pause**, **Resume**, **Run now** when waiting for idle time, or **Stop queue** to control the current run. Queue order and file handling follow the same rules as before.

- The six graphs sample the Windows system about once per second while this window is open. The last minute stays in memory. CPU, busiest GPU engine, physical memory and busiest disk use a 0–100% scale. Read and write rates cover all physical disks and all apps. Each rate graph scales to its own visible maximum. Missing samples leave gaps and unavailable readings show a dash.
- The activity area shows elapsed wall time and the current job. A transfer reports its own copy speed and copy ETA when available. A queued proxy reports progress for the current encoding or verification phase. Archive verification advances by bytes in completed, checked files. A large file can take time before the next update.
- Phase ETA needs at least two seconds of advancing measurements and disappears after eight seconds without an update. A pause, idle wait or phase change can interrupt the estimate. Unknown totals such as inventory and duplicate discovery use live messages. There is no whole-queue completion forecast.
- **This run** counts finished attempts, including failures, against the current run plus remaining eligible work. Adding or removing pending jobs changes the total. The adjacent counts cover all retained jobs.
- **Queue history** shows the latest 200 attempts, including retries, with local start times, outcomes and elapsed times when known. Attempts begin when a worker claims the job. Closing the app unexpectedly can leave the end time unknown. Opening the queue recovers abandoned attempts. Removing an entry deletes its associated history. Existing 04.46 entries keep their order and status. Earlier attempt times cannot be reconstructed.
- **Session history** lists activity from this app session. Resource samples are never added to the local queue database.

**Desktop check.** Start a queue with two disposable clips, inspect the charts, pause and resume, then close and reopen Operations. Check the result in Queue history after restarting the application. If Windows does not expose a GPU or disk counter, the other readings can still work.

### Queue a production session

Open **Operations** in the Qt footer. Add **Inventory** first if you want a fresh index, then **Duplicates** and any media work. Use **Up** and **Down** to change the order of waiting jobs. Select a row to review the scope and latest result. **Run queue** starts one worker. The current Performance and idle settings apply. A waiting queue occupies the worker. Keep Library Sorter open while it runs.

| Job | Scope and restart behavior |
| --- | --- |
| Inventory | Index connected drives. Reuse the job's saved drive checkpoints when drives and index still match. The current unfinished drive may repeat. |
| Duplicates | Compare files on connected indexed drives at the chosen minimum size. Rebuild groups using eligible cached hashes. The latest completed comparison replaces the previous report. |
| Proxies | Choose source videos, a size and a destination outside weekly sources. Completed proxies with matching receipts and file identities are reused. An unfinished clip starts again. A changed destination or source can fail the job. A hard shutdown can leave a partial folder. |
| Archive | Select a package containing production.json. Recheck the entire interrupted archive to establish current integrity. Completed queue entries are historical. |
| Backups | Recheck all registered copies of a saved revision. Missing or unverified locations need review in Projects → Backups. |

**Stop queue** stops at a checkpoint and keeps pending work. Reopen **Operations** after a restart and press **Run queue**. A previous running entry becomes **Interrupted** once the worker lock is free. Nothing starts solely because the app reopened. A failed job lets other jobs proceed. Fix the issue, choose **Retry** and run the queue again. **Remove** forgets the entry only. An associated scan checkpoint must be resolved first. Use the queue to resume queued scans. Manually completing or discarding their checkpoint in Command center can cause the queue to start the scan again.

Jobs added here persist locally in `workloads.sqlite3` under Reports, including selected paths and file identities. Keep this database private. The queue stores no shell commands. It excludes deletion, cleanup, transfers and restores. Immediate actions outside Operations remain separate. Queued proxy creation leaves saved project revisions unchanged. To attach generated proxies, choose the same size and folder in the project's proxy dialog and reuse them.

**Restart check.** Queue two disposable clips as one proxy job. Stop during the second clip, reopen Operations, and run again. Check the reuse count and both proxy receipts. Test archive integrity with a separate disposable package.

### Save heavy work for idle time

In **Performance**, check **Wait for 5 idle minutes and available resources**, then select **Apply**. This is off by default. Start a drive inventory, indexed duplicate comparison, proxy batch, archive verification or **Verify all** in production backups as usual. The preference applies to new jobs. A proxy batch can override it before starting. The idle option in **Scan schedule** also enables this behavior for that scheduled run.

1. Leave Library Sorter open and keep the selected drives connected. After five minutes without keyboard or mouse input in the Windows session, the worker checks for two readings about two seconds apart with all available CPU, RAM, disk and GPU readings below 85%. Missing counters are ignored. Without counters, Windows inactivity alone qualifies. If Windows cannot confirm inactivity, use **Run now**.
2. When input returns, work waits at the next eligible checkpoint. It resumes after inactivity and another resource check. Long reads can delay a pause. During processing, the selected performance mode controls speed. High load alone can slow Auto without repeatedly suspending a job because of its own usage.
3. **Run now** bypasses the idle and resource checks for the current job only. A manual pause still requires **Resume**. **Stop** or **Cancel** remains available while waiting. A stopped proxy batch keeps completed proxies. Run the batch again to reuse verified outputs.

This works in the current session. A waiting job occupies its worker and a paused scan can hold the scan lock. Use **Operations** to persist proxy or verification jobs across restarts. A scan stopped before its first checkpoint may have no saved work. Library Sorter does not schedule file moves, cleanup, archive creation, backup copies or restores through this option. Adding a backup location still verifies it immediately.

**Quick test.** Enable idle waiting on a small proxy batch. Confirm that the dialog shows a wait message, then select **Run now**. Repeat without overriding, leave the PC alone and check that processing starts. On a longer batch, return to the keyboard and watch for the wait message before canceling.

### Keep editing while Library Sorter works

In the Qt desktop, select **Performance** beside **Operations**, choose a mode and press **Apply**. During a slowdown the same button reads **Easing off**. Open it to see the current scan's latest readings. Your choice applies to an active background scan and becomes the local default for future scans and proxy batches. In **Editing proxies**, use **Batch performance** before starting to override the default for that batch. Hover over the proxy progress bar for the latest readings.

| Mode | Behavior |
| --- | --- |
| Auto (default) | Samples available Windows counters about every two seconds. At 85% load the worker waits 60 ms per 100 ms of work. At 95% it waits 150 ms. Two readings below 75% clear the delay. |
| Editing | Uses the longer delay even without Windows counters. Try this while scrubbing or rendering in another app. |
| Full speed | Removes the manager's delays and sampling. Scheduled low priority still applies when enabled. |

Auto uses the highest reading across CPU, physical memory in use, busiest physical disk and busiest GPU engine. Some drivers and Windows installations omit counters. Missing readings are ignored. Two consecutive empty samples clear throttling. Readings stay local and include other programs and Library Sorter itself.

Workers yield at checkpoints, so long individual reads and frames can take longer. These modes do not cap memory or reserve hardware. They leave interactive playback, transfers, recovery, cleanup and Classic unchanged. The mode and idle preference are stored in `performance.json` in the local Reports folder. A missing or invalid preference defaults to Auto.

To check on your workstation, create a proxy for the same clip in two separate empty output folders, once in Full speed and once in Editing. Using the same destination can reuse an existing proxy. Compare editing responsiveness as well as elapsed time. For Auto, watch the readings during another workload and after it stops.

### Check video acceleration

Open **Browse footage** and install the optional media tools first. Run **Video-Benchmark.cmd** from the installation folder and choose one trusted local clip. Try landscape camera footage at your usual editing resolution. The tool reads up to 180 frames twice, first with CPU and then with the configured decoder. The report in `%LOCALAPPDATA%\LibrarySorter\Reports` includes startup time in the frame rate and omits source names, paths and images. A successful comparison checks timestamps, dimensions and rotation. It does not compare pixels, measure playback speed or time a complete proxy export. Repeat with several clips because driver startup and disk caching can dominate short runs.

- **Auto** tries CUDA and then D3D11VA when exposed by the installed PyAV build for H.264, HEVC, VP9, AV1 or MPEG-2 video. The driver and video profile must also work. The first CPU frame supplies a timing and geometry reference. Rotated clips stay on CPU to preserve orientation.
- **Browse footage** and **multicam** show the active decoder. Each reader reuses its last JPEG for the same frame and size after validating the source. The proxy receipt records the source decoder. ProRes encoding, proxy verification and audio processing use CPU.
- If a device cannot start, the reader can fall back to CPU. A hardware preview failure retries the requested time on CPU. An accelerated frame read failure during proxy creation discards the partial attempt and starts again on CPU. A cancellation or output error does not trigger this retry.
- For troubleshooting, close the app, set `$env:LIBRARY_SORTER_DECODE = "cpu"` in PowerShell and run `.\Start.cmd` from the same window. Other choices are `cuda`, `d3d11va` and `auto`. A device preference still allows CPU fallback. Use `Remove-Item Env:LIBRARY_SORTER_DECODE` to restore automatic selection.

**04.43 local measurement.** Six local clips, 40 repeated requests per clip for the first frame after warm-up, 960 px limit. Median of the six per-clip mean render times on a Linux CPU was 7.18 ms in 04.42 and 0.14 ms in 04.65. This measures cached worker responses only. GPU throughput still needs a hardware run.

### Rehearse a shoot with your own clips

Choose **Production-Pilot.cmd** from your installation folder. Start with two to eight short, trusted local MOV or MP4 clips. On a fresh installation, open **Start.cmd** first and install media tools through Browse footage and NumPy through Group by audio. Select the clips and confirm the temporary rehearsal. No files go to GitHub.

The pilot uses temporary storage under your Windows profile. It checks for four times the total input size plus 2 GiB before starting. Allow extra room for ProRes proxies, especially for long, highly compressed footage. Keep the drive connected. The pilot writes a dated text report under **Open reports** and removes its temporary media on normal exit. A forced shutdown may leave a StudioPilot- folder in your profile. Inspect it before cleanup.

1. The pilot stages numbered copies. It imports them into a temporary production and checks that repeating the import creates zero additional files.
2. It samples the first and middle frames, reads capture metadata, generates and verifies compact proxies, checks reuse, and runs audio grouping. Separate takes can legitimately remain separate. Confirm sync using a slate or shared sound.
3. It saves a temporary timeline, checks the recordings, writes both timeline XML formats at 29.97 fps, parses the exports and checks media references. Those files belong to the temporary rehearsal.
4. It verifies a local archive, takes the temporary working paths offline, restores the project, opens the restored clips and compares their hashes with the inputs.
5. From the restored clips it builds up to three seconds of two-layer video, preferring a readable audio source. It splits the linked clip, adds an overlay, checks undo and redo and reopens two saved Tracks versions. It renders H.264 with stereo AAC, decodes the entire result and checks both clocks and duration. Three sampled frames are compared with the compositor. It then rechecks the selected sources. Only the report is retained. Use Archive revision separately to make a lasting backup.

**Phone audio.** A MOV can list an unsupported audio stream before a usable stereo mix. Preview, audio analysis, sync and proxy generation now choose a supported track, preferring the default. If audio exists but none can be read, export and proxy generation stop. Multiple readable streams still require separate review. Unsupported extra channels stay in the original. Check channel mapping after XML import. Color tags are passed to the proxy encoder. Compare color against the originals in a color-managed editor.

**Limits.** The rehearsal checks file integrity and XML structure on one machine. It cannot certify editor import, playback quality, alignment of unrelated takes, independent disks or camera-card hardware. A failure report may contain local paths. Review before sharing.

**04.42 test evidence.** Two disposable Linux rehearsals covered eight 1080p HEVC phone clips with a companion audio stream and five silent H.264 exports. Repeat imports made zero new copies. All 13 proxies were verified and reused. The rehearsals parsed 26 XML exports across both formats and reopened 13 restored clips with matching SHA-256 hashes. All eight phone proxies retained HLG and BT.2020 tags. A separate controlled 250 ms delay test used each recording against its own shifted audio. These were separate takes, so the test does not demonstrate alignment across cameras. [Windows CI](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52646145858) used disposable fixtures and passed 74 production checks, 115 desktop tests and 467 regression tests. The suites overlap.

### Run the production audit

On Windows, use **Start.cmd** to set up the private desktop environment. If needed, use **Browse footage** for media tools and **Group by audio** for NumPy. Quit Library Sorter and double-click **Production-Audit.cmd** in the existing checkout. No real camera card, production folders, external drives or editor are required. Keep at least 2 GiB free on the profile drive for temporary files and the transfer reserve.

Read the dated production-audit report in **Open reports**. Each test has a result. The report lists the five slowest checks including setup time. PASSED requires a successful run without skips. FAILED means a test failed or errored. INCOMPLETE means checks were skipped or prerequisites are missing. If dependencies are missing, see the console instructions before retrying. This command installs nothing. You can also run the following from the application folder.

```powershell
.\.venv\studio-6.10.3\Scripts\python.exe -I -B audit.py --production --ci
```

| Rehearsal | Evidence |
| --- | --- |
| Camera to edit | Import two generated MOV recordings and an XMP companion using the production template. Repeat the import with zero new copies. Recover a known 250 ms offset and reuse generated proxies. Save timing and favorites, then parse FCPXML and legacy XML. |
| Backup and recovery | Package the media and exports, replicate to a simulated second disk, temporarily remove the original media, cache and first archive paths, then restore from the replica. Recheck timing, re-export with restored links and recover the previous revision through the index. |
| Load | Synchronize eight generated recordings. Read 500 revisions sharing two originals and check link reuse. Copy and verify 256 small assets plus a 32 MiB payload and the fixture files. |
| Failure handling | Simulate low space, cancellation during the final read, altered originals with preserved timestamps and a modified staged file while another copy is underway. Check that a failed operation cannot publish a completed package. |

**Archive fix.** An early file could change after its individual verification while a later file was being copied. Archive creation, replication and restore now hash the staged files after all writes, then recheck the manifest and file signatures before publishing. Creation also compares recordings with available saved fingerprints. A failed job can leave an .incomplete- folder. Keep the original and investigate any mismatch. Run **Backups → Verify all** for existing packages. Updating does not retroactively check them.

**Windows validation.** [04.41 workflow run](https://github.com/streamsnipepluto-arch/Library-Sorter/actions/runs/52643373935) passed 70 production checks in 65.5 seconds without skips, 115 desktop tests and 467 regression tests. The suites overlap. Installer, OpenGL and focused Windows purge checks passed too. Timings include temporary fixture setup.

**One additional load run** used 5,000 revisions referencing two originals and a 4,100-file package of 285,212,706 bytes. The dashboard snapshot made two original-link checks. The package passed creation, verification, restore and a second verification. This used temporary memory-backed storage on Linux. The automated Windows audit uses the smaller repeatable workload above.

**Physical acceptance check.** Use a disposable shoot on two separate devices. Compare the slate and audio at the beginning and end, open each export in a compatible editor, verify the second archive, eject the original drive after all writes finish, then restore to a new folder and check playback and external links. Test a cancelled copy separately. Keep the source media until these checks pass. XML parsing and simulated disk mappings cannot establish editor compatibility, hardware reliability or transfer speed.

### Production dashboard

Choose **Production dashboard** in the top bar from any main page. **Archives → Media catalog → Projects** opens the same workspace. For a first project, use Browse footage to create a production timeline and save a revision.

![Qt production dashboard with sample projects](docs/production-dashboard.png)

*Qt desktop with illustrative data. Each row represents a saved revision. Header counts cover the full history, including older revisions of the same shoot.*

Search by name, revision number, track, date or path. Choose **Needs attention** to focus on revisions with media, proxy or backup issues. **No media check** finds revisions without a recorded check. Select a row to inspect its details.

| Tab | What to check | Action |
| --- | --- | --- |
| Recordings | Original paths, size, timing offsets, favorites, unavailable drives and the last integrity result | Reconnect drives and refresh. Use **Check and recover** for a full read or to find replacements. A recorded content change blocks opening and archiving until resolved. |
| Proxies | Available links out of saved links, cache paths and protection status | Inspect **Media cache** or generate new proxies from the timeline. A missing proxy alone does not block the original. |
| Backups | Package locations, manifest changes, last successful verification and last audit result | Use **Backups → Verify all** to confirm current disk coverage. Archive a revision or add an existing package if no locations are tracked. |

**Refresh** checks saved links, proxy receipts and archive manifests. It does not rehash footage or backup payloads. The media check date refers to the latest completed Check and recover run, which can include first-time baselines. Check results are recorded from 04.40 onward. Older projects may initially show Unchecked or Check disks.

**Backup gaps** include missing packages, unavailable or failed locations, and packages without two connected matching locations on distinct disks confirmed by the last recorded audit. Disk identities from that audit are historical. Run Verify all again after changing drives. The dashboard does not run cleanup or copy files on its own.

### Keeping independent production backups

Open **Archives → Media catalog → Projects**, select a revision, then choose **Backups**. You can do this even when the camera originals are offline.

1. **Register the first package.** Archive revision now records a successful copy automatically. For an existing archive, choose **Add archive** and select the folder containing production.json. Library Sorter verifies every file, checks the revision against the saved timeline and compares any known recording fingerprints.
2. **Make another copy.** Select the package and choose **Back up to**. Pick a folder on a separate local disk, review the size and destination, then approve. The complete archive, including project extras, is copied to a fresh folder and checked against its original manifest. Allow 1 GiB of free space beyond the package size. Failed or cancelled jobs can leave .incomplete- folders. Inspect those separately.
3. **Verify all** rereads every connected registered package. Select a location to see the package digest, disk count, last successful check in UTC and any errors. Verification can take hours for large shoots. Test a restore and open the editor project before retiring source drives.

**Reading the count.** Aim for two verified archive disks for each package, with a copy stored offsite. Original recordings do not count. Two folders or partitions on one disk count once. Two archives with different manifests have separate counts, even if they came from the same timeline. The location list shows historical dates until you run Verify all. An offline drive, changed manifest, damaged copy or unknown disk contributes no current credit. A disconnected copy still has a saved record.

**Hardware limits.** Windows reports current disk numbers through Get-Partition and Get-Disk. Library Sorter tracks paths by persistent volume identity and checks disk numbers again during verification. Unavailable or ambiguous disk queries and unsupported storage types such as RAID and virtual disks receive no credit. Copying to a separate volume with unknown hardware is allowed with a warning. Check the hardware yourself for shared enclosures, virtualized storage and shared failure risks. The app cannot establish offsite protection.

**Moving an archive.** Add the new location, verify it, then choose **Forget location** for the old record. Forgetting only removes the local registration. A registered location on the same known disk blocks another copy of that package there. The registry lives in the local production database. Backups are user-initiated snapshots. New edits require a new archive.

### Checking a production and recovering missing recordings

**Before moving footage**, save the timeline, then choose **Archives → Media catalog → Projects → Check and recover** while all originals are connected. The first check records SHA-256 fingerprints locally for recordings whose saved volume, path and file metadata still match. A new baseline describes the bytes available today. It cannot establish whether earlier damage occurred. Saving or opening a project alone does not run this full read. Check each new production before retiring a drive.

**After a move**, run the check again. It rereads available recordings and compares them with known hashes. The tool searches the Whole PC index and Archives catalog for replacements of the same size and extension, even under different names. Refresh stale indexes or use **Browse** for an unindexed recording. Offline leads are unverified. Reconnect the drive and check again. Searches consider up to 100 online candidates per size and extension, with up to five offline hints. System, hidden, quarantine and linked paths are excluded from recovery. Large recordings can take time to hash.

**Older projects** can use a duplicate scan fingerprint matching the original volume, path and saved file signature. Alternatively choose **Use trusted manifest** and select the corresponding production archive folder. The manifest must match the original track records. This reads reference hashes only. Use **Verify archive** to check the package itself. If no trusted fingerprint exists, reconnect the unchanged original or restore a verified archive. A filename or similar timestamp cannot authorize relinking.

**Review links** shows the old and proposed locations. Choose one verified file for each affected track. All tracks must resolve to distinct paths. Approval rereads every track and saves a new Recovered revision with timing, favorites and labels intact. Replaced tracks lose their old proxy links. Open the new revision from Projects and check playback. The earlier revision and all media remain in place. This feature repairs Library Sorter timeline links only. It cannot reconstruct deleted bytes or update external editor projects.

### Archiving a production

1. Save a revision in Production timeline. Open **Archives → Media catalog → Projects** and select it. If **Archive revision** is disabled, reconnect unchanged originals and refresh.
2. Choose **Archive revision**. All timeline recordings across all groups are included once per path. Add the editor project, sidecars and asset folders you want to preserve. Include the entire shared tree for relative links. Review warnings for missing or external assets. Cancel and add any omissions before copying.
3. Pick an existing destination folder outside the sources, preferably near the root of a separate local drive. Allow room for the files plus 1 GiB. Check the inventory and choose **Copy and verify**. A new Production folder contains production.json and Media, with separate numbered trees preserving volume-relative paths. Keep these together. The manifest contains private path and project information.
4. From **Projects → Verify archive**, select the Production folder to reread all files against their SHA-256 hashes. This works without the source drives or project database. Verify checks integrity against the enclosed manifest. Only open packages you trust.
5. Choose **Restore archive** and select a separate destination. Restore checks the copies and registers a new revision linked to the restored recordings. Reopen it and check sync, favorites and playback. Open your editor project separately and check dependencies before retiring any drive. Keep an independent backup.

**Scope.** Each package covers one saved revision. Proxy links are omitted. Any caches inside explicitly added folders are copied, so choose those folders carefully. Protected, offline or linked entries can block the selection. Dependency hints cover selected formats only. Library Sorter never fetches external references, rewrites editor paths or installs fonts and plug-ins. Pack or relink those in the editor.

**Interruptions.** Originals and earlier revisions stay in place. A stopped copy can leave a .incomplete- folder in the destination. Review it separately and start a fresh copy. A failed registration after copying reports the restored folder. No copy step deletes or overwrites an existing production.

### Managing proxy storage

Open **Media cache** in **Media catalog** or **Cleanup**. New proxy jobs register their destinations. Saved project revisions also identify proxy folders. For other existing caches, choose **Add cache folder** and select the folder containing `Library Sorter Proxies`, that folder itself or its `Proxies` child. Refresh after reconnecting a drive. The manager checks these specific folders. It does not search unrelated media, editor caches or thumbnail databases.

- **Review space.** The largest entries appear first. Filter by drive, status, age or text. Age uses the proxy modification date. It cannot tell when someone last watched a clip. Offline totals use the last scanned logical bytes and exclude unknown files.
- **Check project use.** Protected proxies show the referencing project revisions. In **Projects**, select a finished revision and choose **Release proxies** to remove only that revision’s protection. **Protect proxies** reinstates it. Every other revision retains its own protection. A proxy used as a saved original stays protected. Close open viewers and check external editors, exported timelines and unsaved work yourself. Unlinked means no protected references were found in this installation’s saved projects.
- **Hold and restore.** Select unlinked proxies with Ctrl or Shift and review the paths. **Hold** renames the entire generated package on its current drive. This frees zero bytes and prevents regeneration at that location until resolved. **Restore** returns the package to its recorded path if vacant. You can restore even if the camera original is temporarily offline. Previous 04.35 or imported packages have no local creation hash and support hold and restore only.
- **Permanent purge on Windows.** Only a held MOV recorded at creation by this installation is eligible. Review the list and type the displayed count confirmation. The worker rechecks project references, original availability, identities, folder contents and the generated MOV’s SHA-256 hash. It uses Windows file handles to lock the original and remove the verified MOV. Extra streams, busy files or unsupported filesystems can block removal. **Purge cannot be undone.** The small receipt stays on the drive. Regenerate from the original if needed. Logical bytes removed can differ from free space gained.
- **Check activity.** The latest 500 recorded steps appear under **Activity**. Pending entries without a matching completion need review. A batch can stop after earlier items completed. Refresh and inspect the affected folders before retrying. Changed or incomplete packages stay under Review. Avoid manually moving files inside cache packages.

The local registry in `Reports/media-cache.sqlite3` stores folder identities, last scanned sizes, creation hashes, revision releases and activity. Keep the production project database and this registry with the installation. External software and other installations do not share these records.

### Editing with proxies

1. In **Archives → Media catalog**, select videos on the current page. Choose **Browse footage → Proxies** to process the videos in the browser. In **Production timeline**, **Proxies** processes only the current group's cameras. External WAVs stay untouched.
2. Choose **Auto** to keep recordings at or below 1280 pixels on the long edge on their originals and reduce larger clips to a maximum of 1280. The manual 960, 1280 and 1920 settings encode even smaller clips at their existing size. Dimensions round to even pixels. For example, Auto turns 3840 × 2160 into 1280 × 720. Portrait rotation is baked into the preview.
3. Choose a writable folder outside weekly source folders. The encoder writes ProRes Proxy MOVs and signed 16-bit PCM audio where present. ProRes can take **more disk space** than a highly compressed camera original. Check free space before starting. A periodic 256 MiB reserve check cannot guarantee a batch will fit.
4. **Cancel** stops the current job and keeps completed files. Check the per-file results and use **Show folder** to locate the output. Run the same settings against the same folder to reuse valid matches. A conflicting file is left in place. Use another destination if a receipt or output has changed.
5. Close the batch dialog. A **Proxy** label identifies previews using a linked file. Clear **Use proxies** to compare against originals. Audio monitoring and sync analysis continue to read the original recordings. **Save project** in the production timeline keeps the links for future sessions. Browser-only links last until the window closes.

Each completed folder under `Library Sorter Proxies/Proxies` holds one MOV and a `receipt.json` with source and proxy volume identities, relative paths, file signatures, profile size and verification counts. Before publishing the folder, the worker decodes the result, checks frame positions on a 90 kHz clock, compares duration and frame count, and checks the encoded PCM against the prepared samples. One audio stream with up to eight channels is supported. Audio follows the video span with silence for gaps. Verification checks timing and audio integrity, not color accuracy. A forced shutdown may leave a hidden or visible `.partial-` directory. Partial directories are never reused as completed outputs.

Original recordings must remain connected. Missing or changed proxies fall back to the originals. Reuse checks file metadata and the receipt, without a new full decode. Use Media cache to review and retire eligible proxies after checking external editor projects.

**Editor handoff.** Legacy XML continues to reference originals only. FCPXML includes a valid linked proxy as an additional media representation alongside the original, independent of the preview checkbox. Confirm proxy attachment and switch to original media for final rendering in your editor. Generated copies are for review, not camera metadata, grading or archival use.

### Sending a production group to an editor

1. Open **Production timeline** from **Browse footage** or reopen a saved revision from **Media catalog → Projects**. Select one group, check the camera placements and choose **Export timeline**. Export uses the current placements, including unsaved adjustments. Save a project revision separately to preserve your Library Sorter work.
2. Give the sequence a name. Choose **Premiere Pro / DaVinci Resolve · XML** for Final Cut Pro 7 XML (xmeml version 5), or **Final Cut Pro · FCPXML** for FCPXML 1.10. Select the intended timeline frame rate. The suggested setting is the closest available rate to the first camera. Check it against the project settings, especially for phone recordings.
3. Choose a **new** file in a dedicated project folder. Exports never overwrite existing files. Keep project files separate from loose media awaiting weekly organization. The XML contains absolute file URLs, which can reveal private folder names. It references the original recordings and does not copy, transcode or package them.
4. Import the XML as a timeline in a test project in your editor. Relink media when paths differ, especially on a Mac importing a Windows export. Verify a shared sound near the start and end, the first and last frames, orientation, microphone routing and favorite markers. Mute unwanted tracks before listening to the mix.

The earliest recording starts at zero. Placements and durations round to the nearest sequence frame. The first camera determines the canvas size, with a 1920 × 1080 fallback for audio-only groups. Legacy XML writes one video layer per camera and separate source channels on linked audio tracks. Favorites become sequence markers. FCPXML connects the original clips to a common gap, puts external audio below the storyline and attaches markers to each clip. Upper layers can hide lower angles. This is a stacked sequence for choosing cuts manually, with no automatic switching or native multicam object.

**Limits.** One audio stream per file is supported. Legacy XML requires whole-number or supported 1000/1001 source frame rates. Variable-rate media, nonzero camera timecode, unusual audio layouts, metadata rotation and mixed frame rates need particular scrutiny. The export uses elapsed time from the beginning of each source and does not compensate for drift or recreate camera timecode. The interchange files have been checked against Apple’s [legacy XML DTD](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/DTD/DTD.html) and [FCPXML DTD](https://developer.apple.com/documentation/professional-video-applications/document-type-definition). Import into the three editors still needs hands-on verification.

### Saving and reopening a production project

1. In **Production timeline**, select a lane and use **Name track** to label a camera or recorder. This only changes the display label. A new timeline reads the existing footage browser favorites for each recording. **Track favorites** jumps to the start of a marked range using that track’s placement.
2. Choose **Save project**, enter a name and save. Each save creates a separate numbered revision containing all groups in the timeline, including unmatched recordings. The saved position, group and selected track determine where review resumes. The viewer warns before closing with changed placements, groups or labels. Save explicitly to keep a new playhead position or selection.
3. Return to **Archives → Media catalog → Projects**. Search by project name and select a revision to inspect the tracks, relative starts, paths and favorite counts. Choose **Open revision** to resume paused and muted. Save again after adjusting timing to keep both versions. You can reopen an older revision without changing the latest one.
4. If a recording is unavailable, reconnect its drive and choose **Refresh**. Project details remain readable offline. Playback needs all original recordings. The app checks volume identity, relative path, recorded file metadata and duration. A changed, replaced or renamed original can block reopening. There is no automatic relinking.

The local database is `Reports/production-projects.sqlite3`. It stores project data and references to the original recordings. It contains no backup of the footage or audio. Favorite ranges are snapshots independent of later edits to the browser’s favorites. These projects cover the two to eight recordings in the production timeline. Standalone A/B settings and editor sequences are outside the saved project.

### Reviewing a multi-camera shoot

1. In **Archives → Media catalog**, filter to **Video**, select clips on one page and open **Browse footage**. Pick the primary camera in **A**. Use **Add WAV** once per external recorder file. Open **Production timeline** with two to eight distinct recordings in total. All videos in this browser and all added WAVs participate. A comes first, followed by the selected B and remaining recordings. The timeline opens with all starts at zero. It does not inherit the A/B offset.
2. Choose **Group by audio** for a local scan. If prompted, install NumPy in the private environment. The worker compares each pair using the audio matcher below. It joins the strongest matches first and can connect two recordings through a third. The first listed recording in each group becomes its reference. Use the group menu to switch between independent timelines. A single track indicates no accepted connection. Missing or unreadable audio can leave a track on its own. Cancelling keeps the previous layout.
3. Click a lane to select and seek. Press **Space** to play or pause. The clock spans the earliest start through the latest end. Each camera shows its own frame time. A WAV pane shows its local time. Blank periods outside a recording are labeled. Pick one source under **Mute** to monitor it, then press Play again. Optional miniaudio provides playback. Slow decoding can skip frames.
4. Verify the timing at two recognizable events. The waveforms show the first two minutes at most, normalized independently for each recording. To correct a start, select a non-reference track and adjust its millisecond value (±1 hour). A negative value starts earlier than the group reference. **Set start at playhead** uses the current instant within that range. To align unmatched sources manually, **Reset all** puts every track back together at zero.
5. **Copy group timing** copies tab-separated paths, volume IDs, durations and two start values in milliseconds. Relative starts use the first listed track as zero. Timeline starts use the earliest recording as zero. For example, a second camera starting 500 ms before the first has a relative start of −500 ms and a timeline start of 0 ms. Place the first camera at 500 ms in the editor.

Use **Save project** before resetting or regrouping to preserve the current placements. **Copy group timing** sends only the selected group to the clipboard. No recordings, import timestamps, favorites or transfer plans change. The preview uses constant offsets. Check long takes for clock drift and review indirect matches carefully before editing.

### Matching a second camera or microphone

1. In **Archives → Media catalog**, select the videos on one page and open **Browse footage**. Choose your reference camera in **A**. Choose another camera in **B**, or click **Add WAV** to use a local recorder file as B. Both recordings need usable audio. Keep the originals connected.
2. Click **Sync B to A**. The first run offers to install NumPy from PyPI into the private app environment if needed. The local worker compares the first audio track of each recording. A successful match shifts the B preview. The score is absolute normalized correlation, not a probability. The overlap shown covers only the sampled interval. Cancelling or failing to match preserves the previous offset.
3. Click **Analyze audio** to draw the shifted waveforms. Seek to a clap or a spoken word and compare **Listen A** with **Listen B**. Check a second event near the end. Adjust the millisecond field if necessary. Changing timing clears the previous waveform analysis. Outside the aligned B recording the pane shows a message and B playback is silent. **Reset** restores original timing.
4. Choose **Copy timing** before changing clips, reloading or closing. The clipboard includes relative paths and both offset conventions. For example, if a clap occurs at 2.000 s in A and 2.500 s in B, the browser reads B at A + 500 ms. Place B **500 ms earlier** than A in your editor. Repeat against the same A for additional cameras.

The matcher uses the most variable channel per recording at 4 kHz, comparing up to the first 120 seconds with offsets up to 60 seconds in either direction. Overlap must cover at least two seconds and 35% of the shorter sample. Quiet, weak or repetitive matches can be rejected. Background music or echoes can still give a misleading match. Use the manual field (±1 hour) when necessary. This is a single constant offset for one pair at a time. It does not correct clock drift, change import timestamps, rewrite media or create an editor sequence.

### Checking audio in a shoot

1. In **Archives → Media catalog**, select videos and choose **Browse footage**. Pick A and optionally B. Click **Analyze audio** to read the first embedded audio track of each active clip locally. Keep the originals connected. **Stop audio scan** cancels the scan. Changing clips or reloading resets the analysis.
2. Read the upper waveform for A and the lower one for B. Click either waveform to seek both clips. Use the warning menu to jump to a flagged interval. Dark gray marks quiet sections. Muted red marks possible clipping. The white line shows the shared playhead.
3. Compare RMS (average signal level) and peak in dBFS, where 0 is full scale. A positive B − A difference means B has a higher RMS level over its analyzed span. Differences in silence, channel count and duration affect this value. Listen before deciding which take to use.
4. Change **Mute** to **Listen A** or **Listen B** and press **Space** or **Play range**. Switching audio pauses playback. The first use offers to install miniaudio 1.73 from PyPI into the private app environment. Analysis uses the existing media tools and works without audio output. Listening uses a 48 kHz stereo mix and advances video with the output callback. Device latency and video decode time can affect sync.

The timeline starts at each clip’s first video frame. A sets the end. If B runs longer, only the portion overlapping A is analyzed. Timestamp gaps and missing tails are filled with silence. Results stay in memory and leave media and favorites intact.

The analyzer measures all channels together before stereo mixing, using signed 16-bit samples. Quiet means consecutive 50 ms windows at or below −50 dBFS RMS for at least half a second. A sample magnitude of 32,735 or higher flags its window for review. Adjacent warnings merge. A peak near full scale alone cannot prove distortion. Levels have a −100 dBFS floor. The display compresses peak heights to make quiet sounds visible and keeps about 1,600 peak values per take. Only the first 500 intervals of each warning type per take are drawn and listed. The summary includes all intervals.

### Comparing takes and saving favorite segments

1. Open **Archives → Media catalog**. Filter to **Video**, select clips on the current page and choose **Browse footage**. This quick view loads eight evenly spaced thumbnails per active clip. To use scene thumbnails instead, run **Analyze video**, choose a scene and press **Browse footage** there. Each scene tile shows a representative frame and jumps to the estimated start. The analysis preview and scene limits still apply.
2. Select a primary clip in **A**. Choose a second clip in **B** for simultaneous playback or choose **Single view**. Both panes follow elapsed time from their own first video frame. The A clip controls the timeline and favorites. In the original timing mode a shorter B video holds its final frame. The browser displays each decoded frame time separately. Use Sync B to A for audio alignment. External timecode is ignored.
3. Press **Space** to play or pause. When paused, hover over the timeline to skim, then move away to restore the playhead. Click or drag to seek. The vertical marks show scene or sample positions. Saved ranges appear below the timeline.
4. Set **I** at the start of a favorite and **O** at its end. Use **Play range** to check it, then **Save favorite**. Choose a saved range to recall it. **Remove favorite** removes only the selected mark. Saving the same interval twice keeps one entry. **Copy ranges** puts the relative path and tab-separated In and Out times for A on the clipboard. Times are elapsed minutes, seconds and milliseconds.
5. Favorites live locally in `Reports/footage-favorites.sqlite3` under the drive identity, relative path and file signature. Keep originals connected. After reconnecting, choose **Reload**. Changed or renamed files require reindexing and do not inherit the former file's marks. No files are trimmed, copied, rated or added to a transfer by this viewer.

The reduced-resolution preview starts muted and targets about 24 updates per second. Slow decoding can skip preview frames. Long keyframe intervals can delay seeks. Confirm exact edit boundaries in the editor. If duration is missing, try opening from **Analyze video**. Use the same optional PyAV and Pillow preview tools as the media browser.

### Reviewing footage before editing

1. Connect the source drive. Open **Archives → Media catalog**, index a folder and filter to **Video**. Select one or more video tiles on the current page with Ctrl or Shift and choose **Analyze video**. No cached thumbnails are required. Approve the optional preview tools if prompted.
2. Start with a few clips. A local worker reads each selected clip sequentially, so long or high-resolution footage can take time. **Pause** and **Stop scan** control the analysis. Unavailable files get their own messages. Reindex a changed original before retrying.
3. Select a clip on the left. Related groups compare each member with the first clip. The folder, drive and event must match. The same camera label and capture times within ten minutes suggest a shared shoot. Similar representative frames can also link clips with incomplete metadata. Different known cameras or incompatible recorded times keep clips separate. These are suggestions only. Grouping changes no files, ratings or transfer selections.
4. Click a scene to see its representative frame. **Scene start** and **Frame** show minutes, seconds and milliseconds from the first decoded video frame. Frame choice favors detail, moderate brightness and low movement. The initial selection favors the scene with the most samples. Use **Copy scene list** for tab-separated timing notes including the source path. The clipboard may retain paths.
5. **Editor handoff** opens the existing review with DaVinci Resolve preselected for the whole clip. Verify cuts in the editor before trimming. No clips, timelines or audio tracks are created.

| Reading | How to use it |
| --- | --- |
| Scene | A large change in color and layout between sampled frames. An isolated flash can be skipped. Fast edits, pans, fades and lighting changes may cause missed or extra cuts. |
| Motion | Mean change in a small brightness grid after compensating for overall light changes. Low is below 4 and high is at least 14. Camera movement also counts. A single sample gives no motion estimate. |
| Exposure | Mean rendered brightness on a 0–255 scale. Below 45 is dark and above 210 is bright. Near-black and near-white percentages use values up to 5 and from 250. These are review hints, especially for log and HDR recordings. |

**Limits.** The analyzer uses the first video stream excluding cover art, samples up to four frames per second and ignores audio. It needs usable timestamps and a supported container and codec. Try MP4 or MOV first. Proprietary BRAW and R3D are outside this decoder. Frames above 40 megapixels are refused. The review lists up to 120 scenes per clip and keeps up to 2 MiB of encoded preview data per clip. Later rows can have timings without pictures. Closing discards the analysis.

### Sending files to an editor

1. In **Archives → Media catalog**, select media tiles and choose **Editor handoff**. On a **Contact sheet**, use Space to build a shortlist across pages first. For project files such as PSD or BLEND, use **Transfers → Editor handoff → Add files**. The Transfers entry opens an empty list, independent of the transfer queue.
2. Choose an editor profile. **Remove from list** affects only this window. **Check files** verifies local volumes, file signatures, allowed extensions and Reject flags. Read the related-file list and acknowledge any warnings before continuing.
3. Open your editor. Hold **Drag to editor** and drop onto a compatible target in that application. Library Sorter offers a copy-only file drop. **Copy paths** puts file URLs and newline-separated absolute paths on the clipboard for compatible tools. Clipboard history may retain those paths. Either action repeats the checks. If a drive or file changes, review the selection again.
4. Confirm the exact files, destination and import settings in the receiving application. A drop acknowledgement only means a target accepted the drop. Profiles provide workflow guidance and extension filters. They do not launch applications, constrain where you drop, guarantee codec support or control what an editor imports, copies or changes.

| Profile | Example input | What to check | Reusable layout |
| --- | --- | --- | --- |
| Lightroom Classic | CR3, DNG, JPEG | Review the import source and choose Add where available to keep files in place. | Originals, catalog, selects, web and print delivery |
| Photoshop | PSD, PSB, TIFF, PNG | Check linked layers and save edits under a new name. | Source, linked assets, working PSD, proofs and delivery |
| DaVinci Resolve | MOV, MP4, BRAW, WAV | Drop clips into the Media Pool. Check audio, proxies and sequence grouping. | Media, proxies, project exports, graphics and renders |
| Blender | BLEND, OBJ, glTF, EXR | Use trusted scenes, keep script auto-execution disabled and check textures. | Plates, scenes, textures, models, cache and renders |

**Save layout** registers a named folder template for **Organize shoot** and **Camera import**. It creates no folders or native project files. Existing names are protected. Choose the template in the shoot planner to edit, remove or preview it. Templates do not relocate existing projects.

**Dependency limits.** The review checks common same-stem companions such as XMP, JPEG and RAW files. For OBJ, glTF and readable Blender scenes it also checks directly detected relative references inside the source folder. Missing or unsafe local targets block the handoff. External references are reported without opening them. Large, compressed or proprietary projects, nested dependencies, dynamic paths and sidecars with different names can escape detection. Use **Transfers → Dependency map** for a broader project review. Only selected files are offered to the editor. Keep related files in place and use **Copy project** separately when relocating an entire project.

### Reviewing a shoot on a contact sheet

1. Open **Archives → Media catalog**, index a shoot with thumbnails and filter by folder or event, such as LA COMIC CON. Choose **Photos** or **All media**, then **Contact sheet**. All matching photos are included across catalog pages. The app holds their metadata in memory and loads 48 previews at a time. Narrow the filters first for a very large archive.
2. Choose **Compact**, **Standard** or **Large**. The sheet sorts by recorded capture text, then drive and path. Undated files come last. Times from different zones are not normalized. Changing marks keeps the sheet order and membership stable until you reopen it.
3. Use the arrow keys to focus a tile. Press **1–5** for stars, **0** to clear stars, **P** to pick, **X** to reject or **U** to clear the flag. **Ctrl+Z** undoes the last rating or flag change while this sheet stays open. The app verifies the online original and saves marks locally. Reject removes the photo from the shortlist and leaves the original in place.
4. Use **Space** or double-click to add or remove a photo. **Page Up** and **Page Down** change pages. **Add all picks** adds every Pick in the filtered sheet. **Review list** lets you remove entries across pages. Check RAW, JPEG and other variants separately. The list contains only the files you add.
5. With exactly two photos listed, choose **Compare two** for a side-by-side view. Offline photos can use cached previews. Connect both drives and reopen the sheet for **Inspect originals at 100%**. The original inspector requires the optional media tools.
6. Choose **Copy file references**. The app rechecks every path, drive and saved signature before replacing the clipboard. A failed check or cancellation leaves the clipboard unchanged. Paste into an editor that accepts file URLs or newline-separated paths. Keep drives connected. Clipboard history or sync can retain paths. The receiving program controls what it imports or copies.

The shortlist and undo history clear when the sheet closes. Picks and stars persist. To rebuild a shortlist later, use **Pick** and **Add all picks**. This workflow does not create copies, write sidecars or change transfer checks.

### Checking portraits for eye focus

1. Connect the drive and index a shoot with thumbnails in **Archives → Media catalog**. Filter to a small event first. Turn on **Eye focus** and choose **Review bursts**. Leave it off for conventional offline review.
2. On first use, approve the optional OpenCV headless 4.13.0.92, NumPy and missing preview tools from PyPI. Use Start.cmd for the private environment. For RAW-only shots, install the separate decoder via **RAW studio** first.
3. The app groups cached thumbnails as described below and reads connected burst files one at a time. It uses oriented previews up to 1600 pixels on the longest side, with half-size development for RAW. This takes longer than ordinary review. **Stop scan** cancels the review. No images are sent away. Face and eye measurements stay in memory during review. There is no identity matching.
4. **Eye detail L / R** follows the sides of the picture. The lower of the two relative edge scores determines each shot's rank. Compare within a burst only. A suggestion needs a lead of at least six points, a minimum eye score of 15, comparable framing and sufficient overall detail and exposure. Rejected shots remain excluded from recommendations.
5. Use **Next undecided** to check close calls, missing originals, multiple faces and uncertain eyes. **Possible blink** means the eye detector found no eye centers and both expected eye regions contain a narrow dark band. Shadows and glasses can mimic this pattern. The detector can miss blinks, even when it locates both eyes.
6. Choose **Inspect originals at 100%**. If both shots have two measured eyes, the inspector starts at the left eye of each photo. Use **Right eye** or **Left eye** to compare each side. Clicking an overview or choosing **Center** restores linked navigation.

Best for one front-facing subject. Small faces, masks, profiles, reflections, noise, sharpening and changing subjects can mislead the detector. Inspect the actual expression and focus before selecting a keeper. This mode never flags, rates, moves or removes a file.

### Choosing a keeper from a burst

1. Open **Archives → Media catalog**. Choose **Index media folder** and enable thumbnails. For RAW thumbnails, set up **RAW studio** below and reindex. Cached previews also work offline.
2. Filter by event or folder name if needed. Choose **Photos** or **All media**, then **Review bursts**. Review covers every page matching the filters. Clear star and flag filters to include your entire shoot.
3. When a shot has a clear technical advantage, it stays on the left. **Compare** starts with the strongest alternative. Step through the others to check expressions, framing and motion. Choose **Inspect originals at 100%** while connected to verify fine detail.
4. Use **Next undecided** for close calls. These groups stay in capture order. **Back to catalog** returns to the gallery where you can rate your choice. Review never changes flags, ratings, transfer selections or files.

**Grouping rules.** Each shot needs a readable preview, camera name and embedded capture time. The same volume, folder, camera label, time offset and event must match. The default limits are two seconds between consecutive shots and ten seconds overall. Each preview must stay within 4% of the first aspect ratio and 24 levels of mean RGB difference on an 8 × 8 grid. Rapid scene changes can split a burst. Identical camera models can share a label.

**RAW + JPEG.** If exactly one RAW and one JPEG share a stem and capture second in that group, the JPEG represents both. The caption lists its RAW companion. A Reject on either excludes the pair from recommendations. Pairing only considers files with usable previews and metadata in the filtered results.

**Recommendations.** Edge detail, brightness, possible clipping and directional softness determine the ranking. The app needs two eligible shots, measurable detail and a lead of at least six points. It also withholds weak or heavily clipped winners. A thumbnail cannot tell whether a subject blinked or which moment tells the story. Your existing Picks and stars remain independent.

### Comparing RAW and JPEG in RAW studio

1. Open **Archives → Media catalog → Index media folder**. Select a folder containing your camera files. Metadata indexing works without the RAW decoder.
2. Select **one online RAW** and choose **RAW studio**. On first use, approve the optional installation from PyPI. Start.cmd uses the private app environment. RAW studio needs 64-bit Python 3.11–3.14, rawpy 0.28.0, NumPy and the media preview tools. You can decline and continue using the catalog.
3. For a file such as `IMG_0042.CR3`, the right pane shows the adjacent `IMG_0042.JPG`. Matching ignores case and accepts JPG, JPEG or JPE. A shared name is a hint, so check the subject. Multiple candidates stop the comparison. Without a JPEG, the right pane holds the default RAW rendering.
4. Try **−1 EV** on the left to look for detail in bright areas. Adjust from −2 to +3 EV. **Camera** uses the recorded white balance when available and falls back to **Daylight**. **Auto** estimates white balance from the scene. The readout compares camera and daylight RGB multipliers normalized to green. **Reconstruct highlights** estimates missing color and cannot guarantee accurate detail.
5. Clear **Fit frame** for linked 100% crops and **Highlight clipping**. The graphs measure rendered 8-bit sRGB, so a channel at 255 does not prove sensor saturation. **Reset** restores the left rendering. Closing discards adjustments. No RAW, JPEG, XMP, rating or transfer selection is edited.

After installation, index the folder again with offline thumbnails enabled to cache RAW previews. Use **Clear thumbnails** to remove cached previews across drives. The browser and catalog use smaller renders. Studio requires the originals and can use substantial memory. Files above 512 MiB or sensor frames above 64 MP are refused. Formats include CR3, CR2, DNG, NEF, NRW, ARW, RAF, RW2, ORF, PEF, SRW and RAW. Support depends on the [LibRaw camera and recording mode](https://www.libraw.org/supported-cameras). Test a representative photo before relying on a new camera workflow.

### Inspecting original photos at 100%

1. Connect both source drives. Open **Archives → Media catalog → Visual stacks** and select a pair. Choose **Inspect originals at 100%**. If the button is disabled after reconnecting a drive, reopen Visual stacks. Cached comparisons remain available offline.
2. Click the subject in either small overview. Both views move to the same relative position in their respective images. The white rectangle shows the crop. Arrow keys pan and **Center** resets both views. Framing differences can place the subject at different positions.
3. Compare the same detail, such as an eye or a lettering edge. Each crop shows up to 360 × 240 original pixels at native resolution. The cyan box marks the focus sample, up to 128 × 128 pixels. The score estimates edge definition before highlighting. Low texture or noise can produce an uncertain result. This inspection leaves thumbnail recommendations, picks and stars unchanged.
4. Turn on **Highlight clipping**. Magenta marks pixels in the crop with any decoded channel at 255. The crop percentage counts a pixel once even when multiple channels reach the limit. The full-frame RGB histograms use logarithmic pixel counts from 0 on the left to 255 on the right. The three percentages below each graph count channels separately.

**Limits.** The decoder uses the oriented still image in 8-bit RGB. Saturated colors can trigger the overlay. These readings cannot establish sensor clipping, recoverable RAW detail or artistic quality. Use a RAW editor for camera negatives and high-bit-depth work. Supported still formats include JPEG, PNG, TIFF, WebP and HEIC where the optional codecs permit. Video, unsupported formats, photos above 64 megapixels each, changed files and slow or inaccessible drives can prevent inspection.

The separate local decoder holds both full frames in memory until you close the inspector. It checks the saved volume and file signatures when loading and on each crop request. A failed check clears the comparison. Reindex the containing folder after a file changes. **Back to stack** releases the decoder and returns to the existing review.

### Reviewing quality suggestions

Open **Archives → Media catalog → Visual stacks**. The app analyzes grouped photo thumbnails locally, even while the source drive is offline. Your existing reference stays on the left. If a different frame has a clear technical advantage, **Show suggestion** displays it on the right and turns off the difference overlay. When the reference wins, it is already visible. The explanation compares the suggested photo with the next highest scoring eligible frame.

| Reading | Interpretation |
| --- | --- |
| Sharpness, 0–100 | Relative edge definition on a grayscale preview up to 96 pixels long. Compare within a stack. Texture, noise, resizing and sharpening affect this estimate. |
| Brightness, 0–255 | Mean preview brightness. Dark means below 45 and bright means above 210. A silhouette or high-key shot may be intentional. |
| Near-white and near-black | Percentage of sampled pixels at 250 or higher and 5 or lower. Check the original histogram for clipping, including individual color channels. |
| Possible motion blur | One axis has much softer edges than the other. Scene geometry can also cause this warning. |

The ranking starts with edge definition and discounts extreme brightness, near-white or near-black pixels and directional softness. Rejected shots never qualify. The app withholds suggestions for insufficient evidence, severely soft or heavily clipped candidates and scores less than six points apart. Ratings and Picks still determine the reference independently of this ranking.

Suggestions are temporary. They never set flags, adjust stars, select transfers or start cleanup. Inspect full-resolution originals before deciding which frames to keep. These estimates cannot establish exact focus, motion, sensor clipping or artistic merit.

### Comparing similar photos

1. Open **Archives → Media catalog**. Use **Index media folder** with offline thumbnails enabled for each folder you want to compare. Previously cached photos work even when their drives are offline.
2. Choose **Photos** or **All media**. Narrow the results by event, search text, drive availability, stars or flags. **Visual stacks** checks photos across every matching page, regardless of which tiles are selected. The dialog reports how many photos lacked usable previews. Video frames and audio are excluded.
3. Use **Stack** to move between groups and **Compare** to change the right-hand photo. The left reference stays fixed. Picks have priority over unflagged photos, then rejects. Higher stars win within each flag group. Each member must match its reference directly. Stacks are temporary and rebuilt on each run.
4. Toggle **Highlight differences ×4** to replace the right preview with amplified per-channel differences. Black means the sampled pixels agree. Compression, scaling or small shifts can cause bright edges. Always check the originals for fine details such as foil variants, watermarks or subtle retouching.

**How matches work.** The app compares aspect ratio and the mean absolute RGB difference of two 8 × 8 samples. The normal limit is 11 on a 0–255 scale with up to 4% aspect ratio variation. Possible bursts allow a difference of 24 for shots within two seconds in the same folder on the same volume with matching camera tags and clock offsets. Estimated dates do not qualify. A camera tag can identify a model shared by several devices.

**Review only.** Similarity cannot establish identical file contents. No file, rating, transfer check or cleanup selection changes. Stacks do not feed duplicate cleanup. Very different crops, rotations or edits can be missed, and distinct subjects with similar colors can group together.

### Browsing the media catalog

Open **Archives → Media catalog**. The gallery uses the archive index, including completed import receipts. It lists up to 48 photos, videos and audio files per page. It does not automatically read every drive. Files marked missing are excluded.

1. Choose **Index media folder** for each shoot you want to browse. Select **Yes** to cache local photo and video thumbnails, or **No** to read metadata only. The first thumbnail run can offer to install the same optional preview tools as Media browser. Audio and unsupported formats display a file type tile.
2. Select a tile to see its saved location, size and available camera and capture information. **Online** describes the drive. **Rate** and **Show folder** check the actual file before proceeding. Ratings and pick/reject filters use the same records as Media browser.
3. Ctrl-click or Shift-click multiple tiles on the current page. **Set event** assigns one collection name such as LA COMIC CON. **Set tags** replaces the selected files’ tags with a comma-separated list such as `cosplay, interviews`. Blank input clears that field. You can edit these local annotations offline.
4. Search for `R50 2026-10 cosplay` to match all three terms across camera, capture date, tags, saved paths and other indexed text. Combine search with event, media type, drive availability, minimum stars or flag. Press **Search** again after reconnecting a drive.
5. Reindex the folder after files change. Saved previews and annotations belong to a particular volume, relative path and file signature. Renames or replacements can leave them behind.

**Local privacy and storage.** Cached previews remain visible when the drive is disconnected. The JPEG payload limit is 512 MiB across the catalog. When full, new files can still receive metadata. **Clear thumbnails** removes all gallery previews while retaining originals, metadata, ratings, events and tags. SQLite can keep allocated space for reuse. Reindex with thumbnails enabled to rebuild the cache.

### Importing cameras and SD cards

1. Connect the card reader and open **Organize → Camera import**. Library Sorter looks for a `DCIM` folder at the root of each mounted local volume. **Find more cards** adds newly connected sources. Check only the folders you intend to import. **Add camera folder** also supports local exports and nonstandard card layouts. A device visible only through MTP or PTP needs an export or a mounted card first.
2. Give each source a unique, stable label such as `R50` or `Pocket3`. Compare a shared moment on both cameras. If the Pocket 3 reads 12 seconds ahead, enter `-12` for that camera. The preview combines corrected camera-local times and handles midnight crossings. Offsets are manual, apply to this import and do not edit embedded metadata. Import clock settings are independent of footage browser audio alignment. Neither corrects drift.
3. Enter a shoot name and choose a production template. Select an existing primary parent folder outside the card. For a second verified copy, choose an existing folder on a separate volume, ideally on a different physical device. Use ordinary local folders such as `D:\Shoots` and `E:\Field Copies`. Protected paths, including names containing “backup”, are excluded by the shared destination policy.
4. **Preview import** reads supported media regardless of ratings. Inspect the combined capture order, planned paths, unchanged entries and scan notes. Check that you have every camera and requested copy. A standalone image can become `01_Media/2026-10-01/Photos/R50/100CANON/R50_153012_IMG_0042.JPG`. Same-stem groups keep original names together, including supported companions such as XMP, AAE, LRV, THM, SRT and VTT. Missing or uncertain dates go to `Undated`.
5. **Copy and verify import** rechecks the plan, copies new files and verifies each against its source with SHA-256. Keep cards connected and unchanged until you have checked both destinations. The app never erases or formats cards. Review interrupted or partial imports under **Recovery** using the `CAMERA` receipt. Undo requires the original files and retains verified copies in recovery storage.

**Returning to a shoot.** Use the same source folder, camera label, correction, template, shoot name and destination. A matching completed camera receipt plus unchanged source and destination signatures lets the app skip a copy without hashing it again. This is an incremental check, not a fresh integrity audit. You can add a second destination later. The app blocks conflicting files and unrelated existing project folders. Only the camera importer can extend its own previous layouts. Use **Organize shoot** separately for a ratings-based selection.

### Choosing a production template

In **Import sessions** or **Media browser**, open **Organize shoot**. Keep **Standard** for the 04.16 layout or choose a template. Review the folder list below the picker and scroll to see longer layouts. **Preview shoot** lists the actual paths before anything is copied.

| Template | Project name for a shoot called Demo | Workspace highlights |
| --- | --- | --- |
| Standard | Demo | Capture day, media type, edit and exports |
| YouTube | YT - Demo | Sources by type, thumbnail graphics and YouTube exports |
| Shorts | Short - Demo | Clips by day, vertical edit, captions and 9x16 exports |
| Photography | Photo - Demo | Originals, catalog, retouch, web and print delivery |
| Convention | Event - Demo | Event days, interviews, gallery and recap |
| Product | Product - Demo | Captures by type, retouch, turntable, store and social |
| VFX | VFX - Demo | Plates, tracking, Blender scenes, compositing, renders and delivery |

**Save as…** starts a custom copy of any layout. For example, choose VFX and enter the following settings for a recurring production.

| Field | Example |
| --- | --- |
| Template name | Berserk short film |
| Project name | `BS - {shoot}` |
| Media folders | `01_Plates/{day}/{type}` |
| Additional folders, one per line | `02_Post/Blender`, `02_Post/Composite`, `03_Review` |

Use `{shoot}` once in the project name. Start the media path with a fixed folder and include `{day}` and `{type}` once each. Use forward slashes for nested paths. Choose up to 32 additional folders outside the media root, with at most eight levels per path. A project named LA COMIC CON could then contain `BS - LA COMIC CON/01_Plates/2026-10-01/Video/MVI_0001.MP4`.

**Edit** and **Remove** apply only to custom templates saved locally in `Reports/production-templates.sqlite3`. Existing projects and already reviewed plans keep their layouts. Templates preserve media filenames. They create folders only and leave editing, transcoding and publishing to your production tools.

### Organizing a shoot for editing

1. From a preview, choose **Import sessions**, select one session and click **Organize shoot**. This includes session audio. Alternatively, rate photos and clips in **Media browser** and click **Organize shoot** there to use the entire filtered filmstrip across all pages.
2. Enter a project name such as `LA COMIC CON` and choose an existing parent folder outside the import source. A suggested name is editable. The project folder must be new.
3. Start with **Picks only**, add unflagged shots with a minimum of 3, 4 or 5 stars, or include all eligible non-rejected media. A pick qualifies regardless of its stars. Audio without ratings needs the last option. Rejects always stay out of the shoot, even at five stars. Holds and known pairs stay together at the source.
4. Choose **Preview shoot**. Read the size, full source paths, relative destinations and exclusions. This selection is separate from weekly checks and can include unchecked files. It never runs weekly moves. Cancel leaves the original preview intact.
5. Choose **Copy and verify shoot** to create the folders and verify copies against the originals. The app checks available space with a 1 GiB reserve. Completion clears the staged preview. Build a fresh plan before any weekly work.

| Standard template path inside LA COMIC CON | Purpose |
| --- | --- |
| `01_Media/2026-10-01/Video/MVI_0001.MP4` | Camera-local capture day and original filename |
| `01_Media/2026-10-01/Photos/IMG_0002.CR3` | Selected still |
| `01_Media/Undated/Audio/interview.wav` | Recording without a reliable capture day |
| `02_Edit` | Empty folder for the editor project |
| `03_Exports` | Empty folder for deliverables |

Only populated media folders are created. If two cameras produce the same filename for the same day and media type, split the selection into separate shoots. A project or companion warning requires review of the source folder. This workflow neither relinks an existing edit nor creates an editor-specific project file.

**Recovery.** Look for the `SHOOT` receipt after a completed or interrupted copy. A failure can leave a partial project. Undo retains verified copies in recovery storage, checks that originals still match and removes only empty created folders. Inspect uncertain entries before retrying. Quarantine and weekly checks remain separate.

### Inspecting a shoot before filing

1. Open **Smart Inbox → Review changes**, a weekly plan or a manual preview. Narrow the list with search, status or **Import sessions → Show session**. Select a photo or clip and choose **Media browser**. The filmstrip includes matching media from every page.
2. On first use, approve the optional PyPI download into the app environment. The browser uses PyAV 16.1.0, Pillow 12.2.0 and pillow-heif 1.3.0. Open through **Start.cmd** for this setup. Decline to keep using the normal file list. Media stays local.
3. Click a thumbnail or use the left and right arrow keys. The white border marks the selected file. Each strip contains up to seven items. Recorded local capture times determine order, without time zone or camera clock correction. Live Photo companions use the still's time for ordering. Uncertain dates appear last.
4. Drag the slider on a clip with a known duration for a silent frame preview. The time shown reflects the decoded frame and can differ from the requested position. Check the camera, capture details, planned action and check status on the right. Hover over the filename for its source path and the action for the destination or review reason.
5. Close the browser to return to the same preview. Viewing never changes checks, names or destinations. Review all checked paths before approval, including files hidden by filters.

### Rating and comparing shots

For a shoot like LA COMIC CON, filter to that session before opening **Media browser**. Pick a reference shot and press **C** once its preview appears. The left frame stays pinned while the arrows change the right frame. The slider can pin a particular moment in a video if you scrub before comparing. Press **C** again to return to one preview.

| Key | Applies to the active file on the right during comparison |
| --- | --- |
| 1–5 | Set stars |
| 0 | Clear stars and keep the flag |
| P / X / U | Pick, reject or remove the flag while keeping stars |

**A checked reject can still transfer.** Ratings and flags leave your plan alone. Uncheck unwanted files before approval. Marks persist locally in `Reports/media-ratings.sqlite3` by volume, relative path and file signature. Renaming, moving or changing a file can leave its marks behind. No tags are written into originals or sidecars.

**Review ratings** starts with rejects from the current browser filter. Switch to picks, unflagged or all media and optionally set a minimum star count. Select a row and choose **Show in browser** to inspect it.

To set files aside, select rejects from one folder on one page and choose **Review quarantine**. Check every path before **Move to bin**. Cancel to keep all files in place. Library Sorter rechecks flags and source identities and blocks holds, known pairs, matching stems and protected project locations. Only eligible files under your local Desktop, Downloads, Documents, Pictures, Music or Videos can move. External references can still break. The bin frees no space. Restore through **Cleanup** and refresh the preview before continuing.

**Preview limits.** A separate local process reads one request at a time and stops when the dialog closes. Thumbnails stay in memory. Common JPEG, HEIC, PNG, WebP, TIFF, MOV and MP4 files are supported where codecs permit. RAW without the optional decoder, unsupported codecs, damaged files, images above 64 megapixels and slow reads may show metadata only. The browser checks the saved volume and file signature before decoding. Refresh the plan if a file changes or a drive disconnects. Use an editor for full playback, color grading or critical focus checks.

**Quick check.** Open a disposable folder with a JPEG, an HEIC and a short video. Scrub to the end, filter to one shoot and reopen. Confirm the checked count and original files are unchanged.

### Recognizing shoots and phone imports

1. Choose **Smart Inbox → Review changes**, **Build weekly plan** or **Manual preview**. Open **Import sessions** in the preview. The analysis uses metadata already collected for this preview. It does not open the media again.
2. Check the suggested name, time range, size and device list. The default split occurs after a gap longer than 90 minutes between consecutive captures. Choose 30 or 180 minutes to adjust it. Separate volumes, event folders, recorded days and UTC offsets stay separate. Local clocks without offsets are grouped separately from zoned times. Unsynchronized cameras can still produce misleading groups.
3. Use **Copy name** to copy a suggestion such as `LA COMIC CON · 2026-12-28 10-00`. Suggestions are descriptive labels. They never replace event folders, rename media, change your pipeline or override a hold. Use **Timeline** separately to stage names for eligible event files.
4. Choose **Show session** to narrow the preview. Select a file for its embedded device information and time source. Choose **All files** to return. **Checked files outside the session still count toward approval.** Inspect the full approval list before committing.

**Device evidence.** A supported embedded make or model is shown when available. The iPhone label requires a matching model tag. A DJI filename prefix is only a hint. An IMG filename alone cannot establish the device. Camera models cannot distinguish two physical bodies of the same model. Select the Phone pipeline in Organize for monthly destinations. Recognized Live Photo pairs stay together under the still image's date.

**Date review.** Missing, invalid, estimated and conflicting timestamps appear in **Check dates** groups. File modification times never substitute for a capture time. The session view covers supported photo, video and audio rows in the preview. Protected or excluded assets stay subject to the regular scanner.

**Quick check.** Preview two disposable clips from the same event and recorded day, with matching clock offsets and capture times one hour apart. Switch from 90 to 30 minutes. Confirm one session becomes two and that filtering leaves all transfer checks unchanged.

### Reviewing the Smart Inbox

1. Add local folders under **Organize**. Choose the pipeline and subfolder exclusions first. For example, configure a camera import folder as **Event inbox** before adding a named event folder.
2. Open **Smart Inbox → Start monitoring**. Wait for the first metadata check to finish before importing. Existing files establish the baseline. Monitoring is optional and continues in the tray.
3. Copy your shoot into a folder such as `LA COMIC CON`. Under **Event inbox**, its camera subfolders share the event name. Under **Event**, the selected source itself is the event. Unclear names fall back to the source. This grouping never renames or moves files.
4. Open **Smart Inbox**. Choose **All imports** or a folder, then search by file or path. The count and size cover all matching pages of 200 files. **Review changes** sends the entire filtered set through the weekly planner. It checks current routing, file signatures and project safeguards and omits incomplete Live Photo pairs. Check the actual destinations and actions before approving.
5. A reported verified copy, move or identical destination clears the matching version from an active inbox. Failed operations stay available for review. **Dismiss changes** clears matching notices across all pages after confirmation. Your files remain untouched. Editing a dismissed file can return it to the queue. Use **Build weekly plan** to include eligible files outside this queue.

**What survives a restart.** Library Sorter stores source identities, relative paths, file signatures and review states in `smart-inbox.sqlite3` in Reports. Preview checks and approvals remain session-only. On restart, the app compares each available source with its saved baseline. Files added or modified while closed can appear after two matching checks at least ten seconds apart. Confirm imports have finished, since a paused copy can look stable.

**Offline and stopped monitoring.** The offline count includes queued records on unavailable sources. Reconnect the same drive to recheck them. **Stop monitoring** retains the baseline for the next start. Removing a source drops its saved inbox records. The first 04.12 scan creates a baseline because 04.11 held its list in memory. Run a full weekly plan for earlier files.

**Performance.** Windows notifications trigger metadata checks on affected sources. Quiet sources get a check every ten minutes. A fallback checks about every 30 seconds where notifications are unavailable. Choose focused sources to limit disk use. Building a review can still scan the full weekly source list to check eligibility.

**Disposable test.** Establish a baseline, import two small files under separate event names, and wait for them to settle. Quit the app, add a third file and reopen. Filter to one event. Verify its preview excludes the other event. Cancel, dismiss one file and restart to verify it stays dismissed. Edit that file and check that it returns.

### Running in the Windows tray

1. Run **Start.cmd** and finish Qt setup. From Command center open **System tray** in the top right. **Hide in tray** keeps this session running. Turn on **Close to tray** if you want the X button to do the same. The default X behavior exits or asks you to stop a running scan.
2. Choose **Start in tray at Windows sign-in** for an optional personal startup entry. It launches the installed Qt environment on your next sign-in. Sign-in skips Git updates and package setup. No Windows service is installed. Sign-out, shutdown and sleep can interrupt scans.
3. Leave **Command center**, **Storage** or **Duplicates** open before hiding. Scheduled work waits on other pages to preserve edits. If you launch at sign-in, the hidden window starts on Command center. A saved checkpoint still needs a manual resume or discard.
4. Right-click the skull for pause, resume, stop and schedule controls. **Scan notifications** starts on and reports outcomes for background inventories and indexed comparisons without paths. Windows notification settings may suppress them. Click the icon to reopen or check **Operations** for details.
5. Select **Quit Library Sorter** before updating or opening Classic. If a scan is running, confirm **Save and close** and wait for the icon to disappear. A transfer must finish or be stopped using its own controls. Running **Start.cmd** while the app is already open requests a restore instead of an update.

**Windows check** — Try hiding, restoring and starting a second time. Verify you see one window. With a disposable scan, pause in the tray, then quit and verify the checkpoint on relaunch. Test sign-in separately. If the tray is unavailable the window stays visible. After moving the checkout or changing Python, run **Start.cmd** to check Qt setup.

**Removing startup** — Turn off **Start in tray at Windows sign-in** before moving or uninstalling. The installer preserves the checkout and per-user settings. The optional startup entry is named `BerserkStudios.LibrarySorter` under the current user's Windows Run key. Tray preferences are in `%LOCALAPPDATA%\LibrarySorter\tray.ini`.

### Scheduling a scan in Qt

Scheduling starts off. Open **Scan schedule**, check **Enable automatic inventory**, choose a weekday or **Every day**, set the local time and choose **Save schedule**. The dialog shows the next due time and the last scheduled run status. Clear the checkbox and save to disable future runs.

For a media workstation, start with Sunday at 02:00, low CPU priority and a five-minute idle requirement. Select **Check duplicate files after inventory** and try 100 MiB to focus on large footage. Lower the threshold to include smaller files. Use manual comparisons for folder matches or a full rehash.

- Keep Library Sorter open on Command center, Storage or Duplicates. It can be minimized or hidden in the tray. Qt checks every 30 seconds. No Windows service is installed and the app cannot wake your PC. When reopened, one run covers all missed intervals.
- A job, open dialog, weekly preview or saved scan delays the next start. Resume or discard pending work first. Idle mode waits for five minutes without Windows input before starting. With idle waiting enabled, returning to the keyboard pauses work at a checkpoint. Low CPU priority does not cap disk reads.
- The inventory walks connected drives again, reusing unchanged records. Disconnected drives retain their previous snapshots. If the inventory reports skipped drives, the optional comparison is skipped. A scheduled comparison replaces the previous duplicate report with file matches in the chosen size range. It never approves cleanup or organization.
- Pause or stop using the footer. A stopped attempt consumes its scheduled slot. **Resume scan** continues the interrupted stage only. If you stopped during inventory, run **Compare indexed** manually afterward if needed. Settings and the latest scheduled status are stored in `scan-schedule.json` in Reports.

**Quick check** — On a test installation, set a time two minutes ahead, disable idle waiting both here and under **Performance**, and stay on Command center. Check Operations for one scheduled scan, confirm the next due time advanced and then disable the schedule.

### Leaving a scan and coming back

Use **Pause** for a short break. You can switch pages in the sidebar and browse saved Storage and Duplicates results. Other workspaces are view-only during the scan. **Operations → Session history** shows the current session. Only one scan checkpoint is saved at a time.

Choose **Stop scan** or confirm **Save and close** when quitting from the tray or closing the window with Close to tray off. Wait for the current checkpoint. Scanning stops when the app exits. On the next launch, choose **Resume scan** to continue or **Discard scan** to remove the checkpoint and private inventory copy. Discarding keeps published results, fingerprints and your files. No cleanup, transfer or weekly plan starts automatically.

- **Inventory** keeps completed drives at their scan times and restarts the unfinished drive. Allow space for a second copy of the index and SQLite temporary files. The previous inventory remains visible until the replacement is ready. Start over for a new reading of all drives.
- **Duplicate comparison** restores the scope and minimum size, checks candidates again and rebuilds groups. Counts start over. Completed fingerprints with matching file signatures can save hours of reads. Reused hashes count as cached evidence. **Rehash** repeats all reads. A forced exit can lose the last uncommitted batch of hashes. An interrupted file starts over.
- **Changed drives** must be reconnected at their original mounts. If you replaced the index, discard the checkpoint and start a new scan. Use one instance and one interface at a time. Checkpoints are local to the Reports directory.

To test, stop a comparison after hashing begins, close and reopen, then resume. Confirm the old results stay available until completion. Repeat with two disposable volumes and stop during the second one. The first volume should retain its saved timestamp.

### Reviewing a weekly plan in 05.24

1. In **Organize**, check which drives are online. Select a row to edit that source. Removing a source only changes the scan list and clears the staged preview.
2. Choose **Build weekly plan**. Inspect the destination column and select any row to see the full paths and reason. **Scan summary** shows the original scan results. The counts in the preview update as you edit checks.
3. Press **Ctrl+F** to search source or destination paths. Filter to Checked or Unchecked. Search covers the whole plan. Use **‹** and **›** to page through matches. **Check visible** and **Clear visible** affect only the displayed page. Bulk checking skips files that require individual approval. Clear the search and choose **All** to browse the full plan.
4. Read the move, copy and hidden counts across all pages. **Review checked files** lists every checked source and destination across filters. Cancel to revise the plan. The manual Copy and Move buttons override the weekly actions for every checked file.
5. Return to the command center and choose **Continue preview** to resume within this session. Rebuilding asks before replacing your edits. Quitting ends the session.

**Cleanup** shows the original path and recorded keeper for a selected entry. Filtering clears the selection. Restore selected applies to one eligible entry. Restore batch includes hidden files in that batch. Preview purge accepts 1–100 selected entries and runs the existing checks. A selection alone never authorizes deletion.

### Performance and measurement

Whole PC still checks file metadata on every pass. A file can change without its parent directory timestamp changing. First scans skip old-row lookups for new volumes. Repeat scans reconcile saved metadata in batches of up to 512 names and reuse unchanged rows. The app reports inaccessible drives separately and retains their previous snapshots. Cancellation before commit leaves the previous index intact. The directory listing and project detection still require memory proportional to the number of entries in a folder.

The Qt preview keeps the complete plan in memory while creating table cells only for the current page. Searches over more than 1,000 rows wait briefly for typing to settle and process 1,000 rows per event-loop turn. The final approval still lists all checked actions. Generating that list can take time for a large selection.

| Local exercise | 04.06 median | 04.07 median |
|---|---:|---:|
| Unchanged metadata scan | 578 ms | 463 ms |
| Index process peak resident memory | 62.5 MiB | 49.7 MiB |
| Open an already prepared 20,000-row Qt preview | 1,312 ms | 33 ms |
| Preview process peak resident memory | 193.3 MiB | 101.3 MiB |

These are synthetic Linux results with Python 3.12 and offscreen Qt. Four fresh processes per version and exercise ran in alternating order. The index fixture contained 24,000 empty JPEG files in one directory and 40 each in another 400 directories. Only the disposable root was mounted for the test. Each process built a new index then repeated the scan three times, reusing 40,401 entries each time. Times use the median of 12 repeat scans. The preview fixture used 20,000 checked video rows, timing preview construction through one Qt event pass after row preparation. Memory is the median process high-water mark across four runs. Timing varied with host load. These measurements exclude actual media hashing, physical external drives and production Windows storage.

To check a real installation, compare two completed **Storage → Scan all drives** runs in **Operations**. Check the unchanged count on each volume. Duplicate comparison is separate. After hashing, it groups fingerprints, rechecks matches and saves results. The verification counter can advance while the number of hashed files stays fixed.

### Finding tools in 05.24

| Workspace | How to use it |
|---|---|
| Organize | Select a source, then **Choose subfolders** or **My folders**. Double-click branches to expand. Toggling a parent replaces its exceptions. **Discover** searches for existing destinations on the same drive. Select one proposal per match. |
| Preview | **Build weekly plan** applies saved pipelines. **Manual preview** offers an optional pass over filed copies. Search, check visible files, select by folder or assign a destination. Manual Copy and Move override saved actions for all checked rows, including hidden ones. Review all paths before approval. |
| Timeline | In a weekly preview, check dated event files and choose **Timeline**. Double-click a camera label, correction in seconds or missing UTC offset to edit it. Preview the names before staging. The files stay put until you approve the batch. |
| Storage | **Time Machine and sources** measures drives and eligible sources. Scrub the date slider for folder changes. Use **Map** for the source hierarchy or choose **Recommendations** to review a suggested transfer. **Deep analysis** ranks saved whole-drive data. Double-click folders to drill down. A completed focused folder comparison replaces saved duplicate results. |
| Duplicates | **Compare sources** can uncheck copies in a staged preview. **Compare indexed** supports minimum sizes, rehashing and file or folder matches. **Plan quarantine** checks eligible personal files. Select groups with Ctrl or Shift, choose keepers and review every KEEP and BIN path. Under **Folder matches**, choose a non-managed folder to plan an archive copy. This route keeps both originals. |
| Archives | Search by drive, availability, extension, size and date. Name a drive or refresh a saved root. **Show folder** checks the online file against its recorded identity. Offline paths may be stale. |
| Transfers | Add folders on one drive, select a destination on another drive and review projected space. Inspect a project with **Dependency map** or use **Copy project**. Expand the tree for all detected references. The graph shows up to 60 per project. Check unsupported or external references in the original editor. |
| Rules | Create or duplicate a preset. Add conditions for filename, type, parent, size and dates. Reorder, disable or simulate rules before saving. Leaving without saving discards draft changes. |
| Cleanup | **Installed apps** opens a local review with Keep flags. Removal uses Windows Settings and cannot be undone here. Review filtered app, deep storage and duplicate exports before sharing. Saving creates a text file under Reports/Share. |
| Reclaim | Filter the saved analysis by risk or search term. Review the underlying duplicate group or bin batch before acting. Estimated bytes can include intentional copies. |

**Quarantine and purge.** Storage → **Move files to bin** accepts selected eligible personal files. Quarantine frees no space. Use **Cleanup** to inspect keepers and restore one entry or a batch. For duplicates past their review date, run the Windows purge check first. Select up to 100 entries from one batch and choose **Preview purge**. Review eligible and blocked paths. Only the exact confirmation phrase for the eligible count enables permanent deletion. Purge bypasses the Recycle Bin and cannot be reversed. A matching hash alone does not establish that a catalog variant, application resource or project asset is expendable.

**Operations.** The footer opens the workload queue and session history. One job runs at a time. Pause and stop take effect at safe checkpoints. For interrupted cross-drive transfers check **Recovery** before starting another job. The Qt interface uses the existing local engine, which still imports Tk. The Classic layout and its saved node positions are separate from the Qt orbit view.

**First-run smoke test.** Add a disposable event folder with dated photos from two cameras. Exclude one subfolder, preview the event, stage timeline names and cancel the final review. Confirm the originals are unchanged. Then copy a disposable file, verify its receipt, undo the copy and confirm the original remains. Test external-drive behavior with expendable copies before moving production projects.

The storage renderer requests OpenGL and uses a painter fallback when a context is unavailable. To force compatibility mode in PowerShell, set `$env:LIBRARY_SORTER_SOFTWARE="1"` before launching. The OpenGL workflow uses a virtual display with Mesa software rendering. Test performance and graphics drivers on your hardware.

### Windows installer and update policy

Install Git for Windows and Python first. The **Library-Sorter-Windows** artifact in a successful GitHub Actions desktop build contains an unsigned per-user Inno Setup installer. It installs a Git checkout under `%LOCALAPPDATA%\Programs\Library-Sorter` and adds Start menu shortcuts. It leaves an existing checkout intact. Update an older checkout with Git first. Uninstall removes shortcuts and setup metadata, preserving the checkout, settings, receipts and recovery files. The installer includes repository history and is intended for repository users only. Do not redistribute this build publicly.

Updates require the expected GitHub HTTPS origin, a clean main branch, an available Git credential and fast-forward ancestry. The launcher never resets local changes. If a fetch fails, check connectivity and Git sign-in or use the manual update instructions below. Close other copies and tests before launching. Classic.cmd bypasses automatic updates. Keep updates off if you want to inspect changes yourself.

Run **Test.cmd** for engine and Classic checks, **Production-Audit.cmd** for the production pipeline, **Purge-Audit.cmd** for focused disposable tests, and `.venv\studio-6.10.3\Scripts\python.exe -B -m unittest test_qt_studio` for Qt checks. Older instructions below refer to Classic controls.

## One Windows installation

Close the app. In PowerShell with Git for Windows installed, run this once.

```powershell
$app = Join-Path $env:LOCALAPPDATA 'Programs\Library-Sorter'
git clone https://github.com/streamsnipepluto-arch/Library-Sorter.git "$app"
if ($LASTEXITCODE -eq 0) { explorer.exe "$app" }
```

If GitHub asks, sign in with the account that can access this repository. A Git clone contains a hidden `.git` folder. A downloaded ZIP cannot update itself.

- Use **Start.cmd** for normal launches. Pin the installation folder to Quick access.
- For updates, choose **System tray → Quit Library Sorter** and close tests. Use the PowerShell commands below from a clean main branch. Run **Test.cmd** to audit the new version.
- If an older updater or Git pull reports multiple branches, close the app and use the recovery commands below from the clean main checkout. They select one remote branch explicitly, even when FETCH_HEAD has multiple entries.
- Use your usual Windows account. Settings, receipts and the index stay in `%LOCALAPPDATA%\LibrarySorter\Reports`. Keep that directory and the recovery bins. Once you confirm the new installation sees your history, check older ZIP folders for personal files or edits before removing them.

### Update from PowerShell

```powershell
$app = Join-Path $env:LOCALAPPDATA 'Programs\Library-Sorter'
git -C "$app" fetch --no-write-fetch-head --refmap= origin refs/heads/main:refs/remotes/origin/main
if ($LASTEXITCODE -eq 0) {
    git -C "$app" merge --ff-only refs/remotes/origin/main
    if ($LASTEXITCODE -eq 0) { git -C "$app" log -1 --oneline }
}
```

## 03.23 · Intelligent Storage Reclamation Center

Open **Reclaim** (Ctrl+9) and choose **Analyze saved scans**. The review reads local scan databases, checks duplicate candidates against current metadata and project markers, and checks recorded quarantine locations. It does not start a new drive scan, hash file contents, move files, empty the bin or uninstall software. Cancel from Operations if needed.

If reports are missing, **Whole PC → Scan all drives** builds the index. **Find duplicates** opens Whole PC comparison. Choose a mode that includes files and start the comparison there. Return to Reclaim and analyze again after a scan, restore, purge, drive change or other file operation. An unavailable estimate displays a dash. A zero means the current review found no qualifying groups in its coverage.

| Priority | What to inspect |
|---|---|
| Review | Personal duplicate groups with at least 10 MiB extra per group. **Review group** opens just that group to compare paths and change the keeper. Every move needs approval and a fresh content check. |
| Investigate | Older installers or archives and recorded quarantine batches. **Review batch** opens the matching receipt in Cleanup. Check paths, dependencies and restore options first. |
| Protected | Saved backup, managed and project matches, plus selected application data, caches, games, virtual disks and dependency footprints. Review with the owning application. **App cleanup** opens the separate optional software review. |
| Offline | Stored paths on disconnected drives. Reconnect and refresh the index before acting. |

**Duplicate potential** counts extra logical file bytes once per qualifying group. For example, three matching 5 MiB files contribute 10 MiB. Saved hashes may be cached and the scan minimum, skipped files or offline drives can limit coverage. Current file metadata cannot prove a match. **In quarantine** counts held files matching receipt metadata, including files that may never qualify for purge. Same-drive quarantine frees no space.

Search the displayed results by category, name or detail, or switch to **Largest first**. Filters affect the list only. Deep analysis supplies up to 100 entries per category per saved drive. Its folder and file footprints can overlap or be stale. Protected match amounts describe the saved comparison. Folder matches, protected groups, storage footprints and bin sizes never add to duplicate potential. Actual space recovered depends on the filesystem and other drive activity.

## 03.22 · In-app purge safety check

Open **Cleanup** (Ctrl+8) and click **Run purge check**. No scan or receipt is required. Library Sorter runs the 14 Windows checks in a separate process with disposable files. The main workspace waits for the result. Use **View report** to read the test log inside the app. If the run times out after three minutes, try the command launcher below.

The latest focused check from the app or **Purge-Audit.cmd** is saved locally in the Reports folder. The dashboard shows its timestamp. The full **Test.cmd** suite uses its own temporary profile and leaves this result alone. Older releases did not record the summary, so run a new check after upgrading.

| What you see | What to do |
|---|---|
| 14 Windows checks passed | Review every proposed purge and keeper path. A pass only covers the fixtures. |
| No result, interrupted run, skipped tests, or missing or changed report | Run the check again. |
| App or Python changed | Retest using the current installation. |
| Failures or errors | Keep files in the bin and inspect the report. |

The preview repeats this advice. The check is advisory and never starts cleanup, changes a selection or grants permission to delete. Permanent deletion still requires a separate preview, typed confirmation and fresh checks on the actual files.

## 03.21 · Windows purge safety audit

Close Library Sorter and run **Purge-Audit.cmd** as your normal Windows user. The equivalent command is `python -I -B audit.py --windows-purge`. It needs no duplicate scan or real cleanup history. The focused run prints its result and writes an audit report in `%LOCALAPPDATA%\LibrarySorter\Reports`. **Test.cmd** also includes these checks on Windows.

The tests create a temporary profile, private journal, synthetic PDFs and separate quarantine. They advance the review date inside the test process only. One test permanently deletes a disposable duplicate using the production Windows API. It verifies that the retained copy and an unrelated bin file survive and that undo does not recreate the purged file. The audit does not approve real batches or inspect your live bin.

- Six checks cover confirmation, hard links, redirected receipts, replacement, missing keeper records and same-timestamp changes.
- Eight native checks cover permanent deletion, read-only and busy files, write and rename conflicts, extra streams before and during verification, expired handles and keeper protection.
- Exit 0 means all selected checks passed. Exit 1 indicates failure. Exit 2 means incomplete, including attempts to run the focused audit outside Windows. If any check fails or skips, keep your quarantine intact and review the log. Redact local paths before sharing logs.
- GitHub Actions runs the focused audit on Windows Server 2022 with Python 3.10 and 3.14, plus the full suite on 3.14. Those results cover disposable fixtures on the runner's filesystem. They cannot validate your specific volume, sync software, backups or project dependencies.

## 03.20 · Safe Quarantine Purge & Storage Reclamation

**Permanent and optional.** Scans, updates and review dates never delete files. Purge bypasses the Windows Recycle Bin. An identical file elsewhere on the drive cannot replace an independent backup or preserve a link to the original path.

1. Open **Cleanup** (Ctrl+8), select a duplicate batch and choose **In bin**. Use Ctrl or Shift to select rows on this page only (up to 100). Use **Restore selected** instead if an application needs a path back.
2. Choose **Preview purge**. Read every PURGE and KEEP path. Entries stay protected until the batch review date (7, 30 or 90 calendar days). Manual removals, absent keeper records, changed files, occupied paths, unavailable drives and detected dependencies are blocked. Some additional checks, including alternate data streams, run only at execution.
3. Only if you accept permanent removal, type the displayed phrase including the eligible count and click **Permanently delete**. This deletes just the listed eligible bin files. A fresh identity and SHA-256 check runs on both files with Windows handles locked against writes and renames. Unsupported filesystems or sharing conflicts can block removal. There is no fallback to recursive or path-based deletion.
4. Filter by **Purged** for confirmed removals. **Purged size** adds logical bytes. The result shows the observed change in drive free space across all activity. Each successful receipt records the same run-level readings when available, so do not add those readings together. Compression, filesystem allocation and unrelated writes can affect the result. Refresh Whole PC and rerun duplicate comparison for a new baseline.

If interrupted, completed deletions remain permanent. Inspect **Review** for unconfirmed entries. Restore is possible only if the verified bin file still exists. No automatic retry runs. Test on disposable copies before using this on important files.

## 03.19 · Cleanup Activity Dashboard

Open **Cleanup** in the sidebar (Ctrl+8) or choose **Recovery → Cleanup activity**. It also opens after a successful manual or duplicate cleanup. Select a batch, search by path or protection reason and use **Review** to find possible dependencies and conflicts. **Refresh** rechecks current bin metadata. Nothing is moved by opening this page.

- **Originally moved** counts successful receipt entries, including later restores. **In bin** and **Bin size** count bin files currently matching the recorded identity, size and modification time. An occupied original path can appear both in the bin and under Review. Offline, missing and changed files need inspection. Full content verification runs at restore time.
- **Space freed by quarantine** is zero because the bin keeps the bytes on the same volume. New batches also record drive free space before and after cleanup. Other activity can change those readings. Older receipts cannot supply missing measurements or keeper choices.
- **Whole PC file excess** shows the original snapshot alongside an estimate across all batches. It discounts recorded bin moves only when volume, relative path and digest match a saved file group and the original path is absent on an online volume. The reduction is capped at each group's saved excess. The estimate updates after restoration. It cannot account for all outside changes. Run a fresh index and comparison for a new baseline.
- Select a row to see the original and bin paths, receipt detail and, for new duplicate batches, the retained copy and selection reason. **Restore selected** targets just that entry. **Undo batch** covers every eligible bin entry in the chosen batch, even on hidden pages. Both ask for confirmation and use the private local journal. Existing paths are never overwritten. Restoration never purges files.

To test with disposable data, quarantine two test files. Restore one and confirm the other remains in the bin. Create a different file at the second original path and refresh. Confirm the conflict is visible and the replacement is preserved. Move the replacement aside and retry undo.

## 03.18 · Application & dependency protection

**Start in Recovery after updating.** A [Review] prefix marks earlier bin batches containing paths now flagged by the automatic cleanup rules. Select a marked batch and choose **View receipt** to inspect its original paths. Close affected applications before **Undo selected**. Undo covers the entire eligible batch. Occupied paths and modified bin entries are skipped. The update itself never restores or moves anything.

**Duplicates → Min. extra per group** defaults to 10 MiB. Three identical 5 MiB files meet that threshold because retaining one leaves 10 MiB of extra content. Choose 1 MiB, 100 MiB or All sizes before **Clean duplicates…** to change this filter. The filter applies only to duplicate cleanup and never overrides protection. Existing Whole PC results work without another hashing pass.

- A protected member excludes its entire file group. Known application trees, audio presets, game saves, configuration files, website assets, source repositories and project resources are checked using path components, extensions and project markers. Automatic cleanup also excludes nested creative media and unrecognized file types.
- The preview counts shared images, dependency exclusions and groups below the minimum. The total may be higher because it includes groups already guarded by the scan, cross-volume matches, inaccessible files and other exclusions. Saved snapshot statistics do not measure current eligibility.
- Eligible files are checked again before moving. The weekly sorter skips recognized application and repository trees. A detected application resource can restrict a whole-folder transfer to copy only. Explicit manual cleanup still checks project boundaries and protected file types.
- These are conservative local rules. They cannot discover every external reference or identify every custom application folder. Keep unknown dependencies out of cleanup, check the retained paths and maintain an independent backup.

## 03.17.1 · Shared catalog images

A Normal and Reverse Holofoil card can use identical artwork at separate paths. Keep both paths if a catalog uses them. **Duplicates → Whole PC** can still show the byte match. The **Shared image** caution flags otherwise unprotected image groups for review, including results saved before this patch. Snapshot totals include matched bytes that are ineligible for cleanup.

**Clean duplicates** excludes recognized image groups with different folders, distinct base names, mixed extensions or detected card-catalog labels. Only obvious same-folder copy names such as `photo.jpg` and `photo (1).jpg` remain eligible for image cleanup outside those labels. Weekly automatic sorting holds shared matches for review. These checks use paths and recognized extensions. They cannot identify a physical card finish or validate artwork against a catalog.

If a prior cleanup moved a required image, open **Recovery → View receipt** and check the original paths. **Undo selected** restores the whole eligible batch and skips occupied paths. Matching files in a scan alone leaves them in place.

## 03.17 · Automatic duplicate cleanup

Open **Duplicates → Clean duplicates…**. This uses the most recent local Whole PC duplicate database, including scans from 03.15 and 03.16. Close the read-only review window first. Exported text cannot authorize changes. If you have no results, run **Storage → Whole PC → Scan all drives**, then **Duplicates → Whole PC → Start scan** with files included.

1. **Review the proposed batch.** Each group keeps one copy. A filed copy is preferred over Desktop or Downloads, then a name without a copy suffix, then a shallower path. Select a group to inspect its full paths. Choose a different file and **Keep selected copy**, or **Exclude group**. Decisions apply across pages.
2. **Check the total.** Only individual files count toward the proposed quarantine size. **Matching folders** collapses corresponding nested matches. A parent and its child do not add two cleanup amounts. Folders stay intact. Select a path and **Plan archive copy…** to open the separate copy-only transfer planner when supported. Use a separate physical device for backups. Two different drive letters can share a device.
3. **Approve once.** Choose **Review cleanup…**. A fresh SHA-256 check compares every retained and redundant file with the saved match before moves start. The app rechecks file identities and project boundaries and verifies each quarantined file. Changes can stop the batch. Look in Recovery even if the operation failed midway.
4. **Restore or review.** Open **Recovery**, select the matching manual-bin-duplicates receipt and choose **Undo selected…**. Occupied original paths and changed bin entries are skipped. Review reminders appear in Recovery after 7, 30 (default) or 90 days. Files stay in the same-drive bin until restored or explicitly purged. **No immediate space is freed and no automatic purge runs.** Refresh the index and duplicate scan after changes.

Automatic cleanup requires every copy in a group to be eligible on the same volume under the current user's local Desktop, Downloads, Documents, Pictures, Music or Videos. Detected projects, backups, managed groups, protected locations, recent or partial downloads, hard links and uncertain paths are excluded. Folder-only scans have no file cleanup candidates. A duplicate hash proves content equality, not that an external application no longer uses a path. Review the proposed keepers before approval.

For a disposable Windows check, put copies of an old test PDF in Documents and Downloads. Allow five minutes after writing, index and scan, choose All sizes for the test, verify the keeper, exclude unrelated groups and approve. Confirm that Recovery restores the Downloads copy with its original name and content.

## 03.16 · Background operations manager

Start **Duplicates → Whole PC → Start scan** and choose **Background**. Closing the active duplicate window with X also hides it. Open **Operations** in the main header or press **Ctrl+J** from the workspace. The panel shows elapsed time including pauses, the latest progress and up to eight recent operations for this session. Use **Return to scan** or **Open review** to bring back the original window. **Hide** closes only the panel.

- **Pause** waits for the next checkpoint. **Resume** continues that scan while the app stays open. **Cancel** ends the scan and keeps the last completed review. A new scan may reuse saved fingerprints. Quitting and restarting does not resume the exact position.
- **Storage → Deep analysis** also has a Background button. Only one analysis runs at a time. You can browse pages, inspect the index and search archives. Finish or cancel analysis before weekly organization, moving files, restoring a receipt or rebuilding the Whole PC index.
- Operations also tracks archive indexing, source scans, storage refreshes, cleanup and verified transfers. Controls appear only when supported. File transfers retain their existing workspace lock and safe stopping points. Check Recovery and receipts for durable transfer status.

**Windows check.** With disposable duplicate folders, send a comparison to the background, change pages and open Operations. Pause, resume, then return to the same review. Repeat and cancel while paused. Confirm that the last completed result remains available and the header returns to idle.

## 03.15 · Universal Duplicate Intelligence

**Start with one folder.** Open **Storage → Deep analysis → Largest folders**, select an online folder and choose **Find copies → Compare folder**. The focused check starts with fresh hashing enabled. It looks for other indexed folders with the same logical size and file count, then compares live contents. A matching group must contain the selected path. Choose the result to see the saved paths. Project IDs in a previous export may change after a rescan.

**Compare across drives.** Refresh **Storage → Whole PC → Scan all drives** if the index is out of date. Then use **Duplicates → Whole PC**. Choose files, folders or both and a size threshold. The default includes all indexed nonempty candidates on connected volumes. A folder threshold applies to the whole tree. Even tiny files and empty subdirectories inside it matter. Allow time and free space for the local cache, temporary sorting and results. A first scan can read hundreds of gigabytes and take hours. Use Cancel to keep the last completed result. Completed fingerprint batches may be retained for reuse.

| Result | Interpretation |
| --- | --- |
| SHA-256 | Every matched file was hashed in this run. Folder fingerprints include exact relative names, entry types, sizes, subdirectories and file digests. Root folder names may differ. Permissions, alternate data streams and external references are outside the comparison. |
| Cached | At least one fingerprint came from an earlier run with matching volume, path and file metadata. Metadata can miss changes. Enable **Rehash all candidates** for a fresh comparison. |
| Backup, Project, Managed | Conservative name and project-marker hints. Unflagged copies may also be intentional. These results have no move, delete or automatic selection controls. |
| File excess | One logical copy retained per file group. Fresh unflagged excess excludes cached and flagged groups. Folder sizes overlap and never increase the file estimate. Hard links, filesystem allocation and independent backup requirements affect actual savings. |
| Skipped | Inaccessible, changed, protected, linked or excluded entries can prevent comparison of an entire folder. Offline indexes are counted separately. Missing matches cannot establish that all content is unique. |

The original **Find duplicates** button still compares selected sort sources. Its reports and the separate duplicate summary in Deep analysis remain scoped to those sources. Whole PC results never change Organize selections.

**Privacy and history.** The newest completed Whole PC or focused review replaces the previous one. The local files `content-fingerprints.sqlite3` and `whole-pc-matches.sqlite3` under Open reports contain sensitive metadata and paths. Keep them private. **Export** previews a separate `Duplicate-review-*.txt` file with aggregate counts, skip reasons and up to 100 groups per type. No filenames, paths, hashes or drive identities are included. Save a report before running a different scope if you want both summaries.

**Validation.** Use disposable folders with identical contents and different root names. Check that adding an empty child folder or renaming a file breaks the folder match, while equal file contents still match. Repeat with cached and fresh hashing. Cancel a scan and check the prior result. The Linux suite used simulated volume identities. A synthetic index with 2,903,034 entries produced 295,980 candidates in about 5.2 seconds, excluding file reads, SHA-256 work and verification. Desktop and physical-drive behavior need a Windows check.

## 03.14 · Deep Storage Analysis

Close Library Sorter, run **Update.cmd**, then **Start.cmd → Storage → Deep analysis**. The tool reads the existing Whole PC index in the background without opening the indexed files. If no snapshot exists or you need current data, run **Whole PC → Scan all drives** first. Online status is checked when analysis starts. Offline paths and timestamps are historical. The view has no cleanup actions.

Select **All saved drives** or one drive. Each view ranks up to 100 entries by logical bytes. Double-click a folder or press Enter to inspect up to 100 immediate children. Use **Back** to return. Selecting an entry shows its saved path locally. **Copy saved path** copies that text without opening it.

| View | Interpretation |
| --- | --- |
| Largest folders, Largest files, Drive roots | Overlapping rankings. A folder already includes its descendants. Shared files and virtual disks can overstate physical usage. |
| Desktop, Downloads, AppData | Direct entries in standard profile folders, including Local, LocalLow and Roaming app directories across profiles. Custom or redirected folders may appear only in the general rankings. |
| Game libraries | Folder patterns for Steam games and Workshop content, Xbox, Epic, EA, Origin, GOG, Riot and Ubisoft. Folder names alone cannot confirm a current installation. Use the launcher to manage games. |
| Creative caches and temp | Adobe caches and preview paths, Blender caches, backups and local Temp. Autosaves and simulations can be valuable. Check the project before clearing anything. |
| Virtual disks | Docker and possible WSL images plus other virtual disks. Keep these files intact and manage them in the owning application. |
| Old installers and archives | Known archive, disk image or installer extensions and setup-like EXE names with modification dates at least 180 days before the drive snapshot. This does not measure last use. |
| Unmatched app folders | A heuristic comparing system-drive folder names against a fresh local app and publisher list. Partial inventory disables this comparison. Portable software, shared resources and custom names can all appear here. An unmatched folder does not establish an abandoned installation. |

The duplicate estimate uses the latest complete, internally consistent **Duplicates** comparison across its original sources and any included targets. It stays separate when filtering drives. Run **Duplicates → Find duplicates** for a new comparison. No duplicate estimate is inferred from names or sizes.

### Sharing results

Choose **Export analysis**. Review the text and choose **Save report**. Open **Open reports → Share** for the new `Deep-storage-*.txt` file. The report includes all ranked views for the chosen drive scope plus the separate duplicate summary. It excludes filenames, paths, app names, drive letters and persistent drive IDs. Categories, logical sizes, modification-age groupings and snapshot times can still be sensitive. Only the reviewed text is saved. Nothing is uploaded automatically.

Use the local ID column to look up an entry mentioned in the report. The same ranked entry keeps its ID across views in this analysis. IDs may change after rescanning. Unranked children display a dash and stay out of the report. Parent IDs appear only for ranked parents.

### Validation

Run **Test.cmd**. On Windows compare a familiar folder with its saved contents, switch drives and inspect an offline snapshot. Confirm that the preview omits personal paths, cancel it, then save a separate report. A Linux test with 2,903,034 synthetic entries across two volumes ranked the saved index in about 7.7 seconds. This excludes filesystem indexing and Windows software discovery.

## 03.13 · Export a cleanup report

Run **Update.cmd**, launch Library Sorter and choose **Storage → App cleanup → Export report** after the software scan finishes. The preview includes all scanned apps by default, even if you are viewing Suggestions. Use **Only apps currently shown** to export a filtered list. Set the options before editing. Changing an option rebuilds the preview.

The text report includes app names, publishers, versions, estimated sizes, Keep choices, protection flags, suggestion reasons and scan warnings. If available, it includes the last saved Whole PC summaries for all drives. These show drive letters, scan dates, counts and logical sizes in standard categories. Personal folder totals combine profiles. Nested categories overlap. You can omit storage entirely. For fresher totals, run **Whole PC → Scan all drives** first.

The export skips indexed filenames, arbitrary folder names, drive IDs, raw scan errors and registry keys. It masks common paths and email addresses in app metadata. This cannot guarantee anonymity. Read the preview and edit sensitive details before choosing **Save report**. Edits change the output only. The app writes a new UTF-8 text file in **Open reports → Share** and offers to open that folder. It never uploads the report.

For help prioritizing cleanup, attach just the reviewed **Cleanup-review-…txt** file and mention software or workflows you rely on. Keep the database files and receipts private. App presence alone cannot establish usage or whether a dependency is safe to remove.

## 03.12 · App cleanup

Close the previous build and run **Update.cmd**. In **Storage → App cleanup**, use **Suggestions** to review selected optional Windows packages, vendor extras and software with trial labels. The shortlist uses names and package identifiers. It cannot determine actual usage, installation origin, subscription status or whether a program is safe to remove.

- **All apps** shows the inventory, largest reported estimates first. Search by name or publisher. A dash means no size was reported. Sizes are estimates and do not predict reclaimed space.
- **Keep** hides a suggestion across launches. Use the Keep filter and **Remove from Keep** to reverse that preference.
- Select an app, use **Copy name** if helpful, then **Open Windows Settings**. Check the exact name and publisher before using Windows' uninstall control. Packaged apps request their own Settings page. For desktop programs paste the name into Installed apps. Use **Scan again** afterward.
- Windows uninstalls can remove data and require reinstallation. Library Sorter cannot undo them. It never runs registry uninstall strings, removes packages, or deletes leftover folders. The shortcut is disabled for kept entries and recognized protected software. Protection is heuristic and incomplete.

This local scan reads desktop uninstall metadata in the current user and machine registry views and queries main packages for the current user with Windows PowerShell. Hidden components, unregistered portable apps, other profiles and inaccessible records may be absent. Partial scans show a warning. Keep preferences and Settings requests are stored in `app-review.sqlite3` under **Open reports**. A request records neither a verified removal nor a recovery point.

For a non-destructive Windows test, compare a known app with Installed apps, toggle Keep, reopen the dialog, remove the Keep preference and confirm that cancelling the Settings prompt leaves the program installed. No uninstall is required.

## 03.11 · Manual cleanup before transfer

1. In **Storage → Whole PC** open a local personal folder containing unwanted files. Use **Next** to reach files if folders fill the first pages.
2. Choose **Clean up files**. The dialog lists individual files from the current page, with none selected. Use Ctrl or Shift to select, check the names and total, then choose **Move to bin**. Confirmation defaults to No.
3. After cleanup, **[Bin]** marks removed entries in the saved view. Rescan for current totals and prepare a fresh sort or transfer plan. The previous sort preview clears on approval.
4. To restore, use **Recovery → manual-bin receipt → Undo selected**. Restore the batch before moving its containing folder. Undo skips missing parent folders, occupied names and changed files. If interrupted, inspect the receipt and use Undo to recover verified files that reached the bin.

This is a same-drive move to `%USERPROFILE%\.LibrarySorter-Bin`. It preserves the bytes and does not reclaim disk space. No automatic purge or permanent delete is provided. Leave the bin and receipt database in place. A batch can finish partially. Each move is journaled and verified separately.

Cleanup is limited to files inside Desktop, Documents, Downloads, Pictures, Music and Videos under the current local profile. Offline snapshots, folders, other drives, protected paths, known project or companion folders and linked files are excluded. An unrelated project marker in the same folder can also block cleanup. Detection cannot identify every external reference. Select only files you know are disposable.

**Windows check.** Use a disposable Downloads subfolder with two text files. Scan, open cleanup and cancel first. Confirm both remain. Move one to the bin, verify the other stays, then undo the manual-bin receipt and compare the restored contents.

## 03.10.1 · Windows metadata and map readability

The 03.10 Windows audit passed 301 of 302 tests. One unchanged-entry check reported one reused record instead of two. The original log did not identify the differing field. The scanner now uses each directory’s own timestamp. The fixture sets reproducible dates, reports both records if reuse fails, and separately checks timestamp-only updates. The two-record expectation remains in place. Rerun **Test.cmd** on Windows to confirm.

Whole PC keeps the selected path stable while hovering and shows a separate preview on the canvas. At typical fit scales the map retains shaded nodes and labels up to eight entries where space permits. The first scan can show zero unchanged entries. Scan notes include deliberate exclusions such as junctions and the local index itself.

## 03.10 · Universal Storage Index

Open **Storage → Whole PC → Scan all drives**. The first scan can take several minutes. The volume selector shows the last saved inventory for each drive. Click a folder orb or double-click a list entry to open it. Use **Parent** to return, **Next** for more entries and **Scan notes** to inspect skipped paths. **Source map** returns to the original organizer view.

- **Coverage.** Browse identifiable fixed and removable local drives, including hidden entries, system directories where readable, empty folders, unknown formats and project trees. A diamond flags a folder with project markers. An exclamation mark indicates a skipped or inaccessible entry. Windows network shares, ambiguous drives and volumes without an identifiable local drive letter are outside this scan. Links, junctions and cloud reparse points are listed without traversing them.
- **Totals.** Logical file sizes count paths, including hard links. Compression, inaccessible trees and filesystem overhead can make disk usage different. Each page contains up to 60 entries, folders first. The drive totals include all pages. Offline paths reflect the last saved mount. The saved date matters even if a drive is currently online.
- **Refresh.** Each explicit scan enumerates metadata again, reuses unchanged records and removes stale entries on scanned drives. No file contents are hashed or copied. Stopping the scan or changing drive identities before commit rolls back the update. A denied drive root keeps its previous snapshot. A denied subfolder gets a note and its previously visible children are removed from the current inventory.
- **Privacy.** Names, relative paths, drive identifiers, modification times, sizes and notes are stored locally in `whole-pc.sqlite3` under **Open reports**. Treat this database as private. To forget all Whole PC snapshots, close the app and remove only that database. Leave receipt and recovery files alone.
- **Sorting stays separate.** Browsing never changes chosen sources, eligibility rules, checked files or Time Machine history. A separately confirmed manual cleanup clears the sort preview. Project markers are hints. Existing transfer safeguards still apply in the source view.

Run **Test.cmd** from a fresh extraction. For the desktop check, create an empty folder and an unfamiliar file outside your sources. Scan and locate both in Whole PC, return to Source map and confirm your checks are unchanged. Rename the sample, refresh, and verify the old path disappears. Stop another scan and confirm the last saved snapshot remains. Disconnect an idle external drive safely between scans and check its offline label.

## 03.09.1 · Windows audit follow-up

The 03.09 Windows audit reported two errors converting early archive dates and one failure checking the Organize table. Archive review now handles dates before the Unix epoch without asking Windows to convert them. The desktop check processes window events for up to two seconds and reports geometry if the widget stays hidden. Both changes need a fresh Windows run. Extract into a new folder and run **Test.cmd** before using real files.

**What the source map counts.** Capacity covers the entire volume. Storage draws the eligible files from your selected sources and the folders leading to them. Empty folders, excluded project trees and folders with no eligible files can disappear from this view. Check your sources under **Organize** and use **Refresh storage** after changes. **All drives** changes the view without expanding scan permissions or sources.

## 03.09 · Weekly integration audit

Read the [audit findings and Windows checklist](AUDIT-03.09.md) before using real files. Run **Test.cmd** after extracting the entire ZIP. The Linux run passed 289 checks and skipped one native window check. Windows and physical-drive validation remain open.

The weekly plan now shows separate Move and Copy counts in the main selection summary. It checks for changed settings, conflicting paths and stale files before starting, and shares a lock with Recovery and folder transfers. If the plan becomes stale, correct the problem and run **Organize my files** again. Later changes can still interrupt a batch. Review the receipt for completed operations.

Weekly scans skip content hashing for historical file sizes absent from the current batch. The full Duplicates view remains available. The test report includes the five slowest checks and manual follow-up steps.

## 03.08 · Discover existing folders

Use the setup wizard to find destinations for **one source at a time**. Start by setting its pipeline. The source is where new files arrive. The search folder is where you already keep organized work.

1. Select an incoming source such as Downloads in **Organize**. Choose **My folders → Discover folders → Choose search folder**.
2. Select an existing parent folder on the same drive. For example, choose your personal library to look for folders such as Photography, Berserk Studios and CS 140.
3. Review the reason and full path for each suggestion. All start unchecked. Click a row or press Space to toggle it. Choosing another location for the same match replaces that selection. **Cancel** discards the draft.
4. Click **Save selected** to add the checked matches together. Existing matches are omitted and never replaced by discovery. Saving clears the current preview and excludes saved destination trees from subsequent organization scans. It never moves, copies or renames files.
5. Choose **Done → Organize my files**. Choose **No** to inspect **My folders**, **Attention** and the complete **Checked** list. A separate approval runs the weekly plan. To remove a mapping, select it in My folders and choose **Remove selected match**.

| Source pipeline | Example found | Suggested match |
| --- | --- | --- |
| Weekly or Cleanup | 01_Photography | Photos |
| Weekly or Cleanup | CS_140 | Filename phrase matching CS140 or CS 140 |
| Weekly or Cleanup | Berserk Studios | Filename phrase matching those words |
| Weekly or Cleanup | Favorites containing four JPEGs and one text file | Photos, based on extensions |
| Cleanup | 12_Archives | Archives |
| Event or Event inbox | Camera Imports | Event imports, retaining the shoot and date layout |
| Phone | iPhone Imports | Phone imports, retaining the month layout |

**How suggestions work.** The wizard uses local directory names, file extensions and filesystem attributes. It does not read media or document contents. Recognized folder names, supported course codes and a small set of business and development phrases take priority. In an otherwise unrecognized named folder, at least three files and 80% of the counted files must point to one type. Review sources have no automatic routing. Use **Choose folder** in My folders for other names.

**Limits.** Search a folder below the drive root. The search visits up to 1,000 folders, five levels below the selected folder and 30,000 entries. Choose a smaller branch if it reaches a limit. Protected paths, detected projects and linked directories are excluded. A destination cannot contain or equal a configured source. The wizard checks folder identities and settings again before saving. If a folder was replaced or another session saved the same match, the batch is rejected. Scan again.

**Desktop check.** Create empty Photos and Pictures folders inside a disposable search folder. Select a different disposable Weekly source with a sample JPEG. Choose Photos and then Pictures. Verify only Pictures is checked. Cancel and confirm no mapping appeared. Repeat, save, then review the proposed JPEG destination before approving a copy.

## 03.07 · My folders

Use the folders you already have. Library Sorter does not guess your business, school or project paths. Each match belongs to one source on one volume. Start with **Copy** and a few disposable files.

1. In **Organize**, select exactly one source, such as Downloads. Click **My folders**.
2. Choose a file type or **Filename phrase**. For a phrase, type the words that appear in the filename. Click **Choose folder** and select an existing folder on that drive. This saves the match immediately and clears the preview. Select an existing match to update its folder. **Remove selected match** forgets the link and leaves files in place.
3. Click **Done → Organize my files**. Choose **No** to review. Filter by **My folders** to inspect the resolved destinations and **Attention** to inspect any conflicts. Check the complete **Checked** list before approving **Review plan**. Previously filed copies stay skipped. **Recovery** uses the original receipt even after you remove a match.

| Pipeline | Match to save | Example file | Choose your existing folder for |
| --- | --- | --- | --- |
| Cleanup | Filename phrase · Berserk Studios | Berserk Studios quotes.pdf | Studio paperwork |
| Weekly | Filename phrase · CS 140 | CS140_HW01.pdf | Course assignments |
| Weekly | Filename phrase · web development | Web-development notes.md | Development notes outside repositories |
| Weekly or Cleanup | Photos or Videos | IMG_4120.JPG or interview.mp4 | Standalone media |
| Event or Event inbox | Event imports | LA COMIC CON/R50/IMG_1.JPG | Parent of shoot folders |
| Phone | Phone imports | IMG_4121.HEIC | Parent of year and month folders |

**Matching order.** The closest configured source wins. Existing custom rules, sensitive-file holds and project protections take priority. Weekly and Cleanup use phrases before file types. Phrases match consecutive words in the filename stem, ignoring case and punctuation and splitting letters from digits. CS 140 matches CS140 but not CS1400. Multiple matching phrases require review. A specific phrase can route an otherwise unrecognized document or course. File type mappings alone do not override a document that needs review. Files without a match follow their usual pipeline. **Preview sort** remains manual.

**Folder layout.** Standalone files go directly into the chosen folder. Event imports retain the event name, shooting date, media type, camera folders and optional Timeline names. Phone imports retain year, month and category, including Live Photos. Select the corresponding import match for these pipelines. Choosing **Assign selected** manually switches that row back to a standard Library destination.

**Boundaries.** Select an existing local folder on the same drive, outside protected projects and system paths. Direct filing into code repositories and linked project trees is excluded. Use **Transfers** for whole projects or other drives. Use separate destinations for separate libraries. A destination cannot contain a configured source. Saved destination trees are excluded from organization scans to prevent repeat filing, including when they are inside a scanned folder. Mappings persist if a source is removed and re-added. Remove unused matches before removing the source to release these exclusions.

**Safety check.** A missing, replaced or unsafe destination holds affected files for review. Select the new folder again after a move. Conflicting names are never overwritten. Test with a disposable existing destination, approve one copy, scan again and undo. Verify the original remains and the pre-existing destination folder is still there.

## 03.06 · One approval for a weekly plan

Choose how each source is organized with **Set pipeline**, then choose what happens to its originals with **Copy or move**. The two settings are independent. Every source starts with **Copy**. **Move** removes originals from their current paths and can break links. Use it only for backed-up, standalone files.

| Example local source | Pipeline | Suggested action |
| --- | --- | --- |
| Downloads | Cleanup | Move after checking the source for linked assets |
| Camera Imports | Event inbox | Copy |
| iPhone Export | Phone | Copy |
| Unsorted projects | Review | Leave unchecked and use Transfers for whole projects |

1. Select one or more source rows, choose **Copy or move**, then **Use Copy** or **Use Move**. The source list shows the saved action. Saving clears the draft without transferring files.
2. Click **Organize my files**. The approval groups checked files by action with counts, sizes, source folders and a destination preview. **Yes** executes the whole checked plan on the original drives. The default answer is **No**.
3. Choose **No** to inspect individual files, adjust checks or apply Timeline names. **Copy** and **Move** filters show ready rows by planned action, including unchecked rows. **Checked** shows the complete selection across filters. Choose **Review plan** for an updated approval without another scan.
4. Open **Recovery** to inspect or undo the weekly receipt. Each successful copy or move is recorded separately in the same batch. A failure can leave earlier successes in place. Undo checks the files first, restores moved originals when safe and retains undone copies in recovery storage.

**Overrides.** The manual **Move checked** and **Copy & verify** buttons apply one action to every checked file for that run. They do not change saved preferences. Live Photo pairs always copy in weekly plans, and manual moves of pairs are blocked. **Preview sort** remains manual. No background process runs.

**Persistence.** Preferences follow the volume identity and relative source folder. A nested source uses its own setting, defaulting to Copy. Removing a source clears its Move preference. Re-adding it keeps its pipeline and starts with Copy. Previously filed, unchanged copies stay skipped even if the action later changes. A drive change or an edited file can stop a transfer.

**Windows acceptance test.** In a disposable setup, use two separate source folders with different standalone files. Set one to Move and one to Copy. Decline the first approval, verify both originals remain and inspect each row. Use Review plan and approve. Confirm only the Move source lost its file, rerun to check for repeats, then undo the weekly receipt. Verify the original filenames and contents in both folders.

## 03.05 · Downloads and Desktop cleanup

Select **Downloads** or **Desktop** in Organize, then choose **Set pipeline → Cleanup**. Repeat for any other loose-file source. Each choice persists. **Organize my files** scans the immediate files in each Cleanup folder. A subfolder is scanned only if also configured as a source. Weekly remains the default for other sources.

**To clear clutter**, select the source and choose **Copy or move → Use Move** for independent files. Choose **No** at the weekly prompt to inspect **Cleanup**, **Attention** and finally **Checked** across all sources. Uncheck anything you want to keep in place and choose **Review plan**. Previously filed copies with unchanged signatures are skipped on later automatic runs, so decide between copying and moving before approval.

| Loose file | Suggested Library destination |
| --- | --- |
| CS101 homework 1.pdf | 02_Education/02_City College/2026_Fall/CS_101/03_Assignments |
| guide.pdf, notes.docx | 08_Resources/13_Documents |
| data.csv, budget.xlsx | 08_Resources/14_Spreadsheets |
| deck.pptx | 08_Resources/15_Presentations |
| pack.zip, assets.7z, export.tar.gz | 08_Resources/12_Archives |
| font.otf, font.ttf | 08_Resources/04_Fonts |
| cover.webp, reference.jpg | 08_Resources/09_Reference Images |
| Screenshot 42.png | 05_Media/03_Screenshots |
| Screen Recording 1.mp4 | 05_Media/04_Screen Recordings |
| part.stl, print.3mf | 06_Creative/05_3D Printing |
| Setup.exe, tool.msi | 08_Resources/10_Software Installers, individually checked only |

**Review behavior.** Custom exclusions and filing rules apply first. Recognized course and document matches take precedence over generic destinations. The sample courses are examples. Add rules for your own classes. Unclear assignments, conflicting courses, sensitive names and unknown executables stay for review. Decisions rely on names and extensions. They cannot establish that a file is safe or identify every sensitive document.

**Download safeguards.** Files modified within five minutes, future-dated files and files with a matching temporary companion such as .part or .crdownload are deferred. Close downloads before running. The app rechecks before transfer. Temporary downloads and shortcuts outside the supported extensions are ignored. Archives stay intact. Installers are never launched, and neither folder checks nor **Check visible** select them. Verify the source yourself before checking one. Existing project protections can skip a whole source with project markers or related assets. Inspect **Open reports** if a folder appears empty.

**Test on Windows.** Use an isolated folder with a document, ZIP, duplicate under another name, subfolder and an inert text fixture named Setup.exe. Use files older than five minutes. Confirm the subfolder is untouched and the installer stays unchecked. Approve a move of one disposable file, then undo the receipt and verify its original path and contents. The extra archive, installer and font formats are limited to automatic Cleanup. Manual Preview sort and rule simulation use the standard scan.

## 03.04 · Phone imports by month

First export originals to a local folder on Windows. Keep the still and movie together when exporting Live Photos. Library Sorter reads local files only. It cannot browse a connected iPhone directly or download from iCloud.

1. In **Organize**, add the export folder or local DCIM folder. Select it and choose **Set pipeline → Phone**. Use a dedicated folder for these imports.
2. Click **Organize my files**. Choose **No** to inspect the plan. Select **Phone** to see suggested destinations and **Attention** for unresolved items. The **Checked** list spans all sources and filters.
3. Approve **Copy & verify**. The original filenames and embedded metadata stay intact. Add later exports to the same source and run again. Unchanged, previously filed copies are skipped. Use **Recovery** to undo a batch.

| Local export | Example destination under 05_Media/10_Original Imports/Phone |
| --- | --- |
| IMG_0123.HEIC captured Dec 31 local time | 2026/12/Photos/IMG_0123.HEIC |
| IMG_0124.MOV captured Jan 1 | 2027/01/Videos/IMG_0124.MOV |
| IMG_0125.HEIC and IMG_0125.MOV | 2027/01/Live Photos/ (both original names) |
| Screenshot_20270102-120000.png | 2027/01/Screenshots/Screenshot_20270102-120000.png |
| IMG_0126.PNG without a capture date | Undated/Photos/IMG_0126.PNG (unchecked) |

**Dates and screenshots.** The recorded local capture date wins. A screenshot name beginning with Screenshot or Screen Shot, or an immediate Screenshots or Screen Shots folder, identifies a screenshot. When metadata is missing or unsupported, a valid YYYYMMDD or YYYY-MM-DD after the screenshot prefix can supply its date. A generic IMG filename alone cannot identify a screenshot. Other undated standalone media require an individual check. Non-photo and non-video files go to review unless covered by a custom rule.

**Possible Live Photos.** A single HEIC, HEIF, JPG or JPEG and one MOV with matching stems in one directory are candidates. Pairing uses filenames and capture times, without verifying Apple's asset identifiers. The still sets the month, including across midnight. If both have dates, they must agree within ten seconds. Mixed zoned and unzoned times are compared by wall clock. A missing still date, conflicting timestamps, rule override, missing scan member, duplicate or destination conflict keeps the pair out of automatic copying. Export both parts together before scanning. Files exported separately can appear as standalone media.

**Safeguards.** Pair selection is linked and copy-only. Each file is verified and receipted separately. A failure between writes can leave one copy. Check Results and undo the batch before retrying. AAE edits and matching originals stay in the source. Inspect scan notes for exclusions. Custom rules still apply to standalone files. This DCIM and companion exception applies only during automatic Phone organization. Manual **Preview sort** keeps the original project exclusions.

**First desktop test.** Use a disposable export with a Live Photo, a dated screenshot and a standalone video. Check the month, toggle one half of the pair and verify both checks change. Copy, rerun to confirm no repeats, then undo and confirm the export is intact.

## 03.03 · Multi-camera timeline

Leave Timeline closed to keep original names. To number a shoot across cameras, use disposable copies for the first run.

1. Put each camera in a separate folder such as `LA COMIC CON/R50` and `LA COMIC CON/DJI`. Select **Event** on the shoot or **Event inbox** on its parent. Click **Organize my files** and choose **No** at the weekly prompt to review.
2. Check the files you want, then open **Timeline**. Select an event and set the prefix, starting number and format. The timeline includes all checked, ready, dated files for that event on that drive, even across filters. Undated, held and rule-routed items stay outside the timeline.
3. Select each camera to edit its label, signed correction in seconds and optional UTC offset. If a clock ran 12 seconds fast, enter `-12`. Use **Preview order** after edits. Preview shows the corrected local times, original paths and proposed names.
4. Choose **Use names** to update the plan. Inspect **Checked** and choose **Review plan** to keep the saved actions. Other checked files will also transfer. Reopen Timeline and choose **Restore original plan** to reset the checked timeline files in that event. A fresh scan discards the entire draft.
5. Use **Recovery** with the receipt to undo. A move restores the source name and path if safe. A copy leaves the source intact and undo retains the verified copy in recovery. Metadata inside the files never changes. Use whole-project copy for linked footage.

For example, a DJI clip at 10:00:00 and an R50 photo at 10:00:01 in the same zone become `LACC_0001_DJI.MP4` and `LACC_0002_R50.JPG` with the first format. You can omit the camera label or include the corrected date and time. Each file keeps its extension, media category and nested folders. A midnight correction can change the shooting day.

**Clock assumptions.** The first subfolder and embedded camera name identify each group. Separate identical cameras into distinct top-level folders. Corrections apply to this plan only, up to one day in either direction. When every clock lacks a zone, ordering assumes a shared local clock. When some timestamps have zones, supply the missing offsets. Existing offsets take priority. Offsets are fixed, so split imports across daylight-saving changes if needed. Zoned times sort by UTC, with source path breaking ties. The app cannot infer clock drift.

**Numbering.** The local receipt database tracks the highest approved number attempted per drive and event name. Late arrivals append even if captured earlier. Numbers can have gaps after skips, errors or undo. Earlier files are never renumbered. The counter does not track external edits or imports made with another database. An occupied destination blocks staging, and transfers check again before writing.

## 03.02 · Event recognition and shooting days

For **one shoot**, add the named folder and select **Set pipeline → Event**. For **recurring imports**, add a parent folder such as Camera Imports and choose **Set pipeline → Event inbox** once. Place each named shoot directly inside it. Click **Organize my files**. Choose **No** to inspect destinations before approving any copies. The **Events** filter shows event rows, a count of shooting days across events and any undated files awaiting review.

| Inside Camera Imports | Destination under Library/05_Media/10_Original Imports/Camera |
| --- | --- |
| LA COMIC CON/R50/Card 1/IMG_01.JPG | LA COMIC CON/2026-10-02/Photos/R50/Card 1/IMG_01.JPG |
| LA COMIC CON/Phone/IMG_02.MOV | LA COMIC CON/2026-10-03/Video/Phone/IMG_02.MOV |
| Studio session/DJI/clip.mp4 with only a movie header | Studio session/Undated/Video/DJI/clip.mp4, unchecked |
| R50/loose.jpg or loose.jpg | Review manually |

These dates illustrate what happens when the first two files contain original timestamps on consecutive days. Each recognized event keeps its nested folders. The recorded local calendar day is used even when the corresponding UTC date differs. An original timestamp without an offset still supplies a day. Verify camera clocks before importing. Late arrivals use the same date paths. Existing filed copies stay where they are.

**Undated** covers absent, conflicting, invalid, unsupported, inaccessible and estimate-only timestamps. These files stay unchecked during automatic filing and bulk selection. Select **Attention** and check an eligible file individually to accept its Undated destination. Project exclusions, same-name conflict checks and existing duplicate safeguards still apply.

The inbox uses the first folder below the source as the event name. It rejects loose files, numeric names and common camera or generic labels such as R50, DJI Pocket 3 and Day 1. This is a naming convention. Use **Event** directly for an unusual name. Use distinct names for unrelated events on the same drive to avoid grouping them together. Explicit rules and more specific source assignments retain precedence. The Weekly pipeline keeps its existing behavior.

## 03.01 · Media metadata

Open **Organize → Preview sort** and turn on **Media details** above the results. Search for a camera name or a date such as `2026-12-01`. Select a row to see its path, proposed destination, date source and quality. Turn off **Media details** to return to the destination columns. Switching views and filtering preserves checks. With **Organize my files**, choose **No** at confirmation to inspect the plan first.

The **Date review** filter includes every media row without an unambiguous capture date and offset. The counts cover the entire preview. A local capture date counts both as a capture date and as needing review because the offset is unknown.

| Label | How to interpret it |
| --- | --- |
| Capture | An embedded original date or QuickTime creation-date key includes an offset. Verify camera clocks before comparing cameras. |
| Local time | A capture date exists, but the time zone is unknown. |
| Estimate | A movie header, legacy day field or Broadcast WAV origination time is the best available clue. |
| Conflict | Comparable embedded dates disagree. Select the file to inspect a second value. |
| Missing, Invalid, Unsupported or Unavailable | No usable date, malformed or out-of-bounds data, unsupported format or inaccessible file. |

The [local reader](media_metadata.py) checks JPEG, PNG, WebP, classic TIFF and compatible raw files including DNG and CR2. Canon CR3 support covers recognized CMT1 and CMT2 blocks. HEIC, HEIF and AVIF support covers single-extent EXIF items stored at file offsets. MOV, MP4, M4V and M4A support includes selected QuickTime metadata keys and movie headers. WAV support covers Broadcast Wave origination fields. Proprietary layouts and compressed metadata can yield partial results. Maker and model are displayed when embedded. No additional installation is required.

The reader prioritizes original dates over container timestamps and keeps the recorded offset. It does not infer camera identity from filenames, substitute filesystem dates, rename originals or change Weekly routing. Unknown dates do not prevent ordinary filing. Project and companion exclusions still apply. Each metadata read has a 2 MiB and 8,192 read-request budget. Verification and duplicate checks can still read full files. Results are cached in local history by volume, relative path, signature and reader version. Local preview reports include the extracted fields. GPS and serial numbers are outside the selected fields.

**Camera check** — Put copies of one standalone phone photo, one camera photo and one camera clip in a disposable folder. Use distinct stems and keep paired originals together elsewhere. Compare the displayed date, offset and device with the original camera or editor. If a file is missing from the preview entirely, check the source selection, previous filing history and project exclusions in Reports.

## 03.00 · Automatic organization pipelines

**Organize → Organize my files** scans your saved sources and prepares a checked batch. Choose **Yes** to run the displayed Copy and Move actions or **No** to inspect the plan. Copy is the default. There is no background schedule.

Choose one or more source rows and click **Set pipeline**. Choices are stored by drive identity and relative source path, including after removing and re-adding a source. When sources overlap, the deepest configured source wins.

| Pipeline | What gets checked |
| --- | --- |
| Weekly (default) | Eligible documents and standalone media with a destination from your active preset or the built-in classifier. |
| Cleanup | Loose files in the selected folder. Installers require individual checks. |
| Phone | Local phone exports organized by capture month, with linked selection for likely Live Photos. |
| Event | Photos, videos and audio grouped under the selected event folder name. Existing subfolders and original filenames are preserved. Explicit filing rules take priority. |
| Event inbox | Each named immediate child is a separate shoot. Event files are grouped by local capture day. |
| Review | Nothing. Use Assign selected to choose a destination manually. |

For example, add **LA COMIC CON** itself as a source and set it to **Event**. A clip at `LA COMIC CON/R50/clip.mp4` recorded on 2026-10-02 goes to `Library/05_Media/10_Original Imports/Camera/LA COMIC CON/2026-10-02/Video/R50/clip.mp4` on that drive. Use Timeline for optional event naming or Phone for monthly grouping.

### What stays out of the batch

- Protected project trees, companion pairs and excluded folders stay outside the plan. This includes protected DCIM and Footage directories, with the limited Phone exception above. Use the project workflow for linked assets. Review scan notes under **Open reports**.
- **Attention** filters the list to ambiguous or sensitive items, destination conflicts and failed checks. **Duplicate** shows duplicate holds. Resolve conflicts at the source and rerun. Existing destination files are never overwritten.
- Duplicate comparison covers eligible ready candidates and reachable destinations in transfer receipts. Equal-size candidates are compared by SHA-256. Recorded copies take priority, otherwise one candidate per group is preferred by path. Other originals stay put. This is not a whole-drive search. Disconnected archive content cannot be verified.
- Previously filed copies with unchanged recorded signatures are skipped, even after changing pipelines. **Preview sort** is the manual workflow. It leaves files unchecked and ignores pipeline assignments. Use **Include filed copies in preview** to revisit old copies.

### Windows acceptance test

1. Extract the archive and run **Test.cmd**. Check the report, including the live window test.
2. Make a disposable local folder named **LA COMIC CON** outside the app. Put a short clip in **R50** and a byte-identical copy with a different name in **Phone**. Add one different photo and an unknown text file. Use standalone files without project markers.
3. In **Start.cmd**, remove other sources from the list for this test. Add the event folder, select it and choose **Set pipeline → Event**. Use the built-in preset. Click **Organize my files**. With original capture dates on the clip and photo, expect two checked files, one duplicate and one review item on a clean library. Estimate-only media stays unchecked. Choose **No** and confirm no copies were created.
4. Inspect the paths, then **Copy & verify**. Confirm originals and copies, run again and check that no second copy is proposed. Use **Recovery** to inspect and undo the test receipt. Unchanged copies are retained in recovery storage. Confirm the original paths and rerun the plan.

## 02.10 · Guided desktop and audit

Open **Organize** to review your source folders. **Remove from list** keeps files on disk. **Choose subfolders** controls which branches are scanned. **Preview sort** shows suggestions and saves local scan information. No file transfer starts during preview. The result table appears when there are files to review. Check a ready file to enable **Copy & verify** or **Move checked**. Both require confirmation.

The starting screen also links to Storage, Duplicates and Transfers. Storage distinguishes eligible folder sizes from whole-drive capacity. Archives keeps extensions, size and date filters under **More filters**. A label indicates when a hidden filter is active. Transfers and Recovery show receipt controls once there is a receipt.

### Check this build on Windows

Extract the complete ZIP. Double-click [Test.cmd](Test.cmd) to run the packaged tests. A test window briefly opens. The launcher saves and opens a new text report under **Open reports**. On Windows, disposable test data goes in a temporary SorterTest- folder under the user profile so the scanner’s AppData exclusion stays in effect. The audit uses separate settings and history. If interrupted, temporary test data may remain.

- **PASSED** means the packaged tests completed without failures or skips.
- **INCOMPLETE** means a check was skipped. Look for the reason in the report.
- **FAILED** means a test failed or could not run. Review the failure before using real files. Reports may contain local paths.

The tests simulate multiple volumes. For a manual check, open [Start.cmd](Start.cmd), preview a disposable folder, check one file and choose **Copy & verify**. Confirm the original and copy match, then check the receipt and try undo in Recovery. Test an external drive separately with disposable files. Check readability at your usual scaling and with the window resized.

## 02.09 · Project Dependency Visualizer

Open **Transfers → Dependency map** and select a complete project folder. No destination is required. Choose a source file, then click a node or select a row. The map shows eight links at a time. Selecting a later row reveals its group. **Follow link** opens another recognized source within the map, such as an OBJ file’s material library.

![Example of a helmet model with a missing decal and an external visor texture](dependency-map-example.svg)

*Illustration using the [map renderer](dependency_map.py) and sample references.*

| Status | Meaning |
| --- | --- |
| Included | The relative path matches a file in the selected folder inventory. |
| Missing | The referenced relative path was absent from that inventory. Check the path in the editor. |
| External | The reference uses an absolute path, URI or a path leaving the folder. It may depend on the original location. |
| Unchecked | The path or directive needs manual review. |

The reader checks glTF JSON image and buffer URIs, simple OBJ material and MTL texture directives, REAPER FILE entries and Final Cut Pro XML asset and media URLs. Embedded glTF data URIs are skipped. Uncompressed Blender files get a limited search for relative path strings. Treat those as hints, including any apparent missing files. Recognized unsupported formats, compressed Blender files, changed files and read failures get source notes. Nearby assets alone do not establish links.

**Before copying**, review the source notes as well as the link states. Copy project opens the viewer for recognized files before asking for confirmation. In the cross-drive planner, preview the route and open **Dependency map**. Each source folder is checked separately. A link between two selected folders still counts as external. Project protections remain copy-only. The map cannot prove that a project is self-contained. Verify the copy in its editor before relying on it.

The scan uses the existing local project inventory safeguards and reads only inventoried project sources. It never follows external references, loads URLs, executes project code or rewrites paths. Limits are 8 MiB per source, 64 MiB of source bytes per folder scan and 1,000 distinct references per source. No dependency database is created.

## 02.08 · Storage Time Machine

Open **Storage → Refresh storage → Time Machine**. Choose a drive and a 30, 90 or 365 day window. Drag across the chart or use **Earlier**, **Later** and **Latest**. The white marker snaps to a recorded day. The dim line shows later readings. Gaps between points have no measurements.

![Sample drive history with a November snapshot selected](time-machine-example.svg)

*Illustration using the [timeline chart renderer](time_machine.py) and fictional weekly readings.*

- **Drive history** shows the whole volume. A successful refresh replaces that drive’s reading for the local calendar day. Offline drives keep their saved history. The window ends on each drive’s most recent reading, even if it was months ago. No background scan runs.
- **Folder change** compares the selected date with the previous reading in the window. Each row counts eligible files directly inside one scanned folder. Subfolders have their own rows. The list shows up to 200 folders ranked by absolute change, then size. A dash means there is no comparable baseline. Missing folders are omitted. Changes to eligibility, skipped files and renames can affect comparisons. The numbers need not add up to the change in whole-drive usage.
- **Estimated full date** projects the trend in used bytes onto the free space at the selected date. The linear fit uses up to 90 days within the chosen window, ending at that snapshot. It needs at least three readings spanning 14 days at unchanged capacity, a positive slope and a net increase. Large transfers can make the estimate unreliable.
- **Local data** stays in the existing history.sqlite3 database. Starting with 02.08, Storage records compressed drive-relative folder names and eligible byte counts alongside daily capacity. Earlier versions recorded capacity alone. Browsing history does not alter files or restore their contents. Use **Recovery** for eligible receipt-based undo.

## 02.07 · Intelligent Storage Recommendations

Open **Storage → Refresh storage → Recommendations**. Choose a source volume and age. Select a row to see the evidence and projected destination space. The list shows up to 100 entries per category, largest first. Each estimate assumes that one suggestion runs alone. Estimates may overlap.

![Example of routing an older shoot to a second drive with 384 GiB left](recommendations-example.svg)

*Illustration with sample data and the [destination bar renderer](recommendations.py).*

- **Archive** uses the selected folders and the 6, 12 or 24 month cutoff. Every entry must be accounted for by an eligible, nonempty file old enough by modification date or a fully covered subfolder. Skipped entries prevent a parent recommendation. Eligible siblings can still appear. Age alone cannot tell you whether a file is still needed.
- **Project** uses metadata from **Archives → Index folder** on connected drives, including folders outside your weekly selection. Nested project and companion file markers roll up to the outermost indexed project folder. Sizes may be incomplete or stale. Reindex before planning and check external links. These plans allow copying only.
- **Duplicates** uses the latest complete local SHA-256 report. It lists groups involving the selected volume. Extra bytes represent all reported copies beyond one, including intentional backups on other drives. **Review duplicates** opens Duplicates. Run **Find duplicates** again to verify current matches. No files are deleted.

**Review plan** opens the existing planner. Choose a parent on the suggested drive, preview the full current inventory and approve explicitly. The suggestion uses the other online volume with the most free space measured during refresh and keeps a 1 GiB reserve. For a different drive, start a new plan from Transfers. With no suitable destination, planning from that row is disabled.

A copy frees no source space. Move estimates use logical file sizes. The planner rechecks drive identities, capacity and project protection. Review any newly added files and confirm an independent backup before moving. Approved transfers use the existing verification, receipts and Recovery workflow.

## 02.06 · Live Transfer Visualization

Start an approved folder plan from **Transfers** or resume a saved job from **Recovery**. The live panel opens automatically. It covers cross-drive folder transfers, including multi-folder plans. Weekly filing and the separate **Copy project** command keep their existing progress indicators.

![Live transfer between two sample drives during the second folder of a move](live-transfer-example.svg)

*Illustration drawn with the [live panel renderer](live_transfer.py) and sample data.*

- **Moving dots** indicate recent copy activity. They stop during hashing, verification, pauses and cleanup. The panel hides speed and time estimates after 1.5 seconds without byte progress. A slow drive may still be working.
- **Copy average** measures newly copied logical bytes per second during copying. **Copy time left** estimates the remaining byte transfer only. The estimate needs at least half a second of active copying and excludes hashing, verification, pauses and source cleanup.
- **Copied or reused** includes bytes in the current copy and complete staged files accepted during recovery. **Staging checks passed** tracks bytes that passed initial file checks. On resume from a later phase, the saved staging total carries over. Reused bytes do not increase measured throughput.
- **Free space** samples both volumes during worker updates, at most once a second. An unavailable reading can mean the drive identity changed. The existing capacity reserve and identity checks still apply.

**100% copied does not mean the transfer is finished.** Wait for the completion message and check the receipt before disconnecting drives. Pause and stop requests take effect at safe boundaries, which can take time for large files. Resume from Recovery applies to one saved folder at a time.

## 02.05 · Holographic Transfer Planning

Press **Ctrl+5** and choose **Plan transfer…**. You can also start in **Storage**. Ctrl-select whole folders in the drive tree and click **Plan selected folders…**, or enter a constellation folder and choose **Plan current folder…**. The latter uses the folder at the center, regardless of which child is highlighted.

![Illustrated move preview for two folders between sample drives](transfer-plan-example.svg)

*Sample measurements. The illustration uses the [planner](transfer_plan.py) to draw both capacity gauges. The arrow represents a proposed route.*

1. Use **Add folder…** to select one or more complete folders on a single local volume. **Remove** only changes the plan. Choose **Destination…** and pick an existing parent folder on a different volume.
2. Choose **Preview route**. Review the full inventory, including empty folders and files absent from the weekly scan. Each top-level folder keeps its name. Overlapping trees, duplicate destination names and existing targets block the plan. Changing a selection clears the preview.
3. Switch between **Copy** and **Move** to compare projected usage and free space. Copy keeps original files. A move releases space only after verification. The estimates use logical file sizes. Compression, sparse files, allocation units and other disk activity can change actual results. All folders together must leave at least 1 GiB free on the destination.
4. **Copy and verify** starts the copy. **Move and verify…** asks for a second confirmation. A detected project or companion bundle makes the entire plan copy-only. Split unrelated folders into another plan if needed. Close editors and keep an independent backup. External project references are never rewritten.
5. The app checks all folder inventories again before the first transfer. It then processes folders in order, with independent SHA-256 verification and a receipt for each. Use **Transfers** for progress and **Recovery** for resume or undo.

**If a folder stops or fails**, earlier completed folders remain in place. Check their receipts before undoing them individually. Resume any interrupted folder from Recovery where available. Unstarted folders need a new plan. The queue itself is temporary. Previewing or cancelling before approval does not create a transfer receipt or move files.

## 02.04 · Spatial Navigation Engine

Press **Ctrl+2** and click an online drive with scanned files. Or choose a folder in the drive tree and click **Constellation**. All children share a continuous map, including folders with thousands of entries.

![Storage map of a sample Studio folder with twelve nodes](spatial-example.svg)

*Illustration drawn with the folder renderer using sample data. Windows fonts and controls can vary.*

| Action | Control |
| --- | --- |
| Zoom around a point | Roll the mouse wheel over it. The **+** and **−** buttons zoom around the center. |
| Move the camera | Drag the background. **Fit** brings all children back into view. |
| Find a child | Select a name in the scrollable list to center it. Double-click or press Enter to inspect it. |
| Explore a dense area | Click a count marker to zoom in. More labels appear as space allows. |
| Arrange the view | Drag a child node. Zoom in first if prompted. An occupied drop keeps the last clear position. |
| Return to a parent | Click the center or **Parent**. The previous selection and camera are remembered while browsing. |
| Restore automatic placement | Choose **Reset layout** and confirm. Only the current folder's saved positions are cleared. |

Dragging never renames, transfers or changes a source file. Manually placed nodes persist across restarts in `spatial.sqlite3` in the local Reports folder. Its keys include volume identity, relative folder path and child names. Treat this database as private. Renamed items receive new layout keys. Camera position and zoom are session-only. **Fit** preserves saved positions.

## 02.03 · Interactive Folder Constellations

Open **Storage** with **Ctrl+2** and click an online drive core with scanned files. To start deeper in the tree, choose a volume from the list, select a folder in **Scanned folders** and click **Constellation →**.

![Folder constellation showing six creative folders in a sample Studio directory](constellation-example.svg)

*Example with synthetic file sizes. The nodes use the [constellation renderer](constellation.py). Windows controls and fonts may vary.*

- **Explore.** The center represents the current folder. Click a ringed node or double-click its list entry to enter a child folder. Click the center or **Parent** to return to the previous view. **All drives** returns to the map.
- **Inspect.** Hover over a node or select its name for the type, size and path. The bottom field lets you select and copy a long path. Selecting a file shows its metadata without opening it or changing transfer checks.
- **Compare.** Larger nodes represent more scanned bytes. Sizes are scaled to the largest child in the current folder, with a minimum radius for small items. Read the numeric labels for exact comparisons. Color reflects the category with the most bytes across a folder's descendants. Ties and zero-byte folders appear as Mixed. A file uses its own category.
- **Order.** The list shows folders first and then files, largest first within each group. **Reports** and **← Folders** preserve your place.
- **Scope.** The graph uses the current eligible scan only. Empty folders, excluded paths and protected projects may be absent. It never rescans on expansion. Use **Refresh storage** after changes and **Archives** for indexed offline paths.

## 02.02 · Multi-Drive Holographic Explorer

Press **Ctrl+2** to open Storage. Select a drive core or use the **Volume** list. The bright white core is selected. Each arc shows the fraction of that whole volume in use. Core sizes are identical regardless of capacity. The map shows up to six volumes per page with arrows for additional pages.

![Illustration of the multi-drive map and expandable folder tree](drive-map-example.svg)

*Sample data. The drive cores use the [map renderer](drive_map.py). Windows controls and fonts may vary.*

- **Refresh storage** updates the snapshot after connecting or removing a drive. Selection follows the volume ID across a drive-letter change within this window. Names set in Archives appear after refresh.
- **Pause links** stops the animated connections between online volumes. They indicate which drives were connected at scan time. They provide no evidence of a transfer or backup.
- **Offline** means the last recorded letter and any capacity reading are historical. The inspector dates the last known reading. A dash means capacity is unavailable. Search **Archives** for previously indexed offline paths.
- **Scanned folders** includes eligible source files only. Expand a folder to see nested folders and files. Folder totals include descendants, so adding a parent to its children double-counts them. The Largest folders report still uses direct files only. Double-click **More…** or select it and press Enter for another 100 entries.
- **Inspect rings** opens the focused view below. **Reports** opens charts and tables. **All drives** returns to the map. Browsing uses snapshot metadata, leaves transfer checks intact and cannot start a file operation.

## 02.01 · Holographic Storage Engine

Open **Storage** with **Ctrl+2** and choose a volume, then **Inspect rings**. Drag horizontally to rotate the rings and vertically to tilt them. Adjust **Layer spacing** to reveal overlapping surfaces. Select a ring or its numbered button to highlight it in white. **Reset view** restores the initial camera and selection.

![Storage explorer illustration with sample data](hologram-example.svg)

*Illustration rendered with the ring drawing code and sample measurements. Actual Windows controls and fonts may differ.*

Each ring uses a separate scale. Read the illuminated fraction of its circumference. The three percentages do not add together.

| Ring | Measurement | Linked report |
| --- | --- | --- |
| 01 · Drive usage | Used bytes divided by whole volume capacity | Capacity history |
| 02 · Leading file type | Bytes in the largest category divided by all eligible scanned bytes on this volume | Up to 200 largest files in that category |
| 03 · Archive review | Nonempty files meeting the modification age threshold divided by the count of eligible scanned files | Up to 200 candidates by size |

A dash means the measurement is unavailable. Disconnected drives retain their last known capacity and date when recorded. Reconnect and refresh to measure files. The scan covers eligible source folders only. Review scan notes for missing or excluded paths. No ring selection changes transfer checks or moves files.

Use **Reports** to see the charts, largest folders, duplicate summary and scan notes. **← Rings** restores your viewing angle. The [renderer](hologram.py) projects the three layers onto Tk Canvas and runs locally without extra packages. It uses the same storage snapshot as the reports.

## 02.00 · Desktop workspace

Use the permanent sidebar or press Ctrl and a number to switch pages. The Windows launcher, saved sources, rule presets, archive index and receipt database carry over. Keep the existing Reports folder when updating.

[Earlier dashboard illustration with sample data](dashboard-example.svg)

| Shortcut | Page | What to do here |
| --- | --- | --- |
| Ctrl+1 | Organize | Choose sources, preview suggestions and check the total size before filing. |
| Ctrl+2 | Storage | Compare drive usage over time and review large files. |
| Ctrl+3 | Duplicates | Compare files and remove unwanted copies from the checked batch. |
| Ctrl+4 | Archives | Search the local index, including disconnected drives. |
| Ctrl+5 | Transfers | Transfer a folder, copy a project or monitor a running folder transfer. |
| Ctrl+6 | Recovery | Inspect receipts, undo eligible operations and resume interrupted folder transfers. |
| Ctrl+7 | Rules | Edit and simulate a preset before activating it. |
| Ctrl+8 | Cleanup | Inspect receipts, run the purge check and restore files. |
| Ctrl+9 | Reclaim | Rank opportunities from saved scans and review one group or batch. |

Switching pages preserves search filters, checked files and unsaved rule edits. Changing sources or activating a preset clears the preview. Changing the checked batch clears its duplicate review. Finish or cancel active scans before switching pages. The app opens Recovery when it detects interrupted transfers and waits for you to choose whether to resume.

## First run

1. Extract the ZIP or clone this repository. Install [Python 3.10 or newer](https://www.python.org/downloads/windows/) with Tcl/Tk and the Python launcher. No additional packages are required.
2. Double-click [Start.cmd](Start.cmd). Remove the default sources from the list and add a small test folder outside the repository. Removing a source leaves its files intact.
3. Put some nonempty sample documents there and click **Preview sort**. Preview writes a local report. It does not create the destination tree or transfer documents.
4. Select a row to inspect both paths. Use **Assign selected** to correct a suggestion or resolve a **Review** row. Assignment checks those rows. Clear the search and switch to **Checked** before confirming because checks persist across filters.
5. Try **Copy & verify** first. Check **Results** and open the copies. A same-drive copy offers no protection against disk failure. Make an independent backup before using **Move checked…**.

See [READ-FIRST.txt](READ-FIRST.txt) for supported extensions, default sources and exclusions.

## 01.10 · Custom organization rules

Open **Rules** and create a preset. **Built-in only** is the default and remains available to turn off all custom suggestions. Presets stay in your local SQLite database.

1. Choose **New preset** or **Duplicate**. **Add rule** opens an editor. Set a name, at least one condition and an action. **Use in draft** updates only the open editor.
2. Use **Up**, **Down** and **Toggle** to prioritize rules. The first enabled match wins, including exclusions. Put exceptions above broad rules. Without a match, Library Sorter keeps its built-in suggestion.
3. Select **Simulate on sources…** before saving. Compare built-in and proposed folders, filter to **Changed**, **Overlaps**, **Review** or **Excluded**, and inspect **Scan notes** for unavailable sources. The simulator includes eligible filed originals even if weekly preview would hide them. It does not transfer files, change checks or save the draft.
4. **Save & activate** saves all preset edits, activates the selected preset and clears the current preview and checks. **Cancel** discards the editor session. Run **Preview sort** to review the new suggestions. Confirm transfers separately.

### Example preset for a studio

| Order | Rule | Conditions | Action |
| --- | --- | --- | --- |
| 1 | Leave drafts | Filename pattern `*draft*` | Exclude from sorting |
| 2 | Inspect large videos | Extensions `mov, mp4` and minimum `2048` MiB | Review |
| 3 | Sort camera photos | Extensions `cr3, jpg` and parent path contains `Camera Imports` | Suggest `05_Media/01_Photography` |

These are examples to enter yourself. Conditions combine with AND. Extension lists accept alternatives, with or without a leading dot. Filename patterns are case-insensitive and include the extension. Use `*` for any sequence or `?` for one character. Parent text matches anywhere in the containing path. Minimum and maximum sizes are inclusive, as are local modification dates in `YYYY-MM-DD` format.

**Suggest folder** chooses an existing Library layout entry on the file's original volume. A folder need not exist on disk yet. **Review** leaves the destination blank for manual assignment. **Exclude** omits the file from both sorting previews and names the rule in the preview report. It does not hide files from independent duplicate scans, the dashboard, archive indexing or whole-folder transfers.

Custom rules run after the built-in suggestion cache. They cannot enable unsupported extensions, bypass scan exclusions, extract protected project assets or automatically check files in the manual preview. Organize my files can preselect safe rule matches. Empty files and sensitive matches cannot be routed by a custom suggestion. Already filed copies stay hidden in weekly preview unless you select **Include filed copies in preview**.

## 01.09 · Offline archive search

Open **Archives**. The catalog is local. You can search a disconnected drive without reconnecting it.

| How files enter the catalog | What updates |
| --- | --- |
| **Preview sort** | Adds or refreshes eligible observations in selected sources, including unchanged files omitted from the weekly results. |
| **Transfer receipts** | Imports completed destinations, including whole-folder transfers. Search by destination, original path or batch. Undo updates the recorded locations when you reopen or refresh the index. |
| **Index folder…** | Inventories regular files of any extension in a chosen archive, including RAW, Blender, sidecars and unknown formats. This is separate from weekly scan rules and never makes files eligible for transfers. |

### Find a file on an unplugged drive

1. With the drive connected, choose **Index folder…** and select the archive folder. Choose its volume in the **All drives** filter and use **Name drive…** to give it a local nickname such as *Camera archive 2*. This does not rename the Windows volume.
2. After disconnecting it, click **Refresh drives**. Enter space-separated words such as `session sunset`, extensions such as `cr3, jpg`, and choose **Offline**. All words must match. Extensions are alternatives. Set an optional minimum in MiB or inclusive local modification dates in `YYYY-MM-DD` format.
3. Click **Search**. Sort by name, size, modification time or recorded time. Use **Next** and **Previous** for pages of 100 results. Select a row to see the stored path, drive identity, last sighting and receipt batch where available.
4. Reconnect the named volume and **Refresh drives**. **Show in folder** checks volume identity and file metadata before opening its parent directory. **Copy path** can return a historical drive letter while offline. Verify the volume before using the path.

### Keep metadata current

**Online** describes the drive, not the current existence of every file. Reindex a saved folder after changes outside Library Sorter. A successful reindex marks paths no longer observed under that folder as **Missing**. A rename appears as a missing old path and a new path. **History** includes missing paths. Each path holds its latest metadata, not a version history. Weekly previews do not reconcile deletions.

Reindexing updates one folder at a time. Cancellation, a missing root, an access error or a detected drive change before commit leaves its previous snapshot available. Protected, linked, hidden, offline, temporary and common synced or system entries can be excluded. Indexing never reads file contents or computes new hashes. Project protections still apply when sorting.

The catalog stores private filenames, relative paths, dates, sizes, volume identities, nicknames and file signatures in `history.sqlite3`. No separate service or scheduled crawl runs. Index only folders whose metadata you want to retain. Removing a weekly source does not erase its catalog records. Do not share the database.

## 01.08 · Visual storage dashboard

Choose **Storage** to analyze the selected source folders without changing your transfer checks. Choose a volume, a history window (30, 90 or 365 days) and an archive age (6, 12 or 24 months). **Refresh storage** repeats the measurement. **Stop scan** cancels the folder analysis.

| View | How to read it |
| --- | --- |
| Drive capacity | Used, free and total space for the entire volume. Disconnected volumes show their last measurement when available. |
| Selected files | Logical sizes of eligible files inside your scan rules. Excluded projects, protected paths and unsupported types are absent. This chart will rarely add up to whole-drive usage. |
| Largest files and folders | Up to 200 entries, largest first. Folder totals include direct files only, so nested files count once. Select a row for its full path. |
| Archive review | Nonempty files last modified at least the selected number of months ago, largest first. An old modification date cannot tell you when a file was last used. Nothing is moved automatically. |
| Duplicates | Extra logical bytes from the last completed **Find duplicates** report across its original scan scope. Changing the selected drive does not filter this card. Run a fresh comparison after changes. Intentional backups can be included. |
| Capacity history | The latest reading for each measured local calendar day. The chart connects actual readings and starts after two measured days. |
| Scan notes | Errors, offline sources and exclusions across drives. Check here if expected content is missing. |

The dashboard and weekly preview save capacity samples in the local receipt database, keyed by volume identity. The period ends at the latest measurement for each drive. There is no historical backfill, scheduled monitoring or automatic cleanup. A dashboard scan reads metadata and previous reports without hashing files.

## 01.07 · Interrupted transfer recovery

After approval, **Transfers → Plan transfer…** saves a restart plan for each folder as it starts. The local SQLite receipt records the original inventory, volume identities, destination parent and transfer phase. Keep the database and both drives intact. A completed copy is still an independent backup only if it lives on a separate physical device.

- **Pause** waits for a safe boundary. **Resume** continues in the open window.
- **Stop and save** ends the worker at a safe boundary and keeps partial progress. A large file or an operating system I/O call may take time to finish. Wait for the worker to stop before ejecting a drive.
- After a crash or disconnect, reopen the app. It detects unfinished transfers automatically. Leave them untouched by switching pages. Return to **Recovery** when ready.
- Reconnect both drives, click **Refresh drives**, select a receipt and choose **Resume selected…**. Confirm again before a resumed move can remove originals. A different disk at the old letter is refused.

| Saved phase | What recovery checks |
| --- | --- |
| Staging | Recheck the source tree and staging folder. Compare SHA-256 for complete files. Preserve short files beside the stage as `.LibrarySorter-partial-…` and recopy those files from the beginning. |
| Publish | Verify the staged tree or recognize a destination already renamed into place. |
| Hold | Verify the published tree and identify whether the source was already moved to its holding folder. |
| Cleanup | Verify the destination and remaining originals. Remove only matching original files after confirmation. The receipt also supports undo here. |

This is file-level recovery. A partially copied file can temporarily require room for both versions. Source changes, ambiguous stages, conflicting contents or an occupied destination may block recovery. Preserve both paths and inspect **Reports** before acting. There is no automatic deletion of partials or unattended restart.

Only cross-drive **Transfers → Plan transfer…** operations started with 01.07 or later support resume. Older receipts, standalone file batches, the separate **Transfers → Choose project…** command and interrupted undo operations still require inspection. Keep an independent backup.

## 01.06 · Verified cross-drive folders

1. Choose **Transfers → Plan transfer…**, use **Add folder…**, then select an existing parent on another volume with **Destination…** and click **Preview route**. The destination must have room for the entire folder plus 1 GiB. An existing folder of the same name blocks the transfer.
2. Check the paths, file list, counts and size. This command uses the whole selected tree, including empty subfolders and unknown file types. It is independent of weekly exclusions and transfer checkboxes. Protected entries, links and detected system paths can block the entire transfer.
3. Choose **Copy and verify** to retain the source. **Move and verify…** requires a second confirmation and releases source space only after verification. Recognized project and companion bundles are copy-only. Close applications, keep both drives connected and keep a separate backup.

The app copies into a temporary sibling on the destination, flushes each file, checks SHA-256 and verifies both directory trees. It renames the completed folder into place without merging. For a move, it renames the source to a temporary holding path and commits the undo receipt before removing individual originals. Each removal rechecks both files. The receipt records the tree, file identities, hashes and temporary paths. Completed folders are searchable in **Archives** and available to duplicate review.

**Rollback** — Reconnect both volumes and open **Recovery**. Select the DRIVE-MOVE or DRIVE-COPY receipt. An unchanged destination and an unoccupied original location are required for move rollback. The app restores and verifies the source tree before parking the destination under `.LibrarySorter-Recovery`. A copy rollback also requires the original to be intact. Recovery data still takes space on the destination.

**If interrupted** — Stop editing the folders. Check both locations and the receipt before retrying. A failed transfer may leave a `.LibrarySorter-stage-` folder. An incomplete source cleanup can leave a `.LibrarySorter-hold-` folder containing some originals. A failed restore may leave a `.LibrarySorter-restore-` folder. Preserve these for inspection. A completed receipt supports undo. Check **Recovery** for a resumable receipt. Other planned or uncertain records require manual review.

Verification covers the normal data stream and relative hierarchy. Windows permissions, alternate data streams, folder timestamps, application references and device failure are outside that guarantee. Keep specialized data in its native backup workflow.

## 01.05 · Find duplicates

1. Choose source folders with **Choose subfolders…**. To trim a transfer, preview first and check the files you plan to copy or move.
2. Click **Duplicates → Find duplicates…**. Choose **No** for the selected source trees alone. Choose **Yes** to also compare recorded destinations on connected drives, including previously filed projects outside the selected trees. **Cancel scan** stops the comparison without applying decisions.
3. Expand a group to see its paths and transfer status. Filter by **Only groups spanning multiple volumes** to compare drives. A matching backup can be intentional.
4. Select a file and choose **Uncheck others** to exclude its checked peers from the current transfer. Selecting a file outside the batch leaves that file untouched and unchecks all its checked peers. **Uncheck group** excludes the whole group. **Reset** clears all staged changes, including hidden groups. **Apply unchecks** only clears checkboxes. Review the main list before starting a transfer.

The scan includes eligible files even if weekly preview normally hides them. Source exclusions and project safeguards still apply. Previously recorded destinations are optional, read-only comparison points. Disconnected volumes and unreadable files cannot establish a live match. Look in **Reports** for a private JSON Lines summary, hashes, paths and exclusions.

The scanner groups nonempty files by byte length and computes fresh SHA-256 hashes only for shared sizes. It checks volume and file metadata around hashing and before reporting groups. Names and extensions may differ. It excludes linked files and counts overlapping paths once. Extra bytes are the logical size of all copies beyond one per group. This includes backups and does not predict actual free space. The scan never deletes files, moves them or changes receipts.

## 01.04 · Folder and file selection

| Control | What it changes | How long it lasts |
| --- | --- | --- |
| **Choose subfolders…** | Which source branches are eligible for preview | Saved locally across restarts |
| **Choose files by folder…** | Which Ready files are checked for the next copy or move | Current preview only |

Expand a folder with its arrow, then click the **Include** column or press Space. A check includes a branch, an empty box skips it and a dash indicates a mixed branch. Clicking a mixed branch includes it all. Click again to exclude it. A parent toggle replaces the settings for every child, including collapsed folders. Cancel or Escape discards edits.

**Example** — To scan only the Finals folder inside a large Photography source, clear Photography, expand it and check Finals. Choose **Save folders**, then **Preview sort**. New folders under Finals are included. New siblings of Finals are skipped. The settings follow the volume across drive-letter changes and apply to overlapping sources and full previews. Removing a source retains its rules if added again.

After preview, use **Choose files by folder…** to check a folder, then clear individual files to leave behind. This tree includes all Ready files across filters. Review rows need a destination first. **Apply checks** updates the main list. Verify the paths and totals before confirming a copy or move. Saving new scan rules clears the current preview.

Folder selection respects project safeguards. It groups individual files by source and keeps their suggested or assigned destinations. For an intact project hierarchy, use **Transfers > Choose project**.

## Weekly preview

Select folders once with **Add folder** and **Remove**. The list persists, including an empty selection. Run **Preview sort** each week. The app walks the selected trees and rechecks exclusions and file metadata. It reuses suggestions for unchanged files and recalculates them if sorting rules change. No scheduled job runs.

| What happened | What the next preview does |
| --- | --- |
| A file is new or its ID, size or modification time changed | Calculate a fresh suggestion |
| An unchanged file still needs a decision | Keep it visible using its cached suggestion |
| A verified copy or identical match has unchanged source and target metadata | Count it as already filed and hide it |
| A copy was undone, changed, deleted or is unavailable | Show the source again if accessible |
| A selected volume is absent or ambiguous | Keep the selection and skip it. Never substitute a disk at its old letter. |

Use **Include filed copies in preview** to include filed copies and bypass classification reuse. Neither preview hashes file contents. Edits that preserve every checked metadata field can go unnoticed. Transfers and undo still check SHA-256. When an older copy predates the index, review it once. A same-name identical destination is recorded on the next copy attempt without rewriting it or making it eligible for undo.

## Volume identification

Windows drive-letter roots are matched by volume GUID and filesystem serial on this computer. A drive can return under a new letter. Reformatting or using another computer can change this identity. Only local fixed and removable lettered volumes are supported. The separate **Create Library folders** command still explicitly targets C: and D:. Normal filing creates needed folders under the selected volume's Library on demand.

Source preferences, metadata, volume history and receipts share the private local history database. Keep it out of version control. Old receipts lack volume information and are not automatically mapped to new drives.

## How suggestions work

For documents, the classifier uses the filename and parent folders. It does no OCR or content analysis. A parent folder can change a match, so try these examples in a neutral folder such as `C:\SortDemo`.

| Sample file | Expected preview |
| --- | --- |
| `CS101 HW3.docx` | City College → Fall 2026 → CS 101 → Assignments |
| `Acme Studios Invoice.pdf` | Acme Studios → Financial |
| `MATH 202 notes.txt` | Review until the semester is clear |
| `Resume tax return.pdf` | Review because a sensitive keyword takes priority |
| `clip.mov` | Videography, unless a project marker is detected |

Detection is incomplete. Keep sensitive, cloud-synced and live project folders out of the scan. A project marker can exclude an entire folder. Check the preview report if files appear to be missing.

## Creative work

| Workflow | Examples | What happens |
| --- | --- | --- |
| Preview sort | CR3, NEF, JPEG, MOV, MP4, WAV, FLAC, SVG, STL, 3MF, G-code | Suggest a folder by extension. Verify files are independent before moving. |
| Transfers > Choose project | Blender scenes, OBJ and MTL pairs, video timelines, DAW sessions, RAW and XMP sets | Select the whole folder and a destination parent. Copy into a new subfolder with the same name. Originals stay in place. |

See [creative.py](creative.py) for the extension lists. Preview skips folders containing recognized project markers, sidecars, companion media with the same stem or common resource directories. The check runs again before individual transfers. A marker can exclude the whole source. See **Reports** for exclusions.

**Treat project detection as a warning system.** It cannot discover every reference, image sequence or library outside the selected tree. Close editing apps. Collect external dependencies into the project first. Use **Transfers > Choose project** to preserve relative paths and empty directories. It includes unknown file types and refuses detected links, excluded entries and existing destinations. It does not rewrite absolute paths or pack external files. Open the new copy and check textures, footage, fonts and audio before relying on it.

## Receipts and undo

Each new operation commits its plan to a local SQLite database before changing files. Completed entries record destination identity and, for files, a SHA-256 digest. JSON Lines reports are readable exports. Editing them does not change the undo plan.

1. Open **Recovery** even after restarting. Select a batch and choose **View receipt** to inspect the paths. Undo the newest dependent batch first.
2. Reconnect the original drives. New receipts resolve current letters by volume identity. Older receipts still require their original drive letters. Choose **Undo selected…** and confirm. The batch runs in reverse file order, then removes empty directories from the bottom up.
3. Review skipped entries. Resolve occupied paths or reconnect missing drives and retry. Already undone entries are ignored.

| Action | Undo behavior |
| --- | --- |
| Move | Return an unchanged file to the original path only when vacant. |
| Copy | Confirm the original still matches. Rename the verified copy into `.LibrarySorter-Recovery` beside the source, without creating another copy. |
| Project copy | Retain verified copies under the chosen destination parent in `.LibrarySorter-Recovery/<batch>/<project>/`. |
| Folder creation | Remove only matching, empty folders the batch created. |

**Undoing a copy does not reclaim disk space.** Recovery folders keep the data. If a file changed, a path is occupied or an original disappeared, inspect the remaining files. A partial undo can leave a project split between the destination and recovery directory. The original project remains in place.

Keep `%LOCALAPPDATA%\LibrarySorter\Reports\history.sqlite3` private and intact. Deleting the database loses automatic undo. Earlier session-only reports cannot be imported. After interruption, inspect entries marked planned, undoing or uncertain against source, target and recovery paths. Never assume a planned transfer finished. Failed transfers may leave partial files. No automatic rollback can recover data lost to drive failure. Keep independent backups.

Copies check for 1 GiB of remaining space and verify content. Existing names are skipped. No duplicate cleanup runs. Keep reports, paths and screenshots containing private names out of public issues.

## Customize and test

[folders.txt](folders.txt) uses one line per parent, with children separated by pipes. For example, `08_Resources|Books|Manuals` adds two choices under Resources. Course folders like `CS_101` receive the subfolders defined in `SUBS`.

Adding a folder makes it available for manual assignment. For custom routing, choose the new destination in **Rules**. Built-in routing is defined in [sorter.py](sorter.py). Update `CLASSES`, the term checks in `classify()` and the folder tree together when changing semesters. Keep personal edits local.

Run the [tests](test_sorter.py) from the repository root.

```powershell
py -3 -m unittest -v
```

The [recovery tests](test_recovery.py) and classifier tests use temporary directories and simulate Windows rename behavior. They do not exercise the GUI or physical drives. On Windows, verify preview, copy, collision handling and move/undo with disposable files before sorting a real collection.

The [desktop tests](test_desktop.py) include a live window check. Run `py -3 -m unittest test_desktop.NativeSmoke -v` in a Windows desktop session. This opens each page using temporary local history. The check skips when no display is available.
