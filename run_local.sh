#!/usr/bin/env bash
set -euo pipefail

echo "========================================="
echo "  D.MON - مشغل التحميل المحلي (Linux/macOS)"
echo "========================================="

PYTHON_BIN="python3"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

echo "جاري تحديث مكتبة yt-dlp إلى أحدث إصدار..."
"$PYTHON_BIN" -m pip install -U yt-dlp --quiet

echo ""
echo "اختر طريقة التشغيل:"
echo "  1) تشغيل تطبيق سطح المكتب (D.MON)"
echo "  2) تشغيل واجهة الويب المحلية على http://localhost:8080"
read -rp "اختيارك [1/2]: " RUN_MODE
RUN_MODE="${RUN_MODE:-1}"

if [ "$RUN_MODE" = "2" ]; then
  "$PYTHON_BIN" -m pip install -r requirements.txt --quiet
  echo "افتح المتصفح على: http://localhost:8080"
  exec "$PYTHON_BIN" app.py
fi

exec "$PYTHON_BIN" D.MON
