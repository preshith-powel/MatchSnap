import cv2
import numpy as np
import time

from src.modules.highlight_timeline_limited import build_highlight_timeline_limited

from src.modules.video_loader import VideoLoader
from src.modules.audio_module import AudioAnalyzer
from src.modules.ocr_module import ScoreboardOCR
from highlight_exporter import generate_highlights
from combine_highlights import combine_highlights


VIDEO_PATH = "data/raw_videos/sample1.mp4"
AUDIO_PATH = "data/raw_videos/audio.wav"

loader = VideoLoader(VIDEO_PATH)
audio = AudioAnalyzer(AUDIO_PATH)
ocr = ScoreboardOCR()

fps, total_frames, duration = loader.info()
print(f"[VideoLoader] fps={fps}, total_frames={total_frames}, duration={duration:.2f} sec ({int(duration//60):02d}:{int(duration%60):02d})")

start_time_wall = time.time()

print("Scanning video...\n")

prev_frame = None
frames_data = []

goal_events = []
events = []

prev_score = None
last_goal_time = -100
GOAL_COOLDOWN = 60


def sec_to_hms(sec):
    sec = int(sec)
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


# Format seconds as mm:ss
def sec_to_mmss(sec):
    sec = int(sec)
    m = sec // 60
    s = sec % 60
    return f"{m:02d}:{s:02d}"


# ------------------------------------------------
# Gameplay detection
# ------------------------------------------------

def is_wide_gameplay_frame(frame):

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    lower = np.array([35,40,40])
    upper = np.array([85,255,255])

    mask = cv2.inRange(hsv,lower,upper)

    green_ratio = np.sum(mask>0)/mask.size

    return green_ratio > 0.30


# ------------------------------------------------
# Goalpost detection
# ------------------------------------------------

def detect_goalpost(frame):

    gray = cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)

    edges = cv2.Canny(gray,80,150)

    lines = cv2.HoughLinesP(
        edges,1,np.pi/180,
        threshold=120,
        minLineLength=80,
        maxLineGap=10
    )

    if lines is None:
        return False

    vertical = 0

    for line in lines:

        x1,y1,x2,y2 = line[0]

        if abs(x1-x2)<5:
            vertical+=1

    return vertical>=2


# ------------------------------------------------
# Attacking zone detection
# ------------------------------------------------

def detect_attacking_zone(frame):

    hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)

    lower=np.array([35,40,40])
    upper=np.array([85,255,255])

    mask=cv2.inRange(hsv,lower,upper)

    green_ratio=np.sum(mask>0)/mask.size

    if green_ratio<0.25:
        return False

    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)

    edges=cv2.Canny(gray,60,150)

    lines=cv2.HoughLinesP(
        edges,1,np.pi/180,
        threshold=100,
        minLineLength=80,
        maxLineGap=10
    )

    if lines is None:
        return False

    vertical=0
    horizontal=0

    for line in lines:

        x1,y1,x2,y2=line[0]

        if abs(x1-x2)<5:
            vertical+=1

        if abs(y1-y2)<5:
            horizontal+=1

    return vertical>=1 and horizontal>=1


# ------------------------------------------------
# Replay detection
# ------------------------------------------------

def detect_replay_frame(frame):

    hsv=cv2.cvtColor(frame,cv2.COLOR_BGR2HSV)

    lower=np.array([35,40,40])
    upper=np.array([85,255,255])

    mask=cv2.inRange(hsv,lower,upper)

    green_ratio=np.sum(mask>0)/mask.size

    gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)

    edges=cv2.Canny(gray,50,150)

    edge_ratio=np.sum(edges>0)/edges.size

    return green_ratio<0.15 and edge_ratio>0.02


def detect_replay_start(start_time):

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))

    for i in range(int(10 * fps)):

        ret, frame = loader.cap.read()
        if not ret:
            break

        if detect_replay_frame(frame):
            return start_time + i / fps

    return None


# ------------------------------------------------
# Ball reset detection
# ------------------------------------------------

def ball_back_to_play(start_time):

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_time * fps))

    away_time = 0

    for i in range(int(6 * fps)):

        ret, frame = loader.cap.read()
        if not ret:
            break

        attacking = detect_attacking_zone(frame)

        if not attacking:
            away_time += 1 / fps
        else:
            away_time = 0

        if away_time >= 3:
            return start_time + i / fps

    return None


# ------------------------------------------------
# Find gameplay start
# ------------------------------------------------

def find_wide_start(time):

    start=max(0,time-10)

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES,0)

    for i in range(int(12*fps),5):

        ret,frame=loader.cap.read()

        if not ret:
            break

        if is_wide_gameplay_frame(frame):
            return start+i/fps

    return max(0,time-6)


