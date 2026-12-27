<div dir="rtl">

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="360">
  </picture>
</p>

# CostAnatomy

`v0.0.1` · [المعاينة الحية والتحميل](https://kareemsafwat.com/costanatomy) · [English](README.md) | العربية

تُدخل إلى مساعدك الذكي بند مقايسة إنشائياً واحداً مع المدينة والكمية ودورك في المشروع، فتجري CostAnatomy استقصاءً حياً لأسعار السوق وبناءً تفصيلياً للسعر وفق 6 محاور هندسية شاملة (الخامات والنقل والتعتيق، إكسسوارات التثبيت، معدات الصب والمعالجة والاختبارات، أجور الطواقم المحمّلة بالسكن والمواصلات والإعاشة والسيفتي، السهرات والإشراف والمساحة، والأعباء النظامية وهامش مقاول الباطن) وصولاً إلى صافي التكلفة المباشرة، مع حساسية اقتصاديات الحجم (25% / 100% / 250%) وتحليل حساسية أسلوب التنفيذ. تصدر النتائج في ملف إكسيل هندسي من 3 أوراق بمعادلات حية وتنسيق قياسي، وصفحة ويب تفاعلية بتصميم دافئ وبسيط يدعم الوضع الفاتح والداكن و3 أنماط جاهزة لطبيعة الموقع واتجاه العربية تلقائياً، وخطوات حسابية متسلسلة مضبوطة الاتجاه في المحادثة. يعرض المساعد خطة مختصرة أولاً وينتظر موافقتك (`موافق` أو `Approve`)، ثم يشغّل محرك بايثون 3.10+ دون أي مكتبات خارجية (`decimal.Decimal`) فلا يُجري النموذج اللغوي أي حسابات ذهنياً.

اطلب من مساعدك الذكي:
> حلل بند توريد وتركيب واجهة ستائرية نظام Stick عازل للحرارة (قطاع 55 مم ألومنيوم 6063-T6 بدهان PVDF + زجاج مزدوج مقسى 6+12+6 مم Low-E أرجون) بمساحة 1,500 م² في القاهرة الجديدة بصفتي مقاولاً عاماً بنظام التوريد والتركيب الشامل.

تبني CostAnatomy سلسلة توريد وتركيب شامل من 6 مراحل و6 محاور تبدأ من خام سلندرات الألومنيوم وألواح الزجاج حتى التركيب والتزجيج، وتحسب صافي تكلفة مباشرة على المقاول العام قدرها **13,889.44 جنيه/م²** (بإجمالي مشروع 20,834,160.00 جنيه، منها 1,488.15 جنيه/م² هامش مقاول الواجهات المتخصص، مع فصل 1,944.52 جنيه/م² ضريبة قيمة مضافة قابلة للاسترداد ليصبح الإجمالي شامل الضريبة 15,833.96 جنيه/م²)، وذلك داخل النطاق السوقي المحلي المرجعي بين 11,500 و16,500 جنيه/م².

جرّب التقريرين التفاعليين الحيين عبر [kareemsafwat.com/costanatomy](https://kareemsafwat.com/costanatomy): الواجهة الستائرية بالقاهرة الجديدة (**13,889.44 جنيه/م²**) وخرسانة النظافة العادية سمك 10 سم بالعاصمة الإدارية الجديدة (**407.87 جنيه/م²** / **4,078.70 جنيه/م³**، مع فصل 57.10 جنيه/م² ضريبة قيمة مضافة قابلة للاسترداد بإجمالي شامل الضريبة 464.97 جنيه/م² داخل النطاق السوقي 350 إلى 490 جنيه/م²)، وحمّل حزمة `v0.0.1` المستقلة مع بصمة التحقق SHA256.

<p align="center"><img src="assets/report_preview_ar.png" alt="معاينة تقرير CostAnatomy التفاعلي لبند واجهة ستائرية في القاهرة الجديدة بتكلفة مباشرة 13,889.44 جنيه/م²" width="860"></p>

## ما لا تفعله الأداة

- تحلل بند مقايسة واحداً في كل تشغيل، وليست أداة لإعداد ملخص عطاء كامل متعدد التخصصات.
- تتوقف عند تكلفتك المباشرة، فتستبعد مصاريفك الإدارية وهامش ربحك وتفصل ضريبة القيمة المضافة القابلة للاسترداد في بند مستقل.
- لا تتضمن جداول أسعار أو ضرائب مخزنة مسبقاً، بل تستقصي أحدث الأسعار المحلية (مع رصد النطاق السعري واعتماد المتوسط الحسابي) والضرائب وأسعار الصرف عالمياً عبر الويب (مع البدء بمنصة [QS Mind](https://qsmind.app) للأسواق التي تغطيها ديناميكياً مثل مصر والسعودية والإمارات ثم الاستقصاء الحي المفتوح).

## الإعداد

### ChatGPT أو Claude أو Gemini (الويب وسطح المكتب)

تشغّل تطبيقات المحادثة بايثون داخل بيئة معزولة دون اتصال بالإنترنت. نزّل ملف [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (دون مكتبات خارجية، وأبقه مضغوطاً) وارفعه مرة واحدة (أو أرفقه كملف مشروع داخل ChatGPT أو Claude إن لم يظهر تبويب Skills في حسابك بعد):

- Claude (جميع الباقات بما فيها المجانية): من Settings ثم Capabilities ثم Code execution، ثم Customize ثم Skills ثم + ثم Upload a skill.
- ChatGPT (باقات Plus أو Pro أو Team أو Enterprise): من القائمة الجانبية ثم Plugins ثم Skills ثم Add ثم Upload from your computer.
- Gemini (الويب أو Enterprise): من Skills ثم + ثم Upload skill.

ثم اطلب التحليل بلغة طبيعية:
> حلل بند المقايسة هذا من المواد الخام إلى تكلفتي المباشرة بصفتي مقاولاً عاماً: [وصف البند والمواصفات والمدينة والكمية وعرض سعر اختياري]. اعرض خطة التحليل أولاً وانتظر موافقتي بكلمة Approve قبل التشغيل.

### Cursor أو Antigravity أو Claude Code أو Codex أو Gemini CLI

تستطيع أدوات البرمجة المحلية تثبيت الأداة وتشغيلها مباشرة. الصق هذا الطلب (أو ثبّت الحزمة مباشرة عبر `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`):

> اقرأ `https://github.com/kareem-sf/costanatomy` (`llms.txt` و`SKILL.md`)، ثم ثبّت CostAnatomy أو شغّلها لتحليل بند المقايسة هذا إلى تكلفتي المباشرة: [البند، الدور، الموقع، الكمية، وعرض سعر اختياري]. اعرض الخطة أولاً وانتظر موافقتي بكلمة Approve قبل التشغيل.

## التشغيل المحلي

يتطلب Python 3.10 أو أحدث دون أي مكتبات خارجية:

<div dir="ltr">

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

python3 -m costanatomy analyze examples/plain_concrete_nac_egypt.json \
  --xlsx out/plain_concrete_nac.xlsx --html out/plain_concrete_nac.html --chat
python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy qsmind prices --country egypt --query "rebar" --limit 15
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

</div>

<details>
<summary>روابط المراجع والمطورين</summary>

- [`llms.txt`](llms.txt): فهرس المستودع المقروء آلياً.
- [`SKILL.md`](SKILL.md): خطوات العمل ومخطط البيانات القياسي (ومنسوخ في [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md)).
- [`benchmarks/DATASET.md`](benchmarks/DATASET.md): حزمة تقييم تضم 36 بنداً عبر 12 دولة وفحوصات التطابق الحسابي.
- [`assets/brand/README.md`](assets/brand/README.md): الشعار ولوحة الألوان وملفات SVG وPNG.
- [`scripts/build_skill_zip.py`](scripts/build_skill_zip.py): ينشئ حزمة `dist/costanatomy-skill.zip` المستقلة.
- [`CHANGELOG.md`](CHANGELOG.md): سجل الإصدارات.

</details>

## الترخيص

CostAnatomy برمجية متاحة المصدر (ليست مفتوحة المصدر وفق تعريف OSI)، ويمكن مراجعة جميع معادلاتها وملفاتها علناً.

| نوع الاستخدام | الترخيص | التكلفة |
| :--- | :--- | :--- |
| الدراسة الشخصية، الطلاب، البحث العلمي العام، المؤسسات التعليمية، الجمعيات الخيرية، والجهات الحكومية | [PolyForm Noncommercial 1.0.0](LICENSE) | مجاني |
| العمل، المستقلون وأصحاب الأعمال الفردية لصالح عملاء، الشركات، وأي دمج في أنظمة أو مسارات ذكاء اصطناعي تجارية | [Commercial License](COMMERCIAL-LICENSE.md) | مدفوع |

راجع [NOTICE](NOTICE) و[TRADEMARKS.md](TRADEMARKS.md) و[CLA.md](CLA.md) و[CONTRIBUTING.md](CONTRIBUTING.md) و[SECURITY.md](SECURITY.md). تطوير كريم صفوت ([kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)).

</div>
