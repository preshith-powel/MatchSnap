import streamlit as st
import os
import subprocess
import threading
import queue
import time
import json
import base64
from pathlib import Path


st.set_page_config(
    page_title="MatchSnap – Football Highlight Generator",
    layout="centered",
    initial_sidebar_state="collapsed"
)


# ── Load local assets as base64 ────────────────────────────────────
def img_to_b64(path):
    try:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()
    except:
        return ""


ASSETS_DIR   = "assets"
COVER_PATH   = os.path.join(ASSETS_DIR, "cover_image.jpg")

cover_b64 = img_to_b64(COVER_PATH)

cover_src = f"data:image/jpeg;base64,{cover_b64}" if cover_b64 else ""


# ── Full CSS ────────────────────────────────────────────────────────
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@700;900&family=DM+Sans:wght@300;400;500;600&display=swap');

/* Pink to white gradient background */
.stApp {{
    background: linear-gradient(135deg, #FF1493 0%, #FFB6D9 25%, #FFFFFF 100%);
    min-height: 100vh;
    font-family: 'DM Sans', sans-serif;
}}

#MainMenu, footer, header {{ visibility: hidden; }}
.block-container {{
    padding-top: 0 !important;
    padding-bottom: 3rem;
    position: relative;
    z-index: 1;
}}

/* Cover image strip */
.cover-strip {{
    width: 100%;
    display: block;
    margin-bottom: 1.5rem;
    border-bottom: 2px solid rgba(13,184,211,0.3);
}}
.cover-strip img {{
    width: 100%;
    max-height: 220px;
    object-fit: cover;
    object-position: center top;
    display: block;
}}

/* Hero */
.hero-badge {{
    display: inline-block;
    background: rgba(0, 0, 0, 0.1);
    color: #333333;
    border: 1px solid rgba(0, 0, 0, 0.2);
    font-family: 'DM Sans', sans-serif;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    padding: 0.3rem 0.9rem;
    border-radius: 20px;
    margin-bottom: 0.8rem;
}}
.hero-title {{
    font-family: 'Montserrat', sans-serif;
    font-size: 4rem;
    font-weight: 900;
    letter-spacing: 0.03em;
    color: #333333;
    line-height: 1.0;
    margin: 0;
    text-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}}
.hero-sub {{
    font-size: 1.05rem;
    color: #555555;
    font-weight: 400;
    margin-top: 0.5rem;
    margin-bottom: 1.5rem;
}}

/* Section labels */
.section-label {{
    font-family: 'Montserrat', sans-serif;
    font-size: 1.3rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: #FF1493;
    border-left: 4px solid #FF1493;
    padding-left: 0.75rem;
    margin-top: 1.8rem;
    margin-bottom: 0.8rem;
}}

/* Cards */
.snap-card {{
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid rgba(255, 20, 147, 0.2);
    border-radius: 14px;
    padding: 1.5rem;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    margin-bottom: 1rem;
    box-shadow: 0 4px 24px rgba(0, 0, 0, 0.1);
    color: #333333;
}}

/* Video preview card */
.preview-card {{
    background: rgba(255, 255, 255, 0.9);
    border: 1.5px solid rgba(255, 20, 147, 0.25);
    border-radius: 14px;
    padding: 1rem;
    backdrop-filter: blur(12px);
    margin-bottom: 1rem;
    box-shadow: 0 4px 24px rgba(255, 20, 147, 0.08);
    color: #333333;
}}
.preview-label {{
    font-family: 'DM Sans', sans-serif;
    font-size: 0.82rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #FF1493;
    margin-bottom: 0.6rem;
}}

/* Locked button notice */
.locked-notice {{
    background: rgba(255, 20, 147, 0.1);
    border: 1px dashed rgba(255, 20, 147, 0.4);
    border-radius: 8px;
    padding: 0.75rem 1rem;
    color: #FF1493;
    font-size: 0.88rem;
    font-family: 'DM Sans', sans-serif;
    text-align: center;
    margin-top: 0.5rem;
}}

.snap-divider {{
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(255, 20, 147, 0.4), transparent);
    margin: 1.5rem 0;
}}
.log-item {{
    font-size: 0.88rem;
    color: #FF1493;
    padding: 0.35rem 0.75rem;
    border-left: 3px solid #FF1493;
    background: rgba(255, 20, 147, 0.08);
    border-radius: 0 4px 4px 0;
    margin-bottom: 0.3rem;
    font-family: 'DM Sans', sans-serif;
}}

