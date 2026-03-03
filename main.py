from src.modules.video_loader import VideoLoader
from src.modules.audio_module import AudioAnalyzer
import math

VIDEO_PATH = "data/raw_videos/sample1.mp4"
AUDIO_PATH = "data/raw_videos/audio.wav"

# ---------------------------
# Video Initialization
# ---------------------------
loader = VideoLoader(VIDEO_PATH)

fps, total_frames, duration = loader.info()

print("FPS:", fps)
print("Total Frames:", total_frames)
print("Duration (sec):", duration)
print("Duration (min):", round(duration / 60, 2))

print("\nCalibrating visual intensity statistics...\n")

prev_frame = None
scores = []

# ---------------------------
# First Pass: Collect Scores
# ---------------------------
for frame_id, frame in loader.frame_generator(step=10):

    if prev_frame is not None:
        score = loader.compute_frame_difference(prev_frame, frame)
        scores.append(score)

    prev_frame = frame

# ---------------------------
# Statistics
# ---------------------------
mean_score = sum(scores) / len(scores)
variance = sum((x - mean_score) ** 2 for x in scores) / len(scores)
std_dev = math.sqrt(variance)

threshold = mean_score + 2.5 * std_dev

print("Min Score:", min(scores))
print("Max Score:", max(scores))
print("Average Score:", mean_score)
print("Standard Deviation:", std_dev)
print("Spike Threshold (mean + 2.5σ):", threshold)

print("\nDetecting strong events...\n")

# ---------------------------
# Reset Video
# ---------------------------
loader.reset()

prev_frame = None
events = []

min_gap_seconds = 20
min_gap_frames = int(fps * min_gap_seconds)
last_spike_frame = -min_gap_frames

# ---------------------------
# Second Pass: Detect Events
# ---------------------------
for frame_id, frame in loader.frame_generator(step=10):

    if prev_frame is not None:
        score = loader.compute_frame_difference(prev_frame, frame)

        if score > threshold and (frame_id - last_spike_frame) > min_gap_frames:

            time_sec = frame_id / fps

            start = max(0, time_sec - 7)
            end = min(duration, time_sec + 7)

            events.append({
                "center": time_sec,
                "start": start,
                "end": end,
                "score": score
            })

            last_spike_frame = frame_id

    prev_frame = frame


# ---------------------------
# Merge Overlapping Windows
# ---------------------------
events = sorted(events, key=lambda x: x["start"])
merged_events = []

for event in events:
    if not merged_events:
        merged_events.append(event)
    else:
        last = merged_events[-1]

        if event["start"] <= last["end"]:
            last["end"] = max(last["end"], event["end"])
            last["score"] = max(last["score"], event["score"])
        else:
            merged_events.append(event)

events = merged_events

print("Total merged events:", len(events))

total_highlight_duration = sum(e["end"] - e["start"] for e in events)

print("Total highlight duration (sec):", round(total_highlight_duration, 2))
print("Total highlight duration (min):", round(total_highlight_duration / 60, 2))


# ===========================
# AUDIO INTEGRATION
# ===========================
print("\nInitializing audio analyzer...\n")
audio = AudioAnalyzer(AUDIO_PATH)

print("\nComputing audio scores for events...\n")

for e in events:
    audio_score = audio.get_audio_score(e["start"], e["end"])
    e["audio_score"] = audio_score


# ===========================
# NORMALIZATION + FUSION
# ===========================
visual_scores = [e["score"] for e in events]
audio_scores = [e["audio_score"] for e in events]

min_v, max_v = min(visual_scores), max(visual_scores)
min_a, max_a = min(audio_scores), max(audio_scores)

for e in events:
    e["visual_norm"] = (e["score"] - min_v) / (max_v - min_v + 1e-6)
    e["audio_norm"] = (e["audio_score"] - min_a) / (max_a - min_a + 1e-6)

    # Weighted fusion
    e["final_score"] = 0.6 * e["visual_norm"] + 0.4 * e["audio_norm"]


# ---------------------------
# Sort by Final Score
# ---------------------------
events = sorted(events, key=lambda x: x["final_score"], reverse=True)


# ---------------------------
# Print Top Ranked Events
# ---------------------------
print("\nTop 10 Ranked Events:\n")

for e in events[:10]:
    minutes = int(e["center"] // 60)
    seconds = int(e["center"] % 60)

    print(
        f"{minutes:02d}:{seconds:02d} | "
        f"Final: {round(e['final_score'], 3)} | "
        f"VisualN: {round(e['visual_norm'], 3)} | "
        f"AudioN: {round(e['audio_norm'], 3)}"
    )

print("\nFirst ranked event at:", events[0]["center"])
print("Last ranked event at:", events[-1]["center"])