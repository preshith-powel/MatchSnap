import cv2
import numpy as np
import time
import sys
import os

from src.modules.video_loader import VideoLoader
from src.modules.audio_module import AudioAnalyzer
from src.modules.ocr_module import ScoreboardOCR
from highlight_exporter import generate_highlights

# Accept video and audio file paths as command-line arguments
if len(sys.argv) > 2:
    VIDEO_PATH = sys.argv[1]
    AUDIO_PATH = sys.argv[2]
elif len(sys.argv) > 1:
    VIDEO_PATH = sys.argv[1]
    AUDIO_PATH = os.path.splitext(VIDEO_PATH)[0] + ".wav"
else:
    VIDEO_PATH = "data/raw_videos/sample1.mp4"
    AUDIO_PATH = "data/raw_videos/audio.wav"

loader = VideoLoader(VIDEO_PATH)
audio = AudioAnalyzer(AUDIO_PATH)
ocr = ScoreboardOCR()

fps, total_frames, duration = loader.info()

print(f"Scanning video: {VIDEO_PATH}\n")

# Start timing
scan_start_time = time.time()

prev_frame = None
frames_data = []

goal_events = []
prev_score = None
last_goal_time = -100

GOAL_COOLDOWN = 60

def sec_to_hms(sec):
    sec = int(sec)
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{h:02d}:{m:02d}:{s:02d}"


# ------------------------------------------------
# Wide Gameplay Detection
# ------------------------------------------------

def is_wide_gameplay_frame(frame):

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    lower = np.array([35, 40, 40])
    upper = np.array([85, 255, 255])

    mask = cv2.inRange(hsv, lower, upper)

    green_ratio = np.sum(mask > 0) / mask.size

    return green_ratio > 0.30


# ------------------------------------------------
# Goalpost Detection (shot heuristic)
# ------------------------------------------------

def detect_goalpost(frame):

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    edges = cv2.Canny(gray, 80, 150)

    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=120,
        minLineLength=80,
        maxLineGap=10
    )

    if lines is None:
        return False

    vertical = 0

    for line in lines:

        x1, y1, x2, y2 = line[0]

        if abs(x1 - x2) < 5:
            vertical += 1

    return vertical >= 2


# ------------------------------------------------
# Find gameplay start before event
# ------------------------------------------------

def find_wide_start(event_time):

    search_start = max(0, event_time - 10)

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(search_start * fps))

    for i in range(int(10 * fps)):

        ret, frame = loader.cap.read()

        if not ret:
            break

        if is_wide_gameplay_frame(frame):

            return search_start + i / fps

    return max(0, event_time - 6)


# ------------------------------------------------
# Detect next broadcast cut
# ------------------------------------------------

def detect_next_cut(start_time):

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))

    prev = None

    for i in range(int(15 * fps)):

        ret, frame = loader.cap.read()

        if not ret:
            break

        if prev is None:
            prev = frame
            continue

        diff = loader.compute_frame_difference(prev, frame)

        if diff > 35:
            return start_time + i / fps

        prev = frame

    return start_time + 6


# ------------------------------------------------
# Frame Scan
# ------------------------------------------------

for frame_id, frame in loader.frame_generator(step=10):

    time_sec = frame_id / fps

    progress = min(100, (frame_id / total_frames) * 100)

    # Timing calculations
    elapsed = time.time() - scan_start_time
    if progress > 0:
        estimated_total = elapsed / (progress / 100)
        remaining = estimated_total - elapsed
    else:
        estimated_total = 0
        remaining = 0

    def format_time(t):
        t = int(t)
        h = t // 3600
        m = (t % 3600) // 60
        s = t % 60
        return f"{h:02d}:{m:02d}:{s:02d}"

    print(
        f"\rProgress: {progress:.2f}% | Frame: {frame_id}/{total_frames} | Time: {format_time(time_sec)}/{format_time(duration)} | Elapsed: {format_time(elapsed)} | ETA: {format_time(remaining)}",
        end=""
    )

    if prev_frame is not None:

        visual_score = loader.compute_frame_difference(prev_frame, frame)

        audio_score = audio.get_audio_score(
            max(0, time_sec - 1),
            min(duration, time_sec + 1)
        )

        frames_data.append({
            "frame_id": frame_id,
            "time": time_sec,
            "visual": visual_score,
            "audio": audio_score,
            "frame": frame
        })

    prev_frame = frame


    # ------------------------------------
    # OCR Goal Detection
    # ------------------------------------

    score, conf = ocr.extract_score(frame)

    if score is None or conf < 0.85:
        continue

    if prev_score is None:
        prev_score = score
        continue

    if score != prev_score:

        prev_a, prev_b = map(int, prev_score.split("-"))
        curr_a, curr_b = map(int, score.split("-"))

        if (curr_a + curr_b) - (prev_a + prev_b) == 1:

            if time_sec - last_goal_time < GOAL_COOLDOWN:
                continue

            last_goal_time = time_sec

            start_time = find_wide_start(time_sec - 6)

            end_cut1 = detect_next_cut(time_sec)
            end_cut2 = detect_next_cut(end_cut1)

            goal_events.append({
                "center": time_sec,
                "start": start_time,
                "end": end_cut2,
                "goal": True,
                "priority": 100
            })

        prev_score = score


print("\n\nFrame scan completed.")


# ------------------------------------------------
# Thresholds
# ------------------------------------------------

visual_scores = [f["visual"] for f in frames_data]
audio_scores = [f["audio"] for f in frames_data]

visual_mean = np.mean(visual_scores)
visual_std = np.std(visual_scores)

audio_mean = np.mean(audio_scores)
audio_std = np.std(audio_scores)

visual_threshold = visual_mean + 2.5 * visual_std
audio_threshold = audio_mean + 2.5 * audio_std


# ------------------------------------------------
# Event Detection
# ------------------------------------------------

events = []

min_gap_seconds = 15
last_event_time = -min_gap_seconds


for f in frames_data:

    if (
        f["visual"] > visual_threshold or
        f["audio"] > audio_threshold
    ):

        time_sec = f["time"]

        if time_sec - last_event_time < min_gap_seconds:
            continue

        frame = f["frame"]

        goalpost = detect_goalpost(frame)

        start_time = find_wide_start(time_sec - 5)

        end_time = detect_next_cut(time_sec)

        if goalpost:
            priority = 70
        else:
            priority = 40

        events.append({
            "center": time_sec,
            "start": start_time,
            "end": end_time,
            "priority": priority,
            "goal": False
        })

        last_event_time = time_sec


# ------------------------------------------------
# Merge goal events
# ------------------------------------------------

events.extend(goal_events)


# ------------------------------------------------
# Rank events
# ------------------------------------------------

events = sorted(events, key=lambda x: x["priority"], reverse=True)


print("\nTop events:\n")

for e in events[:10]:

    print(
        sec_to_hms(e["center"]),
        "GOAL" if e.get("goal", False) else "EVENT"
    )


# ------------------------------------------------
# Export Highlights
# ------------------------------------------------
from highlight_exporter import generate_highlights
from combine_highlights import combine_highlights
import os

generate_highlights(VIDEO_PATH, events[:10])

video_name = os.path.splitext(os.path.basename(VIDEO_PATH))[0]

combine_highlights(video_name)