/* Buttons */
.stButton > button {{
    background: linear-gradient(135deg, #FF1493 0%, #FF69B4 100%) !important;
    color: #FFFFFF !important;
    font-family: 'Montserrat', sans-serif !important;
    font-weight: 700 !important;
    font-size: 1rem !important;
    letter-spacing: 0.05em !important;
    border: none !important;
    border-radius: 8px !important;
    padding: 0.65rem 2rem !important;
    box-shadow: 0 2px 16px rgba(255, 20, 147, 0.3) !important;
    transition: all 0.2s ease !important;
}}
.stButton > button:hover {{
    background: linear-gradient(135deg, #FF69B4 0%, #FF1493 100%) !important;
    transform: translateY(-2px) !important;
    box-shadow: 0 6px 20px rgba(255, 20, 147, 0.45) !important;
}}
.stButton > button:disabled {{
    background: rgba(255, 20, 147, 0.15) !important;
    color: rgba(255, 20, 147, 0.4) !important;
    cursor: not-allowed !important;
    transform: none !important;
    box-shadow: none !important;
}}

.stProgress > div > div {{ background: linear-gradient(90deg, #FF1493, #FF69B4) !important; }}

.stDownloadButton > button {{
    background: transparent !important;
    color: #FF1493 !important;
    border: 2px solid #FF1493 !important;
    font-family: 'DM Sans', sans-serif !important;
    font-weight: 600 !important;
    border-radius: 8px !important;
}}
.stDownloadButton > button:hover {{
    background: #FF1493 !important;
    color: #FFFFFF !important;
}}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {{
    background: rgba(255, 20, 147, 0.08) !important;
    border-radius: 10px !important;
    padding: 5px !important;
    border: 1px solid rgba(255, 20, 147, 0.15) !important;
}}
.stTabs [data-baseweb="tab"] {{
    font-family: 'DM Sans', sans-serif !important;
    font-weight: 500 !important;
    color: #555555 !important;
    border-radius: 7px !important;
}}
.stTabs [aria-selected="true"] {{
    background: rgba(255, 20, 147, 0.25) !important;
    color: #FF1493 !important;
}}

/* Inputs */
.stTextInput > div > div > input {{
    border: 1.5px solid rgba(255, 20, 147, 0.4) !important;
    border-radius: 8px !important;
    background: rgba(255, 255, 255, 0.8) !important;
    color: #333333 !important;
    font-family: 'DM Sans', sans-serif !important;
}}
.stTextInput > div > div > input::placeholder {{ color: #999999 !important; }}
.stSelectbox > div > div {{
    border: 1.5px solid rgba(255, 20, 147, 0.4) !important;
    border-radius: 8px !important;
    background: rgba(255, 255, 255, 0.8) !important;
    color: #333333 !important;
}}

/* File uploader */
[data-testid="stFileUploader"] {{
    background: rgba(255, 255, 255, 0.6) !important;
    border: 2px dashed rgba(255, 20, 147, 0.35) !important;
    border-radius: 12px !important;
    padding: 0.5rem !important;
}}

/* Success/warning */
.stSuccess {{
    background: rgba(255, 20, 147, 0.12) !important;
    border: 1px solid rgba(255, 20, 147, 0.3) !important;
    color: #FF1493 !important;
    border-radius: 8px !important;
}}
</style>
""", unsafe_allow_html=True)


# ── Cover Image (full width at top) ────────────────────────────────
if cover_src:
    st.markdown(f"""
    <div class="cover-strip">
        <img src="{cover_src}" alt="MatchSnap Cover"/>
    </div>
    """, unsafe_allow_html=True)


# ── Hero ───────────────────────────────────────────────────────────
st.markdown('<div class="hero-badge">⚽ MCA Project · La Liga · Automated AI</div>', unsafe_allow_html=True)
st.markdown('<h1 class="hero-title">MatchSnap</h1>', unsafe_allow_html=True)
st.markdown('<p class="hero-sub">Upload a full football match — get a highlight reel in minutes.</p>', unsafe_allow_html=True)
st.markdown('<div class="snap-divider"></div>', unsafe_allow_html=True)


# ── Helpers ────────────────────────────────────────────────────────

def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)


def run_pipeline_threaded(video_path, audio_path, pq):
    """
    Runs main.py in a thread, parses rich stdout into typed queue messages.
    Queue items: (kind, payload_dict)
    kinds: 'progress' | 'log' | 'done' | 'error'
    payload_dict for progress: {pct, frame, total_frames, elapsed, eta, status}
    """
    import re
    # e.g. "90.9% | Frame 142150/156454 | 01:34:46 / 01:44:18 | Elapsed 00:10:58 | ETA 00:01:06"
    RICH_RE = re.compile(
        r'(?P<pct>[\d.]+)%\s*\|\s*Frame\s*(?P<frame>\d+)/(?P<total>\d+)'
        r'(?:\s*\|[^|]+)?\s*\|\s*Elapsed\s*(?P<elapsed>[\d:]+)'
        r'\s*\|\s*ETA\s*(?P<eta>[\d:]+)'
    )
    try:
        cmd = ["python", "main.py", video_path, audio_path]
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1
        )
        last_pct = 0.0
        eta      = "--:--"
        status   = None
        for line in process.stdout:
            line_s = line.strip()
            if line.startswith("PROGRESS:"):
                try:
                    last_pct = float(line.split(":")[1].strip())
                    pq.put(("progress", {"pct": last_pct, "frame": None,
                                         "total": None, "elapsed": None,
                                         "eta": eta, "status": status}))
                except Exception:
                    pass
            elif line.startswith("ETA:"):
                eta = line.split(":", 1)[1].strip()
            elif line.startswith("STATUS:"):
                status = line.split(":", 1)[1].strip()
            else:
                m = RICH_RE.search(line_s)
                if m:
                    last_pct = float(m.group("pct"))
                    eta      = m.group("eta")
                    pq.put(("progress", {
                        "pct":     last_pct,
                        "frame":   int(m.group("frame")),
                        "total":   int(m.group("total")),
                        "elapsed": m.group("elapsed"),
                        "eta":     eta,
                        "status":  status,
                    }))
                elif line_s and not any(
                    line.startswith(p) for p in ("PROGRESS:", "ETA:", "STATUS:")
                ):
                    pq.put(("log", line_s, None, None))
        process.wait()
        pq.put(("done", {"pct": 100.0, "frame": None, "total": None,
                         "elapsed": None, "eta": "00:00", "status": "Complete"}))
    except Exception as e:
        pq.put(("error", str(e), None, None))


def _progress_card_html(pct: float, frame, total, elapsed, eta, status):
    """Returns an HTML string for the animated progress dashboard card."""
    safe_pct    = max(0.0, min(100.0, pct))
    pct_label   = f"{safe_pct:.1f}%"
    # SVG ring: r=52, circumference = 2π*52 ≈ 326.7
    R           = 52
    CIRC        = 2 * 3.14159 * R
    fill        = CIRC * (1 - safe_pct / 100)
    frame_str   = f"{frame:,} / {total:,}" if frame and total else "—"
    elapsed_str = elapsed or "—"
    eta_str     = eta or "—"
    status_str  = status or "Analysing video..."

    return f"""
<div style="
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.18);
    border-radius: 18px;
    padding: 2rem 1.5rem 1.5rem;
    backdrop-filter: blur(12px);
    margin: 1rem 0;
    font-family: 'DM Sans', sans-serif;
">
  <!-- ring + percent -->
  <div style="display:flex;flex-direction:column;align-items:center;gap:0.25rem;">
    <svg width="140" height="140" viewBox="0 0 120 120">
      <!-- track -->
      <circle cx="60" cy="60" r="{R}" fill="none"
              stroke="rgba(255,255,255,0.15)" stroke-width="10"/>
      <!-- fill -->
      <circle cx="60" cy="60" r="{R}" fill="none"
              stroke="#0DD3D9" stroke-width="10"
              stroke-linecap="round"
              stroke-dasharray="{CIRC:.1f}"
              stroke-dashoffset="{fill:.1f}"
              transform="rotate(-90 60 60)"
              style="transition:stroke-dashoffset 0.5s ease;"/>
      <text x="60" y="55" text-anchor="middle"
            font-family="Bebas Neue,sans-serif" font-size="22"
            fill="#ffffff">{pct_label}</text>
      <text x="60" y="72" text-anchor="middle"
            font-family="DM Sans,sans-serif" font-size="9"
            fill="rgba(255,255,255,0.6)">COMPLETE</text>
    </svg>
    <div style="color:rgba(255,255,255,0.7);font-size:0.78rem;letter-spacing:0.12em;text-transform:uppercase;margin-top:-0.2rem;">
      {pct_label} &nbsp;processed
    </div>
  </div>

  <!-- stats row -->
  <div style="
    display:grid;grid-template-columns:1fr 1fr 1fr;
    gap:0.8rem;margin-top:1.4rem;
  ">
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);letter-spacing:0.15em;text-transform:uppercase;">Frame</div>
      <div style="font-size:0.9rem;font-weight:700;color:#ffffff;margin-top:0.25rem;">{frame_str}</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);letter-spacing:0.15em;text-transform:uppercase;">Elapsed</div>
      <div style="font-size:0.9rem;font-weight:700;color:#ffffff;margin-top:0.25rem;">{elapsed_str}</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);letter-spacing:0.15em;text-transform:uppercase;">ETA</div>
      <div style="font-size:0.9rem;font-weight:700;color:#0DD3D9;margin-top:0.25rem;">{eta_str}</div>
    </div>
  </div>

  <!-- status bar -->
  <div style="margin-top:1.2rem;">
    <div style="
      background: rgba(255,255,255,0.06);
      border-radius: 50px;
      height: 6px;
      overflow:hidden;
    ">
      <div style="
        width:{safe_pct:.1f}%;
        height:100%;
        background: linear-gradient(90deg,#0DD3D9,#0097A6);
        border-radius:50px;
        transition: width 0.5s ease;
      "></div>
    </div>
    <div style="
      text-align:center;margin-top:0.45rem;
      font-size:0.78rem;color:rgba(255,255,255,0.55);
    ">{pct_label} &mdash; {status_str}</div>
  </div>
</div>
"""


def render_pipeline_runner(video_path, audio_path, state_prefix, video_ready=True):
    """
    video_ready: False = show locked button, True = allow generating
    """
    ready_key  = f"{state_prefix}_highlights_ready"
    video_name = Path(video_path).stem
    st.session_state.setdefault(ready_key, False)

    st.markdown('<div class="section-label">3 · Generate Highlights</div>', unsafe_allow_html=True)
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    st.markdown("Pipeline scans the full match, detects goals via OCR scoreboard reading, extracts green-pitch highlight segments ranked by audio energy, and produces your final reel.")

    if not video_ready:
        st.markdown('<div class="locked-notice">🔒 Upload your video completely before generating highlights.</div>', unsafe_allow_html=True)
    elif not st.session_state[ready_key]:
        if st.button("⚡ Generate Highlights", key=f"{state_prefix}_gen_btn"):
            pq        = queue.Queue()
            card_ph   = st.empty()   # placeholder for live progress card
            t = threading.Thread(
                target=run_pipeline_threaded,
                args=(video_path, audio_path, pq),
                daemon=True
            )
            t.start()

            # Show initial card immediately
            card_ph.markdown(
                _progress_card_html(0.0, None, None, None, None, "Starting pipeline..."),
                unsafe_allow_html=True
            )

            finished = False
            while not finished:
                try:
                    msg = pq.get(timeout=0.2)
                    kind    = msg[0]
                    payload = msg[1] if len(msg) > 1 else {}

                    if kind == "progress":
                        d = payload if isinstance(payload, dict) else \
                            {"pct": float(payload), "frame": None, "total": None,
                             "elapsed": None, "eta": None, "status": None}
                        card_ph.markdown(
                            _progress_card_html(
                                d.get("pct", 0),
                                d.get("frame"), d.get("total"),
                                d.get("elapsed"), d.get("eta"),
                                d.get("status"),
                            ),
                            unsafe_allow_html=True
                        )
                    elif kind == "log":
                        log(payload if isinstance(payload, str) else str(payload))
                    elif kind == "done":
                        d = payload if isinstance(payload, dict) else {"pct": 100.0}
                        card_ph.markdown(
                            _progress_card_html(100.0, d.get("frame"), d.get("total"),
                                                d.get("elapsed"), "00:00", "Complete!"),
                            unsafe_allow_html=True
                        )
                        st.success("✅ Highlights generated!")
                        log("Highlights generated")
                        st.session_state[ready_key] = True
                        finished = True
                    elif kind == "error":
                        st.warning(f"Pipeline failed: {payload}")
                        log(f"Pipeline failed: {payload}")
                        finished = True
                except queue.Empty:
                    if not t.is_alive():
                        finished = True
                time.sleep(0.1)
    else:
        st.success("✅ Highlights already generated for this session.")

    st.markdown('</div>', unsafe_allow_html=True)


    if st.session_state[ready_key]:
        final_video_path = os.path.join("outputs", f"{video_name}_final_highlights.mp4")
        st.markdown('<div class="section-label">4 · Final Highlight Reel</div>', unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        if os.path.exists(final_video_path):
            st.markdown('<div class="preview-label">🎬 Your Highlight Reel</div>', unsafe_allow_html=True)
            st.video(final_video_path)
            st.write(f"**File:** `{os.path.basename(final_video_path)}`")
            with open(final_video_path, "rb") as f:
                st.download_button(
                    "⬇ Download Highlight Reel", f,
                    file_name=os.path.basename(final_video_path),
                    key=f"{state_prefix}_dl_btn"
                )
            log("Final video ready")
        else:
            st.warning("Final highlight video not found. Check pipeline output above.")
        st.markdown('</div>', unsafe_allow_html=True)


# ── Section 1: Input Tabs ──────────────────────────────────────────
st.markdown('<div class="section-label">1 · Video Input</div>', unsafe_allow_html=True)
tab1, tab2 = st.tabs(["📁  Upload Video", "🔗  Download via Link"])


# ── UPLOAD TAB ─────────────────────────────────────────────────────
with tab1:
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    st.markdown('<div class="preview-label">Select your match video (.mp4)</div>', unsafe_allow_html=True)
    video_file = st.file_uploader("", type=["mp4"], label_visibility="collapsed")
    st.markdown('</div>', unsafe_allow_html=True)

    video_path_up = None
    audio_path_up = None
    upload_done   = False

    if video_file:
        os.makedirs("data/raw_videos", exist_ok=True)
        video_path_up = os.path.join("data", "raw_videos", video_file.name)

        with st.spinner(f"Saving {video_file.name}..."):
            with open(video_path_up, "wb") as f:
                f.write(video_file.read())
        upload_done = True
        log(f"Video uploaded: {video_file.name}")

        # Video preview after upload
        st.markdown('<div class="section-label">2 · Video Preview</div>', unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        st.markdown('<div class="preview-label">📽 Uploaded Video</div>', unsafe_allow_html=True)
        st.video(video_path_up)
        st.markdown(f'<div style="color:#9DD9F0;font-size:0.88rem;margin-top:0.5rem;">✅ <b>{video_file.name}</b> uploaded successfully</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        # Audio extraction
        audio_path_up = os.path.splitext(video_path_up)[0] + ".wav"
        if not os.path.exists(audio_path_up):
            with st.spinner("Extracting audio track..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", video_path_up,
                         "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1",
                         audio_path_up],
                        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                    )
                    log(f"Audio extracted: {Path(audio_path_up).name}")
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")
        else:
            pass  # already exists, no noise

        render_pipeline_runner(video_path_up, audio_path_up, state_prefix="upload", video_ready=True)

    else:
        # Show locked state before upload
        st.markdown('<div class="section-label">3 · Generate Highlights</div>', unsafe_allow_html=True)
        st.markdown('<div class="snap-card">', unsafe_allow_html=True)
        st.markdown("Pipeline scans the full match, detects goals via OCR, extracts highlight segments, and produces your final reel.")
        st.markdown('<div class="locked-notice">🔒 Upload your video above to unlock highlight generation.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)


# ── DOWNLOAD TAB ───────────────────────────────────────────────────
with tab2:
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    st.markdown('<div class="preview-label">Paste a YouTube or direct video link</div>', unsafe_allow_html=True)
    video_url_raw = st.text_input("", placeholder="https://youtube.com/watch?v=...", label_visibility="collapsed")
    st.markdown('</div>', unsafe_allow_html=True)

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
                    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
                    st.markdown('<div class="preview-label">Select Download Quality</div>', unsafe_allow_html=True)
                    quality = st.selectbox("", quality_options, label_visibility="collapsed")
                    st.markdown('</div>', unsafe_allow_html=True)
                else:
                    st.warning("No suitable mp4 formats found.")
            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")

    st.session_state.setdefault('download_complete', False)
    st.session_state.setdefault('downloaded_video_path', None)
    st.session_state.setdefault('downloaded_video_name', None)
    st.session_state.setdefault('proceed_ready', False)
    st.session_state.setdefault('dl_video_processed', False)

    if cleaned_video_url and quality:
        if not st.session_state['download_complete']:
            if st.button("⬇ Download Video", key="dl_btn"):
                log(f"Starting download: {cleaned_video_url} [{quality}]")
                pq           = queue.Queue()
                progress_bar = st.progress(0, text="Downloading...")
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
                            progress_bar.progress(int(item), text=f"Downloading... {int(item)}%")
                            if int(item) >= 100:
                                finished = True
                        elif isinstance(item, str) and item.startswith("error:"):
                            status_ph.warning(f"Download failed: {item[6:]}")
                            finished = True
                    except queue.Empty:
                        if not t.is_alive():
                            finished = True
                    time.sleep(0.1)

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
        dl_video_path = st.session_state['downloaded_video_path']

        # Video preview after download
        st.markdown('<div class="section-label">2 · Video Preview</div>', unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        st.markdown('<div class="preview-label">📽 Downloaded Video</div>', unsafe_allow_html=True)
        st.video(dl_video_path)
        st.markdown(f'<div style="color:#9DD9F0;font-size:0.88rem;margin-top:0.5rem;">✅ <b>{st.session_state["downloaded_video_name"]}</b> ready</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        if not st.session_state['proceed_ready']:
            if st.button("▶ Proceed to Highlight Generation"):
                st.session_state['proceed_ready'] = True

    if st.session_state['proceed_ready'] and not st.session_state['dl_video_processed']:
        dl_video_path = st.session_state['downloaded_video_path']
        dl_audio_path = os.path.splitext(dl_video_path)[0] + ".wav"
        if not os.path.exists(dl_audio_path):
            with st.spinner("Extracting audio track..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", dl_video_path,
                         "-vn", "-acodec", "pcm_s16le", "-ar", "22050", "-ac", "1",
                         dl_audio_path],
                        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                    )
                    log(f"Audio extracted: {Path(dl_audio_path).name}")
                    st.session_state['dl_video_processed'] = True
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")
        else:
            st.session_state['dl_video_processed'] = True

    if st.session_state['dl_video_processed']:
        dl_video_path = st.session_state['downloaded_video_path']
        dl_audio_path = os.path.splitext(dl_video_path)[0] + ".wav"
        render_pipeline_runner(dl_video_path, dl_audio_path, state_prefix="download", video_ready=True)
    elif not st.session_state['download_complete']:
        # Locked state
        st.markdown('<div class="section-label">3 · Generate Highlights</div>', unsafe_allow_html=True)
        st.markdown('<div class="snap-card">', unsafe_allow_html=True)
        st.markdown("Pipeline scans the full match, detects goals via OCR, extracts highlight segments, and produces your final reel.")
        st.markdown('<div class="locked-notice">🔒 Download a video above to unlock highlight generation.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)


# ── Event Log ──────────────────────────────────────────────────────
st.markdown('<div class="snap-divider"></div>', unsafe_allow_html=True)
st.markdown('<div class="section-label">5 · Event Log</div>', unsafe_allow_html=True)

if "event_log" in st.session_state and st.session_state["event_log"]:
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    for msg in reversed(st.session_state["event_log"][-12:]):
        st.markdown(f'<div class="log-item">→ {msg}</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)
else:
    st.markdown('<div class="snap-card"><span style="color:#5A8EAA;font-size:0.9rem;">No events yet — upload or download a match to begin.</span></div>', unsafe_allow_html=True)


# ── Footer ─────────────────────────────────────────────────────────
st.markdown("""
<div style="text-align:center;margin-top:3rem;padding-top:1.5rem;
     border-top:1px solid rgba(13,184,211,0.2);">
    <span style="font-family:'DM Sans',sans-serif;font-size:0.78rem;
          color:#5A8EAA;letter-spacing:0.08em;">
        MATCHSNAP · MCA PROJECT · AUTOMATED FOOTBALL HIGHLIGHT GENERATION
    </span>
</div>
""", unsafe_allow_html=True)