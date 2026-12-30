#!/usr/bin/env bash
set -euo pipefail

echo "======================================"
echo "  D.MON - مشغل التحميل المحلي (Termux)"
echo "======================================"

if ! command -v python >/dev/null 2>&1 || ! command -v ffmpeg >/dev/null 2>&1; then
  echo "جاري تثبيت المتطلبات الأساسية (python و ffmpeg)..."
  pkg update -y
  pkg install -y python ffmpeg
fi

echo "جاري تحديث مكتبة yt-dlp إلى أحدث إصدار..."
python -m pip install -U yt-dlp --quiet

# تجهيز مجلد التنزيلات في أندرويد إن أمكن
DEST_DIR="."
if [ -d "$HOME/storage/downloads" ]; then
  DEST_DIR="$HOME/storage/downloads"
elif command -v termux-setup-storage >/dev/null 2>&1; then
  echo "ملاحظة: يمكنك تشغيل 'termux-setup-storage' مرة واحدة لحفظ الملفات في مجلد Downloads مباشرة."
fi

echo ""
echo "اختر طريقة التشغيل:"
echo "  1) تحميل رابط فيديو أو صوت مباشرة (موصى به)"
echo "  2) تشغيل واجهة الويب المحلية على http://localhost:8080"
read -rp "اختيارك [1/2]: " RUN_MODE
RUN_MODE="${RUN_MODE:-1}"

if [ "$RUN_MODE" = "2" ]; then
  python -m pip install -r requirements.txt --quiet
  echo "افتح المتصفح على: http://localhost:8080"
  exec python app.py
fi

read -rp "أدخل رابط الفيديو: " MEDIA_URL
MEDIA_URL="$(printf '%s' "$MEDIA_URL" | xargs)"
if [ -z "$MEDIA_URL" ]; then
  echo "خطأ: لم يتم إدخال أي رابط."
  exit 1
fi

echo "اختر الصيغة:"
echo "  1) فيديو (Video)"
echo "  2) صوت فقط (MP3)"
read -rp "اختيارك [1/2]: " FORMAT_CHOICE
FORMAT_CHOICE="${FORMAT_CHOICE:-1}"

OUT_TMPL="${DEST_DIR}/%(title)s.%(ext)s"

if [ "$FORMAT_CHOICE" = "2" ]; then
  echo "جاري تحميل الصوت بصيغة MP3 إلى: ${DEST_DIR}"
  python -m yt_dlp -x --audio-format mp3 --audio-quality 192K -o "$OUT_TMPL" "$MEDIA_URL"
else
  echo "جاري تحميل الفيديو إلى: ${DEST_DIR}"
  python -m yt_dlp -f "bestvideo+bestaudio/best" --merge-output-format mp4 -o "$OUT_TMPL" "$MEDIA_URL"
fi

echo "تم التحميل بنجاح!"
