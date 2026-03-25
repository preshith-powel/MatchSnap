import re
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


# ── Asset loading ────────────────────────────────────────────────────
def img_to_b64(path, mime="image/png"):
    try:
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode()
        return f"data:{mime};base64,{data}"
    except Exception:
        return ""

COVER_SRC = img_to_b64(os.path.join("assets", "cover_image.png"), "image/png")
hero_img  = f'<img src="{COVER_SRC}" alt="stadium"/>' if COVER_SRC else ""


# ── CSS ──────────────────────────────────────────────────────────────
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bebas+Neue&family=DM+Sans:wght@300;400;500;600;700&display=swap');

/* Teal gradient body */
.stApp {{
    background: linear-gradient(160deg, #0D9EA8 0%, #0B7EA8 35%, #0A6090 70%, #084878 100%);
    min-height: 100vh;
    font-family: 'DM Sans', sans-serif;
}}
#MainMenu, footer, header {{ visibility: hidden; }}
[data-testid="stHeader"], [data-testid="stDecoration"], [data-testid="stToolbar"] {{
    display: none !important; height: 0 !important;
}}
.block-container {{ padding: 0 !important; margin-top: 0 !important; max-width: 100% !important; }}
section[data-testid="stMain"] > div:first-child {{ padding-top: 0 !important; }}

/* Hero strip */
.hero-wrap {{
    position: relative; width: 100%; height: 300px;
    overflow: hidden; display: flex; align-items: center;
    justify-content: center; flex-direction: column;
}}
.hero-wrap img {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    object-fit: cover; object-position: center 30%; filter: brightness(0.45);
}}
.hero-content {{
    position: relative; z-index: 2; text-align: center;
    padding: 1.5rem 1rem; display: flex; flex-direction: column; align-items: center;
}}
.hero-title {{
    font-family: 'Bebas Neue', sans-serif; font-size: 10rem;
    font-weight: 900; color: #fff; letter-spacing: 0.04em;
    line-height: 1; margin: 0; text-shadow: 0 2px 20px rgba(0,0,0,0.7);
}}
.hero-sub {{
    font-family: 'DM Sans', sans-serif; font-size: 1.05rem; font-weight: 600;
    color: rgba(255,255,255,0.88); letter-spacing: 0.22em;
    text-transform: uppercase; margin-top: 0.6rem; width: 100%; text-align: center;
}}

/* Content container — 50% centered */
.main-body {{ max-width: 50vw; margin: 0 auto; padding: 2.2rem 1.5rem 4rem; }}

