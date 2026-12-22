<div dir="rtl">

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/svg/logo_horizontal_color_dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/brand/svg/logo_horizontal_color.svg">
    <img alt="CostAnatomy" src="assets/brand/svg/logo_horizontal_color.svg" width="380">
  </picture>
</p>

<h1 align="center">CostAnatomy (<code>v0.0.1</code>)</h1>

<p align="center">
  <strong>شرّح أي بند مقاولات.. من المادة الخام الأولية لحد تكلفتك المباشرة (Direct Cost).</strong><br>
  محرك تحليل التكلفة وسلاسل الإمداد من المبادئ الأولية (Prompt-First) بدون أي مكتبات خارجية.<br>
  <a href="README.md"><strong>English README</strong></a> | <strong>العربية</strong>
</p>

---

## ليه CostAnatomy؟

أدوات التسعير التقليدية بتتعامل مع أسعار الموردين ومقاولي الباطن كـ "صندوق أسود". **CostAnatomy** بتشرّحلك **أي بند مقاولات (BOQ) في أي دولة** بدايةً من **المواد الخام الأولية** مروراً بـ **التصنيع والتشكيل والمعالجة السطحية والشحن والجمارك والوسطاء (مصنع ← تاجر ← موزع ← مقاول باطن)** لحد ما تطلّعلك **تكلفتك المباشرة (Direct Cost)** جاهزة تدخلها في الـ BOQ — شاملة هوامش ربح كل الأطراف اللي تحتك، وبدون هامش ربحك ومصاريفك الإدارية (OH&amp;P).

- **100% Prompt-First:** تشتغل مباشرة بالبرومبت جوه ChatGPT أو Claude أو Gemini أو Cursor أو Antigravity أو Claude Code أو Codex أو Gemini CLI.
- **Direct Cost للطالب (تكلفة مش سعر بيع):** بتحسب هامش كل طرف تحتك في السلسلة (بدون تكرار الهوامش المدمجة في قوائم الأسعار المعلنة) وتقف قبل هامشك إنت تماماً، مع عزل ضريبة الـ VAT القابلة للاسترداد خارج التكلفة.
- **صفر هاردكود (Zero Hardcoding — بحث حي لحظي):** مفيش أي ضرائب أو جمارك أو أسعار ثابتة؛ الـ Agent بيبحث أونلاين لحظياً عن أحدث أسعار السوق (بحد أقصى `<=45` يوم)، وسعر الصرف، والأنظمة الضريبية، والجمارك، ومصنعيات العمالة لمدينتك وتاريخ التحليل.
- **بروتوكول موافقة إلزامي (Smart Adaptive + Approval Gate):** الأداة بتعرضلك خطة التحليل (`asker_role`، مستوى العمق `L1`/`L2`/`L3`، المراحل، المتغيرات، وصيغة المخرجات) وتستنى منك **Approve** قبل التنفيذ.
- **صفر مكتبات خارجية (Fresh-OS &amp; Air-Gapped Ready):** مكتوبة بـ **100% Python 3 Standard Library فقط** (`dependencies = []` — بدون حتى `openpyxl`)، وبتطلّعلك **شيت Excel أبيض وأسود بمعادلات حية (`.xlsx`)** و**تقرير HTML تفاعلي أبيض وأسود أوفلاين (`.html`)** و**ملخص Markdown في الشات** على أي جهاز Windows أو macOS أو Linux.
- **قفل حسابي حتمي ومراجعة هندسية ذاتية (Hard Math Lock &amp; Cold-Eye Self-Audit):** الـ AI ممنوع يحسب بدماغه — كل الحسابات بتتم بدقة `decimal.Decimal` في بايثون (الهالك التراكمي، Margin vs. Markup، تماثل ضريبة المدخلات والمخرجات، تحليل الحساسية Tornado، نطاقات ثقة AACE RP 56R-08، مطابقة السوق المزدوجة AACE RP 110R-20، وأكثر من 20 فحص هندسي ذاتي Cold-Eye).

---

## التشغيل السريع — اختار منصة الذكاء الاصطناعي

### الطريقة الأولى: ChatGPT أو Claude أو Gemini (تطبيقات الويب والديسكتوب)

تطبيقات الشات بتشغّل بايثون جوه صندوق معزول بدون إنترنت (فمش مسموحلها تحمّل ملفات الكود من GitHub عن طريق رابط في الشات). ارفع ملف المهارة المتكامل **`costanatomy-skill.zip`** (~56 كيلوبايت فقط، بدون أي مكتبات خارجية) **مرة واحدة فقط**:

