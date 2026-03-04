import subprocess
import os


# ------------------------------------------------
# IMPORTANT: Set your ffmpeg.exe location here
# ------------------------------------------------
FFMPEG_PATH = "C:/ffmpeg/bin/ffmpeg.exe"


# ------------------------------------------------
# Convert seconds → HH:MM:SS
# ------------------------------------------------
def sec_to_hms(sec):

    sec = int(sec)

    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60

    return f"{h:02d}:{m:02d}:{s:02d}"


# ------------------------------------------------
# Extract a single clip
# ------------------------------------------------
def extract_clip(video_path, start, end, index):

    os.makedirs("data/highlights", exist_ok=True)

    video_name = os.path.splitext(os.path.basename(video_path))[0]

    start_hms = sec_to_hms(start)
    end_hms = sec_to_hms(end)

    output_file = f"data/highlights/{video_name}_highlight_{index}.mp4"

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

    print(f"Saved: {output_file}")


# ------------------------------------------------
# Generate all highlights
# ------------------------------------------------
def generate_highlights(video_path, events):

    print("\nGenerating highlight clips (timeline order)...\n")

    # Sort highlights by actual match time
    events = sorted(events, key=lambda x: x["center"])

    for i, e in enumerate(events):

        start = e["start"]
        end = e["end"]

        extract_clip(video_path, start, end, i)

    print("\nAll highlights generated successfully.")