/* Pill tabs */
.stTabs [data-baseweb="tab-list"] {{
    display: flex; gap: 0; background: transparent !important;
    border: 2.5px solid #fff !important; border-radius: 50px !important;
    padding: 0 !important; width: fit-content; margin: 0 auto 2rem; overflow: hidden;
}}
.stTabs [data-baseweb="tab"] {{
    font-family: 'DM Sans', sans-serif !important; font-weight: 700 !important;
    font-size: 0.82rem !important; letter-spacing: 0.14em !important;
    text-transform: uppercase !important; color: #fff !important;
    background: transparent !important; border-radius: 0 !important;
    padding: 0.65rem 1.8rem !important; border: none !important; outline: none !important;
    transition: background 0.2s ease !important;
}}
.stTabs [aria-selected="true"] {{ background: #fff !important; color: #086fa3 !important; border-radius: 0 !important; }}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {{ display: none !important; }}

/* File uploader */
[data-testid="stFileUploader"] {{
    background: #fff !important; border: none !important; border-radius: 16px !important;
    padding: 0.2rem 1rem !important; box-shadow: 0 4px 24px rgba(0,0,0,0.15) !important;
    max-width: 62% !important; margin: 0 auto !important;
}}
[data-testid="stFileUploader"] label {{ color: #111 !important; font-family: 'DM Sans', sans-serif !important; }}
[data-testid="stFileUploadDropzone"] {{ background: #fff !important; border: none !important; }}
[data-testid="stFileUploadDropzone"] * {{ color: #111 !important; }}
[data-testid="stFileUploadDropzone"] p {{ color: #111 !important; font-weight: 700 !important; font-size: 1rem !important; }}
[data-testid="stFileUploadDropzone"] small,
[data-testid="stFileUploadDropzone"] span {{ color: #444 !important; }}
/* Browse files — blue pill */
[data-testid="stFileUploadDropzone"] + div button,
[data-testid="stFileUploader"] section button {{
    background: #1046A8 !important; color: #fff !important;
    border: none !important; border-radius: 8px !important; font-weight: 600 !important;
}}
/* Delete × — red circle */
[data-testid="stFileUploader"] [data-testid="stFileUploaderDeleteBtn"] button,
[data-testid="stFileUploader"] li button,
[data-testid="stFileUploader"] ul button {{
    background: #E01B24 !important; color: #fff !important; border: none !important;
    border-radius: 50% !important; width: 22px !important; height: 22px !important;
    min-width: 22px !important; min-height: 22px !important; padding: 0 !important;
    font-size: 0.8rem !important; display: flex !important;
    align-items: center !important; justify-content: center !important;
}}
/* Uploaded filename — blue so visible on white card */
[data-testid="stFileUploaderFileName"], .uploadedFileName,
[data-testid="stFileUploader"] li span, [data-testid="stFileUploader"] li {{
    color: #1046A8 !important; font-weight: 600 !important;
}}

/* Text inputs */
.stTextInput > div > div > input {{
    background: #fff !important; border: none !important; border-radius: 12px !important;
    color: #222 !important; font-family: 'DM Sans', sans-serif !important;
    font-size: 0.95rem !important; padding: 0.75rem 1rem !important;
    box-shadow: 0 4px 20px rgba(0,0,0,0.15) !important;
}}
.stTextInput > div > div > input::placeholder {{ color: #999 !important; }}

/* Selectbox */
.stSelectbox > div > div {{
    background: #fff !important; border: none !important; border-radius: 12px !important;
    color: #222 !important; box-shadow: 0 4px 20px rgba(0,0,0,0.15) !important;
}}

/* Generate Highlights button */
.stButton > button {{
    background: #1046A8 !important; color: #fff !important;
    font-family: 'DM Sans', sans-serif !important; font-weight: 800 !important;
    font-size: 0.92rem !important; letter-spacing: 0.16em !important;
    text-transform: uppercase !important; border: none !important;
    border-radius: 50px !important; padding: 0.85rem 3rem !important;
    box-shadow: 0 4px 20px rgba(16,70,168,0.45) !important;
    transition: all 0.2s ease !important; display: block; margin: 1.6rem auto !important;
}}
.stButton > button:hover {{
    background: #0D38C8 !important; transform: translateY(-2px) !important;
    box-shadow: 0 8px 28px rgba(16,70,168,0.55) !important;
}}
.stButton > button:disabled {{
    background: rgba(255,255,255,0.2) !important; color: rgba(255,255,255,0.4) !important;
    cursor: not-allowed !important; transform: none !important; box-shadow: none !important;
}}

/* Stop button — red pill */
.stop-btn > button {{
    background: #C0392B !important; color: #fff !important;
    font-family: 'DM Sans', sans-serif !important; font-weight: 700 !important;
    font-size: 0.82rem !important; letter-spacing: 0.12em !important;
    text-transform: uppercase !important; border: none !important;
    border-radius: 50px !important; padding: 0.55rem 2rem !important;
    box-shadow: 0 4px 16px rgba(192,57,43,0.45) !important;
    margin: 0.5rem auto !important;
}}
.stop-btn > button:hover {{
    background: #E74C3C !important;
}}

/* Progress bar */
.stProgress > div > div {{ background: #1046A8 !important; }}

/* Download button */
.stDownloadButton > button {{
    background: transparent !important; color: #fff !important;
    border: 2px solid #fff !important; border-radius: 50px !important;
    font-weight: 700 !important; letter-spacing: 0.1em !important;
}}
.stDownloadButton > button:hover {{ background: rgba(255,255,255,0.15) !important; }}

/* Section labels & cards */
.section-label {{
    font-family: 'DM Sans', sans-serif; font-size: 0.72rem; font-weight: 700;
    letter-spacing: 0.2em; text-transform: uppercase; color: rgba(255,255,255,0.65);
    margin-top: 1.6rem; margin-bottom: 0.6rem;
}}
.preview-card, .snap-card {{
    background: rgba(255,255,255,0.1); border: 1px solid rgba(255,255,255,0.2);
    border-radius: 14px; padding: 1rem; margin-bottom: 1rem; backdrop-filter: blur(8px);
}}
.locked-notice {{
    background: rgba(255,255,255,0.08); border: 1px dashed rgba(255,255,255,0.3);
    border-radius: 8px; padding: 0.75rem 1rem; color: rgba(255,255,255,0.7);
    font-size: 0.88rem; text-align: center; margin-top: 0.5rem;
}}
.snap-divider {{
    height: 1px; background: linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent);
    margin: 1.5rem 0;
}}
.log-item {{
    font-size: 0.85rem; color: rgba(255,255,255,0.8); padding: 0.3rem 0.75rem;
    border-left: 3px solid rgba(255,255,255,0.5); background: rgba(255,255,255,0.08);
    border-radius: 0 6px 6px 0; margin-bottom: 0.3rem;
}}

/* Video preview — compact */
[data-testid="stVideo"] video {{
    max-height: 220px !important; width: 100% !important;
    object-fit: contain !important; border-radius: 8px !important;
}}

/* Alerts */
.stSuccess {{
    background: rgba(255,255,255,0.12) !important; border: 1px solid rgba(255,255,255,0.3) !important;
    color: #fff !important; border-radius: 10px !important;
}}
.stWarning {{ border-radius: 10px !important; }}

/* Circular spinner */
[data-testid="stStatusWidget"] {{ display: none !important; }}
[data-testid="stSkeleton"] {{ background: rgba(255,255,255,0.08) !important; border-radius: 8px !important; }}
.stSpinner > div {{
    background: transparent !important; display: flex !important; flex-direction: column !important;
    align-items: center !important; justify-content: center !important;
    gap: 0.8rem !important; padding: 1.5rem 0 !important;
}}
.stSpinner > div > div:first-child {{
    width: 44px !important; height: 44px !important; border-radius: 50% !important;
    border: 4px solid rgba(255,255,255,0.2) !important; border-top-color: #fff !important;
    animation: mspin 0.8s linear infinite !important; background: transparent !important;
}}
@keyframes mspin {{ to {{ transform: rotate(360deg); }} }}
</style>
""", unsafe_allow_html=True)


# ── Hero ─────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="hero-wrap">
    {hero_img}
    <div class="hero-content">
        <h1 class="hero-title">MATCHSNAP</h1>
        <p class="hero-sub">Automatically extract the best moments from any football match</p>
    </div>
</div>
""", unsafe_allow_html=True)

st.markdown('<div class="main-body">', unsafe_allow_html=True)


# ── Helpers ──────────────────────────────────────────────────────────

def log(msg):
    st.session_state.setdefault("event_log", []).append(msg)


def kill_pipeline():
    """Kill the running main.py subprocess if alive."""
    proc = st.session_state.get("_pipeline_proc")
    if proc:
        try:
            proc.kill()
        except Exception:
            pass
    st.session_state.pop("_pipeline_proc",    None)
    st.session_state.pop("_pipeline_cancel",  None)


def run_pipeline_threaded(video_path, audio_path, pq):
    """
    Runs main.py in a subprocess.
    - Uses CREATE_NEW_PROCESS_GROUP on Windows so Ctrl+C in the
      terminal does NOT propagate to main.py and orphan it.
    - Checks _pipeline_cancel flag between lines so the Stop button
      can kill the process mid-run.
    - Puts throttled progress dicts onto pq; UI loop renders at most
      once per second.
    """
    RICH_RE = re.compile(
        r'(?P<pct>[\d.]+)%\s*\|\s*Frame\s*(?P<frame>\d+)/(?P<total>\d+)'
        r'(?:\s*\|[^|]+)?\s*\|\s*Elapsed\s*(?P<elapsed>[\d:]+)'
        r'\s*\|\s*ETA\s*(?P<eta>[\d:]+)'
    )

    # Windows: isolate child process so Ctrl+C stops Streamlit only
    extra = {}
    if os.name == "nt":
        extra["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    try:
        process = subprocess.Popen(
            ["python", "main.py", video_path, audio_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            **extra
        )
        # Store handle so Stop button can kill it
        st.session_state["_pipeline_proc"] = process

        eta, status = "--:--", "Analysing video..."

        for line in process.stdout:

            # ── Cancel check ──────────────────────────────────────
            if st.session_state.get("_pipeline_cancel"):
                process.kill()
                pq.put(("cancelled", {}))
                return

            ls = line.strip()

            if line.startswith("PROGRESS:"):
                try:
                    pct = float(line.split(":")[1].strip())
                    pq.put(("progress", {
                        "pct": pct, "frame": None, "total": None,
                        "elapsed": None, "eta": eta, "status": status
                    }))
                except Exception:
                    pass

            elif line.startswith("ETA:"):
                eta = line.split(":", 1)[1].strip()

            elif line.startswith("STATUS:"):
                status = line.split(":", 1)[1].strip()

            else:
                m = RICH_RE.search(ls)
                if m:
                    eta    = m.group("eta")
                    status = status or "Analysing video..."
                    pq.put(("progress", {
                        "pct":     float(m.group("pct")),
                        "frame":   int(m.group("frame")),
                        "total":   int(m.group("total")),
                        "elapsed": m.group("elapsed"),
                        "eta":     eta,
                        "status":  status,
                    }))
                elif ls and not any(
                    line.startswith(p) for p in ("PROGRESS:", "ETA:", "STATUS:")
                ):
                    pq.put(("log", ls))

        process.wait()

        if process.returncode == 0:
            pq.put(("done", {
                "pct": 100.0, "frame": None, "total": None,
                "elapsed": None, "eta": "00:00", "status": "Complete!"
            }))
        else:
            pq.put(("error", f"Pipeline exited with code {process.returncode}"))

    except Exception as e:
        pq.put(("error", str(e)))

    finally:
        st.session_state.pop("_pipeline_proc",   None)
        st.session_state.pop("_pipeline_cancel", None)


def _progress_card_html(pct, frame, total, elapsed, eta, status):
    """SVG ring + stats card rendered at most once per second."""
    safe        = max(0.0, min(100.0, pct or 0.0))
    label       = f"{safe:.1f}%"
    R, CIRC     = 52, 2 * 3.14159 * 52
    fill        = CIRC * (1 - safe / 100)
    frame_str   = f"{frame:,} / {total:,}" if frame and total else "—"
    elapsed_str = elapsed or "—"
    eta_str     = eta     or "—"
    status_str  = status  or "Analysing video..."
    return f"""
<div style="background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.18);
     border-radius:18px;padding:2rem 1.5rem 1.5rem;backdrop-filter:blur(12px);margin:1rem 0;
     font-family:'DM Sans',sans-serif;">
  <div style="display:flex;flex-direction:column;align-items:center;gap:0.25rem;">
    <svg width="140" height="140" viewBox="0 0 120 120">
      <circle cx="60" cy="60" r="{R}" fill="none" stroke="rgba(255,255,255,0.15)" stroke-width="10"/>
      <circle cx="60" cy="60" r="{R}" fill="none" stroke="#0DD3D9" stroke-width="10"
              stroke-linecap="round" stroke-dasharray="{CIRC:.1f}" stroke-dashoffset="{fill:.1f}"
              transform="rotate(-90 60 60)" style="transition:stroke-dashoffset 0.5s ease;"/>
      <text x="60" y="55" text-anchor="middle" font-family="Bebas Neue,sans-serif"
            font-size="22" fill="#fff">{label}</text>
      <text x="60" y="72" text-anchor="middle" font-family="DM Sans,sans-serif"
            font-size="9" fill="rgba(255,255,255,0.6)">COMPLETE</text>
    </svg>
    <div style="color:rgba(255,255,255,0.7);font-size:0.78rem;
         letter-spacing:0.12em;text-transform:uppercase;">{label}&nbsp;processed</div>
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:0.8rem;margin-top:1.4rem;">
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);
           letter-spacing:0.15em;text-transform:uppercase;">Frame</div>
      <div style="font-size:0.9rem;font-weight:700;color:#fff;
           margin-top:0.25rem;">{frame_str}</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);
           letter-spacing:0.15em;text-transform:uppercase;">Elapsed</div>
      <div style="font-size:0.9rem;font-weight:700;color:#fff;
           margin-top:0.25rem;">{elapsed_str}</div>
    </div>
    <div style="text-align:center;">
      <div style="font-size:0.65rem;color:rgba(255,255,255,0.5);
           letter-spacing:0.15em;text-transform:uppercase;">ETA</div>
      <div style="font-size:0.9rem;font-weight:700;color:#0DD3D9;
           margin-top:0.25rem;">{eta_str}</div>
    </div>
  </div>
  <div style="margin-top:1.2rem;">
    <div style="background:rgba(255,255,255,0.06);border-radius:50px;
         height:6px;overflow:hidden;">
      <div style="width:{safe:.1f}%;height:100%;
           background:linear-gradient(90deg,#0DD3D9,#0097A6);
           border-radius:50px;transition:width 0.5s ease;"></div>
    </div>
    <div style="text-align:center;margin-top:0.45rem;font-size:0.78rem;
         color:rgba(255,255,255,0.55);">{label} &mdash; {status_str}</div>
  </div>
</div>"""


def render_pipeline_runner(video_path, audio_path, state_prefix, video_ready=True):
    ready_key  = f"{state_prefix}_highlights_ready"
    video_name = Path(video_path).stem
    st.session_state.setdefault(ready_key, False)

    st.markdown('<div class="section-label">3 · Generate Highlights</div>',
                unsafe_allow_html=True)
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    st.markdown(
        "Scanning the full match, detecting the best moments, "
        "extracting highlight segments, and producing your final reel."
    )

    if not video_ready:
        st.markdown(
            '<div class="locked-notice">'
            '🔒 Upload your video completely before generating highlights.'
            '</div>',
            unsafe_allow_html=True
        )

    elif not st.session_state[ready_key]:
        if st.button("⚡ Generate Highlights", key=f"{state_prefix}_gen_btn"):

            # Reset cancel flag from any previous run
            st.session_state.pop("_pipeline_cancel", None)

            pq      = queue.Queue()
            card_ph = st.empty()   # progress card placeholder
            stop_ph = st.empty()   # stop button placeholder

            t = threading.Thread(
                target=run_pipeline_threaded,
                args=(video_path, audio_path, pq),
                daemon=True
            )
            t.start()

            # Initial card render
            card_ph.markdown(
                _progress_card_html(0.0, None, None, None, None, "Starting pipeline..."),
                unsafe_allow_html=True
            )

            # ── Throttled render loop ─────────────────────────────
            # Drains ALL queued messages each tick, keeps only the
            # latest progress values, and redraws UI once per second.
            # This reduces ~13,500 DOM rebuilds down to ~90.
            # ─────────────────────────────────────────────────────
            finished        = False
            last_render     = 0.0
            RENDER_INTERVAL = 1.0   # redraw at most once per second
            latest_d        = {
                "pct": 0, "frame": None, "total": None,
                "elapsed": None, "eta": None,
                "status": "Starting pipeline..."
            }

            while not finished:

                # ── Drain entire queue in one tight loop ──────────
                try:
                    while True:
                        msg  = pq.get_nowait()
                        kind = msg[0]
                        data = msg[1] if len(msg) > 1 else {}

                        if kind == "progress":
                            d = data if isinstance(data, dict) else {"pct": float(data)}
                            latest_d.update(d)   # always overwrite with freshest values

                        elif kind == "log":
                            log(data if isinstance(data, str) else str(data))

                        elif kind == "done":
                            d = data if isinstance(data, dict) else {}
                            latest_d.update(d)
                            latest_d.update({"pct": 100.0, "eta": "00:00", "status": "Complete!"})
                            card_ph.markdown(
                                _progress_card_html(
                                    100.0,
                                    latest_d.get("frame"),
                                    latest_d.get("total"),
                                    latest_d.get("elapsed"),
                                    "00:00", "Complete!"
                                ),
                                unsafe_allow_html=True
                            )
                            stop_ph.empty()
                            st.success("✅ Highlights generated!")
                            log("Highlights generated")
                            st.session_state[ready_key] = True
                            finished = True

                        elif kind == "cancelled":
                            card_ph.markdown(
                                _progress_card_html(
                                    latest_d.get("pct", 0), None, None,
                                    None, "--:--", "Cancelled."
                                ),
                                unsafe_allow_html=True
                            )
                            stop_ph.empty()
                            st.warning("⚠️ Pipeline was cancelled.")
                            log("Pipeline cancelled by user")
                            finished = True

                        elif kind == "error":
                            stop_ph.empty()
                            st.warning(f"Pipeline failed: {data}")
                            log(f"Pipeline failed: {data}")
                            finished = True

                except queue.Empty:
                    pass

                # ── Render card at most once per second ───────────
                now = time.time()
                if not finished and now - last_render >= RENDER_INTERVAL:
                    card_ph.markdown(
                        _progress_card_html(
                            latest_d.get("pct",     0),
                            latest_d.get("frame"),
                            latest_d.get("total"),
                            latest_d.get("elapsed"),
                            latest_d.get("eta"),
                            latest_d.get("status"),
                        ),
                        unsafe_allow_html=True
                    )

                    # ── Stop button — re-rendered alongside card ──
                    with stop_ph.container():
                        st.markdown('<div class="stop-btn">', unsafe_allow_html=True)
                        if st.button("⏹ Stop Pipeline",
                                     key=f"{state_prefix}_stop_{int(now)}"):
                            st.session_state["_pipeline_cancel"] = True
                            kill_pipeline()
                            stop_ph.empty()
                            card_ph.empty()
                            st.warning("⚠️ Pipeline stopped.")
                            log("Pipeline stopped by user")
                            finished = True
                        st.markdown('</div>', unsafe_allow_html=True)

                    last_render = now

                # ── Thread died without sending done/error ────────
                if not finished and not t.is_alive():
                    try:
                        pq.get_nowait()
                    except queue.Empty:
                        finished = True

                time.sleep(0.15)

    else:
        st.success("✅ Highlights already generated for this session.")

    st.markdown('</div>', unsafe_allow_html=True)

    # ── Final reel download ───────────────────────────────────────────
    if st.session_state[ready_key]:
        final_path = os.path.join("outputs", f"{video_name}_final_highlights.mp4")
        st.markdown('<div class="section-label">4 · Final Highlight Reel</div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        if os.path.exists(final_path):
            _c1, _c2, _c3 = st.columns([1, 2, 1])
            with _c2:
                st.video(final_path)
            with open(final_path, "rb") as f:
                st.download_button(
                    "⬇ Download Highlight Reel", f,
                    file_name=os.path.basename(final_path),
                    key=f"{state_prefix}_dl_btn"
                )
            log("Final video ready")
        else:
            st.warning("Final highlight video not found. Check pipeline output.")
        st.markdown('</div>', unsafe_allow_html=True)


# ── UPLOAD TAB ───────────────────────────────────────────────────────
st.markdown('<div class="section-label">1 · Video Input</div>', unsafe_allow_html=True)
tab1, tab2 = st.tabs(["📁  Upload a Video", "🔗  Download via Link"])

with tab1:
    video_file = st.file_uploader(
        "Upload match video", type=["mp4"], label_visibility="collapsed"
    )

    if video_file:
        os.makedirs("data/raw_videos", exist_ok=True)
        video_path_up = os.path.join("data", "raw_videos", video_file.name)

        # Chunked save with progress bar
        file_size = video_file.size
        CHUNK     = 512 * 1024
        written   = 0
        save_bar  = st.progress(0, text="Uploading...  0%")
        with open(video_path_up, "wb") as f:
            while True:
                chunk = video_file.read(CHUNK)
                if not chunk:
                    break
                f.write(chunk)
                written += len(chunk)
                pct = min(int(written / file_size * 100), 100)
                save_bar.progress(pct, text=f"Uploading...  {pct}%")
        save_bar.progress(100, text="✅  Upload complete!")
        log(f"Video uploaded: {video_file.name}")

        # Video preview
        st.markdown('<div class="section-label">Video Preview</div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        _c1, _c2, _c3 = st.columns([1, 2, 1])
        with _c2:
            st.video(video_path_up)
        st.markdown(
            f'<div style="color:rgba(255,255,255,0.7);font-size:0.85rem;margin-top:0.4rem;">'
            f'✅ <b>{video_file.name}</b> uploaded successfully</div>',
            unsafe_allow_html=True
        )
        st.markdown('</div>', unsafe_allow_html=True)

        # Audio extraction
        audio_path_up = os.path.splitext(video_path_up)[0] + ".wav"
        if not os.path.exists(audio_path_up):
            with st.spinner("Extracting audio track..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", video_path_up,
                         "-vn", "-acodec", "pcm_s16le",
                         "-ar", "22050", "-ac", "1", audio_path_up],
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE
                    )
                    log(f"Audio extracted: {Path(audio_path_up).name}")
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")

        render_pipeline_runner(
            video_path_up, audio_path_up, state_prefix="upload"
        )

    else:
        st.markdown('<div class="section-label">Generate Highlights</div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="snap-card">', unsafe_allow_html=True)
        st.markdown(
            "Pipeline scans the full match, detects goals via OCR, "
            "extracts highlight segments, and produces your final reel."
        )
        st.markdown(
            '<div class="locked-notice">'
            '🔒 Upload your video above to unlock highlight generation.'
            '</div>',
            unsafe_allow_html=True
        )
        st.markdown('</div>', unsafe_allow_html=True)


# ── DOWNLOAD TAB ─────────────────────────────────────────────────────
with tab2:
    video_url_raw = st.text_input(
        "YouTube URL",
        placeholder="https://youtube.com/watch?v=...",
        label_visibility="collapsed"
    )

    def clean_youtube_url(url):
        if "youtube.com" in url or "youtu.be" in url:
            return url.split("?")[0]
        return url

    cleaned_url = clean_youtube_url(video_url_raw) if video_url_raw else None
    quality     = None

    if cleaned_url:
        with st.spinner("Fetching available qualities..."):
            try:
                result = subprocess.run(
                    ["yt-dlp", "-F", cleaned_url, "--print-json"],
                    capture_output=True, text=True, check=True
                )
                info       = json.loads(result.stdout.strip().split('\n')[-1])
                mp4_formats = [
                    f for f in info.get("formats", [])
                    if f.get("ext") == "mp4" and f.get("vcodec") != "none"
                ]

                def label_for_format(f):
                    res    = f.get('format_note') or f.get('resolution') or ''
                    fps    = f.get('fps')
                    vcodec = f.get('vcodec')
                    acodec = f.get('acodec')
                    typ    = 'audio+video' if acodec != 'none' else 'video-only'
                    return (
                        f"{res} ({typ}, {vcodec or ''}"
                        f"{', ' + str(fps) + 'fps' if fps else ''})"
                    ).strip(', ')

                quality_options = [label_for_format(f) for f in mp4_formats]
                format_id_map   = {label_for_format(f): f['format_id'] for f in mp4_formats}
                if quality_options:
                    quality = st.selectbox(
                        "Download quality", quality_options,
                        label_visibility="collapsed"
                    )
                else:
                    st.warning("No suitable MP4 formats found.")
            except Exception as e:
                st.warning(f"Could not fetch formats: {e}")

    st.session_state.setdefault('dl_complete',   False)
    st.session_state.setdefault('dl_video_path', None)
    st.session_state.setdefault('dl_video_name', None)
    st.session_state.setdefault('dl_proceed',    False)
    st.session_state.setdefault('dl_audio_done', False)

    if cleaned_url and quality and not st.session_state['dl_complete']:
        if st.button("⬇ Download Video", key="dl_btn"):
            log(f"Starting download: {cleaned_url} [{quality}]")
            pq      = queue.Queue()
            dl_bar  = st.progress(0, text="Downloading...  0%")
            err_ph  = st.empty()

            def run_yt_dlp():
                try:
                    fmt     = format_id_map[quality]
                    outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                    cmd     = [
                        "yt-dlp", "-f", fmt, "-o", outtmpl, cleaned_url,
                        "--progress-template",
                        "%(progress._percent_str)s|%(progress._eta_str)s"
                    ]
                    proc = subprocess.Popen(
                        cmd, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, bufsize=1
                    )
                    for line in proc.stdout:
                        if '%' in line:
                            try:
                                pq.put(float(line.split('%')[0].strip()))
                            except Exception:
                                pass
                    proc.wait()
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
                        p = int(item)
                        dl_bar.progress(p, text=f"Downloading...  {p}%")
                        if p >= 100:
                            finished = True
                    elif isinstance(item, str) and item.startswith("error:"):
                        err_ph.warning(f"Download failed: {item[6:]}")
                        finished = True
                except queue.Empty:
                    if not t.is_alive():
                        finished = True
                time.sleep(0.1)

            try:
                fmt     = format_id_map[quality]
                outtmpl = os.path.join("data", "raw_videos", "%(title)s.%(ext)s")
                res = subprocess.run(
                    ["yt-dlp", "--get-filename", "-f", fmt, "-o", outtmpl, cleaned_url],
                    capture_output=True, text=True, check=True
                )
                dl_path = res.stdout.strip()
                st.session_state['dl_video_path'] = dl_path
                st.session_state['dl_video_name'] = os.path.basename(dl_path)
                st.session_state['dl_complete']   = True
                log("Download complete!")
            except Exception as e:
                st.warning(f"Could not determine downloaded file: {e}")

    if st.session_state['dl_complete']:
        dl_path = st.session_state['dl_video_path']
        st.markdown('<div class="section-label">2 · Downloaded Video</div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="preview-card">', unsafe_allow_html=True)
        _d1, _d2, _d3 = st.columns([1, 2, 1])
        with _d2:
            st.video(dl_path)
        st.markdown(
            f'<div style="color:rgba(255,255,255,0.7);font-size:0.85rem;margin-top:0.4rem;">'
            f'✅ <b>{st.session_state["dl_video_name"]}</b> ready</div>',
            unsafe_allow_html=True
        )
        st.markdown('</div>', unsafe_allow_html=True)

        if not st.session_state['dl_proceed']:
            if st.button("▶ Proceed to Highlight Generation"):
                st.session_state['dl_proceed'] = True

    if st.session_state['dl_proceed'] and not st.session_state['dl_audio_done']:
        dl_path  = st.session_state['dl_video_path']
        dl_audio = os.path.splitext(dl_path)[0] + ".wav"
        if not os.path.exists(dl_audio):
            with st.spinner("Extracting audio track..."):
                try:
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", dl_path,
                         "-vn", "-acodec", "pcm_s16le",
                         "-ar", "22050", "-ac", "1", dl_audio],
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE
                    )
                    log(f"Audio extracted: {Path(dl_audio).name}")
                except Exception as e:
                    st.warning(f"Audio extraction failed: {e}")
        st.session_state['dl_audio_done'] = True

    if st.session_state['dl_audio_done']:
        dl_path  = st.session_state['dl_video_path']
        dl_audio = os.path.splitext(dl_path)[0] + ".wav"
        render_pipeline_runner(dl_path, dl_audio, state_prefix="download")
    elif not st.session_state['dl_complete']:
        st.markdown('<div class="section-label">3 · Generate Highlights</div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="snap-card">', unsafe_allow_html=True)
        st.markdown(
            "Pipeline scans the full match, detects goals via OCR, "
            "extracts highlight segments, and produces your final reel."
        )
        st.markdown(
            '<div class="locked-notice">'
            '🔒 Download a video above to unlock highlight generation.'
            '</div>',
            unsafe_allow_html=True
        )
        st.markdown('</div>', unsafe_allow_html=True)


# ── Event Log ─────────────────────────────────────────────────────────
if "event_log" in st.session_state and st.session_state["event_log"]:
    st.markdown('<div class="snap-divider"></div>', unsafe_allow_html=True)
    st.markdown('<div class="section-label">Event Log</div>', unsafe_allow_html=True)
    st.markdown('<div class="snap-card">', unsafe_allow_html=True)
    for msg in reversed(st.session_state["event_log"][-12:]):
        st.markdown(f'<div class="log-item">→ {msg}</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)


# ── Footer ────────────────────────────────────────────────────────────
st.markdown("""
<div style="text-align:center;margin-top:3rem;padding-top:1.5rem;
     border-top:1px solid rgba(255,255,255,0.1);">
    <span style="font-family:'DM Sans',sans-serif;font-size:0.78rem;
          color:rgba(255,255,255,0.4);letter-spacing:0.08em;">
        MATCHSNAP · MCA PROJECT · AUTOMATED FOOTBALL HIGHLIGHT GENERATION
    </span>
</div>
""", unsafe_allow_html=True)

st.markdown('</div>', unsafe_allow_html=True)  # close .main-body