@echo off
chcp 65001 >nul
echo ======================================
echo   D.MON - مشغل التحميل المحلي (Windows)
echo ======================================

where python >nul 2>nul
if errorlevel 1 (
  echo خطأ: لم يتم العثور على Python. يُرجى تثبيته من https://www.python.org/downloads/
  pause
  exit /b 1
)

echo جاري تحديث مكتبة yt-dlp إلى أحدث إصدار...
python -m pip install -U yt-dlp --quiet

echo.
echo اختر طريقة التشغيل:
echo   1) تشغيل تطبيق سطح المكتب (D.MON)
echo   2) تشغيل واجهة الويب المحلية على http://localhost:8080
set /p RUN_MODE=اختيارك [1/2]: 
if "%RUN_MODE%"=="2" (
  python -m pip install -r requirements.txt --quiet
  echo افتح المتصفح على: http://localhost:8080
  python app.py
) else (
  python D.MON
)
pause
