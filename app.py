import ipaddress
import json
import os
import re
import socket
import threading
import time
from functools import wraps
from urllib.parse import urlparse

import jwt
import requests
import yt_dlp
from cryptography.x509 import load_pem_x509_certificate
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "firebase-applet-config.json")

with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    FIREBASE_CONFIG = json.load(f)

PROJECT_ID = FIREBASE_CONFIG["projectId"]
FIREBASE_ISSUER = f"https://securetoken.google.com/{PROJECT_ID}"
GOOGLE_CERTS_URL = (
    "https://www.googleapis.com/robot/v1/metadata/x509/"
    "securetoken@system.gserviceaccount.com"
)
MAX_PROXY_BYTES = 100 * 1024 * 1024  # 100 MB safety cap

app = Flask(__name__, static_folder="static", static_url_path="")

# Allow Vercel deployments, localhost dev, and any explicit ALLOWED_ORIGINS
allowed_origins = [
    re.compile(r"^https://([a-zA-Z0-9-]+\.)+vercel\.app$"),
    re.compile(r"^http://localhost(:\d+)?$"),
    re.compile(r"^https://([a-zA-Z0-9-]+\.)+cloud\.run$"),
    re.compile(r"^https://([a-zA-Z0-9-]+\.)+run\.app$"),
]
extra_origins = os.environ.get("ALLOWED_ORIGINS", "")
for origin in extra_origins.split(","):
    cleaned = origin.strip().rstrip("/")
    if cleaned:
        allowed_origins.append(cleaned)

CORS(
    app,
    resources={r"/api/*": {"origins": allowed_origins}},
    allow_headers=["Authorization", "Content-Type"],
    methods=["GET", "POST", "OPTIONS"],
    max_age=3600,
)

# --- Firebase ID Token Verification Cache ---
_certs_lock = threading.Lock()
_certs_cache = {"certs": {}, "expires_at": 0.0}


def _get_google_public_keys():
    now = time.time()
    with _certs_lock:
        if _certs_cache["certs"] and now < _certs_cache["expires_at"]:
            return _certs_cache["certs"]

    resp = requests.get(GOOGLE_CERTS_URL, timeout=10)
    resp.raise_for_status()
    raw_certs = resp.json()

    keys = {}
    for kid, pem in raw_certs.items():
        cert = load_pem_x509_certificate(pem.encode("utf-8"))
        keys[kid] = cert.public_key()

    cache_control = resp.headers.get("Cache-Control", "")
    max_age = 3600
    m = re.search(r"max-age=(\d+)", cache_control)
    if m:
        max_age = max(60, min(int(m.group(1)), 86400))

    with _certs_lock:
        _certs_cache["certs"] = keys
        _certs_cache["expires_at"] = now + max_age
    return keys


def verify_firebase_id_token(token):
    if not token or not isinstance(token, str):
        raise ValueError("رمز المصادقة مفقود.")

    header = jwt.get_unverified_header(token)
    kid = header.get("kid")
    alg = header.get("alg")
    if alg != "RS256" or not kid:
        raise ValueError("توقيع رمز المصادقة غير صالح.")

    keys = _get_google_public_keys()
    public_key = keys.get(kid)
    if public_key is None:
        # Refresh once in case keys rotated recently
        with _certs_lock:
            _certs_cache["expires_at"] = 0.0
        keys = _get_google_public_keys()
        public_key = keys.get(kid)

    if public_key is None:
        raise ValueError("مفتاح التحقق غير متوفر.")

    decoded = jwt.decode(
        token,
        key=public_key,
        algorithms=["RS256"],
        audience=PROJECT_ID,
        issuer=FIREBASE_ISSUER,
        options={"require": ["exp", "iat", "sub", "aud", "iss"]},
    )

    uid = decoded.get("sub")
    if not uid or not isinstance(uid, str):
        raise ValueError("معرّف المستخدم غير صالح.")
    return decoded


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return (
                jsonify({"error": "يرجى تسجيل الدخول بحساب Google أولاً."}),
                401,
            )
        token = auth_header[7:].strip()
        try:
            claims = verify_firebase_id_token(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "انتهت صلاحية الجلسة، يرجى إعادة المحاولة."}), 401
        except Exception:
            return jsonify({"error": "فشل التحقق من هوية حساب Google."}), 401
        request.firebase_user = {
            "uid": claims["sub"],
            "email": claims.get("email", ""),
            "name": claims.get("name", ""),
        }
        return fn(*args, **kwargs)

    return wrapper


