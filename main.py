    import cv2
    import numpy as np

    from src.modules.video_loader import VideoLoader
    from src.modules.audio_module import AudioAnalyzer
    from src.modules.ocr_module import ScoreboardOCR
    from highlight_exporter import generate_highlights


    VIDEO_PATH = "data/raw_videos/sample1.mp4"
    AUDIO_PATH = "data/raw_videos/audio.wav"


    loader = VideoLoader(VIDEO_PATH)
    audio = AudioAnalyzer(AUDIO_PATH)
    ocr = ScoreboardOCR()

    fps, total_frames, duration = loader.info()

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
    # Replay frame detection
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


    # ------------------------------------------------
    # Replay confirmation
    # ------------------------------------------------

    def replay_confirmation(event_time):

        loader.cap.set(cv2.CAP_PROP_POS_FRAMES,int(event_time*fps))

        for i in range(int(12*fps)):

            ret,frame=loader.cap.read()

            if not ret:
                break

            if detect_replay_frame(frame):
                return True

        return False


    # ------------------------------------------------
    # Find gameplay start
    # ------------------------------------------------

    def find_wide_start(time):

        start=max(0,time-10)

        loader.cap.set(cv2.CAP_PROP_POS_FRAMES,int(start*fps))

        for i in range(int(10*fps)):

            ret,frame=loader.cap.read()

            if not ret:
                break

            if is_wide_gameplay_frame(frame):
                return start+i/fps

        return max(0,time-6)


    # ------------------------------------------------
    # Detect broadcast cut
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
    # Scoreboard visible
    # ------------------------------------------------

    def scoreboard_visible(frame):

        score,conf=ocr.extract_score(frame)

        if score is None:
            return False

        if conf<0.8:
            return False

        return True


    # ------------------------------------------------
    # Detect full time whistle
    # ------------------------------------------------

    def detect_fulltime():

        start_time=duration-300

        loader.cap.set(cv2.CAP_PROP_POS_FRAMES,int(start_time*fps))

        missing_start=None

        for i in range(int(300*fps)):

            ret,frame=loader.cap.read()

            if not ret:
                break

            t=start_time+i/fps

            visible=scoreboard_visible(frame)

            if not visible:

                if missing_start is None:
                    missing_start=t

                if t-missing_start>30:
                    return missing_start

            else:
                missing_start=None

        return None


    # ------------------------------------------------
    # Frame scan
    # ------------------------------------------------

    for frame_id,frame in loader.frame_generator(step=10):

        time_sec=frame_id/fps

        progress=min(100,(frame_id/total_frames)*100)

        print(
            f"\rProgress: {progress:5.1f}% | "
            f"Frame {frame_id}/{total_frames} | "
            f"Time {sec_to_hms(time_sec)}",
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
                "frame":frame
            })

        prev_frame=frame

        # goal detection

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

                goal_events.append({
                    "center":time_sec,
                    "start":start,
                    "end":end2,
                    "priority":100,
                    "goal":True
                })

            prev_score=score


    print("\n\nFrame scan completed.")


    # ------------------------------------------------
    # thresholds
    # ------------------------------------------------

    visual_vals=[f["visual"] for f in frames_data]
    audio_vals=[f["audio"] for f in frames_data]

    audio_threshold=np.mean(audio_vals)+2.5*np.std(audio_vals)


    # ------------------------------------------------
    # highlight detection
    # ------------------------------------------------

    last_event=-30

    for f in frames_data:

        if f["audio"]>audio_threshold:

            t=f["time"]

            if t-last_event<30:
                continue

            frame=f["frame"]

            goalpost=detect_goalpost(frame)
            attack=detect_attacking_zone(frame)

            start=find_wide_start(t-5)
            end=detect_next_cut(t)

            priority=40

            if goalpost:
                priority=70

            if attack:
                priority+=20

            if replay_confirmation(t):
                priority+=20

            events.append({
                "center":t,
                "start":start,
                "end":end,
                "priority":priority,
                "goal":False
            })

            last_event=t


    # ------------------------------------------------
    # intro clip
    # ------------------------------------------------

    intro_event={
        "center":9,
        "start":4,
        "end":14,
        "priority":200
    }


    # ------------------------------------------------
    # fulltime clip
    # ------------------------------------------------

    whistle=detect_fulltime()

    end_event=None

    if whistle is not None:

        start=max(0,whistle-3)

        c1=detect_next_cut(whistle)
        c2=detect_next_cut(c1)
        c3=detect_next_cut(c2)
        c4=detect_next_cut(c3)

        end_event={
            "center":whistle,
            "start":start,
            "end":c4,
            "priority":190
        }


    # ------------------------------------------------
    # build final sequence
    # ------------------------------------------------

    events.extend(goal_events)

    events=sorted(events,key=lambda x:x["start"])


    filtered=[]
    last_end=-999

    for e in events:

        if e.get("goal",False):
            filtered.append(e)
            last_end=e["end"]
            continue

        if e["start"]-last_end>=30:
            filtered.append(e)
            last_end=e["end"]


    final_events=[intro_event]+filtered

    if end_event:
        final_events.append(end_event)


    print("\nFinal highlight list:\n")

    for e in final_events:

        print(
            sec_to_hms(e["start"]),
            "→",
            sec_to_hms(e["end"])
        )


    generate_highlights(VIDEO_PATH,final_events)