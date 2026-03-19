import os
import subprocess


FFMPEG_PATH = "C:/ffmpeg/bin/ffmpeg.exe"

HIGHLIGHT_ROOT = "data/highlights"
OUTPUT_DIR = "outputs"


def combine_highlights(video_name):

    highlight_folder = f"{HIGHLIGHT_ROOT}/{video_name}_highlights"

    if not os.path.exists(highlight_folder):
        print("Highlight folder not found:", highlight_folder)
        return

    clips = [
        f for f in os.listdir(highlight_folder)
        if f.endswith(".mp4")
    ]

    if not clips:
        print("No clips found to combine.")
        return

    # Sort by the trailing index number (timeline order) not alphabetically.
    # e.g. sample1_ENSEMBLE_shot_03.mp4 → key=3
    #      sample1_OCR_goal_12.mp4      → key=12
    # This ensures shots and goals interleave correctly by time.
    def clip_sort_key(filename):
        try:
            return int(filename.rsplit("_", 1)[-1].replace(".mp4", ""))
        except ValueError:
            return 0
    clips.sort(key=clip_sort_key)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    list_file = "concat_list.txt"

    with open(list_file, "w") as f:
        for clip in clips:
            full_path = os.path.abspath(
                os.path.join(highlight_folder, clip)
            )
            f.write(f"file '{full_path}'\n")

    output_file = f"{OUTPUT_DIR}/{video_name}_final_highlights.mp4"

    command = [
        FFMPEG_PATH,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", list_file,
        "-c", "copy",
        output_file
    ]

    subprocess.run(command)

    os.remove(list_file)

    print("\nFinal highlight video created:")
    print(output_file)


if __name__ == "__main__":

    # example for sample1.mp4
    combine_highlights("sample1")