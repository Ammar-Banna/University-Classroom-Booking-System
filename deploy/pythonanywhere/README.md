# النشر التلقائي على PythonAnywhere

الملف `.github/workflows/deploy-pythonanywhere.yml` ينشر تلقائيًا عند كل دمج في `main` (ويمكن تشغيله يدويًا) على
<https://ammarmbanna.pythonanywhere.com>.

## ماذا يحدث في كل نشر

```mermaid
flowchart LR
    T[الاختبارات<br/>Python 3.13] -->|نجحت| D[على الخادم: git fast-forward<br/>+ نسخة من قاعدة البيانات<br/>+ pip عند تغيّر المتطلبات]
    T -->|فشلت| X[لا نشر + Issue تنبيه]
    D --> R[Reload عبر API]
    R --> V{"/api/health = ok<br/>+ دخول visitor@mail.test"}
    V -->|نعم| OK[✅ تم]
    V -->|لا| RB[إرجاع للنسخة السابقة + Reload<br/>+ Issue تنبيه]
```

- لا يلمس ملف WSGI ولا `SECRET_KEY` ولا محتوى قاعدة البيانات. ينسخ قاعدة البيانات فقط (آخر 5 نسخ في `~/.rooms-deploy/`).
- يرفض النشر إن عُدّلت ملفات يدويًا على الخادم، أو إن كان الـcommit ليس على `main`.
- التحقق من الحساب التجريبي يكتفي بالدخول ولا يسجّل الخروج، لأن الخروج يُلغي جلسات كل الزوار الذين يستخدمون الحساب نفسه.
- سجل كل نشر على الخادم في `~/.rooms-deploy/<run>.log`.

## المتطلبات

| الأمر | أين |
|---|---|
| السر `PYTHONANYWHERE_API_TOKEN` | GitHub ← Settings ← Secrets and variables ← Actions |
| السر `DEMO_PASSWORD` (كلمة مرور `visitor@mail.test`) | المكان نفسه |
| **Bash console مفتوح** في PythonAnywhere | واجهة PythonAnywhere API لا تستطيع تشغيل console جديد، لذلك يستخدم النشر الموجود. لا تغلقه ولا تشغّل فيه أوامر طويلة. إن أُغلق (مثلًا بعد صيانة الخادم) يفشل النشر برسالة واضحة: افتح Bash console جديدًا ثم أعد تشغيل الـworkflow |

## عند الفشل

يُفتح Issue بعنوان «🚨 النشر على PythonAnywhere فشل» فيه رابط السجل، ويرسل لك GitHub بريدًا أيضًا.
ملخص كل تشغيل (ما تغيّر، ونتيجة التحقق، وهل حصل إرجاع) يظهر في صفحة التشغيل نفسها.
