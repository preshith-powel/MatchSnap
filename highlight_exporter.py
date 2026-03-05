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

    duration = end - start
    fade_in = "afade=t=in:st=0:d=0.5"
    fade_out = f"afade=t=out:st={max(0, duration - 0.5):.2f}:d=0.5"
    afade_filter = f"{fade_in},{fade_out}"

    command = [
        FFMPEG_PATH,
        "-y",
        "-ss", start_hms,
        "-to", end_hms,
        "-i", video_path,
        "-af", afade_filter,
        "-c:v", "copy",
        "-c:a", "aac",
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

    # Remove old highlight clips
    for old_file in os.listdir(highlight_folder):
        if old_file.endswith(".mp4"):
            try:
                os.remove(os.path.join(highlight_folder, old_file))
            except Exception as ex:
                print(f"Warning: Could not remove {old_file}: {ex}")

    # chronological order
    events = sorted(events, key=lambda x: x["start"])

    for i, e in enumerate(events):
        extract_clip(
            video_path,
            e["start"],
            e["end"],
            i,
            highlight_folder
        )

    print("\nAll highlights generated.")