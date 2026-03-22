import subprocess
import os
import shutil


FFMPEG_PATH     = "C:/ffmpeg/bin/ffmpeg.exe"   # Windows — change to "ffmpeg" on Linux/Mac
BASE_OUTPUT_DIR = "data/highlights"

FADE_IN_DURATION  = 2.0   # seconds — intro clip fade in from black
FADE_OUT_DURATION = 1.0   # seconds — ending clip fade out to black


def sec_to_hms(sec):
    sec = int(sec)
    h   = sec // 3600
    m   = (sec % 3600) // 60
    s   = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def sec_to_precise(sec):
    return f"{float(sec):.3f}"


def generate_highlights(video_path, events):
    """
    clip_type: "intro" | "normal" | "ending"

    Intro   → fade in from black at start only
    Normal  → plain re-encode, no fades, seamless cuts
    Ending  → fade out to black at end only, no fade in
    """

    print("\nGenerating highlight clips (timeline order)...\n")

    video_name       = os.path.splitext(os.path.basename(video_path))[0]
    highlight_folder = f"{BASE_OUTPUT_DIR}/{video_name}_highlights"

    if os.path.exists(highlight_folder):
        shutil.rmtree(highlight_folder)
        print(f"  Cleared old clips from {highlight_folder}")
    os.makedirs(highlight_folder)

    intro_events  = [e for e in events if e.get("clip_type") == "intro"]
    normal_events = [e for e in events if e.get("clip_type") == "normal"]
    ending_events = [e for e in events if e.get("clip_type") == "ending"]

    normal_events = sorted(normal_events, key=lambda x: x["center"])

    last_end = 0

    # ── INTRO CLIP — fade in from black at start ──────────────────
    for e in intro_events:
        clip_start = e["start"]
        clip_end   = e["end"]

        if clip_start >= clip_end:
            print("  Skipped intro (degenerate)")
            continue

        output_file = f"{highlight_folder}/{video_name}_INTRO_intro_00.mp4"

        command = [
            FFMPEG_PATH, "-y",
            "-ss", sec_to_hms(clip_start),
            "-to", sec_to_hms(clip_end),
            "-i",  video_path,
            "-vf", f"fade=t=in:st=0:d={sec_to_precise(FADE_IN_DURATION)}",
            "-af", f"afade=t=in:st=0:d={sec_to_precise(FADE_IN_DURATION)}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
            output_file
        ]
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [INTRO]   {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  ->  {os.path.basename(output_file)}")
        last_end = clip_end

    # ── NORMAL CLIPS — plain re-encode, no fades ─────────────────
    for i, e in enumerate(normal_events):

        clip_start = max(e["start"], last_end + 1)
        clip_end   = e["end"]

        if clip_start >= clip_end:
            print(f"  Skipped clip {i+1:02d} (overlap with previous)")
            continue

        source      = e.get("source", "ens").upper()
        event       = e.get("event", "event")
        idx         = i + 1
        output_file = f"{highlight_folder}/{video_name}_{source}_{event}_{idx:02d}.mp4"

        _run_plain(video_path, clip_start, clip_end, output_file)
        print(f"  [{source:8s}] {event:8s}  {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  ->  {os.path.basename(output_file)}")
        last_end = clip_end

    # ── ENDING CLIP — fade out to black at end only ───────────────
    for e in ending_events:
        clip_start    = e["start"]
        clip_end      = e["end"]
        clip_duration = clip_end - clip_start

        if clip_start >= clip_end:
            print("  Skipped ending (degenerate)")
            continue

        # Fade out starts 1s before end
        fade_out_start = max(0.0, clip_duration - FADE_OUT_DURATION)
        output_file    = f"{highlight_folder}/{video_name}_ENDING_ending_99.mp4"

        command = [
            FFMPEG_PATH, "-y",
            "-ss", sec_to_hms(clip_start),
            "-to", sec_to_hms(clip_end),
            "-i",  video_path,
            "-vf", f"fade=t=out:st={sec_to_precise(fade_out_start)}:d={sec_to_precise(FADE_OUT_DURATION)}",
            "-af", f"afade=t=out:st={sec_to_precise(fade_out_start)}:d={sec_to_precise(FADE_OUT_DURATION)}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "22",
            "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
            output_file
        ]
        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [ENDING]  {sec_to_hms(clip_start)} -> {sec_to_hms(clip_end)}"
              f"  (fade-out {FADE_OUT_DURATION}s)"
              f"  ->  {os.path.basename(output_file)}")

    print("\nAll highlights generated.")


def _run_plain(video_path, start, end, output_file):
    """
    Plain re-encode — no fades, consistent audio at 44100Hz.
    Used for all normal clips (goals + shots).
    """
    command = [
        FFMPEG_PATH, "-y",
        "-ss", sec_to_hms(start),
        "-to", sec_to_hms(end),
        "-i",  video_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "22",
        "-c:a", "aac", "-ar", "44100", "-b:a", "192k",
        output_file
    ]
    subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)