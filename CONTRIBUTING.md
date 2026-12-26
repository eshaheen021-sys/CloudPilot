# دليل العمل على CloudPilot

## أول مرة

اختار فرعك من [جدول الفريق](README.md). المثال لعماد. لو عندك نسخة محلية ابدأ من أمر fetch داخل مجلد المشروع.

```bash
git clone https://github.com/mohamadsaid79/CloudPilot.git
cd CloudPilot
git fetch origin
git switch feat/cp-02-demo-health
```

لو صلاحيتك قراءة فقط، اعمل [Fork](https://github.com/mohamadsaid79/CloudPilot/fork) على حسابك. من نسخة المشروع اللي نزلتها بالأوامر السابقة، أضف الريموت مرة واحدة بعد استبدال YOUR_USERNAME باسم حسابك.

```bash
git remote add personal https://github.com/YOUR_USERNAME/CloudPilot.git
```

## رفع التغييرات

راجع الملفات اللي هترفعها. المثال يفترض إنك أنشأت ملفات التطبيق داخل demo.

```bash
git status --short
git add demo/
git diff --cached
git commit -m "feat(demo): expose instance health (CP-02)"
git push -u origin HEAD
```

لو بتستخدم Fork استبدل أمر الرفع الأخير بـ `git push -u personal HEAD`. افتح طلب دمج من فرعك إلى **mohamadsaid79/CloudPilot → develop**. لو مش ظاهر اختار Compare across forks وحدّد حسابك كمصدر.

## المراجعة والدمج

1. اكتب رقم المهمة في العنوان، مثل `CP-02 Add demo health endpoint`، وفي الوصف اكتب `Refs #2`. اذكر خطوات التجربة والنتيجة.
2. اطلب مراجعة من زميل. يقترح أن يراجع محمد وعمر شغل بعض، وعماد ووليد شغل بعض. لو فيه عائق سجله في المهمة فورًا.
3. بعد نجاح التجربة ادمج في `develop`. أرفق الدليل في المهمة وأغلقها يدويًا بعد استيفاء المطلوب. المهام المشتركة تفضل مفتوحة لحين إتمام كل الأجزاء.
4. بعد اختبار النسخة المجمعة افتح طلب دمج من `develop` إلى `main` للنسخة المستقرة. احتفظ بفرع `develop`.

## المهمة التالية

ابدأ من أحدث نسخة مجمعة. المثال لمهمة CP-05.

```bash
git fetch origin
git switch -c feat/cp-05-nova-status origin/develop
```

## اتفاقات الفريق

- يشارك عماد مع وليد مثالًا لرد `/health` يوضح اسم النسخة وحالة الجاهزية. يختبر وليد الاستجابة الناجحة والمهلة قبل توفر البيئة.
- يشارك عمر مع محمد حالة خدمات OpenStack والموارد المتاحة بدون بيانات الدخول. يشارك محمد مثال JSON مع عماد ووليد قبل دمج الواجهة.
- المستودع عام. راجع التغييرات والصور والسجلات قبل النشر. احتفظ بملفات OpenStack ومفاتيح SSH وتوكن البوت محليًا. استخدم قيمًا وهمية فقط في `.env.example`.
