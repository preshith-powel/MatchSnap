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

    # create folder like data/highlights/sample1_highlights
    highlight_folder = f"{BASE_OUTPUT_DIR}/{video_name}_highlights"

    os.makedirs(highlight_folder, exist_ok=True)

    # chronological order
    events = sorted(events, key=lambda x: x["center"])

    for i, e in enumerate(events):

        extract_clip(
            video_path,
            e["start"],
            e["end"],
            i,
            highlight_folder
        )

    print("\nAll highlights generated.")