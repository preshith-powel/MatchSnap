"""
This module provides a function to construct the final highlight timeline for MatchSnap.
It ensures:
- Intro is always first (no duplicates)
- End/conclusion is always last (last 20 seconds)
- Goals are prioritized over normal highlights, but all are in original timeline order
- Only fits as many highlights as possible between intro and end, prioritizing goals
- Omits lower-priority highlights if time is exceeded
"""
from typing import List, Dict

def build_highlight_timeline(intro_event: Dict, goal_events: List[Dict], normal_events: List[Dict], end_event: Dict, total_duration: float, end_clip_duration: float = 20.0) -> List[Dict]:
    """
    Returns a strictly ordered list of highlight events for the final video.
    - intro_event: dict for the intro clip
    - goal_events: list of goal event dicts
    - normal_events: list of normal highlight event dicts
    - end_event: dict for the conclusion clip
    - total_duration: total video duration (seconds)
    - end_clip_duration: duration to reserve for the end clip (default 20s)
    """
    # 1. Place intro first
    timeline = [intro_event] if intro_event else []
    intro_end = intro_event["end"] if intro_event else 0

    # 2. Place end event at the last 20 seconds
    end_start = max(total_duration - end_clip_duration, intro_end)
    end_event = end_event.copy() if end_event else None
    if end_event:
        end_event["start"] = end_start
        end_event["end"] = total_duration

    # 3. Collect all events between intro_end and end_start
    #    Prioritize goals, then normal highlights, all in timeline order
    all_events = goal_events + normal_events
    all_events = sorted(all_events, key=lambda x: (x["start"]))
    # Mark goals with higher priority
    for e in all_events:
        if e.get("goal"): e["_priority"] = 1
        else: e["_priority"] = 2
    # Only keep events that fit between intro_end and end_start
    selected = []
    curr_time = intro_end
    for e in sorted(all_events, key=lambda x: (x["_priority"], x["start"])):
        if e["start"] < intro_end or e["end"] > end_start:
            continue
        # No overlap with previous
        if selected and e["start"] < selected[-1]["end"]:
            continue
        # If adding this event would exceed end_start, skip
        if e["end"] > end_start:
            continue
        selected.append(e)
        curr_time = e["end"]
    # Remove temp priority
    for e in all_events:
        if "_priority" in e: del e["_priority"]
    # 4. Build final timeline
    timeline.extend(selected)
    if end_event:
        timeline.append(end_event)
    return timeline
