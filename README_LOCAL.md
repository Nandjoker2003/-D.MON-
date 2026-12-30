# تشغيل D.MON محلياً على جهازك (لتحميل روابط YouTube بدون حظر السحابة)

عند استخدام الموقع السحابي (`https://dmon-downloader.cloud.run`)، يفرض **YouTube** أحياناً التحقق ضد الروبوتات على عناوين IP الخاصة بالسيرفرات السحابية. تشغيل الأداة محلياً على جهازك يجعل الطلب يخرج من اتصالك الشخصي ويحفظ الملفات مباشرةً لديك.

## 1. على هاتف أندرويد (تطبيق Termux)

1. ثبّت تطبيق **Termux** ثم نفّذ الأوامر التالية مرة واحدة لتنزيل المشروع وتجهيزه:
   ```bash
   pkg update -y && pkg install -y git python ffmpeg
   termux-setup-storage
   git clone -b feat/dmon-api-server https://github.com/Nandjoker2003/-D.MON-.git dmon
   cd dmon
   chmod +x run_termux.sh
   ```
2. في كل مرة تريد التحميل، نفّذ فقط:
   ```bash
   bash run_termux.sh
   ```
   سيقوم السكربت تلقائياً بتحديث `yt-dlp`، وسؤالك عن الرابط والصيغة (**فيديو MP4** أو **صوت MP3**)، وحفظ الملف في مجلد `Downloads` على هاتفك.

*(بعد دمج طلب الدمج PR #1 في الفرع الرئيسي `main`، يمكنك استخدام `git clone https://github.com/Nandjoker2003/-D.MON-.git dmon` مباشرةً.)*

## 2. على الكمبيوتر (Windows)

اضغط مرتين على الملف `run_windows.bat` — سيقوم بتحديث `yt-dlp` وتشغيل تطبيق سطح المكتب `D.MON` أو واجهة الويب المحلية على `http://localhost:8080`.

## 3. على الكمبيوتر (Linux / macOS)

```bash
chmod +x run_local.sh
./run_local.sh
```