def _is_safe_public_url(raw_url):
    if not raw_url or not isinstance(raw_url, str) or len(raw_url) > 2048:
        return False, "الرابط غير صالح."
    try:
        parsed = urlparse(raw_url.strip())
    except Exception:
        return False, "تعذر قراءة الرابط."
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "يجب أن يبدأ الرابط بـ http:// أو https://"
    hostname = parsed.hostname.lower()
    if hostname in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
        return False, "هذا الرابط غير مسموح به."

    try:
        infos = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False, "تعذر الوصول إلى النطاق المحدد."

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False, "هذا الرابط غير مسموح به."
    return True, None


def _safe_filename(title, ext):
    cleaned = re.sub(r'[\\/*?:"<>|\r\n\t]+', "_", (title or "dmon_media").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)[:120].strip(" .")
    if not cleaned:
        cleaned = "dmon_media"
    safe_ext = re.sub(r"[^a-zA-Z0-9]+", "", (ext or "mp4"))[:10] or "mp4"
    return f"{cleaned}.{safe_ext}"


@app.route("/")
def serve_index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/favicon.ico")
def favicon():
    return "", 204


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "service": "dmon-api",
            "version": "1.1.0",
            "authRequired": False,
            "modes": ["video", "audio"],
        }
    )


@app.route("/api/config", methods=["GET"])
def public_config():
    return jsonify(
        {
            "apiKey": FIREBASE_CONFIG.get("apiKey", ""),
            "authDomain": FIREBASE_CONFIG.get("authDomain", ""),
            "projectId": FIREBASE_CONFIG.get("projectId", ""),
            "appId": FIREBASE_CONFIG.get("appId", ""),
            "messagingSenderId": FIREBASE_CONFIG.get("messagingSenderId", ""),
            "storageBucket": FIREBASE_CONFIG.get("storageBucket", ""),
            "firestoreDatabaseId": FIREBASE_CONFIG.get("firestoreDatabaseId", "dmon-db"),
        }
    )


