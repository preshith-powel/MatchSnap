from src.modules.video_loader import VideoLoader
import math

VIDEO_PATH = "data/raw_videos/sample1.mp4"

loader = VideoLoader(VIDEO_PATH)

fps, total_frames, duration = loader.info()

print("FPS:", fps)
print("Total Frames:", total_frames)
print("Duration (sec):", duration)
print("Duration (min):", round(duration / 60, 2))

print("\nCalibrating visual intensity statistics...\n")

prev_frame = None
scores = []

# ---- First Pass: Collect Scores ----
for frame_id, frame in loader.frame_generator(step=10):

    if prev_frame is not None:
        score = loader.compute_frame_difference(prev_frame, frame)
        scores.append(score)

    prev_frame = frame

# ---- Statistics ----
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

# ---- Reset Video ----
loader.reset()

prev_frame = None
events = []

min_gap_seconds = 20
min_gap_frames = int(fps * min_gap_seconds)
last_spike_frame = -min_gap_frames

# ---- Second Pass: Detect Events ----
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


# ---- Merge Overlapping Windows ----
events = sorted(events, key=lambda x: x["start"])

merged_events = []

for event in events:
    if not merged_events:
        merged_events.append(event)
    else:
        last = merged_events[-1]

        if event["start"] <= last["end"]:
            # Merge overlapping windows
            last["end"] = max(last["end"], event["end"])
            last["score"] = max(last["score"], event["score"])
        else:
            merged_events.append(event)

events = merged_events


# ---- Print Summary ----
print("Total merged events:", len(events))

total_highlight_duration = sum(e["end"] - e["start"] for e in events)

print("Total highlight duration (sec):", round(total_highlight_duration, 2))
print("Total highlight duration (min):", round(total_highlight_duration / 60, 2))

print("\nSample Event Times (MM:SS):")

for e in events[:10]:   # show first 10 only
    minutes = int(e["center"] // 60)
    seconds = int(e["center"] % 60)
    print(f"{minutes:02d}:{seconds:02d}  |  Score: {round(e['score'], 2)}")

if events:
    print("\nFirst event at:", events[0]["center"])
    print("Last event at:", events[-1]["center"])