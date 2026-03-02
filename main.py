from src.modules.video_loader import VideoLoader
import math

VIDEO_PATH = "C:/Users/91773/Desktop/powel/MCA/s4/MAIN_PROJECT/matchsnap/data/raw_videos/sample1.mp4"

loader = VideoLoader(VIDEO_PATH)

fps, total_frames, duration = loader.info()

print("FPS:", fps)
print("Total Frames:", total_frames)
print("Duration (sec):", duration)
print("Duration (min):", duration / 60)

print("\nCalibrating visual intensity statistics...\n")

prev_frame = None
scores = []

# ---- First Pass: Collect Scores ----
for frame_id, frame in loader.frame_generator(step=30):

    if prev_frame is not None:
        score = loader.compute_frame_difference(prev_frame, frame)
        scores.append(score)

    prev_frame = frame

# ---- Statistics ----
mean_score = sum(scores) / len(scores)
variance = sum((x - mean_score) ** 2 for x in scores) / len(scores)
std_dev = math.sqrt(variance)

threshold = mean_score + (1.5 * std_dev)

print("Min Score:", min(scores))
print("Max Score:", max(scores))
print("Average Score:", mean_score)
print("Standard Deviation:", std_dev)
print("Spike Threshold (mean + 1.5σ):", threshold)

print("\nDetecting spikes...\n")

# ---- Reset Video ----
loader.reset()

prev_frame = None
spike_count = 0

# ---- Second Pass: Detect Spikes ----
for frame_id, frame in loader.frame_generator(step=30):

    if prev_frame is not None:
        score = loader.compute_frame_difference(prev_frame, frame)

        if score > threshold:
            time_sec = frame_id / fps
            print(f"Spike at frame {frame_id} | Time {round(time_sec,2)} sec | Score {score}")
            spike_count += 1

    prev_frame = frame

print("\nTotal spikes detected:", spike_count)