# ------------------------------------------------
# Broadcast cut detection
# ------------------------------------------------

def detect_next_cut(start_time):

    loader.cap.set(cv2.CAP_PROP_POS_FRAMES,int(start_time*fps))

    prev=None

    for i in range(int(15*fps)):

        ret,frame=loader.cap.read()

        if not ret:
            break

        if prev is None:
            prev=frame
            continue

        diff=loader.compute_frame_difference(prev,frame)

        if diff>35:
            return start_time+i/fps

        prev=frame

    return start_time+6


# ------------------------------------------------
# Highlight end detection
# ------------------------------------------------

def find_highlight_end(event_time):

    replay_time = detect_replay_start(event_time)

    if replay_time is not None:
        return replay_time - 0.3

    back_to_play = ball_back_to_play(event_time)

    if back_to_play is not None:
        return back_to_play

    return detect_next_cut(event_time)


# ------------------------------------------------
# Full time detection
# ------------------------------------------------

def scoreboard_visible(frame):

    score,conf=ocr.extract_score(frame)

    if score is None:
        return False

    if conf<0.8:
        return False

    return True


def detect_final_event():
    # Scan only the last 3 minutes
    scan_window = 180
    start_scan = max(0, duration - scan_window)
    loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start_scan * fps))

    ocr_vanish_time = None
    scoreboard_invisible_since = None
    last_visible_time = None

    for i in range(int(scan_window * fps)):
        ret, frame = loader.cap.read()
        if not ret:
            break
        t = start_scan + i / fps
        score, conf = ocr.extract_score(frame)
        visible = (score is not None and conf >= 0.80)
        if visible:
            last_visible_time = t
            scoreboard_invisible_since = None
        else:
            if scoreboard_invisible_since is None:
                scoreboard_invisible_since = t
            # If scoreboard has been invisible since this time and never returns
            # and we are near the end of the video, accept this as vanish
            # Check if we are within 10 seconds of video end
            if (duration - t) < 10:
                ocr_vanish_time = scoreboard_invisible_since
                break

    if ocr_vanish_time is None:
        return None

    # Final clip start time: 7 seconds before vanish, clamp to 0
    start = max(0, ocr_vanish_time - 7)
    # Final clip end time: after three broadcast cuts
    cut1 = detect_next_cut(ocr_vanish_time)
    cut2 = detect_next_cut(cut1)
    cut3 = detect_next_cut(cut2)
    end = cut3
    return {
        "center": ocr_vanish_time,
        "start": start,
        "end": end,
        "priority": 190
    }


# ------------------------------------------------
# Frame scan
# ------------------------------------------------

for frame_id,frame in loader.frame_generator(step=10):

    time_sec=frame_id/fps


    progress = min(100, (frame_id / total_frames) * 100)
    elapsed = time.time() - start_time_wall
    if progress > 0:
        est_total = elapsed / (progress / 100)
        eta = est_total - elapsed
    else:
        est_total = 0
        eta = 0
    print(
        f"\rProgress: {progress:5.1f}% | "
        f"Frame {frame_id}/{total_frames} | "
        f"Time {sec_to_hms(time_sec)} | "
        f"Elapsed: {sec_to_mmss(elapsed)} | ETA: {sec_to_mmss(eta)}",
        end=""
    )

    if prev_frame is not None:

        visual=loader.compute_frame_difference(prev_frame,frame)

        audio_score=audio.get_audio_score(
            max(0,time_sec-1),
            min(duration,time_sec+1)
        )

        frames_data.append({
            "time":time_sec,
            "visual":visual,
            "audio":audio_score,
            "frame_id":frame_id
        })

    prev_frame=frame

    score,conf=ocr.extract_score(frame)

    if score is None or conf<0.85:
        continue

    if prev_score is None:
        prev_score=score
        continue

    if score!=prev_score:

        prev_a,prev_b=map(int,prev_score.split("-"))
        curr_a,curr_b=map(int,score.split("-"))

        if (curr_a+curr_b)-(prev_a+prev_b)==1:
            if time_sec-last_goal_time<GOAL_COOLDOWN:
                continue

            last_goal_time=time_sec

            start=find_wide_start(time_sec-6)
            end1=detect_next_cut(time_sec)
            end2=detect_next_cut(end1)
            end=end2

            goal_events.append({
                "center":time_sec,
                "start":start,
                "end":end,
                "priority":100,
                "goal":True
            })

        prev_score=score


print("\n\nFrame scan completed.")


# ------------------------------------------------
# Audio threshold
# ------------------------------------------------

visual_vals=[f["visual"] for f in frames_data]
audio_vals=[f["audio"] for f in frames_data]

audio_threshold=np.mean(audio_vals)+2.5*np.std(audio_vals)


