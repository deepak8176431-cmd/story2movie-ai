import os
import re
import json
import time
import hmac
import hashlib
import asyncio
import shutil
import tempfile
import subprocess
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np
import edge_tts
import imageio_ffmpeg
import streamlit as st
from openai import OpenAI
from PIL import Image, ImageDraw, ImageFont, ImageFilter

try:
    import qrcode
    HAS_QRCODE = True
except Exception:
    HAS_QRCODE = False

try:
    import mediapipe as mp
    HAS_MEDIAPIPE = True
except Exception:
    HAS_MEDIAPIPE = False

try:
    from rembg import remove as rembg_remove, new_session as rembg_new_session
    HAS_REMBG = True
except Exception:
    HAS_REMBG = False

# ==========================================
# OWNER, PLAY STORE & SOCIAL PAID CONFIG
# ==========================================
OWNER_MASTER_KEY = os.environ.get("OWNER_MASTER_KEY", "deepak123")
UPI_ID = "9955324997@axl"
PAYEE_NAME = "Story2Movie AI Pro"
PLAN_PRICE_INR = 20
PLAN_DAYS = 365
APP_DIR = os.path.dirname(os.path.abspath(__file__))
LICENSE_DB_FILE = os.path.join(APP_DIR, "story2movie_licenses.json")

