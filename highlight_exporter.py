import subprocess
import os


# change if needed
FFMPEG_PATH = "C:/ffmpeg/bin/ffmpeg.exe"

# highlights will be saved here
BASE_OUTPUT_DIR = "data/highlights"


def sec_to_hms(sec):

    sec = int(sec)

    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60

    return f"{h:02d}:{m:02d}:{s:02d}"


def extract_clip(video_path, start, end, index, folder):

    start_hms = sec_to_hms(start)
    end_hms = sec_to_hms(end)

    video_name = os.path.splitext(os.path.basename(video_path))[0]

    output_file = f"{folder}/{video_name}_highlight_{index}.mp4"

    command = [
        FFMPEG_PATH,
        "-y",
        "-ss", start_hms,
        "-to", end_hms,
        "-i", video_path,
        "-c", "copy",
        output_file
    ]

    subprocess.run(command)

    print("Saved:", output_file)


def generate_highlights(video_path, events):

    print("\nGenerating highlight clips (timeline order)...\n")

    video_name = os.path.splitext(os.path.basename(video_path))[0]

    highlight_folder = f"{BASE_OUTPUT_DIR}/{video_name}_highlights"

    # Clear folder before every run — prevents old clips mixing with new ones
    import shutil
    if os.path.exists(highlight_folder):
        shutil.rmtree(highlight_folder)
        print(f"  Cleared old clips from {highlight_folder}")
    os.makedirs(highlight_folder)

    # Events must already be in timeline (chronological) order
    events = sorted(events, key=lambda x: x["center"])

    last_end = 0  # track where the previous clip ended

    for i, e in enumerate(events):

        # Fix: clip start must not overlap the previous clip
        clip_start = max(e["start"], last_end + 1)
        clip_end   = e["end"]

        # Skip degenerate clips (start >= end)
        if clip_start >= clip_end:
            print(f"Skipped clip {i+1} (overlap with previous)")
            continue

        source = e.get("source", "ens").upper()
        event  = e.get("event", "event")
        output_file = f"{highlight_folder}/{video_name}_{source}_{event}_{i+1:02d}.mp4"

        start_hms = sec_to_hms(clip_start)
        end_hms   = sec_to_hms(clip_end)

        command = [
            FFMPEG_PATH,
            "-y",
            "-ss", start_hms,
            "-to", end_hms,
            "-i", video_path,
            "-c", "copy",
            output_file
        ]

        subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"  [{source}] {event:8s}  {start_hms} -> {end_hms}  →  {os.path.basename(output_file)}")

        last_end = clip_end

    print("\nAll highlights generated.")