# ------------------------------------------------
# Attack highlight detection
# ------------------------------------------------

last_event=-30

for f in frames_data:
    if f["audio"] > audio_threshold:
        t = f["time"]
        if t - last_event < 30:
            continue

        # Start at wide gameplay frame
        start = find_wide_start(t - 6)
        loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start * fps))
        ret, start_frame = loader.cap.read()
        # Strictly reject if not wide gameplay (no close-up starts)
        if not ret or not is_wide_gameplay_frame(start_frame):
            continue

        # End at first of: non-wide gameplay, replay, broadcast cut, or max duration
        max_duration = 15
        min_duration = 5
        end_cut = detect_next_cut(t)
        end = end_cut

        # Scan forward from start to find first non-gameplay frame (strict)
        loader.cap.set(cv2.CAP_PROP_POS_FRAMES, int(start * fps))
        for i in range(int(max_duration * fps)):
            ret, frame = loader.cap.read()
            if not ret:
                break
            curr_time = start + i / fps
            # If frame is not wide gameplay, stop the clip
            if not is_wide_gameplay_frame(frame):
                end = curr_time
                break
            # Also stop for replay frames
            if detect_replay_frame(frame):
                end = curr_time
                break
            if curr_time - start >= max_duration:
                end = start + max_duration
                break
            if curr_time >= end_cut:
                end = min(end, end_cut)
                break

        # Enforce min/max duration
        clip_duration = end - start
        if clip_duration < min_duration:
            end = start + min_duration
        elif clip_duration > max_duration:
            end = start + max_duration

        # Priority logic
        loader.cap.set(cv2.CAP_PROP_POS_FRAMES, f["frame_id"])
        ret, frame = loader.cap.read()
        goalpost = detect_goalpost(frame)
        attack = detect_attacking_zone(frame)
        priority = 40
        if goalpost:
            priority = 70
        if attack:
            priority += 20

        events.append({
            "center": t,
            "start": start,
            "end": end,
            "priority": priority,
            "goal": False
        })
        last_event = t


# ------------------------------------------------
# Intro clip
# ------------------------------------------------

intro_start = 4
intro_cut = detect_next_cut(intro_start)
if intro_cut < 14:
    intro_end = intro_cut
else:
    intro_end = 14

intro_event = {
    "center": (intro_start + intro_end) / 2,
    "start": intro_start,
    "end": intro_end,
    "priority": 200
}


# ------------------------------------------------
# Full time clip
# ------------------------------------------------

end_event = detect_final_event()


# ------------------------------------------------

# EVENT FILTERING

# Debug print: Detected goal events
print("\nDetected GOAL events:")
if goal_events:
    for e in goal_events:
        print(f"  {sec_to_hms(e['start'])} → {sec_to_hms(e['end'])}  dur={e['end']-e['start']:.2f}s  center={sec_to_hms(e['center'])}")
else:
    print("  None")

# Debug print: Detected normal highlight events
print("\nDetected HIGHLIGHT events:")
if events:
    for e in events:
        print(f"  {sec_to_hms(e['start'])} → {sec_to_hms(e['end'])}  dur={e['end']-e['start']:.2f}s  center={sec_to_hms(e['center'])}")
else:
    print("  None")
# ------------------------------------------------



# Use new timeline builder for strict ordering and time limits
non_goal_events = [e for e in events if not e.get("goal")]
# Limit highlights (intro+goals+highlights) to 3 minutes (180s)
final_events = build_highlight_timeline_limited(
    intro_event,
    goal_events,
    non_goal_events,
    end_event,
    max_highlight_duration=180.0,
    total_duration=duration,
    end_clip_duration=20.0
)


print("\nFinal highlight list:\n")


# Filter out invalid events (end <= start)
valid_final_events = [e for e in final_events if e["end"] > e["start"]]

print(f"{'Type':<10} {'Start':>8} {'End':>8} {'Duration':>8}")
print("-"*40)
for e in valid_final_events:
    etype = 'GOAL' if e.get('goal') else ('INTRO' if e == intro_event else ('END' if e == end_event else 'HIGHLIGHT'))
    start_s = e["start"]
    end_s = e["end"]
    dur = end_s - start_s
    print(f"{etype:<10} {sec_to_hms(start_s):>8} {sec_to_hms(end_s):>8} {dur:8.2f}s")



generate_highlights(VIDEO_PATH, valid_final_events)

video_name=VIDEO_PATH.split("/")[-1].replace(".mp4","")
combine_highlights(video_name)

# Print total time taken
end_time_wall = time.time()
total_time = end_time_wall - start_time_wall
print(f"\nTotal time taken: {sec_to_mmss(total_time)} (mm:ss)")