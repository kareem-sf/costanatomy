<div dir="rtl">

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="360">
  </picture>
</p>

# CostAnatomy

`v0.0.1` · [English](README.md) | العربية

تُدخل إلى مساعدك الذكي بند مقايسة إنشائياً واحداً مع المدينة والكمية ودورك في المشروع، فتنتج CostAnatomy تحليلاً للتكلفة المباشرة من المواد الخام الأولية حتى التركيب في الموقع. تصدر النتائج في ملف Excel تقليدي بالأبيض والأسود بمعادلات حية، وتقرير HTML تفاعلي يعمل دون اتصال بالإنترنت، وملخص نصي بصيغة Markdown. يعرض المساعد خطة التحليل أولاً وينتظر موافقتك بكلمة `Approve`، ثم يشغّل محرك بايثون 3.10+ دون أي مكتبات خارجية (`decimal.Decimal`) فلا يُجري النموذج اللغوي حسابات تدرّج التكلفة ذهنياً.

اطلب من مساعدك الذكي:
> حلل بند واجهة ستائرية بمساحة 1,500 م² من ألومنيوم عازل للحرارة (6063-T6) وزجاج مزدوج مقسى 6+12+6 مم منخفض الانبعاثية مملوء بالأرجون في القاهرة الجديدة بصفتي مقاولاً عاماً، وقارنه بعرض سعر 24,500 جنيه مصري/م².

تبني CostAnatomy سلسلة من 7 مراحل تبدأ من خام الألومنيوم حتى الرفع والتركيب، وتحسب تكلفة مباشرة قدرها **18,280.83 جنيه/م²** (منها 2,245.01 جنيه/م² هوامش مراحل سابقة، مع فصل 2,559.32 جنيه/م² ضريبة قيمة مضافة قابلة للاسترداد). يضع ذلك عرض السعر البالغ 24,500 جنيه/م² أعلى بنسبة **+34.0%** من التكلفة المباشرة مقارنةً بنطاق سوقي محلي يتراوح بين 16,200 و19,800 جنيه/م².

<p align="center"><img src="assets/report_preview.png" alt="معاينة تقرير CostAnatomy التفاعلي بصيغة HTML لبند واجهة ستائرية في القاهرة الجديدة" width="860"></p>

## ما لا تفعله الأداة

- تحلل بند مقايسة واحداً في كل تشغيل، وليست أداة لإعداد ملخص عطاء كامل متعدد التخصصات.
- تتوقف عند تكلفتك المباشرة، فتستبعد مصاريفك الإدارية وهامش ربحك وتفصل ضريبة القيمة المضافة القابلة للاسترداد في بند مستقل.
- لا تتضمن جداول أسعار أو ضرائب مخزنة مسبقاً، بل يبحث المساعد الذكي عن أحدث الأسعار المحلية والضرائب وأسعار الصرف عبر الويب.

## الإعداد

### ChatGPT أو Claude أو Gemini (الويب وسطح المكتب)

تشغّل تطبيقات المحادثة بايثون داخل بيئة معزولة دون اتصال بالإنترنت. نزّل ملف [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip) (قرابة 68 كيلوبايت، دون مكتبات خارجية، وأبقه مضغوطاً) وارفعه مرة واحدة (أو أرفقه كملف مشروع داخل ChatGPT أو Claude إن لم يظهر تبويب Skills في حسابك بعد):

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

python3 -m costanatomy analyze examples/curtain_wall_egypt.json \
  --xlsx out/curtain_wall.xlsx --html out/curtain_wall.html --chat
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
- [`scripts/build_skill_zip.py`](scripts/build_skill_zip.py): ينشئ حزمة `dist/costanatomy-skill.zip` (قرابة 68 كيلوبايت).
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
