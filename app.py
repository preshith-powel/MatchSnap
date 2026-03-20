import streamlit as st
import os
import subprocess
import threading
import queue
import time
import json
from pathlib import Path


st.set_page_config(page_title="MatchSnap – Automated Football Highlight Generator", layout="centered")
st.title("MatchSnap – Automated Football Highlight Generator")
st.write("Upload a full football match video and automatically generate highlight clips.")


# ------------------------------------------------
# Helpers
# ------------------------------------------------

def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)
    st.success(msg)


def run_pipeline_threaded(video_path, audio_path, pq):
    """Runs main.py in a background thread, pushes progress to queue."""
    try:
        cmd = ["python", "main.py", video_path, audio_path]
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1
        )
        eta = None
        status = None
        for line in process.stdout:
            if line.startswith("PROGRESS:"):
                try:
                    percent = int(line.split(":")[1].strip())
                    pq.put(("progress", percent, eta, status))
                except Exception:
                    pass
            elif line.startswith("ETA:"):
                eta = line.split(":", 1)[1].strip()
            elif line.startswith("STATUS:"):
                status = line.split(":", 1)[1].strip()
            elif line.strip() and not any(
                line.startswith(p) for p in ("PROGRESS:", "ETA:", "STATUS:")
            ):
                pq.put(("log", line.strip(), None, None))
        process.wait()
        pq.put(("done", 100, eta, status))
    except Exception as e:
        pq.put(("error", str(e), None, None))


def render_pipeline_runner(video_path, audio_path, state_prefix):
    """
    Renders Generate Highlights button + progress + Section 4 output.
    state_prefix keeps upload/download tabs independent in session state.
    """
    ready_key  = f"{state_prefix}_highlights_ready"
    video_name = Path(video_path).stem

    st.session_state.setdefault(ready_key, False)

    st.header("3. Generate Highlights")

    if not st.session_state[ready_key]:
        if st.button("Generate Highlights", key=f"{state_prefix}_gen_btn"):
            pq           = queue.Queue()
            progress_bar = st.progress(0, text="Starting pipeline...")
            status_ph    = st.empty()

            t = threading.Thread(
                target=run_pipeline_threaded,
                args=(video_path, audio_path, pq),
                daemon=True
            )
            t.start()

            finished = False
            while not finished:
                try:
                    kind, val, eta, status = pq.get(timeout=0.2)

                    if kind == "progress":
                        bar_text = f"Analyzing... {val}%"
                        if eta:
                            bar_text += f"  |  ETA: {eta}"
                        progress_bar.progress(val, text=bar_text)
                        if status:
                            status_ph.info(status)

                    elif kind == "log":
                        log(val)

                    elif kind == "done":
                        progress_bar.progress(100, text="Pipeline complete!")
                        st.success("Highlights generated!")
                        log("Highlights generated")
                        st.session_state[ready_key] = True
                        finished = True

                    elif kind == "error":
                        status_ph.warning(f"Pipeline failed: {val}")
                        log(f"Pipeline failed: {val}")
                        finished = True

                except queue.Empty:
                    if not t.is_alive():
                        finished = True
                time.sleep(0.1)

    # Section 4: show output once ready
    if st.session_state[ready_key]:
        final_video_path = os.path.join("outputs", f"{video_name}_final_highlights.mp4")
        st.header("4. Final Highlight Video")
        if os.path.exists(final_video_path):
            st.video(final_video_path)
            st.write(f"File: {os.path.basename(final_video_path)}")
            with open(final_video_path, "rb") as f:
                st.download_button(
                    "Download Highlights", f,
                    file_name=os.path.basename(final_video_path),
                    key=f"{state_prefix}_dl_btn"
                )
            log("Final video ready")
        else:
            st.warning("Final highlight video not found. Check pipeline output above.")


# ------------------------------------------------
# Section 1: Upload or Download
# ------------------------------------------------

st.header("1. Upload or Download Football Match Video")
tab1, tab2 = st.tabs(["Upload Video", "Download via Link"])


# ── Upload Tab ────────────────────────────────────────────────────────────────
with tab1:
    video_file = st.file_uploader("Upload .mp4 video", type=["mp4"])

    if video_file:
        os.makedirs("data/raw_videos", exist_ok=True)
        video_path_up = os.path.join("data", "raw_videos", video_file.name)

        with open(video_path_up, "wb") as f:
            f.write(video_file.read())
        log(f"Video uploaded: {video_file.name}")

        audio_path_up = os.path.splitext(video_path_up)[0] + ".wav"

        st.header("2. Audio Extraction")
        if not os.path.exists(audio_path_up):
            with st.spinner("Extracting audio..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", video_path_up,
                         "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1",
                         audio_path_up],
                        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                    )
                    st.success("Audio extraction complete")
                    log(f"Audio extracted: {Path(audio_path_up).name}")
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")
        else:
            st.success("Audio already extracted")

        render_pipeline_runner(video_path_up, audio_path_up, state_prefix="upload")