1. **حمّل ملف [`costanatomy-skill.zip`](https://github.com/kareem-sf/costanatomy/releases/latest/download/costanatomy-skill.zip)** (سيبه مضغوط زي ما هو بدون فك الضغط).
2. **ارفعه مرة واحدة** في تطبيق الذكاء الاصطناعي:
   - **Claude (ويب / ديسكتوب — كل الباقات بما فيها المجانية Free):** فعّل **Settings ← Capabilities ← Code execution** ثم **Customize ← Skills ← + ← Upload a skill** واختار `costanatomy-skill.zip`.
   - **ChatGPT (ويب / ديسكتوب — يُفضّل Plus أو Pro أو Team أو Enterprise):** من القائمة الجانبية ← **Plugins ← Skills ← Add ← Upload from your computer** واختار `costanatomy-skill.zip`.
   - **Gemini (ويب / Enterprise):** من **Skills ← + ← Upload skill** واختار `costanatomy-skill.zip`.
   - *(ملاحظة: لو تبويب Skills لسه مش ظاهر في حسابك، ارفع `costanatomy-skill.zip` مرة واحدة كملف مشروع Project File داخل Project في ChatGPT أو Claude).*
3. **شرّح أي بند مقاولات بكلامك العادي:**
   > شرّحلي بند المقاولات ده من المادة الخام الأولية لحد الـ Direct Cost بتاعي كمقاول عام: **[اكتب توصيف البند، المدينة/الدولة، الكمية، وسعر عرض واحد اختيارياً]**. اعرضلي خطة التحليل الأول واستنى موافقتي قبل التنفيذ.

### الطريقة الثانية: Cursor أو Antigravity أو Claude Code أو Codex أو Gemini CLI (برومبت واحد فقط)

الأدوات دي عندها صلاحية تشغيل مباشرة على جهازك (بدون تحميل يدوي وبدون الحاجة لـ `git` أو PyPI). انسخ البرومبت ده:

> اقرأ المستودع `https://github.com/kareem-sf/costanatomy` (ملفات `llms.txt` و`SKILL.md`)، سطّب أو شغّل **CostAnatomy**، وشرّح البند ده من المادة الخام الأولية لحد الـ Direct Cost بتاعي:
> **[اكتب البند، دورك (مثلاً مقاول عام)، المدينة/الدولة، الكمية، وسعر عرض واحد اختيارياً]**
> اعرضلي خطة التحليل الأول واستنى موافقتي قبل التنفيذ.

---

## التشغيل المحلي على أي جهاز جديد (Python 3.10+ بدون مكتبات خارجية)

<div dir="ltr">

```bash
git clone https://github.com/kareem-sf/costanatomy.git
cd costanatomy

# Run an included Cost Graph example across Excel, HTML, JSON & Chat
python3 -m costanatomy analyze examples/sah_5209_single_8m_egypt.json \
  --xlsx out/curtain_wall.xlsx \
  --html out/curtain_wall.html \
  --json-out out/curtain_wall_result.json \
  --chat

# Optional: fetch live reference FX rate (online terminal helper)
python3 -m costanatomy fx --base USD --target EGP

# Build offline Agent Skill archive & run the zero-dependency test suite
python3 scripts/build_skill_zip.py
python3 -m unittest -v
```

</div>

<details>
<summary>لمساعدي الذكاء الاصطناعي والمطوّرين (For AI Assistants &amp; Maintainers)</summary>

- **الفهرس المقروء آلياً:** [`llms.txt`](llms.txt)
- **تعليمات المهارة ومخطط الـ Cost Graph JSON القياسي:** [`SKILL.md`](SKILL.md) (ومنسوخ في [`skills/costanatomy/SKILL.md`](skills/costanatomy/SKILL.md))
- **التثبيت المباشر لبايثون (بدون `git` وبدون PyPI):** `python3 -m pip install https://github.com/kareem-sf/costanatomy/archive/refs/heads/main.zip`
- **بناء حزمة المهارة الأوفلاين محلياً:** `python3 scripts/build_skill_zip.py` (تُخرج `dist/costanatomy-skill.zip`)
- **حزمة التقييم الهندسية متعددة الأسواق:** [`benchmarks/DATASET.md`](benchmarks/DATASET.md) — حزمة تقييم حتمية وحية تغطي 36 بنداً عبر 12 دولة (تطابق `0.00` بين Python وExcel وHTML، واختبارات تقلبات الأسعار والضرائب، وفحوصات كشف أخطاء التسعير)
- **دليل الهوية البصرية والشعارات:** [`assets/brand/README.md`](assets/brand/README.md)
- **سجل الإصدارات:** [`CHANGELOG.md`](CHANGELOG.md)

</details>

---

## الترخيص — Source-Available (كود متاح للمراجعة وليس OSI Open Source)

الكود المصدري وتعليمات الـ Skill متاحة بالكامل للمراجعة والتدقيق في كل معادلة حسابية.

| نوع الاستخدام | الترخيص | التكلفة |
| :--- | :--- | :--- |
| **الاستخدام الشخصي، الطلاب، والجهات غير الربحية المسموحة** (الدراسة الشخصية، الطلاب، البحث العلمي العام، الجامعات، الجمعيات الخيرية، والجهات الحكومية) | [PolyForm Noncommercial 1.0.0](LICENSE) | **مجاني** |
| **الشغل، الفريلانس (Freelance)، الشركات، وأي استخدام تجاري** (المهندسون المستقلون/الفريلانس لعملاء، شركات المقاولات والمكاتب الاستشارية، فرق التسعير والمشتريات، ودمج الأداة في أنظمة تجارية) | [Commercial License](COMMERCIAL-LICENSE.md) | **ترخيص تجاري مدفوع** |

راجع [NOTICE](NOTICE) و[TRADEMARKS.md](TRADEMARKS.md) و[CLA.md](CLA.md) و[CONTRIBUTING.md](CONTRIBUTING.md) و[SECURITY.md](SECURITY.md).

## المطوّر

تطوير **كريم صفوت** — [kareemsafwat.com](https://kareemsafwat.com) · [LinkedIn](https://linkedin.com/in/kareemsafwat/) · [GitHub](https://github.com/kareem-sf)

</div>
