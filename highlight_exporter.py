import subprocess
import os
import shutil


FFMPEG_PATH    = "C:/ffmpeg/bin/ffmpeg.exe"   # Windows — change to "ffmpeg" on Linux/Mac
BASE_OUTPUT_DIR = "data/highlights"


def sec_to_hms(sec):
    sec = int(sec)
    h   = sec // 3600
    m   = (sec % 3600) // 60
    s   = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def sec_to_precise(sec):
    """Returns seconds as float string for ffmpeg filter params."""
    return f"{float(sec):.3f}"


def generate_highlights(video_path, events):
    """
    events list must contain dicts with keys:
      center, start, end, event, source, clip_type
      clip_type: "intro" | "normal" | "ending"

    Intro  → normal cut, always index 00
    Normal → normal cut, index 01..98
    Ending → fade to black + audio fade, always index 99
    """

    print("\nGenerating highlight clips (timeline order)...\n")

    video_name      = os.path.splitext(os.path.basename(video_path))[0]
    highlight_folder = f"{BASE_OUTPUT_DIR}/{video_name}_highlights"

    # Clear folder — prevents old clips mixing with new ones
    if os.path.exists(highlight_folder):
        shutil.rmtree(highlight_folder)
        print(f"  Cleared old clips from {highlight_folder}")
    os.makedirs(highlight_folder)

    # Events are already in timeline order from main.py
    # Separate intro, normal, ending
    intro_events  = [e for e in events if e.get("clip_type") == "intro"]
    normal_events = [e for e in events if e.get("clip_type") == "normal"]
    ending_events = [e for e in events if e.get("clip_type") == "ending"]

    # Sort normal events by center time (should already be sorted)
    normal_events = sorted(normal_events, key=lambda x: x["center"])

    last_end = 0   # overlap guard for normal events

    # ── INTRO CLIP (index 00) ─────────────────────────────────────
    for e in intro_events:
        clip_start = e["start"]                 # always second 4
        clip_end   = e["end"]                   # detect_next_cut(4) capped at 14

        if clip_start >= clip_end:
            print("  Skipped intro (degenerate)")
            continue

        output_file = f"{highlight_folder}/{video_name}_INTRO_intro_00.mp4"
        _run_copy(video_path, clip_start, clip_end, output_file)
        print(f"  [INTRO]   {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  →  {os.path.basename(output_file)}")
        last_end = clip_end

    # ── NORMAL CLIPS (index 01..98) ───────────────────────────────
    for i, e in enumerate(normal_events):

        # Overlap guard: clip must start after previous clip ended
        clip_start = max(e["start"], last_end + 1)
        clip_end   = e["end"]

        if clip_start >= clip_end:
            print(f"  Skipped clip {i+1:02d} (overlap with previous)")
            continue

        source = e.get("source", "ens").upper()
        event  = e.get("event", "event")
        idx    = i + 1   # 01, 02, ...
        output_file = f"{highlight_folder}/{video_name}_{source}_{event}_{idx:02d}.mp4"

        _run_copy(video_path, clip_start, clip_end, output_file)
        print(f"  [{source:8s}] {event:8s}  {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  →  {os.path.basename(output_file)}")
        last_end = clip_end

    # ── ENDING CLIP (index 99) with fade to black ─────────────────
    for e in ending_events:
        clip_start    = e["start"]
        clip_end      = e["end"]
        clip_duration = clip_end - clip_start

        if clip_start >= clip_end:
            print("  Skipped ending (degenerate)")
            continue

        # Fade starts 1 second before end
        fade_start = max(0.0, clip_duration - 1.0)

        output_file = f"{highlight_folder}/{video_name}_ENDING_ending_99.mp4"

        # Req 5: must re-encode to apply video + audio fade filters
        command = [
            FFMPEG_PATH,
            "-y",
            "-ss", sec_to_hms(clip_start),
            "-to", sec_to_hms(clip_end),
            "-i",  video_path,
            "-vf", f"fade=t=out:st={sec_to_precise(fade_start)}:d=1",
            "-af", f"afade=t=out:st={sec_to_precise(fade_start)}:d=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
            "-c:a", "aac",
            output_file
        ]

        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [ENDING]  {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  (fade {fade_start:.1f}s)  →  {os.path.basename(output_file)}")

    print("\nAll highlights generated.")


def _run_copy(video_path, start, end, output_file):
    """Fast ffmpeg copy — no re-encode."""
    command = [
        FFMPEG_PATH,
        "-y",
        "-ss", sec_to_hms(start),
        "-to", sec_to_hms(end),
        "-i",  video_path,
        "-c",  "copy",
        output_file
    ]
    subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)