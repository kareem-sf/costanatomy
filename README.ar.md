<div dir="rtl">

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/costanatomy-lockup-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/costanatomy-lockup.svg">
    <img alt="CostAnatomy" src="assets/costanatomy-lockup.svg" width="260">
  </picture>
</p>

<p align="center">
  <strong>شرّح أي بند مقاولات.. من المادة الخام الأولية لحد تكلفتك المباشرة (Direct Cost).</strong><br>
  أداة تحليل التكلفة وسلسلة الإمداد من المبادئ الأولية (Prompt-First) بدون أي مكتبات خارجية.<br>
  <a href="README.md">English README</a>
</p>

## ليه CostAnatomy؟

أدوات التسعير التقليدية بتتعامل مع أسعار الموردين ومقاولي الباطن كـ "صندوق أسود". **CostAnatomy** بتشرّحلك **أي بند مقاولات في أي دولة** بدايةً من **المواد الأولية** مروراً بـ **التصنيع والتشكيل والمعالجة السطحية والشحن والجمارك والوسطاء (مصنع ← تاجر ← موزع ← مقاول باطن)** لحد ما تطلّعلك **تكلفتك المباشرة (Direct Cost)** جاهزة تدخلها في الـ BOQ — شاملة هوامش ربح كل الأطراف اللي تحتك، وبدون هامش ربحك إنت.

- **100% Prompt-First:** تشتغل مباشرة ببرومبت عادي جوه ChatGPT أو Claude أو Gemini أو أي AI Agent.
- **Direct Cost للطالب (تكلفة مش سعر بيع):** بتحسب هامش كل طرف تحتك في السلسلة وتقف قبل هامشك إنت تماماً، مع عزل ضريبة الـ VAT القابلة للاسترداد برا التكلفة.
- **صفر هاردكود (Zero-Hardcode):** مفيش أي ضرائب أو جمارك أو أسعار ثابتة؛ الـ Agent بيبحث أونلاين لحظياً عن متغيرات أي بلد وأي عملة.
- **بروتوكول موافقة إلزامي (Smart Adaptive + Approval Gate):** الأداة بتعرضلك خطة التحليل ومستوى العمق والمراحل وتستنى منك **Approve** قبل ما تنفّذ.
- **تشتغل على أي جهاز جديد (Fresh OS — Zero Dependencies):** مكتوبة بـ **100% Python 3 Standard Library فقط** (بدون حتى `openpyxl` ولا `pip install`)، وبتطلّعلك **Excel أبيض وأسود بمعادلات حية (`.xlsx`)** و**HTML تفاعلي أبيض وأسود يشتغل أوفلاين (`.html`)** أو **رد مباشر في الشات**.
- **قفل حسابي حتمي:** الـ AI ممنوع يجمع أو يضرب بدماغه — كل الحسابات بتتم بدقة `Decimal` في بايثون (الهالك التراكمي، Margin vs Markup، عزل الـ VAT القابل للاسترداد، تحليل الحساسية، وتصنيف AACE 56R-08).

## التشغيل السريع (برومبت مباشر — بدون تثبيت)

انسخ البرومبت ده في ChatGPT أو Claude أو Gemini:

> اقرأ المستودع `https://github.com/kareem-sf/costanatomy` (ملفات `llms.txt` و`SKILL.md`) واستخدم **CostAnatomy** لتشريح البند ده من المادة الخام الأولية لحد الـ Direct Cost بتاعي:
> **[اكتب البند، دورك (مثلاً مقاول عام)، الدولة، الكمية، وسعر عرض واحد اختيارياً]**
> اعرضلي خطة التحليل الأول واستنى موافقتي قبل التنفيذ.

## التشغيل المحلي على أي جهاز جديد (Python 3.10+ بدون `pip install`)

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

# تشغيل مثال الـ Curtain Wall قطاع شريف علي حسن في مصر
python3 -m costanatomy analyze examples/sah_5209_single_8m_egypt.json \
  --xlsx out/curtain_wall.xlsx \
  --html out/curtain_wall.html \
  --chat

# تشغيل الاختبارات
python3 -m unittest discover -s tests -v
```

## الترخيص — Source-Available (كود متاح للمراجعة وليس OSI Open Source)

| نوع الاستخدام | الترخيص | التكلفة |
| :--- | :--- | :--- |
| **الأفراد، الطلاب، البحث العلمي، الجهات غير الربحية والحكومية** | [PolyForm Noncommercial 1.0.0](LICENSE) | **مجاني** |
| **الشركات، مكاتب المقاولات والاستشارات، وأي استخدام تجاري** | [Commercial License](COMMERCIAL-LICENSE.md) | **ترخيص تجاري مدفوع** |

المساهمات الخارجية تخضع لاتفاقية [CLA.md](CLA.md).

## المطوّر

تطوير **كريم صفوت** — [kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)

</div>
