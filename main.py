import cv2
import numpy as np

from src.modules.video_loader import VideoLoader
from src.modules.audio_module import AudioAnalyzer
from src.modules.ocr_module import ScoreboardOCR

VIDEO_PATH = "data/raw_videos/sample1.mp4"
AUDIO_PATH = "data/raw_videos/audio.wav"

loader = VideoLoader(VIDEO_PATH)
audio = AudioAnalyzer(AUDIO_PATH)
ocr = ScoreboardOCR()

fps, total_frames, duration = loader.info()

print("FPS:", fps)
print("Total Frames:", total_frames)
print("Duration (sec):", duration)
print("Duration (min):", round(duration / 60, 2))

print("\nScanning video...\n")

prev_frame = None
frames_data = []

goal_events = []
prev_score = None


# ---------------------------
# Time helper
# ---------------------------
def sec_to_hms(sec):
    sec = int(sec)
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


# ---------------------------
# Frame Scan
# ---------------------------
for frame_id, frame in loader.frame_generator(step=10):

    time_sec = frame_id / fps

    progress = (frame_id / total_frames) * 100

    print(
        f"\rProgress: {progress:5.1f}% | "
        f"Frame {frame_id}/{total_frames} | "
        f"Time {sec_to_hms(time_sec)}",
        end=""
    )

    # ---------------------------
    # Visual + Audio Signals
    # ---------------------------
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
            "audio": audio_score
        })

    prev_frame = frame

    # ---------------------------
    # OCR Goal Detection
    # ---------------------------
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

            goal_events.append({
                "center": time_sec,
                "start": max(0, time_sec - 5),
                "end": min(duration, time_sec + 5),
                "goal": True,
                "final_score": 999
            })

        prev_score = score


print("\n\nFrame scan completed.")


# ---------------------------
# Threshold Calculation
# ---------------------------
visual_scores = [f["visual"] for f in frames_data]
audio_scores = [f["audio"] for f in frames_data]

visual_mean = np.mean(visual_scores)
visual_std = np.std(visual_scores)

audio_mean = np.mean(audio_scores)
audio_std = np.std(audio_scores)

visual_threshold = visual_mean + 2.5 * visual_std
strong_cut_threshold = visual_mean + 1.5 * visual_std
audio_threshold = audio_mean + 2.5 * audio_std

print("Visual Threshold:", visual_threshold)
print("Audio Threshold:", audio_threshold)


# ---------------------------
# Event Detection
# ---------------------------
events = []

min_gap_seconds = 20
last_event_time = -min_gap_seconds

i = 0

while i < len(frames_data):

    current = frames_data[i]

    if (
        (current["visual"] > visual_threshold or
         current["audio"] > audio_threshold)
        and (current["time"] - last_event_time) > min_gap_seconds
    ):

        spike_time = current["time"]
        start_time = max(0, spike_time - 5)

        cut_counter = 0
        j = i
        end_time = spike_time

        audio_peak = current["audio"]

        while j < len(frames_data):

            audio_peak = max(audio_peak, frames_data[j]["audio"])

            if frames_data[j]["visual"] > strong_cut_threshold:
                cut_counter += 1
            else:
                cut_counter = 0

            if cut_counter >= 3:
                break

            end_time = frames_data[j]["time"]
            j += 1

        events.append({
            "center": spike_time,
            "start": start_time,
            "end": end_time,
            "visual_peak": current["visual"],
            "audio_score": audio_peak,
            "goal": False
        })

        last_event_time = spike_time
        i = j
    else:
        i += 1


# ---------------------------
# Normalize Scores
# ---------------------------
visual_peaks = [e["visual_peak"] for e in events]
audio_vals = [e["audio_score"] for e in events]

min_v, max_v = min(visual_peaks), max(visual_peaks)
min_a, max_a = min(audio_vals), max(audio_vals)

for e in events:

    e["visual_norm"] = (e["visual_peak"] - min_v) / (max_v - min_v + 1e-6)
    e["audio_norm"] = (e["audio_score"] - min_a) / (max_a - min_a + 1e-6)

    e["final_score"] = e["audio_norm"]


# ---------------------------
# Add Goal Events
# ---------------------------
events.extend(goal_events)


# ---------------------------
# Remove Events Overlapping Goals
# ---------------------------
filtered = []

for e in events:

    if e.get("goal", False):
        filtered.append(e)
        continue

    overlap = False

    for g in goal_events:

        if not (e["end"] < g["start"] or e["start"] > g["end"]):
            overlap = True
            break

    if not overlap:
        filtered.append(e)

events = filtered


# ---------------------------
# Rank Events
# ---------------------------
events = sorted(events, key=lambda x: x["final_score"], reverse=True)


# ---------------------------
# Display Results
# ---------------------------
print("\nTop Ranked Events:\n")

for e in events[:10]:

    center = sec_to_hms(e["center"])
    start = sec_to_hms(e["start"])
    end = sec_to_hms(e["end"])

    tag = "GOAL" if e.get("goal", False) else "EVENT"

    print(
        f"{center} | {tag} | "
        f"{start} → {end} | "
        f"Score: {round(e['final_score'],3)}"
    )