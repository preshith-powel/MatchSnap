import streamlit as st
st.set_option('server.maxUploadSize', 2000)  # Set upload limit to 2GB
import os
import subprocess
from pathlib import Path

st.set_page_config(page_title="MatchSnap – Automated Football Highlight Generator", layout="centered")

st.title("MatchSnap – Automated Football Highlight Generator")
st.write("Upload a full football match video and automatically generate highlight clips.")

# Event log
log_messages = []
def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)
    st.success(msg)

# SECTION 1: VIDEO UPLOAD
st.header("1. Upload Football Match Video")
video_file = st.file_uploader("Upload .mp4 video", type=["mp4"])
video_path = None
video_name = None
if video_file:
    video_name = video_file.name
    video_path = os.path.join("data", "raw_videos", video_name)
    with open(video_path, "wb") as f:
        f.write(video_file.read())
    st.success(f"Uploaded: {video_name} ({video_file.size // 1024} KB)")
    log(f"Video uploaded: {video_name}")

# SECTION 2: AUDIO EXTRACTION
if video_path:
    audio_path = os.path.splitext(video_path)[0] + ".wav"
    if not os.path.exists(audio_path):
        with st.spinner("Extracting audio..."):
            ffmpeg_cmd = [
                "ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1", audio_path
            ]
            try:
                subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                st.success("Audio extraction complete")
                log(f"Audio extracted: {os.path.basename(audio_path)}")
            except Exception as e:
                st.warning(f"Audio extraction failed: {e}")
    else:
        st.success("Audio already extracted")

# SECTION 3: RUN MATCHSNAP PIPELINE
pipeline_run = False
if video_path:
    st.header("3. Generate Highlights")
    if st.button("Generate Highlights"):
        with st.spinner("Running MatchSnap pipeline..."):
            try:
                subprocess.run(["python", "main.py"], check=True)
                st.success("Highlights generated!")
                log("Pipeline started")
                log("Highlights generated")
                pipeline_run = True
            except Exception as e:
                st.warning(f"Pipeline failed: {e}")

# SECTION 4: DISPLAY FINAL HIGHLIGHT VIDEO
if video_name:
    final_video_path = os.path.join("outputs", f"{Path(video_name).stem}_final_highlights.mp4")
    if os.path.exists(final_video_path):
        st.header("4. Final Highlight Video")
        st.video(final_video_path)
        st.write(f"File: {os.path.basename(final_video_path)}")
        with open(final_video_path, "rb") as f:
            st.download_button("Download Highlights", f, file_name=os.path.basename(final_video_path))
        log("Final video ready")
    else:
        st.warning("Final highlight video not found yet.")


import streamlit as st
st.set_option('server.maxUploadSize', 2000)  # Set upload limit to 2GB

st.title("MatchSnap – Automated Football Highlight Generator")
st.write("Upload a full football match video and automatically generate highlight clips.")

# Event log
def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)
    st.success(msg)

# SECTION 1: VIDEO UPLOAD
st.header("1. Upload Football Match Video")
video_file = st.file_uploader("Upload .mp4 video", type=["mp4"])
video_path = None
video_name = None
if video_file:
    video_name = video_file.name
    video_path = os.path.join("data", "raw_videos", video_name)
    with open(video_path, "wb") as f:
        f.write(video_file.read())
    st.success(f"Uploaded: {video_name} ({video_file.size // 1024} KB)")
    log(f"Video uploaded: {video_name}")

# SECTION 2: AUDIO EXTRACTION
audio_path = None
if video_path:
    audio_path = os.path.splitext(video_path)[0] + ".wav"
    if not os.path.exists(audio_path):
        with st.spinner("Extracting audio..."):
            ffmpeg_cmd = [
                "ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1", audio_path
            ]
            try:
                subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                st.success("Audio extraction complete")
                log(f"Audio extracted: {os.path.basename(audio_path)}")
            except Exception as e:
                st.warning(f"Audio extraction failed: {e}")
    else:
        st.success("Audio already extracted")

# SECTION 3: RUN MATCHSNAP PIPELINE
pipeline_run = False
if video_path and audio_path:
    st.header("3. Generate Highlights")
    if st.button("Generate Highlights"):
        with st.spinner("Running MatchSnap pipeline..."):
            try:
                subprocess.run(["python", "main.py", video_path, audio_path], check=True)
                st.success("Highlights generated!")
                log("Pipeline started")
                log("Highlights generated")
                pipeline_run = True
            except Exception as e:
                st.warning(f"Pipeline failed: {e}")

# SECTION 4: DISPLAY FINAL HIGHLIGHT VIDEO
if video_name:
    final_video_path = os.path.join("outputs", f"{Path(video_name).stem}_final_highlights.mp4")
    if os.path.exists(final_video_path):
        st.header("4. Final Highlight Video")
        st.video(final_video_path)
        st.write(f"File: {os.path.basename(final_video_path)}")
        with open(final_video_path, "rb") as f:
            st.download_button("Download Highlights", f, file_name=os.path.basename(final_video_path))
        log("Final video ready")
    else:
        st.warning("Final highlight video not found yet.")

# SECTION 5: EVENT LOG PANEL
st.header("5. Event Log")
if "event_log" in st.session_state:
    for msg in st.session_state["event_log"]:
        st.write(msg)
else:
    st.write("No events yet.")
