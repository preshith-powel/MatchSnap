import streamlit as st
import os
import subprocess
import json
from pathlib import Path

st.set_page_config(page_title="MatchSnap – Automated Football Highlight Generator", layout="centered")

st.title("MatchSnap – Automated Football Highlight Generator")
st.write("Upload a full football match video and automatically generate highlight clips.")

# Event log
def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)
    st.success(msg)

st.header("1. Upload or Download Football Match Video")
tab1, tab2 = st.tabs(["Upload Video", "Download via Link"])

# --- Upload Tab ---
with tab1:
    video_file = st.file_uploader("Upload .mp4 video", type=["mp4"])
    video_path = None
    video_name = None
    audio_path = None
    if video_file:
        video_name = video_file.name
        video_path = os.path.join("data", "raw_videos", video_name)
        with open(video_path, "wb") as f:
            f.write(video_file.read())
        log(f"Video uploaded: {video_name}")
        audio_path = os.path.splitext(video_path)[0] + ".wav"

# --- Download Tab ---
with tab2:
    video_url_raw = st.text_input("Paste video link (YouTube, etc.)")
    # Strip query parameters for yt-dlp compatibility
    video_url = video_url_raw.split('?')[0] if video_url_raw else None
    # Strip query parameters for YouTube links for yt-dlp compatibility
    def clean_youtube_url(url):
        if "youtube.com" in url or "youtu.be" in url:
            return url.split("?")[0]
        return url
    cleaned_video_url = clean_youtube_url(video_url) if video_url else None
    quality = None
    video_name_dl = None
    video_path_dl = None
    if cleaned_video_url:
        with st.spinner("Fetching available qualities..."):
            try:
                cmd = ["yt-dlp", "-F", cleaned_video_url, "--print-json"]
                result = subprocess.run(cmd, capture_output=True, text=True, check=True)
                lines = result.stdout.strip().split('\n')
                info = json.loads(lines[-1])
                formats = info.get("formats", [])
                mp4_formats = [f for f in formats if f.get("ext") == "mp4" and f.get("vcodec") != "none"]
                def label_for_format(f):
                    res = f.get('format_note') or f.get('resolution') or ''
                    fps = f.get('fps')
                    vcodec = f.get('vcodec')
                    acodec = f.get('acodec')
                    typ = 'audio+video' if acodec != 'none' else 'video-only'
                    label = f"{res} ({typ}, {vcodec or ''}{',' if fps else ''}{str(fps)+'fps' if fps else ''})"
                    return label.strip(', ')
                quality_options = [label_for_format(f) for f in mp4_formats]
                format_id_map = {label_for_format(f): f['format_id'] for f in mp4_formats}
                if quality_options:
                    quality = st.selectbox("Select quality", quality_options)
                else:
                    st.warning("No suitable mp4 formats found.")
            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")
    if cleaned_video_url and quality:
        # Download state management
        if 'download_complete' not in st.session_state:
            st.session_state['download_complete'] = False
        if 'downloaded_video_path' not in st.session_state:
            st.session_state['downloaded_video_path'] = None
        if 'proceed_ready' not in st.session_state:
            st.session_state['proceed_ready'] = False
        if 'video_processed' not in st.session_state:
            st.session_state['video_processed'] = False
        if 'highlights_ready' not in st.session_state:
            st.session_state['highlights_ready'] = False

        if not st.session_state['download_complete']:
            if st.button("Download Video"):
                import threading
                import queue
                import time
                log(f"Starting download: {video_url} [{quality}]")
                progress_queue = queue.Queue()
                progress_bar = st.progress(0, text="Download progress")
                status_placeholder = st.empty()
                with st.spinner("Downloading video..."):
                    def run_yt_dlp_with_progress():
                        try:
                            format_id = format_id_map[quality]
                            outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                            cmd = ["yt-dlp", "-f", format_id, "-o", outtmpl, video_url, "--progress-template", "%(progress._percent_str)s|%(progress._eta_str)s"]
                            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
                            percent = 0
                            for line in process.stdout:
                                if '%' in line:
                                    try:
                                        percent_str = line.split('%')[0].strip()
                                        percent = float(percent_str)
                                        progress_queue.put(percent)
                                        log(f"Download progress: {int(percent)}%")
                                    except Exception:
                                        pass
                            process.wait()
                            progress_queue.put(100)
                            log("Download complete!")
                        except Exception as e:
                            progress_queue.put(f"error:{e}")
                            log(f"Download error: {e}")
                    thread = threading.Thread(target=run_yt_dlp_with_progress)
                    thread.start()
                    finished = False
                    while not finished:
                        try:
                            item = progress_queue.get(timeout=0.2)
                            if isinstance(item, float) or isinstance(item, int):
                                progress_bar.progress(int(item), text=f"Download progress: {int(item)}%")
                                if int(item) >= 100:
                                    finished = True
                            elif isinstance(item, str) and item.startswith("error:"):
                                status_placeholder.warning(f"Download failed: {item[6:]}")
                                finished = True
                        except queue.Empty:
                            if not thread.is_alive():
                                finished = True
                        time.sleep(0.1)
                # Get downloaded file path
                try:
                    format_id = format_id_map[quality]
                    outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                    result = subprocess.run(["yt-dlp", "--get-filename", "-f", format_id, "-o", outtmpl, video_url], capture_output=True, text=True, check=True)
                    video_path_dl = result.stdout.strip()
                    video_name_dl = os.path.basename(video_path_dl)
                    st.session_state['downloaded_video_path'] = video_path_dl
                    st.session_state['downloaded_video_name'] = video_name_dl
                    st.session_state['download_complete'] = True
                except Exception as e:
                    status_placeholder.warning(f"Could not determine downloaded file: {e}")

        # After download complete, show preview and proceed
        if st.session_state['download_complete']:
            st.success(f"Downloaded: {st.session_state['downloaded_video_name']}")
            st.video(st.session_state['downloaded_video_path'])
            if not st.session_state['proceed_ready']:
                if st.button("Proceed"):
                    st.session_state['proceed_ready'] = True

        # After proceed, extract/merge audio and video
        if st.session_state['proceed_ready'] and not st.session_state['video_processed']:
            video_path = st.session_state['downloaded_video_path']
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
                        st.session_state['video_processed'] = True
                    except Exception as e:
                        st.warning(f"Audio extraction failed: {e}")
            else:
                st.success("Audio already extracted")
                st.session_state['video_processed'] = True

        # After video processed, show generate highlights button
        if st.session_state['video_processed']:
            if not st.session_state['highlights_ready']:
                if st.button("Generate Highlights"):
                    import threading
                    import queue
                    import time
                    progress_queue = queue.Queue()
                    progress_bar = st.progress(0, text="Highlight generation progress")
                    status_placeholder = st.empty()
                    def run_highlight_generation():
                        try:
                            cmd = ["python", "main.py", st.session_state['downloaded_video_path'], os.path.splitext(st.session_state['downloaded_video_path'])[0] + ".wav"]
                            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
                            eta = None
                            status = None
                            for line in process.stdout:
                                if line.startswith("PROGRESS:"):
                                    try:
                                        percent = int(line.split(":")[1].strip())
                                        progress_queue.put((percent, eta, status))
                                    except Exception:
                                        pass
                                elif line.startswith("ETA:"):
                                    eta = line.split(":",1)[1].strip()
                                elif line.startswith("STATUS:"):
                                    status = line.split(":",1)[1].strip()
                                elif "Highlights generated" in line:
                                    progress_queue.put((100, eta, status))
                                elif line.strip():
                                    # Only log important events, not progress/status/ETA
                                    if not (line.startswith("PROGRESS:") or line.startswith("ETA:") or line.startswith("STATUS:")):
                                        log(line.strip())
                            process.wait()
                            progress_queue.put(100)
                        except Exception as e:
                            progress_queue.put(f"error:{e}")
                    thread = threading.Thread(target=run_highlight_generation)
                    thread.start()
                    finished = False
                    while not finished:
                        try:
                            item = progress_queue.get(timeout=0.2)
                            if isinstance(item, tuple):
                                percent, eta, status = item
                                bar_text = f"Highlight generation progress: {percent}%"
                                if eta:
                                    bar_text += f" | ETA: {eta}"
                                if status:
                                    status_placeholder.info(status)
                                progress_bar.progress(percent, text=bar_text)
                                if percent >= 100:
                                    finished = True
                                    st.success("Highlights generated!")
                                    log("Pipeline started")
                                    log("Highlights generated")
                                    st.session_state['highlights_ready'] = True
                            elif isinstance(item, str) and item.startswith("error:"):
                                status_placeholder.warning(f"Highlight generation failed: {item[6:]}")
                                finished = True
                        except queue.Empty:
                            if not thread.is_alive():
                                finished = True
                        time.sleep(0.1)
            # After highlights ready, show download
            if st.session_state['highlights_ready']:
                final_video_path = os.path.join("outputs", f"{Path(st.session_state['downloaded_video_name']).stem}_final_highlights.mp4")
                if os.path.exists(final_video_path):
                    st.header("4. Final Highlight Video")
                    st.video(final_video_path)
                    st.write(f"File: {os.path.basename(final_video_path)}")
                    with open(final_video_path, "rb") as f:
                        st.download_button("Download Highlights", f, file_name=os.path.basename(final_video_path))
                    log("Final video ready")
                else:
                    st.warning("Final highlight video not found yet.")

        # SECTION 3: RUN MATCHSNAP PIPELINE
        if 'video_path' in locals() and 'audio_path' in locals() and video_path and audio_path:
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
pipeline_run = False
if video_path and audio_path:
    st.header("3. Generate Highlights")
    if st.button("Generate Highlights"):
        with st.spinner("Running MatchSnap pipeline..."):
            try:
                log(f"Starting highlight generation for {video_name}")
                result = subprocess.run(["python", "main.py", video_path, audio_path], capture_output=True, text=True, check=True)
                st.success("Highlights generated!")
                log("Pipeline started")
                log("Highlights generated")
                # Show output in event log
                if result.stdout:
                    log(result.stdout)

                if result.stderr:
                    log(f"stderr: {result.stderr}")
                pipeline_run = True
            except Exception as e:
                st.warning(f"Pipeline failed: {e}")
                log(f"Pipeline failed: {e}")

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
        st.warning("Final highlight video not found or not ready yet.")

# SECTION 5: EVENT LOG PANEL
st.header("5. Event Log")
if "event_log" in st.session_state:
    for msg in st.session_state["event_log"]:
        st.write(msg)
else:
    st.write("No events yet.")
