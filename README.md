# CloudPilot

مشروع تجريبي لاختبار توافر تطبيق على خادمين داخل OpenStack. نراقب رابطًا واحدًا أثناء إيقاف أحد الخادمين وإعادته، ونقيس أثر العطل ووقت وصول تنبيه Telegram. نطاق التوافر المطلوب للمنصة نفسها قيد التأكيد في [CP-01](https://github.com/mohamadsaid79/CloudPilot/issues/1).

[كل المهام بالترتيب](https://github.com/mohamadsaid79/CloudPilot/issues?q=is%3Aissue+sort%3Acreated-asc) · [دليل العمل](CONTRIBUTING.md) · [طلبات الدمج](https://github.com/mohamadsaid79/CloudPilot/pulls)

## ابدأ من هنا

| المسؤول | أول مهمة | فرع البداية | مكان الشغل المقترح |
|---|---|---|---|
| محمد | [تأكيد نطاق HA وتوثيق القرار](https://github.com/mohamadsaid79/CloudPilot/issues/1) | [`docs/cp-01-ha-scope`](https://github.com/mohamadsaid79/CloudPilot/tree/docs/cp-01-ha-scope) | `docs/` |
| عماد | [صفحة التطبيق ومسار الصحة](https://github.com/mohamadsaid79/CloudPilot/issues/2) | [`feat/cp-02-demo-health`](https://github.com/mohamadsaid79/CloudPilot/tree/feat/cp-02-demo-health) | `demo/` |
| عمر | [فحص OpenStack وتشغيل VM](https://github.com/mohamadsaid79/CloudPilot/issues/3) | [`infra/cp-03-openstack`](https://github.com/mohamadsaid79/CloudPilot/tree/infra/cp-03-openstack) | `infra/` |
| وليد | [تجربة تنبيه Telegram](https://github.com/mohamadsaid79/CloudPilot/issues/4) | [`feat/cp-04-telegram`](https://github.com/mohamadsaid79/CloudPilot/tree/feat/cp-04-telegram) | `monitoring/` |

بعد إنجاز المهمة الأولى، افتح فرعًا جديدًا من آخر نسخة من `develop` لكل مهمة. الفروع في الجدول مؤقتة ويمكن حذفها بعد الدمج. يتولى محمد الربط في `backend/` وعماد لوحة المتابعة في `frontend/`.

## ترتيب التنفيذ

| الفترة المستهدفة | الهدف | المهام |
|---|---|---|
| 26–28 ديسمبر | إثبات تشغيل نسختين والاستعداد للقياس | 01–08 |
| 29 ديسمبر – 3 يناير | توزيع الحمل والتنبيهات واختبار الأعطال | 09–14 |
| 4–9 يناير | تحليل النتائج والتقرير والعرض والتسليم | 15–20 |

لو تعذّر تشغيل خادمين أو توفير Octavia، سجّل العائق في مهمة البيئة قبل نهاية 28 ديسمبر. تأكدوا من موعد التسليم حسب رد الدكتور قبل الاعتماد على خطة يناير.