# ── Download Tab ──────────────────────────────────────────────────────────────
with tab2:
    video_url_raw = st.text_input("Paste video link (YouTube, etc.)")

    def clean_youtube_url(url):
        if "youtube.com" in url or "youtu.be" in url:
            return url.split("?")[0]
        return url

    cleaned_video_url = clean_youtube_url(video_url_raw) if video_url_raw else None
    quality = None

    if cleaned_video_url:
        with st.spinner("Fetching available qualities..."):
            try:
                result = subprocess.run(
                    ["yt-dlp", "-F", cleaned_video_url, "--print-json"],
                    capture_output=True, text=True, check=True
                )
                lines       = result.stdout.strip().split('\n')
                info        = json.loads(lines[-1])
                formats     = info.get("formats", [])
                mp4_formats = [
                    f for f in formats
                    if f.get("ext") == "mp4" and f.get("vcodec") != "none"
                ]

                def label_for_format(f):
                    res    = f.get('format_note') or f.get('resolution') or ''
                    fps    = f.get('fps')
                    vcodec = f.get('vcodec')
                    acodec = f.get('acodec')
                    typ    = 'audio+video' if acodec != 'none' else 'video-only'
                    label  = f"{res} ({typ}, {vcodec or ''}{',' if fps else ''}{str(fps)+'fps' if fps else ''})"
                    return label.strip(', ')

                quality_options = [label_for_format(f) for f in mp4_formats]
                format_id_map   = {label_for_format(f): f['format_id'] for f in mp4_formats}

                if quality_options:
                    quality = st.selectbox("Select quality", quality_options)
                else:
                    st.warning("No suitable mp4 formats found.")

            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")

    # Download state
    st.session_state.setdefault('download_complete', False)
    st.session_state.setdefault('downloaded_video_path', None)
    st.session_state.setdefault('downloaded_video_name', None)
    st.session_state.setdefault('proceed_ready', False)
    st.session_state.setdefault('dl_video_processed', False)

    if cleaned_video_url and quality:
        if not st.session_state['download_complete']:
            if st.button("Download Video"):
                log(f"Starting download: {cleaned_video_url} [{quality}]")
                pq           = queue.Queue()
                progress_bar = st.progress(0, text="Download progress")
                status_ph    = st.empty()

                def run_yt_dlp():
                    try:
                        fmt     = format_id_map[quality]
                        outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                        cmd     = [
                            "yt-dlp", "-f", fmt, "-o", outtmpl, cleaned_video_url,
                            "--progress-template", "%(progress._percent_str)s|%(progress._eta_str)s"
                        ]
                        process = subprocess.Popen(
                            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1
                        )
                        for line in process.stdout:
                            if '%' in line:
                                try:
                                    pct = float(line.split('%')[0].strip())
                                    pq.put(pct)
                                except Exception:
                                    pass
                        process.wait()
                        pq.put(100.0)
                    except Exception as e:
                        pq.put(f"error:{e}")

                t = threading.Thread(target=run_yt_dlp, daemon=True)
                t.start()
                finished = False
                while not finished:
                    try:
                        item = pq.get(timeout=0.2)
                        if isinstance(item, (float, int)):
                            progress_bar.progress(int(item), text=f"Download progress: {int(item)}%")
                            if int(item) >= 100:
                                finished = True
                        elif isinstance(item, str) and item.startswith("error:"):
                            status_ph.warning(f"Download failed: {item[6:]}")
                            finished = True
                    except queue.Empty:
                        if not t.is_alive():
                            finished = True
                    time.sleep(0.1)

                # Resolve filename
                try:
                    fmt     = format_id_map[quality]
                    outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                    res     = subprocess.run(
                        ["yt-dlp", "--get-filename", "-f", fmt, "-o", outtmpl, cleaned_video_url],
                        capture_output=True, text=True, check=True
                    )
                    dl_path = res.stdout.strip()
                    st.session_state['downloaded_video_path'] = dl_path
                    st.session_state['downloaded_video_name'] = os.path.basename(dl_path)
                    st.session_state['download_complete']     = True
                    log("Download complete!")
                except Exception as e:
                    st.warning(f"Could not determine downloaded file: {e}")

    if st.session_state['download_complete']:
        st.success(f"Downloaded: {st.session_state['downloaded_video_name']}")
        st.video(st.session_state['downloaded_video_path'])

        if not st.session_state['proceed_ready']:
            if st.button("Proceed"):
                st.session_state['proceed_ready'] = True

    if st.session_state['proceed_ready'] and not st.session_state['dl_video_processed']:
        dl_video_path = st.session_state['downloaded_video_path']
        dl_audio_path = os.path.splitext(dl_video_path)[0] + ".wav"

        st.header("2. Audio Extraction")
        if not os.path.exists(dl_audio_path):
            with st.spinner("Extracting audio..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", dl_video_path,
                         "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1",
                         dl_audio_path],
                        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                    )
                    st.success("Audio extraction complete")
                    log(f"Audio extracted: {Path(dl_audio_path).name}")
                    st.session_state['dl_video_processed'] = True
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")
        else:
            st.success("Audio already extracted")
            st.session_state['dl_video_processed'] = True

    if st.session_state['dl_video_processed']:
        dl_video_path = st.session_state['downloaded_video_path']
        dl_audio_path = os.path.splitext(dl_video_path)[0] + ".wav"
        render_pipeline_runner(dl_video_path, dl_audio_path, state_prefix="download")


# ------------------------------------------------
# Section 5: Event Log
# ------------------------------------------------

st.header("5. Event Log")
if "event_log" in st.session_state:
    for msg in st.session_state["event_log"]:
        st.write(msg)
else:
    st.write("No events yet.")