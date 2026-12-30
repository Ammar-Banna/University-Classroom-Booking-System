# النشر التلقائي على PythonAnywhere

الملف `.github/workflows/deploy-pythonanywhere.yml` ينشر تلقائيًا عند كل دمج في `main` (ويمكن تشغيله يدويًا) على
<https://ammarmbanna.pythonanywhere.com>، **بدون أي console**: الملفات تُرفع عبر واجهة الملفات في PythonAnywhere API.

## ماذا يحدث في كل نشر

```mermaid
flowchart LR
    T[الاختبارات<br/>Python 3.13] -->|نجحت| P[فحص قبل أي كتابة:<br/>هل عُدّل ملف يدويًا على الخادم؟<br/>هل تغيّرت المتطلبات؟]
    T -->|فشلت| X[لا نشر + Issue تنبيه]
    P -->|سليم| U[نسخة من قاعدة البيانات<br/>+ رفع الملفات المتغيّرة فقط<br/>+ حذف المحذوفة]
    P -->|لا| X2[توقّف بلا أي تغيير + Issue]
    U --> R[Reload عبر API]
    R --> V{"/api/health = ok<br/>+ دخول visitor@mail.test"}
    V -->|نعم| OK[✅ تم]
    V -->|لا| RB[إرجاع الملفات كما كانت بالضبط<br/>+ Reload + Issue تنبيه]
```

- يعرف ما على الخادم من الملف `~/.rooms-deploy/deployed_sha` (وأول مرة من git على الخادم)، ويرفع الفرق فقط.
- قبل أن يكتب أي شيء يقرأ كل ملف سيتغيّر من الخادم: إن كان مختلفًا عن git (أي عُدّل يدويًا) يتوقف دون تغيير.
- لا يلمس ملف WSGI ولا `backend/instance/` (فيه `SECRET_KEY` وقاعدة البيانات) ولا محتوى قاعدة البيانات. ينسخ قاعدة البيانات فقط (آخر 5 نسخ في `~/.rooms-deploy/`).
- التحقق من الحساب التجريبي يكتفي بالدخول ولا يسجّل الخروج، لأن الخروج يُلغي جلسات كل الزوار الذين يستخدمون الحساب نفسه.

## المتطلبات

| الأمر | أين |
|---|---|
| السر `PYTHONANYWHERE_API_TOKEN` | GitHub ← Settings ← Secrets and variables ← Actions |
| السر `DEMO_PASSWORD` (كلمة مرور `visitor@mail.test`) | المكان نفسه |

لا حاجة لإبقاء console مفتوح.

## حالتان تحتاجان تدخّلك

**1. تغيّر `backend/requirements.txt`.** تثبيت الحزم يحتاج console، فيتوقف النشر بلا أي تغيير ويكتب لك الأمر في سجل التشغيل. افتح Bash console في PythonAnywhere ونفّذه، ثم من GitHub: Actions ← Deploy to PythonAnywhere ← Run workflow، مع تفعيل **requirements installed**.

**2. لا تستخدم `git pull` على الخادم بعد الآن.** النشر يحدّث الملفات مباشرة ولا يحرّك git هناك، فسيُظهر `git status` على الخادم ملفات معدّلة، وهذا متوقّع. إن أردت مزامنة git يدويًا فاستخدم `git fetch origin main && git reset --hard origin/main` (الملفات نفسها لن تتغيّر إن كان آخر نشر هو آخر `main`).

## إدارة الحسابات والبيانات القديمة

من Bash console في PythonAnywhere:

```bash
cd ~/University-Classroom-Booking-System/backend
source ~/.virtualenvs/rooms-venv/bin/activate
flask --app app list-users                  # عرض الحسابات
flask --app app create-user                 # إضافة حساب
flask --app app set-password EMAIL          # تغيير كلمة مرور
flask --app app delete-user EMAIL           # حذف حساب وحجوزاته
flask --app app backup-db                   # نسخة احتياطية في backend/instance/backups
flask --app app purge-old-data --days 365   # حذف الحجوزات والسجلات القديمة
```

لا شيء يشغّل النسخ الاحتياطي والحذف تلقائيًا على PythonAnywhere: شغّلهما دوريًا، أو أضفهما في صفحة **Tasks** إن كانت متاحة في حسابك.

> إن غيّرت كلمة مرور `visitor@mail.test` فحدّث السر `DEMO_PASSWORD` في GitHub معها، وإلا فشل التحقق وتراجع النشر.

## فحص الاتصال دون نشر

Run workflow مع `mode = probe`: يتأكد أن الـtoken يعمل، وأن القراءة والكتابة والحذف عبر الـAPI تعمل (في مجلد مؤقت داخل `~/.rooms-deploy/`)، وأن الموقع سليم والحساب التجريبي يدخل. لا يغيّر شيئًا في ملفات الموقع.

## عند الفشل

يُفتح Issue بعنوان «🚨 النشر على PythonAnywhere فشل» فيه رابط السجل، ويرسل لك GitHub بريدًا أيضًا.
ملخص كل تشغيل (الملفات التي تغيّرت، ونتيجة التحقق، وهل حصل إرجاع) يظهر في صفحة التشغيل نفسها.
