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

st.header("1. Upload or Download Football Match Video")

tab1, tab2 = st.tabs(["Upload Video", "Download via Link"])

# --- Upload Tab ---
with tab1:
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

# --- Download Tab ---
with tab2:
    import json
    video_url = st.text_input("Paste video link (YouTube, etc.)")
    quality = None
    video_name_dl = None
    video_path_dl = None
    if video_url:
        # Get available formats using yt-dlp
        with st.spinner("Fetching available qualities..."):
            try:
                cmd = ["yt-dlp", "-F", video_url, "--print-json"]
                result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                lines = result.stdout.strip().split('\n')
                info = json.loads(lines[-1])
                formats = info.get("formats", [])
                mp4_formats = [f for f in formats if f.get("ext") == "mp4" and f.get("vcodec") != "none" and f.get("acodec") != "none"]
                quality_options = [f"{f['format_id']} - {f['format_note'] or f['resolution'] or ''}" for f in mp4_formats]
                format_id_map = {f"{f['format_id']} - {f['format_note'] or f['resolution'] or ''}": f['format_id'] for f in mp4_formats}
                if quality_options:
                    quality = st.selectbox("Select quality", quality_options)
                else:
                    st.warning("No suitable mp4 formats found.")
            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")
    if video_url and quality:
        if st.button("Download Video"):
            with st.spinner("Downloading video..."):
                try:
                    format_id = format_id_map[quality]
                    outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                    cmd = ["yt-dlp", "-f", format_id, "-o", outtmpl, video_url]
                    subprocess.run(cmd, check=True)
                    result = subprocess.run(["yt-dlp", "--get-filename", "-f", format_id, "-o", outtmpl, video_url], capture_output=True, text=True, check=True)
                    video_path_dl = result.stdout.strip()
                    video_name_dl = os.path.basename(video_path_dl)
                    st.success(f"Downloaded: {video_name_dl}")
                    log(f"Video downloaded: {video_name_dl}")
                except Exception as e:
                    st.warning(f"Download failed: {e}")

# Use uploaded or downloaded video for next steps
video_path = video_path if 'video_path' in locals() and video_path else video_path_dl if 'video_path_dl' in locals() and video_path_dl else None
video_name = video_name if 'video_name' in locals() and video_name else video_name_dl if 'video_name_dl' in locals() and video_name_dl else None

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

# SECTION 1: VIDEO UPLOAD OR DOWNLOAD
st.header("1. Upload or Download Football Match Video")

tab1, tab2 = st.tabs(["Upload Video", "Download via Link"])

# --- Upload Tab ---
with tab1:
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

# --- Download Tab ---
with tab2:
    import subprocess
    import json
    video_url = st.text_input("Paste video link (YouTube, etc.)")
    quality = None
    video_name_dl = None
    video_path_dl = None
    if video_url:
        # Get available formats using yt-dlp
        with st.spinner("Fetching available qualities..."):
            try:
                cmd = ["yt-dlp", "-F", video_url, "--print-json"]
                result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                # Parse the last JSON object (yt-dlp prints one per format, last is video info)
                lines = result.stdout.strip().split('\n')
                info = json.loads(lines[-1])
                formats = info.get("formats", [])
                # Filter for mp4 video+audio formats
                mp4_formats = [f for f in formats if f.get("ext") == "mp4" and f.get("vcodec") != "none" and f.get("acodec") != "none"]
                quality_options = [f"{f['format_id']} - {f['format_note'] or f['resolution'] or ''}" for f in mp4_formats]
                format_id_map = {f"{f['format_id']} - {f['format_note'] or f['resolution'] or ''}": f['format_id'] for f in mp4_formats}
                if quality_options:
                    quality = st.selectbox("Select quality", quality_options)
                else:
                    st.warning("No suitable mp4 formats found.")
            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")
    if video_url and quality:
        if st.button("Download Video"):
            with st.spinner("Downloading video..."):
                try:
                    format_id = format_id_map[quality]
                    # Download to data/raw_videos/
                    outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                    cmd = ["yt-dlp", "-f", format_id, "-o", outtmpl, video_url]
                    subprocess.run(cmd, check=True)
                    # Find the downloaded file (get info again)
                    result = subprocess.run(["yt-dlp", "--get-filename", "-f", format_id, "-o", outtmpl, video_url], capture_output=True, text=True, check=True)
                    video_path_dl = result.stdout.strip()
                    video_name_dl = os.path.basename(video_path_dl)
                    st.success(f"Downloaded: {video_name_dl}")
                    log(f"Video downloaded: {video_name_dl}")
                except Exception as e:
                    st.warning(f"Download failed: {e}")

# Use uploaded or downloaded video for next steps
video_path = video_path if 'video_path' in locals() and video_path else video_path_dl if 'video_path_dl' in locals() and video_path_dl else None
video_name = video_name if 'video_name' in locals() and video_name else video_name_dl if 'video_name_dl' in locals() and video_name_dl else None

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