@app.route("/api/extract", methods=["POST"])
def extract_media():
    data = request.get_json(silent=True) or {}
    raw_url = (data.get("url") or "").strip()
    mode = (data.get("mode") or "video").strip().lower()

    if mode not in ("video", "audio"):
        return jsonify({"error": "نوع التحميل يجب أن يكون video أو audio."}), 400

    safe, err_msg = _is_safe_public_url(raw_url)
    if not safe:
        return jsonify({"error": err_msg}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 20,
        "extract_flat": False,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(raw_url, download=False)
    except yt_dlp.utils.DownloadError as exc:
        msg = str(exc).lower()
        if "not a bot" in msg or "confirm you" in msg:
            return (
                jsonify(
                    {
                        "error": (
                            "حظر الموقع المصدر الطلب من السيرفر السحابي برسالة التحقق ضد الروبوتات. "
                            "هذا ليس خطأً في تسجيل دخولك — جرّب رابطاً من مصدر آخر أو استخدم نسخة D.MON المحلية على جهازك."
                        )
                    }
                ),
                403,
            )
        if "private video" in msg:
            return jsonify({"error": "هذا الفيديو خاص وغير متاح للتحميل."}), 422
        return jsonify({"error": "تعذر استخراج بيانات الفيديو من هذا الرابط."}), 422
    except Exception:
        return jsonify({"error": "حدث خطأ غير متوقع أثناء معالجة الرابط."}), 500

    if not info:
        return jsonify({"error": "لم يتم العثور على وسائط في هذا الرابط."}), 404

    if info.get("_type") == "playlist" and info.get("entries"):
        first = next((e for e in info["entries"] if e), None)
        if not first:
            return jsonify({"error": "القائمة فارغة."}), 404
        info = first

    raw_formats = info.get("formats") or []
    progressive_videos = []
    audio_streams = []

    for fmt in raw_formats:
        fmt_url = fmt.get("url")
        if not fmt_url or not fmt_url.startswith(("http://", "https://")):
            continue
        proto = (fmt.get("protocol") or "").lower()
        if "m3u8" in proto or "dash" in proto:
            continue

        vcodec = fmt.get("vcodec") or "none"
        acodec = fmt.get("acodec") or "none"
        ext = fmt.get("ext") or ""
        filesize = fmt.get("filesize") or fmt.get("filesize_approx")

        if vcodec != "none" and acodec != "none":
            progressive_videos.append(
                {
                    "formatId": fmt.get("format_id", ""),
                    "ext": ext or "mp4",
                    "label": fmt.get("format_note")
                    or (f"{fmt.get('height')}p" if fmt.get("height") else "فيديو"),
                    "height": fmt.get("height") or 0,
                    "filesize": filesize,
                    "url": fmt_url,
                    "kind": "video",
                }
            )
        elif vcodec == "none" and acodec != "none":
            abr = fmt.get("abr") or fmt.get("tbr") or 0
            audio_streams.append(
                {
                    "formatId": fmt.get("format_id", ""),
                    "ext": ext or "m4a",
                    "label": f"{int(round(abr))} kbps ({ext})" if abr else f"صوت ({ext})",
                    "abr": abr,
                    "filesize": filesize,
                    "url": fmt_url,
                    "kind": "audio",
                }
            )

    progressive_videos.sort(key=lambda x: (x["ext"] == "mp4", x["height"]), reverse=True)
    audio_streams.sort(key=lambda x: (x["ext"] in ("m4a", "mp3"), x["abr"]), reverse=True)

    chosen_list = audio_streams if mode == "audio" else progressive_videos
    fallback_url = info.get("url") if (info.get("url") or "").startswith(("http://", "https://")) else ""
    best = chosen_list[0] if chosen_list else None

    if not best and fallback_url:
        best = {
            "formatId": info.get("format_id", "best"),
            "ext": info.get("ext") or ("m4a" if mode == "audio" else "mp4"),
            "label": "أفضل جودة متاحة",
            "filesize": info.get("filesize") or info.get("filesize_approx"),
            "url": fallback_url,
            "kind": mode,
        }

    if not best:
        return jsonify({"error": "لم يتم العثور على روابط تحميل مباشرة لهذا المحتوى."}), 404

    formats_out = (audio_streams[:5] + progressive_videos[:5]) if mode == "audio" else (progressive_videos[:6] + audio_streams[:4])

    return jsonify(
        {
            "id": str(info.get("id") or "")[:100],
            "title": str(info.get("title") or "بدون عنوان")[:300],
            "uploader": str(info.get("uploader") or "")[:200],
            "thumbnail": str(info.get("thumbnail") or "")[:2048],
            "duration": info.get("duration") if isinstance(info.get("duration"), (int, float)) else 0,
            "webpageUrl": str(info.get("webpage_url") or raw_url)[:2048],
            "mode": mode,
            "best": best,
            "formats": formats_out,
        }
    )


@app.route("/api/download", methods=["POST"])
def proxy_download():
    data = request.get_json(silent=True) or {}
    media_url = (data.get("mediaUrl") or "").strip()
    title = data.get("title") or "dmon_media"
    ext = data.get("ext") or "mp4"

    safe, err_msg = _is_safe_public_url(media_url)
    if not safe:
        return jsonify({"error": err_msg}), 400

    try:
        upstream = requests.get(media_url, stream=True, timeout=25)
    except requests.RequestException:
        return jsonify({"error": "تعذر الاتصال بمصدر الملف."}), 502

    if upstream.status_code >= 400:
        upstream.close()
        return jsonify({"error": "رفض المصدر تحميل الملف أو انتهت صلاحية الرابط."}), 502

    content_length = upstream.headers.get("Content-Length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_PROXY_BYTES:
        upstream.close()
        return jsonify({"error": "حجم الملف أكبر من الحد المسموح للتحميل عبر السيرفر (100MB). استخدم الرابط المباشر."}), 413

    filename = _safe_filename(title, ext)
    content_type = upstream.headers.get("Content-Type") or "application/octet-stream"

    def generate():
        total = 0
        try:
            for chunk in upstream.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_PROXY_BYTES:
                    break
                yield chunk
        finally:
            upstream.close()

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
    }
    return Response(stream_with_context(generate()), content_type=content_type, headers=headers)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    host = "0.0.0.0" if os.environ.get("K_SERVICE") else "127.0.0.1"
    print(f"D.MON API listening on http://localhost:{port}")
    app.run(host=host, port=port, debug=False)
