<div dir="rtl">

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="250">
  </picture>
</p>

<p align="center">
  <strong>تفكيك أي بند مقايسات إلى صافي التكلفة المباشرة من الخامات الأولية بلا حسابات ذهنية للذكاء الاصطناعي.</strong>
</p>

<p align="center">
  <a href="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml"><img src="https://github.com/kareem-sf/costanatomy/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/kareem-sf/costanatomy/releases/tag/v0.0.1"><img src="https://img.shields.io/badge/release-v0.0.1-C96442" alt="Release v0.0.1"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B%20%7C%20zero%20deps-141413" alt="Python 3.10+ zero dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-6E6A61" alt="PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy"><strong>المعاينة الحية</strong></a> ·
  <a href="https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip"><strong>تحميل حزمة المهارة (v0.0.1)</strong></a> ·
  <a href="#الإعداد-السريع"><strong>الإعداد السريع</strong></a> ·
  <a href="README.md">English</a> | العربية
</p>

- **تسعير العطاءات:** يستقصي الأسعار المحلية والأعباء النظامية، ثم يحسب التكلفة المباشرة عبر `Decimal` من 6 محاور.
- **مراجعة عروض الباطن:** يفصل الهوامش والضريبة المستردة ويعاير العرض أمام السوق وحساسية الكميات (25/100/250%).
- **مخرجات فورية:** يصدّر ملف إكسيل هندسياً من 3 أوراق، وتقرير ويب تفاعلياً عربياً وإنجليزياً، ومعادلات محادثة مضبوطة.

**جرّبها في 10 ثوانٍ:** [المعاينة الحية](https://kareemsafwat.com/costanatomy) · ارفع [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) إلى ChatGPT / Claude / Gemini · أو ثبّت CLI:

<div dir="ltr">

```bash
python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip
```

</div>

<p align="center">
  <a href="https://kareemsafwat.com/costanatomy">
    <img src="assets/report_preview_ar.png" alt="معاينة تقرير CostAnatomy التفاعلي لبند واجهة ستائرية في القاهرة الجديدة بتكلفة مباشرة 13,889.44 جنيه/م²" width="860">
  </a>
  <br>
  <sub>تقريران تفاعليان حيان على <a href="https://kareemsafwat.com/costanatomy">kareemsafwat.com/costanatomy</a>: الواجهة الستائرية بالقاهرة الجديدة (<strong>13,889.44 جنيه/م²</strong>) وخرسانة النظافة 10 سم بالعاصمة الإدارية (<strong>407.87 جنيه/م²</strong> / <strong>4,078.70 جنيه/م³</strong>).</sub>
</p>

## أمثلة حية ومحققة

جرّب التقريرين التفاعليين الكاملين مع بصمة التحقق SHA256 لحزمة `v0.0.1` عبر [kareemsafwat.com/costanatomy](https://kareemsafwat.com/costanatomy):

| البند (مصر · المقاول العام) | صافي التكلفة المباشرة | ضريبة القيمة المضافة 14% (معزولة) | الإجمالي شامل الضريبة | النطاق السوقي المحلي |
| :--- | :---: | :---: | :---: | :---: |
| **واجهة ستائرية نظام Stick** (القاهرة الجديدة · 1,500 م² · ألومنيوم 6063-T6 PVDF + زجاج Low-E أرجون) | **13,889.44 جنيه/م²** (20,834,160.00 جنيه) | 1,944.52 جنيه/م² | 15,833.96 جنيه/م² | 11,500 إلى 16,500 جنيه/م² |
| **خرسانة نظافة عادية سمك 10 سم** (العاصمة الإدارية · 1,000 م² / 100 م³) | **407.87 جنيه/م²** (**4,078.70 جنيه/م³**) | 57.10 جنيه/م² | 464.97 جنيه/م² | 350 إلى 490 جنيه/م² |

<sub>يتتبع تحليل الواجهة الستائرية 6 مراحل و6 محاور هندسية من خام سلندرات الألومنيوم وألواح الزجاج حتى التركيب والتزجيج، متضمناً 1,488.15 جنيه/م² هامش مقاول الواجهات المتخصص؛ ويستبعد كلا التحليلين مصاريف وأرباح المقاول العام ويعزل الضريبة المستردة.</sub>

## الإعداد السريع

### ChatGPT أو Claude أو Gemini (الويب وسطح المكتب)

تشغّل تطبيقات المحادثة بايثون داخل بيئة معزولة دون اتصال بالإنترنت. نزّل ملف [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (دون مكتبات خارجية، وأبقه مضغوطاً) وارفعه مرة واحدة (أو أرفقه كملف مشروع إن لم يظهر تبويب Skills في حسابك بعد):

- **Claude** (جميع الباقات بما فيها المجانية): من `Settings -> Capabilities -> Code execution`، ثم `Customize -> Skills -> + -> Upload a skill`.
- **ChatGPT** (باقات Plus أو Pro أو Team أو Enterprise): من `Sidebar -> Plugins -> Skills -> Add -> Upload from your computer`.
- **Gemini** (الويب أو Enterprise): من `Skills -> + -> Upload skill`.

مثال للطلب بلغة طبيعية:
> حلل بند توريد وتركيب واجهة ستائرية نظام Stick عازل للحرارة (قطاع 55 مم ألومنيوم 6063-T6 بدهان PVDF + زجاج مزدوج مقسى 6+12+6 مم Low-E أرجون) بمساحة 1,500 م² في القاهرة الجديدة بصفتي مقاولاً عاماً. اعرض خطة التحليل أولاً وانتظر موافقتي بكلمة Approve قبل التشغيل.

### Cursor أو Antigravity أو Claude Code أو Codex أو Gemini CLI

تستطيع أدوات البرمجة المحلية تثبيت الأداة وتشغيلها مباشرة. الصق هذا الطلب:

> اقرأ `https://github.com/kareem-sf/costanatomy` (`llms.txt` و`SKILL.md`)، ثم ثبّت CostAnatomy أو شغّلها لتحليل بند المقايسة هذا إلى تكلفتي المباشرة: [البند، المواصفات، الدور، المدينة/الدولة، الكمية، وعرض سعر اختياري]. اعرض الخطة أولاً وانتظر موافقتي بكلمة Approve قبل التشغيل.

### التشغيل المحلي

يتطلب Python 3.10 أو أحدث دون أي مكتبات خارجية:

<div dir="ltr">

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

python3 -m costanatomy analyze examples/plain_concrete_nac_egypt.json \
  --xlsx out/plain_concrete_nac.xlsx --html out/plain_concrete_nac.html --chat
python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
python3 -m costanatomy fx --base USD --target EGP
python3 -m unittest
```

</div>

## حدود النطاق

- تحلل **بند مقايسة واحداً في كل تشغيل**، وليست أداة لإعداد ملخص عطاء كامل متعدد التخصصات.
- تتوقف عند **صافي التكلفة المباشرة** لدورك في المشروع، فتستبعد مصاريفك الإدارية وهامش ربحك وتفصل ضريبة القيمة المضافة المستردة في بند مستقل.
- لا تتضمن **جداول أسعار أو ضرائب مخزنة مسبقاً**: يستقصي المساعد أحدث الأسعار المحلية (مع رصد النطاق السعري واعتماد المتوسط الحسابي) والضرائب وأسعار الصرف عالمياً عبر الويب قبل تشغيل محرك بايثون الحتمي.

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
