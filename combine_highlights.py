import os
import subprocess


FFMPEG_PATH    = "C:/ffmpeg/bin/ffmpeg.exe"
HIGHLIGHT_ROOT = "data/highlights"
OUTPUT_DIR     = "outputs"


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

    # Sort by trailing index number (timeline order)
    def clip_sort_key(filename):
        try:
            return int(filename.rsplit("_", 1)[-1].replace(".mp4", ""))
        except ValueError:
            return 0
    clips.sort(key=clip_sort_key)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    list_file   = "concat_list.txt"
    output_file = f"{OUTPUT_DIR}/{video_name}_final_highlights.mp4"

    with open(list_file, "w") as f:
        for clip in clips:
            full_path = os.path.abspath(
                os.path.join(highlight_folder, clip)
            )
            f.write(f"file '{full_path}'\n")

    # Re-encode during concat to fix audio frame boundary noise.
    # -c copy causes AAC frame misalignment at clip boundaries
    # especially after fade filters. Re-encoding with aac fixes this.
    command = [
        FFMPEG_PATH,
        "-y",
        "-f",    "concat",
        "-safe", "0",
        "-i",    list_file,
        "-c:v",  "libx264", "-preset", "fast", "-crf", "22",
        "-c:a",  "aac", "-ar", "44100", "-b:a", "192k",
        "-movflags", "+faststart",
        output_file
    ]

    subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    os.remove(list_file)

    print("\nFinal highlight video created:")
    print(output_file)


if __name__ == "__main__":
    combine_highlights("sample1")