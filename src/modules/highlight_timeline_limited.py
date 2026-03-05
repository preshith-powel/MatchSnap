"""
This module provides a function to construct the final highlight timeline for MatchSnap.
It ensures:
- Intro is always first (no duplicates)
- End/conclusion is always last (last N seconds)
- Goals are prioritized over normal highlights, but all are in original timeline order
- Only fits as many high-priority events (goals first, then highlights) as possible within a max duration (e.g., 3 min)
- Omits lower-priority highlights if time is exceeded
"""
from typing import List, Dict

def build_highlight_timeline_limited(intro_event: Dict, goal_events: List[Dict], normal_events: List[Dict], end_event: Dict, max_highlight_duration: float, total_duration: float, end_clip_duration: float = 20.0) -> List[Dict]:
    """
    Returns a strictly ordered list of highlight events for the final video.
    - intro_event: dict for the intro clip
    - goal_events: list of goal event dicts
    - normal_events: list of normal highlight event dicts
    - end_event: dict for the conclusion clip
    - max_highlight_duration: max duration for intro+highlights+goals (seconds)
    - total_duration: total video duration (seconds)
    - end_clip_duration: duration to reserve for the end clip (default 20s)
    """
    # 1. Place intro first
    timeline = [intro_event] if intro_event else []
    intro_end = intro_event["end"] if intro_event else 0
    curr_time = intro_end
    used_time = intro_end
    print(f"[timeline_limited] intro_end: {intro_end:.2f} sec ({intro_end//60:02.0f}:{intro_end%60:05.2f})")

    # 2. Place end event at the last N seconds
    end_start = max(total_duration - end_clip_duration, intro_end)
    end_event = end_event.copy() if end_event else None
    if end_event:
        end_event["start"] = end_start
        end_event["end"] = total_duration
    print(f"[timeline_limited] end_start: {end_start:.2f} sec ({end_start//60:02.0f}:{end_start%60:05.2f}), total_duration: {total_duration:.2f}")

    # 3. Collect all events between intro_end and end_start
    #    Prioritize goals, then normal highlights, all in timeline order
    all_events = goal_events + normal_events
    all_events = sorted(all_events, key=lambda x: (x["start"]))
    for e in all_events:
        if e.get("goal"): e["_priority"] = 1
        else: e["_priority"] = 2
    # Only keep events that fit between intro_end and end_start and within max_highlight_duration (sum of durations)
    selected = []
    used_time = 0.0
    for e in sorted(all_events, key=lambda x: (x["_priority"], x["start"])):
        reason = ""
        if e["start"] < intro_end or e["end"] > end_start:
            reason = f"SKIP: out of window ({e['start']:.2f}-{e['end']:.2f})"
            print(f"[timeline_limited] {e.get('type','?').upper()} {e['start']:.2f}-{e['end']:.2f} {reason}")
            continue
        # No overlap with previous
        if selected and e["start"] < selected[-1]["end"]:
            reason = f"SKIP: overlaps previous ({selected[-1]['end']:.2f})"
            print(f"[timeline_limited] {e.get('type','?').upper()} {e['start']:.2f}-{e['end']:.2f} {reason}")
            continue
        event_duration = e["end"] - e["start"]
        if used_time + event_duration > max_highlight_duration:
            reason = f"SKIP: would exceed max_highlight_duration ({max_highlight_duration:.2f})"
            print(f"[timeline_limited] {e.get('type','?').upper()} {e['start']:.2f}-{e['end']:.2f} {reason}")
            continue
        selected.append(e)
        used_time += event_duration
        print(f"[timeline_limited] ADD {e.get('type','?').upper()} {e['start']:.2f}-{e['end']:.2f} used_time={used_time:.2f}")
        if used_time >= max_highlight_duration:
            print(f"[timeline_limited] REACHED max_highlight_duration ({max_highlight_duration:.2f})")
            break
    for e in all_events:
        if "_priority" in e: del e["_priority"]
    # 4. Build final timeline
    timeline.extend(selected)
    if end_event:
        timeline.append(end_event)
    return timeline
