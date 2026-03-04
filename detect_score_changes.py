import cv2

from src.modules.video_loader import VideoLoader
from src.modules.ocr_module import ScoreboardOCR

VIDEO_PATH = "data/raw_videos/sample1.mp4"

loader = VideoLoader(VIDEO_PATH)
ocr = ScoreboardOCR()

fps, total_frames, duration = loader.info()

print("Scanning video for scoreboard changes...\n")

prev_score = None


# -----------------------------
# helper: convert score string
# -----------------------------
def score_to_tuple(score):
    a, b = score.split("-")
    return int(a), int(b)


# -----------------------------
# scan video
# -----------------------------
for frame_id, frame in loader.frame_generator(step=25):

    time_sec = frame_id / fps

    # progress tracker
    progress = (frame_id / total_frames) * 100

    hours = int(time_sec // 3600)
    minutes = int((time_sec % 3600) // 60)
    seconds = int(time_sec % 60)

    print(
        f"\rProgress: {progress:5.1f}% | "
        f"Frame {frame_id}/{total_frames} | "
        f"Time {hours:02d}:{minutes:02d}:{seconds:02d}",
        end=""
    )

    score, conf = ocr.extract_score(frame)

    # ignore bad OCR
    if score is None or conf < 0.85:
        continue

    if prev_score is None:
        prev_score = score
        continue

    if score != prev_score:

        prev_a, prev_b = score_to_tuple(prev_score)
        curr_a, curr_b = score_to_tuple(score)

        prev_total = prev_a + prev_b
        curr_total = curr_a + curr_b

        # --------------------------------
        # rule 1: goal must increase by 1
        # --------------------------------
        if curr_total - prev_total != 1:
            continue

        # --------------------------------
        # rule 2: stability check
        # confirm score persists
        # --------------------------------
        stable_count = 0

        for k in range(1, 6):

            next_frame_id = frame_id + int(k * fps)

            loader.cap.set(cv2.CAP_PROP_POS_FRAMES, next_frame_id)
            ret, next_frame = loader.cap.read()

            if not ret:
                continue

            next_score, next_conf = ocr.extract_score(next_frame)

            if next_score == score and next_conf > 0.85:
                stable_count += 1

        if stable_count >= 3:

            print("\n\nScore change detected")
            print("Previous:", prev_score)
            print("Current :", score)
            print("Frame   :", frame_id)
            print(f"Time    : {hours:02d}:{minutes:02d}:{seconds:02d}\n")

            prev_score = score


print("\nFinished scanning.")