st.set_page_config(
    page_title="Story2Movie AI — 15X Ultra-Fast Studio",
    page_icon="🎥",
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>
    .stApp { background-color: #090b10; color: #f1f5f9; }
    .block-container { padding-top: 1.2rem; padding-bottom: 2rem; }
    .studio-banner {
        background: linear-gradient(135deg, #141e30 0%, #243b55 100%);
        padding: 16px 20px; border-radius: 14px; border: 1px solid #d4af37;
        margin-bottom: 16px;
    }
    .studio-banner h1 { margin: 0; font-size: 22px; color: #ffd700; }
    .studio-banner p { margin: 4px 0 0 0; font-size: 13px; color: #cbd5e1; }
    .pay-card {
        background: #111622; padding: 22px; border-radius: 14px;
        border: 1px solid #d4af37; box-shadow: 0 10px 28px rgba(0,0,0,0.6);
    }
    .stButton button, .stDownloadButton button {
        border-radius: 10px !important;
        min-height: 46px !important;
        font-weight: 600 !important;
    }
    .stDownloadButton button {
        background-color: #d4af37 !important;
        color: #090b10 !important;
        font-size: 16px !important;
    }
</style>
""", unsafe_allow_html=True)

# ==========================================
# LICENSE DATABASE & UPI HELPER FUNCTIONS
# ==========================================
def load_licenses():
    if os.path.exists(LICENSE_DB_FILE):
        try:
            with open(LICENSE_DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_licenses(db):
    with open(LICENSE_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)

def generate_license_code(user_id_str, utr_str):
    raw = f"{user_id_str.strip().lower()}|{utr_str.strip()}|{OWNER_MASTER_KEY}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
    return f"S2M-{digest[:4]}-{digest[4:8]}-{digest[8:12]}"

def make_upi_qr_image():
    upi_uri = f"upi://pay?pa={UPI_ID}&pn={PAYEE_NAME.replace(' ', '%20')}&am={PLAN_PRICE_INR}&cu=INR&tn=1YearSubscription"
    if HAS_QRCODE:
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data(upi_uri)
        qr.make(fit=True)
        return qr.make_image(fill_color="#090b10", back_color="#ffffff").convert("RGB"), upi_uri
    return None, upi_uri

def is_local_owner_machine():
    try:
        host = st.context.headers.get("Host", "")
        return host.startswith("localhost") or host.startswith("127.0.0.1")
    except Exception:
        return False

def is_playstore_free_traffic():
    """Detects Play Store app wrapper via ?source=playstore or Android WebView header."""
    try:
        src_param = str(st.query_params.get("source", "")).strip().lower()
        if src_param in ("playstore", "play", "android_free"):
            return True
        req_with = str(st.context.headers.get("X-Requested-With", "")).lower()
        if "story2movie" in req_with or "com.deepak" in req_with:
            return True
    except Exception:
        pass
    return False

# ==========================================
# SMART ACCESS GATE:
# - Localhost / Play Store -> 100% FREE
# - GitHub / WhatsApp / Instagram / Web -> ₹20/Year UPI
# ==========================================
def check_access():
    # 1. Owner ke apne system par 100% Free
    if is_local_owner_machine():
        st.session_state["user_role"] = "owner"
        st.session_state["access_granted"] = True
        return True

    # 2. Google Play Store App se aane wale users ke liye 100% Free
    if is_playstore_free_traffic():
        st.session_state["user_role"] = "playstore_free"
        st.session_state["access_granted"] = True
        return True

    # 3. GitHub / WhatsApp / Instagram / Direct Web Users ke liye ₹20/Year Paid
    if st.session_state.get("access_granted", False):
        return True

    st.markdown("""
    <div class="studio-banner">
        <h1>🎥 Story2Movie AI — Pro Studio (All India Edition)</h1>
        <p>15X Ultra-Fast Video Background Remover • Shuddh Hindi Voice & Subtitles • 15 GB Support</p>
    </div>
    """, unsafe_allow_html=True)

    col_pay, col_login = st.columns([1.2, 1])

    with col_pay:
        st.markdown(f"""
        <div class="pay-card">
            <h3 style="color:#ffd700; margin-top:0;">🇮🇳 1 Year Unlimited Pro Access — ₹{PLAN_PRICE_INR} Only</h3>
            <p style="color:#cbd5e1; font-size:14px;">
                • 365 Din Unlimited Video Background Change & Shuddh Hindi Movies<br>
                • UPI ID: <b style="color:#38bdf8;">{UPI_ID}</b><br>
                • Plan Fee: <b style="color:#4ade80;">₹{PLAN_PRICE_INR} (1 Year Validity)</b>
            </p>
        </div>
        """, unsafe_allow_html=True)

        qr_img, upi_link = make_upi_qr_image()
        if qr_img is not None:
            st.image(qr_img, caption=f"Scan & Pay ₹{PLAN_PRICE_INR} via PhonePe / GPay / Paytm ({UPI_ID})", width=230)
        st.code(UPI_ID, language="text")
        st.markdown(f"[📲 Mobile UPI App Se Seedha ₹{PLAN_PRICE_INR} Pay Karein]({upi_link})")

    with col_login:
        st.subheader("🔑 Activate / Login")
        auth_tab1, auth_tab2, auth_tab3 = st.tabs(["1️⃣ New ₹20 Payment", "2️⃣ Existing Key", "👑 Owner"])

        with auth_tab1:
            u_contact = st.text_input("Apna Mobile No. ya Email:", placeholder="9876543210")
            u_utr = st.text_input("12-Digit UPI UTR / Ref Number:", placeholder="432198765432")
            if st.button("✅ Verify Payment & Activate 1 Year", type="primary", use_container_width=True):
                clean_utr = re.sub(r"\D", "", u_utr)
                if len(u_contact.strip()) < 5:
                    st.error("Sahi Mobile Number ya Email dalein.")
                elif len(clean_utr) < 10:
                    st.error("Sahi 12-digit UPI UTR / Reference Number dalein.")
                else:
                    db = load_licenses()
                    if any(v.get("utr") == clean_utr for v in db.values()):
                        st.error("❌ Ye UTR Number pehle se use ho chuka hai!")
                    else:
                        lic_key = generate_license_code(u_contact, clean_utr)
                        exp_date = (datetime.now() + timedelta(days=PLAN_DAYS)).strftime("%Y-%m-%d")
                        db[lic_key] = {
                            "user": u_contact.strip(),
                            "utr": clean_utr,
                            "amount": PLAN_PRICE_INR,
                            "upi_id": UPI_ID,
                            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "expires_at": exp_date,
                            "active": True
                        }
                        save_licenses(db)
                        st.session_state["access_granted"] = True
                        st.session_state["user_role"] = "paid_user"
                        st.session_state["active_license"] = lic_key
                        st.session_state["license_expiry"] = exp_date
                        st.rerun()

        with auth_tab2:
            existing_key = st.text_input("Apni 1-Year License Key Dalein:", placeholder="S2M-XXXX-XXXX-XXXX")
            if st.button("🚀 Unlock With License Key", use_container_width=True):
                db = load_licenses()
                rec = db.get(existing_key.strip().upper())
                if rec and rec.get("active", False):
                    if rec.get("expires_at", "2000-01-01") >= datetime.now().strftime("%Y-%m-%d"):
                        st.session_state["access_granted"] = True
                        st.session_state["user_role"] = "paid_user"
                        st.session_state["active_license"] = existing_key.strip().upper()
                        st.session_state["license_expiry"] = rec["expires_at"]
                        st.rerun()
                    else:
                        st.error("❌ Aapka 1 saal ka plan expire ho gaya hai. ₹20 se renew karein.")
                else:
                    st.error("❌ Invalid ya Deactivated License Key.")

        with auth_tab3:
            owner_pwd = st.text_input("Owner Master Password:", type="password")
            if st.button("👑 Owner Free Login", use_container_width=True):
                if hmac.compare_digest(owner_pwd, OWNER_MASTER_KEY):
                    st.session_state["access_granted"] = True
                    st.session_state["user_role"] = "owner"
                    st.rerun()
                else:
                    st.error("❌ Galat Owner Password!")

    return False

if not check_access():
    st.stop()

# ==========================================
# HEADER & ACTIVE MODE BADGE
# ==========================================
role = st.session_state.get("user_role", "owner")
if role == "owner":
    badge_txt = "👑 Owner System Mode — 100% Free Unlimited Access • 15X Turbo Pipe Engine"
elif role == "playstore_free":
    badge_txt = "📱 Google Play Store Edition — 100% Free Access • 15X Fast Studio"
else:
    lic = st.session_state.get("active_license", "")
    exp = st.session_state.get("license_expiry", "")
    badge_txt = f"✅ Pro Plan Active (₹{PLAN_PRICE_INR}/Yr) • Key: {lic} • Valid Till: {exp}"

st.markdown(f"""
<div class="studio-banner">
    <h1>🎥 Story2Movie AI — 15X Turbo Studio & Shuddh Hindi</h1>
    <p>{badge_txt}</p>
</div>
""", unsafe_allow_html=True)

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()

def save_uploaded_file_chunked(uploaded_file, dest_path):
    uploaded_file.seek(0)
    chunk_size = 32 * 1024 * 1024
    with open(dest_path, "wb") as out_f:
        while True:
            chunk = uploaded_file.read(chunk_size)
            if not chunk:
                break
            out_f.write(chunk)

def prepare_video_source(uploaded_file, local_path_str, dest_path, status_box=None):
    clean_local = (local_path_str or "").strip().strip('"').strip("'")
    if clean_local:
        if not os.path.exists(clean_local):
            raise FileNotFoundError(f"Local video file nahi mili: {clean_local}")
        if status_box:
            size_gb = round(os.path.getsize(clean_local) / (1024 ** 3), 2)
            status_box.info(f"⚡ Direct Local File ({size_gb} GB) instant ready!")
        return clean_local
    elif uploaded_file is not None:
        size_mb = round((getattr(uploaded_file, "size", 0) / (1024 ** 2)), 1)
        if status_box:
            status_box.info(f"💾 {size_mb} MB video fast-save ho rahi hai...")
        save_uploaded_file_chunked(uploaded_file, dest_path)
        return dest_path
    return None

def get_video_duration_and_fps(vid_path):
    res = subprocess.run([FFMPEG_EXE, "-i", vid_path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
    dur = (int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))) if m_dur else 0.0
    m_fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", res.stderr)
    src_fps = float(m_fps.group(1)) if m_fps else 24.0
    has_audio = "Audio:" in res.stderr
    return dur, src_fps, has_audio

@st.cache_resource
def get_hindi_font(size):
    win_fonts = r"C:\Windows\Fonts"
    linux_fonts = "/usr/share/fonts/truetype/noto"
    candidates = [
        os.path.join(win_fonts, "Nirmala.ttc"),
        os.path.join(win_fonts, "NirmalaB.ttf"),
        os.path.join(win_fonts, "mangal.ttf"),
        os.path.join(linux_fonts, "NotoSansDevanagari-Bold.ttf"),
        os.path.join(linux_fonts, "NotoSansDevanagari-Regular.ttf"),
    ]
    for fp in candidates:
        if os.path.exists(fp):
            for idx in (1, 0):
                try:
                    return ImageFont.truetype(fp, size=size, index=idx)
                except Exception:
                    try:
                        return ImageFont.truetype(fp, size=size)
                    except Exception:
                        pass
    return ImageFont.load_default()

@st.cache_resource
def get_cached_rembg_session(model_name="u2netp"):
    if HAS_REMBG:
        try:
            return rembg_new_session(model_name)
        except Exception:
            return None
    return None

def create_clean_spiritual_backdrop(out_path, w, h, theme_name):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    ny = yy / float(h)
    nx = (xx - w / 2.0) / float(w / 2.0)
    dist = np.sqrt(nx ** 2 + ((yy - h * 0.25) / float(h)) ** 2)

    if "Sunrise" in theme_name or "Maroon" in theme_name:
        r = np.clip(165 * np.exp(-dist * 1.7) + 32 * (1 - ny), 14, 235)
        g = np.clip(95 * np.exp(-dist * 2.0) + 15 * (1 - ny), 8, 185)
        b = np.clip(28 * np.exp(-dist * 2.4) + 15, 10, 95)
    elif "Royal Blue" in theme_name:
        r = np.clip(26 * np.exp(-dist * 2.0) + 10, 8, 85)
        g = np.clip(62 * np.exp(-dist * 1.8) + 20 * (1 - ny), 14, 135)
        b = np.clip(145 * np.exp(-dist * 1.5) + 42 * (1 - ny), 22, 210)
    else:
        r = np.clip(26 * (1 - ny) + 10, 8, 45)
        g = np.clip(22 * (1 - ny) + 10, 8, 40)
        b = np.clip(34 * (1 - ny) + 14, 12, 55)

    arr = np.stack([r, g, b], axis=-1).astype(np.uint8)
    Image.fromarray(arr).save(out_path, format="JPEG", quality=92)

def fit_image_clean(pil_im, w, h, crop_fill=False):
    im = pil_im.convert("RGB")
    src_w, src_h = im.size
    if crop_fill:
        scale = max(w / float(src_w), h / float(src_h))
        nw, nh = int(src_w * scale), int(src_h * scale)
        resized = im.resize((nw, nh), Image.LANCZOS)
        return resized.crop(((nw - w) // 2, (nh - h) // 2, (nw - w) // 2 + w, (nh - h) // 2 + h))
    else:
        bg_scale = max(w / float(src_w), h / float(src_h))
        bg_w, bg_h = int(src_w * bg_scale), int(src_h * bg_scale)
        blurred_bg = im.resize((bg_w, bg_h), Image.BILINEAR).crop(((bg_w - w) // 2, (bg_h - h) // 2, (bg_w - w) // 2 + w, (bg_h - h) // 2 + h))
        blurred_bg = blurred_bg.filter(ImageFilter.GaussianBlur(18))

        scale = min(w / float(src_w), h / float(src_h))
        nw, nh = int(src_w * scale), int(src_h * scale)
        resized = im.resize((nw, nh), Image.LANCZOS)
        blurred_bg.paste(resized, ((w - nw) // 2, (h - nh) // 2))
        return blurred_bg

def clean_halo_free_mask(alpha_arr, threshold=0.22, feather_px=1.5):
    tight = np.clip((alpha_arr - threshold) / 0.32, 0.0, 1.0)
    mask_u8 = (tight * 255.0).astype(np.uint8)
    mask_pil = Image.fromarray(mask_u8)
    if feather_px > 0:
        mask_pil = mask_pil.filter(ImageFilter.GaussianBlur(feather_px))
    return np.array(mask_pil, dtype=np.float32) / 255.0

def composite_without_halo(fg_float, bg_rgb, alpha_2d, warm_match=True):
    alpha = alpha_2d[..., np.newaxis]
    if warm_match:
        fg_adj = fg_float.copy()
        fg_adj[:, :, 0] = np.clip(fg_adj[:, :, 0] * 1.03, 0, 255)
        fg_adj[:, :, 2] = np.clip(fg_adj[:, :, 2] * 0.94, 0, 255)
    else:
        fg_adj = fg_float

    edge_zone = (alpha_2d > 0.02) & (alpha_2d < 0.88)
    if np.any(edge_zone):
        luma = fg_adj.mean(axis=2)
        bright_fringe = edge_zone & (luma > 165.0)
        if np.any(bright_fringe):
            fg_adj[bright_fringe] = fg_adj[bright_fringe] * 0.55 + bg_rgb[bright_fringe] * 0.45

    return fg_adj * alpha + bg_rgb * (1.0 - alpha)

def replace_video_background(
    in_vid_path, bg_img_path, out_vid_path, w, h, method_mode,
    progress_cb=None, status_cb=None, keep_full_frame=True,
    mask_thresh=0.22, feather_val=1.5, preset_speed="ultrafast",
    trim_start=0.0, trim_end=0.0, turbo_skip=3
):
    fps = 18 if turbo_skip >= 2 else 24
    dur_total, _, has_audio = get_video_duration_and_fps(in_vid_path)
    if trim_end > trim_start and trim_end > 0:
        eff_dur = trim_end - trim_start
    else:
        eff_dur = max(dur_total - trim_start, 1.0)
    est_total_frames = max(int(eff_dur * fps), 1)

    bg_rgb = np.array(fit_image_clean(Image.open(bg_img_path), w, h, crop_fill=True), dtype=np.float32)

    if keep_full_frame:
        vf_str = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,fps={fps}"
    else:
        vf_str = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-ow)/2:0,fps={fps}"

    dec_cmd = [FFMPEG_EXE, "-loglevel", "error"]
    if trim_start > 0:
        dec_cmd += ["-ss", f"{trim_start:.2f}"]
    dec_cmd += ["-i", in_vid_path]
    if trim_end > trim_start and trim_end > 0:
        dec_cmd += ["-t", f"{(trim_end - trim_start):.2f}"]
    dec_cmd += ["-vf", vf_str, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]

    enc_cmd = [
        FFMPEG_EXE, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{w}x{h}", "-pix_fmt", "rgb24", "-r", str(fps),
        "-i", "-"
    ]
    if has_audio:
        if trim_start > 0:
            enc_cmd += ["-ss", f"{trim_start:.2f}"]
        enc_cmd += ["-i", in_vid_path]
        if trim_end > trim_start and trim_end > 0:
            enc_cmd += ["-t", f"{(trim_end - trim_start):.2f}"]
        enc_cmd += [
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", out_vid_path
        ]
    else:
        enc_cmd += ["-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p", out_vid_path]

    mp_segmenter = None
    rembg_sess = None
    if "AI Auto" in method_mode:
        if HAS_MEDIAPIPE:
            try:
                mp_segmenter = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
            except Exception:
                mp_segmenter = None
        if mp_segmenter is None:
            rembg_sess = get_cached_rembg_session("u2netp")

    ai_w = 384 if turbo_skip >= 2 else max(512, w // 2)
    ai_h = 216 if turbo_skip >= 2 else max(288, h // 2)
    frame_bytes = w * h * 3

    dec_proc = subprocess.Popen(dec_cmd, stdout=subprocess.PIPE, bufsize=frame_bytes * 4)
    enc_proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, bufsize=frame_bytes * 4)

    cached_alpha = None
    idx_f = 0
    t_loop = time.time()

    try:
        while True:
            raw_bytes = dec_proc.stdout.read(frame_bytes)
            if len(raw_bytes) < frame_bytes:
                break

            arr = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((h, w, 3))
            fg_float = arr.astype(np.float32)

            if "Green Screen" in method_mode:
                non_black_pad = (arr.sum(axis=2) > 8).astype(np.float32)
                r, g, b = fg_float[:, :, 0], fg_float[:, :, 1], fg_float[:, :, 2]
                is_green = (g > 90) & (g > r * 1.2) & (g > b * 1.2)
                raw_mask = np.where(is_green, 0.0, 1.0) * non_black_pad
                alpha_2d = clean_halo_free_mask(raw_mask, threshold=mask_thresh, feather_px=feather_val)
                comp = composite_without_halo(fg_float, bg_rgb, alpha_2d, warm_match=False)
            else:
                if cached_alpha is None or (idx_f % max(1, turbo_skip) == 0):
                    non_black_pad = (arr.sum(axis=2) > 8).astype(np.float32)
                    if mp_segmenter is not None:
                        res = mp_segmenter.process(arr)
                        raw_mask = res.segmentation_mask if res.segmentation_mask is not None else np.ones((h, w), dtype=np.float32)
                        cached_alpha = clean_halo_free_mask(raw_mask * non_black_pad, threshold=mask_thresh, feather_px=feather_val)
                    elif rembg_sess is not None:
                        pil_in = Image.fromarray(arr)
                        small_pil = pil_in.resize((ai_w, ai_h), Image.BILINEAR)
                        cutout_small = rembg_remove(small_pil, session=rembg_sess).convert("RGBA")
                        alpha_small = cutout_small.split()[3].resize((w, h), Image.BILINEAR)
                        raw_alpha = (np.array(alpha_small, dtype=np.float32) / 255.0) * non_black_pad
                        cached_alpha = clean_halo_free_mask(raw_alpha, threshold=mask_thresh, feather_px=feather_val)
                    else:
                        cached_alpha = non_black_pad

                comp = composite_without_halo(fg_float, bg_rgb, cached_alpha, warm_match=True)

            out_bytes = np.clip(comp, 0, 255).astype(np.uint8).tobytes()
            enc_proc.stdin.write(out_bytes)
            idx_f += 1

            if idx_f % 15 == 0:
                pct = min(idx_f / float(est_total_frames), 0.98)
                if progress_cb:
                    progress_cb(pct)
                if status_cb:
                    elapsed = max(time.time() - t_loop, 0.1)
                    fps_real = idx_f / elapsed
                    rem_frames = max(est_total_frames - idx_f, 0)
                    eta = int(rem_frames / max(fps_real, 0.5))
                    status_cb(f"⚡ 15X Turbo Pipe: {idx_f}/{est_total_frames} frames ({int(pct * 100)}%) • Speed: {fps_real:.1f} fps • Baaki ~{eta}s...")

    finally:
        if dec_proc.stdout:
            dec_proc.stdout.close()
        dec_proc.wait()
        if enc_proc.stdin:
            enc_proc.stdin.close()
        enc_proc.wait()
        if mp_segmenter is not None:
            mp_segmenter.close()

# ==========================================
# MAIN NAVIGATION TABS
# ==========================================
tab_names = ["🎭 BG Changer (15X Fast)", "🎥 Story Movie", "⚙️ Settings", "📜 Privacy Policy"]
if role == "owner":
    tab_names.append("👑 Owner License Admin")

tabs = st.tabs(tab_names)
tab_bg, tab_movie, tab_settings, tab_privacy = tabs[0], tabs[1], tabs[2], tabs[3]

if role == "owner":
    with tabs[4]:
        st.subheader(f"👑 Owner License Manager (UPI: {UPI_ID} • ₹{PLAN_PRICE_INR}/Year)")
        st.info("🔗 **Shareable Links:**\n- **Play Store App Link (Free):** `https://your-app-url.com/?source=playstore`\n- **GitHub / WhatsApp / Instagram Paid Link (₹20/Yr):** `https://your-app-url.com/?source=social`")
        db = load_licenses()
        st.metric("Total Paid Users (Social/GitHub/Web)", len(db))

        with st.form("manual_add_user"):
            st.write("**➕ Naya User Manual Activate Karein (1 Saal Ke Liye):**")
            m_user = st.text_input("User Mobile / Email:")
            m_utr = st.text_input("UTR Number:")
            if st.form_submit_button("Generate & Activate Key"):
                if m_user.strip() and m_utr.strip():
                    k = generate_license_code(m_user, m_utr)
                    exp_d = (datetime.now() + timedelta(days=PLAN_DAYS)).strftime("%Y-%m-%d")
                    db[k] = {"user": m_user.strip(), "utr": m_utr.strip(), "amount": PLAN_PRICE_INR, "upi_id": UPI_ID, "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "expires_at": exp_d, "active": True}
                    save_licenses(db)
                    st.success(f"Key Generated: `{k}` (Valid till {exp_d})")

        if db:
            st.write("**📋 Registered Paid Users:**")
            for k, info in list(db.items()):
                c_a, c_b, c_c = st.columns([2.5, 1.5, 1])
                with c_a:
                    st.write(f"**{k}** — {info.get('user')} (UTR: `{info.get('utr')}`)")
                with c_b:
                    st.write(f"Expiry: `{info.get('expires_at')}` | Status: {'✅ Active' if info.get('active') else '🚫 Blocked'}")
                with c_c:
                    if st.button("Toggle Block/Unblock", key=f"tog_{k}"):
                        db[k]["active"] = not info.get("active", True)
                        save_licenses(db)
                        st.rerun()

with tab_settings:
    st.subheader("📐 Screen Size, Framing & 15X Speed Controls")
    aspect_choice = st.radio("Screen Aspect Ratio:", [
        "🖥️ YouTube / Landscape HD (1280x720)",
        "📱 Mobile / Reels Vertical (720x1280)"
    ])
    VID_W, VID_H = (720, 1280) if "Mobile" in aspect_choice else (1280, 720)

    framing_choice = st.radio("Video Framing:", [
        "👤 Full Face & Head Safe (No Zoom Cut)",
        "🔍 Full Screen Zoom Fill (Top Aligned)"
    ])
    KEEP_FULL_FRAME = "Full Face" in framing_choice

    bg_method = st.selectbox("Background Hatane Ka Tarika:", [
        "🤖 AI Auto Person Cutout (Bina Green Screen Ke)",
        "🟩 Green Screen Chroma Key (Green Parda)"
    ])
    custom_bg_photo = st.file_uploader("🌄 Naya Background Photo (Optional):", type=["png", "jpg", "jpeg", "webp"])
    bg_theme = st.selectbox("Built-in Divine Background:", [
        "Golden Divine Sunrise Rays",
        "Peaceful Royal Blue & Gold Aura",
        "Pure Dark Cinema Velvet"
    ])

    turbo_mode = st.selectbox("⚡ Processing Speed Mode:", [
        "🚀 15X Turbo Mode (Recommended for 1GB–15GB Videos)",
        "⚖️ Balanced HD Mode (Medium Speed)",
        "💎 Frame-by-Frame Ultra Sharp (Slowest)"
    ])
    TURBO_SKIP = 3 if "15X" in turbo_mode else (2 if "Balanced" in turbo_mode else 1)

    mask_thresh = st.slider("Cutout Sensitivity (Kam = Kandhe Safe)", 0.10, 0.55, 0.22, 0.02)
    feather_val = st.slider("Edge Smoothness (Feather)", 0.0, 4.0, 1.5, 0.25)
    quality_choice = st.selectbox("Encoding Preset:", [
        "ultrafast (Fastest Render & Download)",
        "fast (Balanced HD)",
        "medium (Studio Quality)"
    ])
    PRESET_SPEED = quality_choice.split(" ")[0]

    c_t1, c_t2 = st.columns(2)
    with c_t1:
        trim_start_sec = st.number_input("Trim Start (sec)", min_value=0.0, value=0.0, step=1.0)
    with c_t2:
        trim_end_sec = st.number_input("Trim End (sec, 0=Full)", min_value=0.0, value=0.0, step=1.0)

    if role == "paid_user":
        if st.button("🔒 Logout / Lock Studio"):
            st.session_state["access_granted"] = False
            st.rerun()

# ==========================================
# TAB 1: 15X ULTRA-FAST VIDEO BACKGROUND CHANGER
# ==========================================
with tab_bg:
    st.subheader("🎭 Video Background Changer (15X Turbo Pipe • Direct Fast Download)")
    bg_vid_upload = st.file_uploader("📹 Video Upload Karein (15 GB Tak — MP4 / MOV / AVI / MKV):", type=["mp4", "mov", "avi", "mkv", "webm"], key="standalone_vid")
    bg_vid_local_path = st.text_input("📂 Ya Direct Local File Path Paste Karein (0-Second Load):", placeholder=r"C:\Users\M S I\Downloads\31032026(1).mp4")

    if st.button("⚡ Start 15X Fast Render & Save MP4", type="primary", use_container_width=True):
        if not bg_vid_upload and not bg_vid_local_path.strip():
            st.error("Pehle koi video upload karein ya Local File Path paste karein!")
        else:
            t0 = time.time()
            wdir = tempfile.mkdtemp(prefix="bg_swap_")
            prog = st.progress(0)
            stat_box = st.empty()
            try:
                temp_in = os.path.join(wdir, "input.mp4")
                actual_in_v = prepare_video_source(bg_vid_upload, bg_vid_local_path, temp_in, status_box=stat_box)

                bg_p = os.path.join(wdir, "new_bg.jpg")
                if custom_bg_photo:
                    fit_image_clean(Image.open(custom_bg_photo), VID_W, VID_H, crop_fill=True).save(bg_p, format="JPEG", quality=92)
                else:
                    create_clean_spiritual_backdrop(bg_p, VID_W, VID_H, bg_theme)

                out_v = os.path.join(APP_DIR, "Background_Changed_Video.mp4")
                replace_video_background(
                    actual_in_v, bg_p, out_v, VID_W, VID_H, bg_method,
                    progress_cb=lambda p: prog.progress(p),
                    status_cb=lambda msg: stat_box.info(msg),
                    keep_full_frame=KEEP_FULL_FRAME,
                    mask_thresh=mask_thresh,
                    feather_val=feather_val,
                    preset_speed=PRESET_SPEED,
                    trim_start=trim_start_sec,
                    trim_end=trim_end_sec,
                    turbo_skip=TURBO_SKIP
                )
                prog.progress(1.0)
                stat_box.empty()
                st.session_state["ready_bg_video"] = out_v
                st.success(f"🎉 Video sirf {round(time.time() - t0, 1)}s mein taiyar! Direct Saved: `{out_v}`")
            except Exception as ex:
                st.error(f"Error: {ex}")
            finally:
                shutil.rmtree(wdir, ignore_errors=True)

    if "ready_bg_video" in st.session_state and os.path.exists(st.session_state["ready_bg_video"]):
        out_path = st.session_state["ready_bg_video"]
        file_mb = round(os.path.getsize(out_path) / (1024 ** 2), 1)
        st.info(f"📁 Output File Ready ({file_mb} MB): `{out_path}`")
        c_dl1, c_dl2 = st.columns(2)
        with c_dl1:
            if is_local_owner_machine() and st.button("📂 Open Output Folder in Windows", use_container_width=True):
                subprocess.Popen(f'explorer /select,"{out_path}"')
        with c_dl2:
            if file_mb <= 500:
                with open(out_path, "rb") as f:
                    st.download_button("⬇️ Download MP4", f, file_name="Background_Changed_Video.mp4", mime="video/mp4", use_container_width=True)
            else:
                st.caption("Large file (>500 MB) seedha aapke local folder mein save ho chuki hai!")
        if file_mb <= 350:
            st.video(out_path)

# ==========================================
# TAB 2: STORY MOVIE + SHUDDH HINDI SUBTITLES
# ==========================================
with tab_movie:
    def render_bottom_subtitle_strip_png(w, strip_h, full_text, active_word_idx, font_obj, color_name):
        overlay = Image.new("RGBA", (w, strip_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        color_map = {
            "Golden Yellow": (255, 215, 0, 255),
            "Aqua Cyan": (0, 245, 255, 255),
            "Pure White": (255, 255, 255, 255)
        }
        hi_rgba = color_map.get(color_name, (255, 215, 0, 255))
        base_rgba = (245, 248, 255, 255) if color_name != "Pure White" else (255, 215, 0, 255)

        words = [wd for wd in full_text.split(" ") if wd.strip()]
        if not words:
            return overlay

        max_text_w = w - 90
        lines, cur_line, cur_str = [], [], ""
        for i, wd in enumerate(words):
            test_str = (cur_str + " " + wd).strip()
            bbox = draw.textbbox((0, 0), test_str, font=font_obj)
            if (bbox[2] - bbox[0]) <= max_text_w or not cur_line:
                cur_line.append((i, wd))
                cur_str = test_str
            else:
                lines.append(cur_line)
                cur_line = [(i, wd)]
                cur_str = wd
        if cur_line:
            lines.append(cur_line)

        active_line_idx = 0
        for l_i, line in enumerate(lines):
            if any(w_i == active_word_idx for (w_i, _) in line):
                active_line_idx = l_i
                break

        start_l = max(0, active_line_idx - 1)
        visible_lines = lines[start_l : start_l + 2]

        sample_bbox = draw.textbbox((0, 0), "कखगघीूेैोौं", font=font_obj)
        line_h = (sample_bbox[3] - sample_bbox[1]) + 14
        box_h = len(visible_lines) * line_h + 24
        box_y1 = max(4, strip_h - box_h - 14)
        box_y2 = strip_h - 8

        draw.rounded_rectangle([28, box_y1, w - 28, box_y2], radius=16, fill=(8, 10, 16, 220), outline=(212, 175, 55, 190), width=2)

        cur_y = box_y1 + 10
        for line in visible_lines:
            full_line_str = " ".join([wd for (_, wd) in line])
            lb = draw.textbbox((0, 0), full_line_str, font=font_obj)
            cur_x = (w - (lb[2] - lb[0])) // 2
            for (w_i, wd) in line:
                col = hi_rgba if w_i == active_word_idx else base_rgba
                draw.text((cur_x + 2, cur_y + 2), wd, font=font_obj, fill=(0, 0, 0, 240))
                draw.text((cur_x, cur_y), wd, font=font_obj, fill=col)
                wb = draw.textbbox((0, 0), wd + " ", font=font_obj)
                cur_x += (wb[2] - wb[0])
            cur_y += line_h
        return overlay

    def normalize_user_video(raw_path, clean_out_path, w, h, preset_speed="ultrafast", trim_start=0.0, trim_end=0.0):
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}:(iw-ow)/2:0,fps=24,format=yuv420p"
        cmd = [FFMPEG_EXE, "-y"]
        if trim_start > 0:
            cmd += ["-ss", f"{trim_start:.2f}"]
        cmd += ["-i", raw_path]
        if trim_end > trim_start and trim_end > 0:
            cmd += ["-t", f"{(trim_end - trim_start):.2f}"]
        cmd += ["-an", "-vf", vf, "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p", clean_out_path]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def split_story_smart(story, duration_mode_str, target_mins):
        clean_story = re.sub(r'\s+', ' ', story).strip()
        raw_sentences = [s.strip() for s in re.split(r'(?<=[।.!?])\s+', clean_story) if len(s.strip()) > 2]
        if not raw_sentences:
            raw_sentences = [clean_story]
        if "Jitni Story" in duration_mode_str:
            return [{"scene_no": i + 1, "narration": s} for i, s in enumerate(raw_sentences)]
        needed_scenes = max(1, target_mins * 4)
        return [{"scene_no": i + 1, "narration": raw_sentences[i % len(raw_sentences)]} for i in range(needed_scenes)]

    async def _tts_async(clean_text, voice_code, rate_str, out_path):
        communicate = edge_tts.Communicate(clean_text, voice_code, rate=rate_str)
        word_timings = []
        with open(out_path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_file.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    word_timings.append((chunk["offset"] / 10_000_000.0, chunk["duration"] / 10_000_000.0, chunk["text"]))
        return word_timings

    def generate_tts_sync(text, voice_code, rate_str, out_path):
        clean_text = re.sub(r'\s+', ' ', re.sub(r'[*#_~{}|\\]+', ' ', text)).strip() or "Om Shanti."
        loop = asyncio.new_event_loop()
        try:
            timings = loop.run_until_complete(_tts_async(clean_text, voice_code, rate_str, out_path))
        finally:
            loop.close()
        return clean_text, timings

    def get_audio_duration(aud_path):
        res = subprocess.run([FFMPEG_EXE, "-i", aud_path], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="ignore")
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", res.stderr)
        return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else 4.0

    def render_scene_ultra_fast(scene_dir, bg_source_path, is_video_bg, aud_path, clean_txt, word_timings, has_subs, font_obj, color_name, clip_path, duration, idx, w, h, preset_speed="ultrafast"):
        strip_h = 175
        words = [wd for wd in clean_txt.split(" ") if wd.strip()]

        if not has_subs or not words:
            if is_video_bg:
                cmd = [
                    FFMPEG_EXE, "-y", "-stream_loop", "-1", "-i", bg_source_path, "-i", aud_path,
                    "-t", f"{duration:.2f}", "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "44100", "-b:a", "128k", "-shortest", clip_path
                ]
            else:
                fps = 24
                frames = max(int(duration * fps), 12)
                zp = f"zoompan=z='min(zoom+0.0008,1.10)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
                cmd = [
                    FFMPEG_EXE, "-y", "-loop", "1", "-framerate", str(fps), "-t", f"{duration:.2f}", "-i", bg_source_path,
                    "-i", aud_path, "-vf", zp,
                    "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-ar", "44100", "-b:a", "128k", "-shortest", clip_path
                ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return

        n_w = len(words)
        if word_timings and len(word_timings) > 1:
            raw_starts = [wt[0] for wt in word_timings]
            step_starts = [raw_starts[min(int((i / float(n_w)) * len(raw_starts)), len(raw_starts) - 1)] for i in range(n_w)]
        else:
            step_starts = [duration * (i / float(n_w)) for i in range(n_w)]

        sub_list_txt = os.path.join(scene_dir, f"sublist_{idx}.txt")
        with open(sub_list_txt, "w", encoding="utf-8") as f_sl:
            for w_i in range(n_w):
                st_t = step_starts[w_i]
                end_t = step_starts[w_i + 1] if (w_i + 1 < n_w) else duration
                seg_dur = max(end_t - st_t, 0.08)
                png_p = os.path.join(scene_dir, f"sub_{idx}_{w_i}.png")
                strip_img = render_bottom_subtitle_strip_png(w, strip_h, clean_txt, w_i, font_obj, color_name)
                strip_img.save(png_p, format="PNG")
                f_sl.write(f"file '{png_p.replace(chr(92), '/')}'\n")
                f_sl.write(f"duration {seg_dur:.3f}\n")
            last_png = os.path.join(scene_dir, f"sub_{idx}_{n_w - 1}.png")
            f_sl.write(f"file '{last_png.replace(chr(92), '/')}'\n")

        y_pos = h - strip_h
        if is_video_bg:
            cmd = [
                FFMPEG_EXE, "-y", "-stream_loop", "-1", "-i", bg_source_path,
                "-f", "concat", "-safe", "0", "-i", sub_list_txt, "-i", aud_path,
                "-t", f"{duration:.2f}",
                "-filter_complex", f"[0:v][1:v]overlay=0:{y_pos}:shortest=1,format=yuv420p[vout]",
                "-map", "[vout]", "-map", "2:a:0",
                "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-b:a", "128k", "-shortest", clip_path
            ]
        else:
            fps = 24
            frames = max(int(duration * fps), 12)
            zp = f"zoompan=z='min(zoom+0.0008,1.10)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}"
            cmd = [
                FFMPEG_EXE, "-y", "-loop", "1", "-framerate", str(fps), "-t", f"{duration:.2f}", "-i", bg_source_path,
                "-f", "concat", "-safe", "0", "-i", sub_list_txt, "-i", aud_path,
                "-filter_complex", f"[0:v]{zp}[bg];[bg][1:v]overlay=0:{y_pos}:shortest=1,format=yuv420p[vout]",
                "-map", "[vout]", "-map", "2:a:0",
                "-c:v", "libx264", "-preset", preset_speed, "-crf", "22", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-ar", "44100", "-b:a", "128k", "-shortest", clip_path
            ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    story_text = st.text_area(
        "✍️ Apni Story ya Script yahan paste karein:",
        height=150,
        placeholder="सन्तुष्टमणियों का भाग्य - दिल का गीत : पाना था सो पा लिया..."
    )

    with st.expander("🎬 Presenter Video, Photos, Voice & BGM Options", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            mode = st.radio("Engine Mode:", ["🆓 100% Free Studio (₹0 Cost)", "💎 Paid Pro Engine (OpenAI TTS)"])
            is_free = "Free" in mode
            api_key = "" if is_free else st.text_input("OpenAI API Key", type="password", placeholder="sk-...")
            presenter_mode = st.radio("Visual Mode:", [
                "🖼️ Photos / Spiritual Background (Neeche Text)",
                "🎬 Apna Video Upload / Local Path Dein"
            ])
        with c2:
            if is_free:
                voice = st.selectbox("Neural Voice:", [
                    "hi-IN-MadhurNeural (Hindi Male)",
                    "hi-IN-SwaraNeural (Hindi Female)",
                    "en-IN-PrabhatNeural (Indian English Male)",
                    "en-IN-NeerjaNeural (Indian English Female)"
                ])
            else:
                voice = st.selectbox("OpenAI Voice:", ["onyx", "nova", "alloy", "echo", "fable", "shimmer"])
            speech_rate = st.selectbox("Bolne Ki Speed:", ["+0% (Normal)", "-10% (Slow & Deep)", "+10% (Fast)"])
            sub_position = st.radio("Subtitles:", ["⬇️ Neeche Subtitle Patti (Bottom)", "🚫 No Subtitles"])
            sub_color_name = st.selectbox("Active Word Color:", ["Golden Yellow", "Aqua Cyan", "Pure White"])
            sub_font_size = st.slider("Text Font Size:", 28, 56, 38)

        user_video_file = None
        user_video_local_path = ""
        apply_bg_change_in_movie = False
        if "Apna Video" in presenter_mode:
            user_video_file = st.file_uploader("📹 Video Upload (15 GB Tak):", type=["mp4", "mov", "avi", "mkv", "webm"])
            user_video_local_path = st.text_input("📂 Ya Desktop Local Path:", placeholder=r"D:\Videos\my_video.mp4")
            apply_bg_change_in_movie = st.checkbox("✨ Is Video Ka Background Bhi Change Karein", value=True)

        scene_photos = st.file_uploader("🖼️ Apni Photos Upload Karein (Optional):", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True)
        duration_mode = st.radio("Duration:", ["⚡ Jitni Story Likhi Hai Utna Hi (Fastest!)", "⏱️ Custom Minutes Set Karein"])
        target_minutes = st.slider("Movie Duration (Minutes):", 1, 120, 2) if "Custom" in duration_mode else 1
        bgm_file = st.file_uploader("🎵 Background Music (MP3/WAV):", type=["mp3", "wav"])
        bgm_volume = st.slider("BGM Volume (%):", 5, 40, 12)

    if st.button("⚡ Generate Movie & Ready Download", type="primary", use_container_width=True):
        if not is_free and not api_key:
            st.error("Paid Mode ke liye OpenAI API Key dalein, ya Free Mode chunein!")
        elif "Apna Video" in presenter_mode and not user_video_file and not user_video_local_path.strip():
            st.error("Pehle apna video upload karein ya Local File Path paste karein!")
        elif not story_text.strip():
            st.error("Pehle story likhein!")
        else:
            start_time = time.time()
            work_dir = tempfile.mkdtemp(prefix="s2m_fast_")
            progress = st.progress(0)
            status = st.empty()

            try:
                hindi_font = get_hindi_font(sub_font_size)
                has_subs = "No Subtitles" not in sub_position

                default_bg_path = os.path.join(work_dir, "default_bg.jpg")
                if custom_bg_photo:
                    fit_image_clean(Image.open(custom_bg_photo), VID_W, VID_H, crop_fill=True).save(default_bg_path, format="JPEG", quality=92)
                else:
                    create_clean_spiritual_backdrop(default_bg_path, VID_W, VID_H, bg_theme)

                clean_user_video_path = None
                if "Apna Video" in presenter_mode and (user_video_file or user_video_local_path.strip()):
                    temp_raw = os.path.join(work_dir, "raw_upload.mp4")
                    actual_raw_vid = prepare_video_source(user_video_file, user_video_local_path, temp_raw, status_box=status)
                    clean_user_video_path = os.path.join(work_dir, "clean_user_vid.mp4")

                    if apply_bg_change_in_movie:
                        replace_video_background(
                            actual_raw_vid, default_bg_path, clean_user_video_path, VID_W, VID_H, bg_method,
                            status_cb=lambda msg: status.info(msg),
                            keep_full_frame=KEEP_FULL_FRAME,
                            mask_thresh=mask_thresh,
                            feather_val=feather_val,
                            preset_speed=PRESET_SPEED,
                            trim_start=trim_start_sec,
                            trim_end=trim_end_sec,
                            turbo_skip=TURBO_SKIP
                        )
                        bg_only_out = os.path.join(APP_DIR, "Background_Changed_Video.mp4")
                        shutil.copy(clean_user_video_path, bg_only_out)
                        st.session_state["ready_bg_video"] = bg_only_out
                    else:
                        status.info("🎬 Video taiyar kiya ja raha hai...")
                        normalize_user_video(actual_raw_vid, clean_user_video_path, VID_W, VID_H, preset_speed=PRESET_SPEED, trim_start=trim_start_sec, trim_end=trim_end_sec)

                extra_scene_paths = []
                if scene_photos:
                    for idx_p, up_f in enumerate(scene_photos):
                        ep = os.path.join(work_dir, f"real_scene_{idx_p}.jpg")
                        fit_image_clean(Image.open(up_f), VID_W, VID_H, crop_fill=False).save(ep, format="JPEG", quality=92)
                        extra_scene_paths.append(ep)

                bgm_path = None
                if bgm_file:
                    bgm_path = os.path.join(work_dir, "bgm.mp3")
                    save_uploaded_file_chunked(bgm_file, bgm_path)

                client = OpenAI(api_key=api_key) if not is_free else None
                voice_code = voice.split(" ")[0]
                rate_code = speech_rate.split(" ")[0]
                scenes = split_story_smart(story_text, duration_mode, target_minutes)

                def process_real_scene(idx, sc):
                    img_p = os.path.join(work_dir, f"img_{idx}.jpg")
                    aud_p = os.path.join(work_dir, f"aud_{idx}.mp3")
                    clip_p = os.path.join(work_dir, f"clip_{idx}.mp4")
                    try:
                        word_timings = []
                        if is_free:
                            clean_txt, word_timings = generate_tts_sync(sc["narration"], voice_code, rate_code, aud_p)
                        else:
                            clean_txt = sc["narration"]
                            sp = client.audio.speech.create(model="tts-1", voice=voice, input=clean_txt)
                            sp.stream_to_file(aud_p)

                        if not os.path.exists(aud_p) or os.path.getsize(aud_p) < 400:
                            return None

                        dur = max(get_audio_duration(aud_p), 0.8)
                        use_video_here = ("Apna Video" in presenter_mode) and ((not extra_scene_paths) or (idx % 2 == 1))

                        if use_video_here:
                            render_scene_ultra_fast(
                                work_dir, clean_user_video_path, True, aud_p, clean_txt, word_timings,
                                has_subs, hindi_font, sub_color_name, clip_p, dur, idx, VID_W, VID_H, preset_speed=PRESET_SPEED
                            )
                        else:
                            if extra_scene_paths:
                                shutil.copy(extra_scene_paths[(idx - 1) % len(extra_scene_paths)], img_p)
                            else:
                                shutil.copy(default_bg_path, img_p)
                            render_scene_ultra_fast(
                                work_dir, img_p, False, aud_p, clean_txt, word_timings,
                                has_subs, hindi_font, sub_color_name, clip_p, dur, idx, VID_W, VID_H, preset_speed=PRESET_SPEED
                            )

                        if os.path.exists(clip_p) and os.path.getsize(clip_p) > 3000:
                            return (idx, clip_p)
                    except Exception:
                        return None
                    return None

                workers = 6 if is_free else 3
                completed_map = {}
                done_count = 0

                with ThreadPoolExecutor(max_workers=workers) as executor:
                    futures = [executor.submit(process_real_scene, idx, sc) for idx, sc in enumerate(scenes, 1)]
                    for fut in as_completed(futures):
                        done_count += 1
                        res = fut.result()
                        if res is not None:
                            completed_map[res[0]] = res[1]
                        elapsed = int(time.time() - start_time)
                        status.text(f"⚡ Rendering: {done_count}/{len(scenes)} Scenes Done ({elapsed}s)...")
                        progress.progress(min(done_count / len(scenes), 0.92))

                ordered_clips = [completed_map[i] for i in sorted(completed_map.keys())]
                if not ordered_clips:
                    st.error("Koi valid scene render nahi ho paya.")
                else:
                    status.info("🎞️ Final MP4 joda ja raha hai...")
                    list_txt = os.path.join(work_dir, "concat_list.txt")
                    with open(list_txt, "w", encoding="utf-8") as f:
                        for cp in ordered_clips:
                            f.write(f"file '{cp.replace(chr(92), '/')}'\n")

                    merged_raw = os.path.join(work_dir, "merged_raw.mp4")
                    subprocess.run([FFMPEG_EXE, "-y", "-f", "concat", "-safe", "0", "-i", list_txt, "-c", "copy", merged_raw],
                                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

                    out_file = os.path.join(APP_DIR, "Story2Movie_ShuddhHindi.mp4")
                    if bgm_path and os.path.exists(bgm_path):
                        vol_factor = bgm_volume / 100.0
                        subprocess.run([
                            FFMPEG_EXE, "-y", "-i", merged_raw, "-stream_loop", "-1", "-i", bgm_path,
                            "-filter_complex", f"[1:a]volume={vol_factor:.2f}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                            "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", out_file
                        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        shutil.copy(merged_raw, out_file)

                    total_sec = round(time.time() - start_time, 1)
                    progress.progress(1.0)
                    st.session_state["ready_movie_file"] = out_file
                    st.session_state["ready_movie_time"] = total_sec
            except Exception as e:
                st.error(f"Error: {e}")
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)

    if "ready_movie_file" in st.session_state and os.path.exists(st.session_state["ready_movie_file"]):
        t_done = st.session_state.get("ready_movie_time", "")
        st.success(f"🎉 Movie {t_done} Seconds Mein Taiyar!")
        st.video(st.session_state["ready_movie_file"])
        c1, c2 = st.columns(2)
        with c1:
            with open(st.session_state["ready_movie_file"], "rb") as f:
                st.download_button("⬇️ Download Final Movie (MP4)", f, file_name="Story2Movie_ShuddhHindi.mp4", mime="video/mp4", use_container_width=True)
        if "ready_bg_video" in st.session_state and os.path.exists(st.session_state["ready_bg_video"]):
            with c2:
                with open(st.session_state["ready_bg_video"], "rb") as f_bg:
                    st.download_button("⬇️ Download BG-Changed Video (MP4)", f_bg, file_name="Background_Changed_Video.mp4", mime="video/mp4", use_container_width=True)

# ==========================================
# TAB 4: PRIVACY POLICY
# ==========================================
with tab_privacy:
    st.subheader("📜 Privacy Policy — Story2Movie AI")
    st.markdown(f"""
    **Effective Date:** November 2026  
    1. **Play Store vs Social Access:** The Google Play Store app edition is 100% free to use. Direct web/social distribution offers a ₹{PLAN_PRICE_INR}/year Pro subscription via UPI (`{UPI_ID}`).  
    2. **Media Processing:** Uploaded videos, images, and audio files are processed in memory streams and temporary storage is automatically cleared after rendering.  
    3. **No Data Selling:** We do not sell, rent, or share personal user media or scripts with third parties.
    """)