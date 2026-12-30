# ربط واجهة `vercel.app` بسيرفر D.MON API

تم تحويل تطبيق `D.MON` إلى سيرفر API يعتمد على `yt-dlp` مع **مصادقة حساب Google** و**سجل تحميلات محفوظ لكل مستخدم**.

## المسارات المتاحة (Endpoints)

| المسار | الطريقة | المصادقة | الوصف |
| --- | --- | --- | --- |
| `/api/health` | `GET` | بدون | فحص حالة السيرفر |
| `/api/config` | `GET` | بدون | إعدادات تسجيل الدخول العامة لموقعك |
| `/api/extract` | `POST` | `Bearer <Google/Firebase ID Token>` | استخراج بيانات الفيديو/الصوت وروابط التحميل |
| `/api/download` | `POST` | `Bearer <Google/Firebase ID Token>` | تحميل الملف عبر السيرفر كـ Stream (حتى 100MB) |

## مثال الربط داخل مشروع `vercel.app`

أضف متغير البيئة التالي في **Vercel → Project Settings → Environment Variables**:

```env
NEXT_PUBLIC_DMON_API_URL=https://YOUR_SERVICE_URL
```

ثم أرسل الطلب مع رمز تسجيل الدخول (`idToken`):

```js
const API_URL = process.env.NEXT_PUBLIC_DMON_API_URL;

async function extractMedia(videoUrl, mode = "video", idToken) {
  const res = await fetch(`${API_URL}/api/extract`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${idToken}`,
    },
    body: JSON.stringify({ url: videoUrl, mode }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || "Request failed");
  }
  return res.json();
}
```

## ملاحظة بخصوص CORS وتسجيل الدخول
- يقبل السيرفر تلقائياً الطلبات القادمة من جميع نطاقات `https://*.vercel.app` و `http://localhost:*`.
- لتقييد الوصول لنطاق محدد فقط، أضف متغير البيئة `ALLOWED_ORIGINS` بقيمة رابط موقعك على Vercel.
- إذا أردت تفعيل زر **تسجيل الدخول بحساب Google** مباشرة داخل واجهتك على `vercel.app`، أضف نطاق `your-app.vercel.app` ضمن النطاقات المصرح بها (Authorized domains) في Firebase Console أو أرسل الرابط لنضيفه لك.
