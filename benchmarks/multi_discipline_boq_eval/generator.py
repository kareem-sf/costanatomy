"""Reproducible seed-controlled 7-discipline randomized BOQ Cost Graph generator.

Spans 17 markets/currencies (12 core markets + 5 extreme 0-decimal/3-decimal currencies),
Arabic and English, all 4 Asker Roles, all 3 Dissection Depths (L1/L2/L3), all 6 buildup
types, and all 7 construction disciplines (6 trade disciplines + 28 adversarial torture cases).

100% Python 3.10+ Standard Library (zero external dependencies).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MarketSpec:
    code: str
    city_en: str
    city_ar: str
    currency: str
    decimals: int
    fx_per_usd: float
    vat_pct: float
    vat_recoverable: bool
    vat_name_en: str
    vat_name_ar: str
    social_ins_pct: float
    allow_ar: bool
    non_rec_input_tax_pct: float = 0.0
    statute_url: str = "https://example.com/tax-statute"


MARKETS: tuple[MarketSpec, ...] = (
    MarketSpec("EG", "New Cairo, Egypt", "القاهرة الجديدة، مصر", "EGP", 2, 53.98, 0.14, True, "Egypt 14% VAT (Law 67/2016)", "ضريبة القيمة المضافة 14% (قانون 67/2016)", 0.1875, True),
    MarketSpec("SA", "Riyadh, Saudi Arabia", "الرياض، السعودية", "SAR", 2, 3.75, 0.15, True, "KSA 15% VAT (ZATCA Regulation)", "ضريبة القيمة المضافة 15% (هيئة الزكاة)", 0.1175, True),
    MarketSpec("AE", "Dubai, UAE", "دبي، الإمارات", "AED", 2, 3.6725, 0.05, True, "UAE 5% VAT (Federal Decree-Law 8)", "ضريبة القيمة المضافة 5% (مرسوم اتحادي 8)", 0.125, True),
    MarketSpec("US", "Dallas, Texas, USA", "دالاس، تكساس، الولايات المتحدة", "USD", 2, 1.0, 0.0, False, "Texas Real Property 0% Output Tax (34 TAC 3.291)", "ضريبة مخرجات تكساس 0% (قانون 34 TAC 3.291)", 0.145, False, non_rec_input_tax_pct=0.0825),
    MarketSpec("GB", "London, United Kingdom", "لندن، المملكة المتحدة", "GBP", 2, 0.7821, 0.20, True, "UK 20% Standard VAT (VATA 1994)", "ضريبة القيمة المضافة البريطانية 20%", 0.138, False),
    MarketSpec("DE", "Munich, Germany", "ميونخ، ألمانيا", "EUR", 2, 0.9215, 0.19, True, "Germany 19% MwSt (UStG Section 12)", "ضريبة القيمة المضافة الألمانية 19%", 0.205, False),
    MarketSpec("AU", "Sydney, Australia", "سيدني، أستراليا", "AUD", 2, 1.542, 0.10, True, "Australia 10% GST (ANTS GST Act 1999)", "ضريبة السلع والخدمات الأسترالية 10%", 0.115, False),
    MarketSpec("CA", "Vancouver, BC, Canada", "فانكوفر، كندا", "CAD", 2, 1.385, 0.05, True, "Canada 5% Federal GST (Excise Tax Act)", "ضريبة السلع الاتحادية الكندية 5%", 0.102, False, non_rec_input_tax_pct=0.07),
    MarketSpec("IN", "Mumbai, India", "مومباي، الهند", "INR", 2, 84.6, 0.18, True, "India 18% Works Contract GST (CGST Act)", "ضريبة عقود المقاولات الهندية 18%", 0.13, False),
    MarketSpec("QA", "Doha, Qatar", "الدوحة، قطر", "QAR", 2, 3.64, 0.0, True, "Qatar 0% VAT Jurisdiction (Law 24/2018)", "قطر نطاق ضريبة قيمة مضافة 0% (قانون 24/2018)", 0.10, True),
    MarketSpec("SG", "Singapore", "سنغافورة", "SGD", 2, 1.345, 0.09, True, "Singapore 9% GST (GST Act Section 16)", "ضريبة السلع والخدمات السنغافورية 9%", 0.17, False),
    MarketSpec("MA", "Casablanca, Morocco", "الدار البيضاء، المغرب", "MAD", 2, 9.95, 0.20, True, "Morocco 20% TVA (CGI Article 98)", "ضريبة القيمة المضافة المغربية 20%", 0.21, True),
    # Extreme 0-decimal and 3-decimal currencies
    MarketSpec("JP", "Tokyo, Japan", "طوكيو، اليابان", "JPY", 0, 154.5, 0.10, True, "Japan 10% Consumption Tax (Act 108)", "ضريبة الاستهلاك اليابانية 10%", 0.155, False),
    MarketSpec("KR", "Seoul, South Korea", "سيول، كوريا الجنوبية", "KRW", 0, 1395.0, 0.10, True, "South Korea 10% VAT (VAT Act Article 30)", "ضريبة القيمة المضافة الكورية 10%", 0.108, False),
    MarketSpec("KW", "Kuwait City, Kuwait", "مدينة الكويت، الكويت", "KWD", 3, 0.3075, 0.0, True, "Kuwait 0% VAT Jurisdiction", "الكويت نطاق ضريبة 0%", 0.115, True),
    MarketSpec("BH", "Manama, Bahrain", "المنامة، البحرين", "BHD", 3, 0.376, 0.10, True, "Bahrain 10% VAT (Decree-Law 48/2018)", "ضريبة القيمة المضافة البحرينية 10%", 0.12, True),
    MarketSpec("OM", "Muscat, Oman", "مسقط، عمان", "OMR", 3, 0.3845, 0.05, True, "Oman 5% VAT (Royal Decree 121/2020)", "ضريبة القيمة المضافة العمانية 5%", 0.115, True),
)

ROLES_EN = ("Main Contractor", "Specialist Subcontractor", "Owner / Developer", "Manufacturer / Fabricator")
ROLES_AR = ("المقاول العام", "مقاول باطن متخصص", "المالك", "المصنع")
DEPTHS = ("L1_COMMERCIAL", "L2_INDUSTRIAL", "L3_DEEP_RAW")

DISCIPLINE_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "civil_structural": [
        {
            "slug": "rc_raft_foundation",
            "expected_visual": "concrete_rc",
            "en": "Cast-in-Situ Reinforced Concrete Raft Foundation 60 cm C40 (Rebar 120 kg/m3 + Formwork + Pump + Lab QC)",
            "ar": "توريد وصب لبشة خرسانة مسلحة سمك 60 سم إجهاد C40 (حديد تسليح 120 كجم/م3 + شدة + مضخة + اختبارات معمل)",
            "unit_en": "m3",
            "unit_ar": "م3",
            "eng_unit_en": "m3",
            "eng_unit_ar": "م3",
            "eng_factor": 1.0,
            "qty_range": (60.0, 650.0),
            "mat_usd": 148.0,
            "mat2_usd": 96.0,
            "acc_usd": 14.0,
            "equip_daily_usd": 620.0,
            "daily_out": 42.0,
            "crew_daily_usd": 880.0,
            "use_reuses": True,
            "use_overtime": True,
        },
        {
            "slug": "excavation_dewatering",
            "expected_visual": "steel_civil",
            "en": "Deep Basement Trench Excavation, Sheet-Pile Shoring & Wellpoint Dewatering",
            "ar": "حفر أساسات بعمق 5 م مع سند جوانب الحفر ونزح المياه الجوفية",
            "unit_en": "m3",
            "unit_ar": "م3",
            "eng_unit_en": "m3",
            "eng_unit_ar": "م3",
            "eng_factor": 1.0,
            "qty_range": (18.0, 1200.0),
            "mat_usd": 8.5,
            "mat2_usd": 5.2,
            "acc_usd": 3.0,
            "equip_daily_usd": 950.0,
            "daily_out": 85.0,
            "crew_daily_usd": 420.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "structural_steel_truss",
            "expected_visual": "steel_civil",
            "en": "Fabricated & Erected Structural Steel Roof Trusses S355JR (Shot-Blasted, Primer & Crane Erection)",
            "ar": "توريد وتصنيع وتركيب جمالونات حديد إنشائي S355JR شاملة الدهان والونش",
            "unit_en": "kg",
            "unit_ar": "كجم",
            "eng_unit_en": "ton",
            "eng_unit_ar": "طن",
            "eng_factor": 0.001,
            "qty_range": (15000.0, 95000.0),
            "mat_usd": 1150.0,
            "mat2_usd": 180.0,
            "acc_usd": 85.0,
            "equip_daily_usd": 1150.0,
            "daily_out": 3.5,
            "crew_daily_usd": 920.0,
            "use_reuses": False,
            "use_overtime": True,
        },
        {
            "slug": "precast_hollowcore_slab",
            "expected_visual": "concrete_rc",
            "en": "Prestressed Precast Hollow-Core Concrete Slabs 250 mm with Structural Topping & Crane Hoist",
            "ar": "توريد وتركيب بلاطات خرسانة سابقة الصب مفرغة 250 مم مع طبقة التسوية والونش",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (250.0, 2400.0),
            "mat_usd": 74.0,
            "mat2_usd": 19.0,
            "acc_usd": 7.5,
            "equip_daily_usd": 1350.0,
            "daily_out": 95.0,
            "crew_daily_usd": 640.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "post_tensioning_tendons",
            "expected_visual": "concrete_rc",
            "en": "Bonded Post-Tensioning Steel Strands (15.2 mm Grade 1860), Ducts, Anchorages & Stressing",
            "ar": "توريد وتركيب وشد كابلات سابقة الإجهاد Post-Tensioning قطر 15.2 مم شاملة الجرابات والحقن",
            "unit_en": "kg",
            "unit_ar": "كجم",
            "eng_unit_en": "ton",
            "eng_unit_ar": "طن",
            "eng_factor": 0.001,
            "qty_range": (8000.0, 40000.0),
            "mat_usd": 1650.0,
            "mat2_usd": 310.0,
            "acc_usd": 120.0,
            "equip_daily_usd": 520.0,
            "daily_out": 1.8,
            "crew_daily_usd": 760.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
    "architectural_finishes": [
        {
            "slug": "porcelain_flooring",
            "expected_visual": "arch_finishes",
            "en": "60x60 cm Full-Body Rectified Porcelain Tile Flooring with Polymer Adhesive, Spacers & Grout",
            "ar": "توريد وتركيب أرضيات بورسلين ليزر 60×60 سم بالمادة اللاصقة والفواصل والسقية",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (200.0, 3500.0),
            "mat_usd": 24.0,
            "mat2_usd": 6.5,
            "acc_usd": 2.4,
            "equip_daily_usd": 95.0,
            "daily_out": 28.0,
            "crew_daily_usd": 260.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "gypsum_acoustic_partition",
            "expected_visual": "arch_finishes",
            "en": "Double-Layer 12.5 mm Fire-Rated Gypsum Board Partition with 75 mm C-Studs & Glass Wool Insulation",
            "ar": "توريد وتركيب قواطيع جبسوم بورد مزدوج مقاوم للحريق 12.5 مم بقطاعات صاج وصوف زجاجي عازل للصوت",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (180.0, 2200.0),
            "mat_usd": 19.5,
            "mat2_usd": 7.8,
            "acc_usd": 3.2,
            "equip_daily_usd": 70.0,
            "daily_out": 32.0,
            "crew_daily_usd": 290.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "clay_brick_masonry",
            "expected_visual": "arch_finishes",
            "en": "200 mm Hollow Clay Block Masonry Wall with Cement-Sand Mortar & Wall Ties",
            "ar": "مباني طوب طفلي مفرغ سمك 20 سم بمونة الأسمنت والرمل وكانات التثبيت",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (300.0, 2800.0),
            "mat_usd": 13.5,
            "mat2_usd": 4.2,
            "acc_usd": 1.6,
            "equip_daily_usd": 85.0,
            "daily_out": 24.0,
            "crew_daily_usd": 240.0,
            "use_reuses": True,
            "use_overtime": False,
        },
        {
            "slug": "curtain_wall_facade",
            "expected_visual": "curtain_wall",
            "en": "Thermal-Break Stick Curtain Wall Facade (6063-T6 PVDF Aluminum + Low-E Argon DGU)",
            "ar": "توريد وتركيب واجهة ستائرية ألومنيوم عازل للحرارة مع زجاج مزدوج Low-E أرجون",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (300.0, 2500.0),
            "mat_usd": 145.0,
            "mat2_usd": 72.0,
            "acc_usd": 26.0,
            "equip_daily_usd": 680.0,
            "daily_out": 18.0,
            "crew_daily_usd": 690.0,
            "use_reuses": False,
            "use_overtime": True,
        },
        {
            "slug": "bituminous_waterproofing",
            "expected_visual": "arch_finishes",
            "en": "4 mm SBS Torch-On Bituminous Waterproofing Membrane with Primer & Protection Board",
            "ar": "عزل مائي بلفائف بيتومين معدل SBS سمك 4 مم باللهب مع البرايمر وألواح الحماية",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (400.0, 4000.0),
            "mat_usd": 9.8,
            "mat2_usd": 3.4,
            "acc_usd": 1.5,
            "equip_daily_usd": 65.0,
            "daily_out": 65.0,
            "crew_daily_usd": 270.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
    "mechanical_hvac": [
        {
            "slug": "gi_ductwork_kg",
            "expected_visual": "hvac_mech",
            "en": "Galvanized Steel (GI) Rectangular HVAC Ductwork with Flanges, Hangers & Glass Wool Insulation",
            "ar": "توريد وتصنيع وتركيب مجاري هواء صاج مجلفن GI شاملة الفلانشات والتعليقات وعزل صوف زجاجي وشريط ألومنيوم",
            "unit_en": "kg",
            "unit_ar": "كجم",
            "eng_unit_en": "kg",
            "eng_unit_ar": "كجم",
            "eng_factor": 1.0,
            "qty_range": (1200.0, 14000.0),
            "mat_usd": 2.9,
            "mat2_usd": 1.15,
            "acc_usd": 0.65,
            "equip_daily_usd": 140.0,
            "daily_out": 135.0,
            "crew_daily_usd": 380.0,
            "use_reuses": False,
            "use_overtime": False,
            "duct_insul_m2_per_kg": 0.16,
        },
        {
            "slug": "chilled_water_piping",
            "expected_visual": "hvac_mech",
            "en": "DN150 Schedule 40 Seamless Black Steel Chilled-Water Piping with Elastomeric Insulation & Cladding",
            "ar": "توريد وتركيب مواسير مياه مثلجة حديد أسود سيملس قطر 150 مم مع العزل الحراري والتكسيات والاختبار",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (120.0, 1600.0),
            "mat_usd": 62.0,
            "mat2_usd": 22.0,
            "acc_usd": 14.5,
            "equip_daily_usd": 260.0,
            "daily_out": 16.0,
            "crew_daily_usd": 490.0,
            "use_reuses": False,
            "use_overtime": True,
        },
        {
            "slug": "air_cooled_chiller_plant",
            "expected_visual": "hvac_mech",
            "en": "300 TR Air-Cooled Screw Chiller Plant Supply, Crane Rigging, Spring Isolators & TAB Commissioning",
            "ar": "توريد وتركيب وتشغيل وحدة تشيلر تبريد هواء قدرة 300 طن تبريد مع الونش وموانع الاهتزاز وأعمال الموازنة TAB",
            "unit_en": "set",
            "unit_ar": "مجموعة",
            "eng_unit_en": "set",
            "eng_unit_ar": "مجموعة",
            "eng_factor": 1.0,
            "qty_range": (2.0, 6.0),
            "mat_usd": 92000.0,
            "mat2_usd": 6800.0,
            "acc_usd": 2400.0,
            "equip_daily_usd": 2200.0,
            "daily_out": 0.5,
            "crew_daily_usd": 1450.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "ahu_fcu_package",
            "expected_visual": "hvac_mech",
            "en": "Double-Skin Air Handling Unit (AHU 15,000 CFM) with VFD, Controls & Duct Connections",
            "ar": "توريد وتركيب وحدة مناولة هواء AHU قدرة 15,000 قدم مكعب/دقيقة مع لوحة التحكم والوصلات المرنة",
            "unit_en": "nr",
            "unit_ar": "عدد",
            "eng_unit_en": "nr",
            "eng_unit_ar": "عدد",
            "eng_factor": 1.0,
            "qty_range": (3.0, 14.0),
            "mat_usd": 16500.0,
            "mat2_usd": 1900.0,
            "acc_usd": 650.0,
            "equip_daily_usd": 680.0,
            "daily_out": 1.0,
            "crew_daily_usd": 620.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
    "electrical": [
        {
            "slug": "xlpe_armored_cable_trench",
            "expected_visual": "electrical",
            "en": "4x240 mm2 Armored XLPE Aluminum MV/LV Power Cable in Sand-Bedded Trench with Warning Tiles & Terminations",
            "ar": "توريد ومد كابل كهرباء مسلح XLPE ألومنيوم 4×240 مم2 داخل خندق رملي وبلاطات تحذير ونهايات كابلات واختبار ميجر",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (250.0, 3200.0),
            "mat_usd": 42.0,
            "mat2_usd": 7.5,
            "acc_usd": 5.2,
            "equip_daily_usd": 380.0,
            "daily_out": 65.0,
            "crew_daily_usd": 460.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "mdb_smdb_switchgear",
            "expected_visual": "electrical",
            "en": "2500A Form 4B Main Distribution Board (MDB) Switchgear Panel with Copper Busbars & ACB Testing",
            "ar": "توريد وتركيب واختبار لوحة توزيع رئيسية MDB سعة 2500 أمبير بقضبان نحاس وقاطع رئيسي ACB",
            "unit_en": "set",
            "unit_ar": "مجموعة",
            "eng_unit_en": "set",
            "eng_unit_ar": "مجموعة",
            "eng_factor": 1.0,
            "qty_range": (2.0, 8.0),
            "mat_usd": 24500.0,
            "mat2_usd": 2200.0,
            "acc_usd": 950.0,
            "equip_daily_usd": 550.0,
            "daily_out": 0.5,
            "crew_daily_usd": 780.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "conduit_wiring_point",
            "expected_visual": "electrical",
            "en": "PVC Conduit & 3x4 mm2 LSF Copper Wiring Power Socket Point with GI Back Box & Testing",
            "ar": "توريد وتركيب نقطة مخرج قوى بمواسير PVC وأسلاك نحاس 3×4 مم2 وعلبة ماجيك واختبار العزل",
            "unit_en": "pt",
            "unit_ar": "نقطة",
            "eng_unit_en": "pt",
            "eng_unit_ar": "نقطة",
            "eng_factor": 1.0,
            "qty_range": (80.0, 900.0),
            "mat_usd": 22.0,
            "mat2_usd": 9.5,
            "acc_usd": 4.0,
            "equip_daily_usd": 75.0,
            "daily_out": 14.0,
            "crew_daily_usd": 280.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "led_lighting_fixture",
            "expected_visual": "electrical",
            "en": "60x60 cm Architectural Recessed LED Troffer Light Fixture (40W DALI) with Driver & Suspension",
            "ar": "توريد وتركيب كشاف إضاءة LED غاطس 60×60 سم قدرة 40 وات بنظام تحكم DALI والتوصيل والاختبار",
            "unit_en": "nr",
            "unit_ar": "عدد",
            "eng_unit_en": "nr",
            "eng_unit_ar": "عدد",
            "eng_factor": 1.0,
            "qty_range": (60.0, 800.0),
            "mat_usd": 56.0,
            "mat2_usd": 8.0,
            "acc_usd": 3.5,
            "equip_daily_usd": 90.0,
            "daily_out": 18.0,
            "crew_daily_usd": 295.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
    "plumbing_fire_fighting": [
        {
            "slug": "ppr_water_supply_piping",
            "expected_visual": "plumbing_ff",
            "en": "DN50 PN20 PPR Cold/Hot Water Supply Piping with Fusion Fittings, Isolation Valves & Hydrostatic Test",
            "ar": "توريد وتركيب مواسير تغذية مياه PPR قطر 50 مم ضغط 20 بار شاملة القطع والمحابس واختبار الضغط الهيدروستاتيكي",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (150.0, 2200.0),
            "mat_usd": 11.5,
            "mat2_usd": 4.8,
            "acc_usd": 2.9,
            "equip_daily_usd": 85.0,
            "daily_out": 36.0,
            "crew_daily_usd": 310.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "ulfm_fire_sprinklers",
            "expected_visual": "plumbing_ff",
            "en": "UL/FM Fire-Fighting Sprinkler Drop & Seamless Schedule 40 Branch Piping with Grooved Couplings & Hydrotest",
            "ar": "توريد وتركيب شبكة رشاشات إطفاء حريق UL/FM بمواسير حديد أسود سيملس جدول 40 والكوبلنج واختبار الضغط",
            "unit_en": "pt",
            "unit_ar": "نقطة",
            "eng_unit_en": "pt",
            "eng_unit_ar": "نقطة",
            "eng_factor": 1.0,
            "qty_range": (90.0, 1100.0),
            "mat_usd": 48.0,
            "mat2_usd": 24.0,
            "acc_usd": 11.5,
            "equip_daily_usd": 180.0,
            "daily_out": 12.0,
            "crew_daily_usd": 420.0,
            "use_reuses": False,
            "use_overtime": True,
        },
        {
            "slug": "ulfm_fire_pump_set",
            "expected_visual": "plumbing_ff",
            "en": "UL/FM 750 GPM Electric + Diesel + Jockey Fire Pump Skid with Controllers, Headers & Commissioning",
            "ar": "توريد وتركيب وتشغيل مجموعة طلمبات إطفاء حريق UL/FM قدرة 750 جالون/دقيقة (كهرباء + ديزل + جوكي) مع اللوحات",
            "unit_en": "set",
            "unit_ar": "مجموعة",
            "eng_unit_en": "set",
            "eng_unit_ar": "مجموعة",
            "eng_factor": 1.0,
            "qty_range": (1.0, 3.0),
            "mat_usd": 68000.0,
            "mat2_usd": 8200.0,
            "acc_usd": 2600.0,
            "equip_daily_usd": 1400.0,
            "daily_out": 0.35,
            "crew_daily_usd": 1100.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "hdpe_drainage_piping",
            "expected_visual": "plumbing_ff",
            "en": "DN160 SDR17 HDPE Acoustic Soil & Waste Drainage Piping with Electrofusion Couplers & Water Test",
            "ar": "توريد وتركيب مواسير صرف صحي HDPE كاتمة للصوت قطر 160 مم باللحام الكهربائي والتعليقات والاختبار",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (140.0, 1800.0),
            "mat_usd": 26.0,
            "mat2_usd": 9.2,
            "acc_usd": 5.5,
            "equip_daily_usd": 115.0,
            "daily_out": 28.0,
            "crew_daily_usd": 340.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
    "infrastructure_roads": [
        {
            "slug": "asphalt_wearing_course",
            "expected_visual": "infrastructure",
            "en": "6 cm Hot-Mix Asphalt Wearing Course Pavement (Prime/Tack Coat, Paver, Tandem Rollers & Marshall QC)",
            "ar": "توريد وفرش ودمك طبقة أسفلت سطحية سمك 6 سم شاملة دهان MC/RC والفنشر والهراسات واختبارات مارشال",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "ton",
            "eng_unit_ar": "طن",
            "eng_factor": 0.144,  # 0.06 m * 2.40 ton/m3
            "qty_range": (1500.0, 18000.0),
            "mat_usd": 78.0,
            "mat2_usd": 9.5,
            "acc_usd": 4.2,
            "equip_daily_usd": 2850.0,
            "daily_out": 360.0,
            "crew_daily_usd": 940.0,
            "use_reuses": False,
            "use_overtime": True,
        },
        {
            "slug": "interlocking_pavers",
            "expected_visual": "infrastructure",
            "en": "80 mm Heavy-Duty Interlocking Concrete Pavers over Compacted Sand Bed & Edge Restraint",
            "ar": "توريد وتركيب بلاط إنترلوك خرساني سمك 8 سم على فرشة رمل مدموكة مع بردورة الحواف",
            "unit_en": "m2",
            "unit_ar": "م2",
            "eng_unit_en": "m2",
            "eng_unit_ar": "م2",
            "eng_factor": 1.0,
            "qty_range": (600.0, 8000.0),
            "mat_usd": 14.5,
            "mat2_usd": 3.8,
            "acc_usd": 1.4,
            "equip_daily_usd": 180.0,
            "daily_out": 75.0,
            "crew_daily_usd": 320.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "precast_kerbstones",
            "expected_visual": "infrastructure",
            "en": "Precast Concrete Roadway Kerbstones (15x30x50 cm) with Haunching Bed & Joint Pointing",
            "ar": "توريد وتركيب بردورات طرق خرسانية سابقة الصب مقاس 15×30×50 سم بالفرشة والكتف والتكحيل",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (300.0, 4500.0),
            "mat_usd": 11.2,
            "mat2_usd": 4.9,
            "acc_usd": 1.5,
            "equip_daily_usd": 150.0,
            "daily_out": 55.0,
            "crew_daily_usd": 290.0,
            "use_reuses": False,
            "use_overtime": False,
        },
        {
            "slug": "hdpe_stormwater_culvert",
            "expected_visual": "infrastructure",
            "en": "DN600 Corrugated HDPE Stormwater Drainage Culvert Pipe with Granular Bedding & Compaction Tests",
            "ar": "توريد وتركيب مواسير صرف أمطار HDPE مموجة قطر 600 مم مع فرشة السن والردم واختبارات الدمك",
            "unit_en": "lm",
            "unit_ar": "م.ط",
            "eng_unit_en": "lm",
            "eng_unit_ar": "م.ط",
            "eng_factor": 1.0,
            "qty_range": (180.0, 2400.0),
            "mat_usd": 92.0,
            "mat2_usd": 21.0,
            "acc_usd": 8.5,
            "equip_daily_usd": 720.0,
            "daily_out": 30.0,
            "crew_daily_usd": 480.0,
            "use_reuses": False,
            "use_overtime": False,
        },
    ],
}


def _round_price(val: float, decimals: int) -> float:
    return round(val, decimals) if decimals > 0 else float(round(val))


def _make_quotes(rng: random.Random, base_val: float, decimals: int) -> list[float]:
    spread = rng.uniform(0.06, 0.14)
    lo = max(10.0 ** (-max(decimals, 2)), base_val * (1.0 - spread))
    hi = base_val * (1.0 + spread)
    mid = (lo + hi) / 2.0
    if rng.random() < 0.5:
        return [_round_price(lo, decimals), _round_price(hi, decimals)]
    return [_round_price(lo, decimals), _round_price(mid, decimals), _round_price(hi, decimals)]


def build_randomized_discipline_case(
    rng: random.Random,
    discipline: str,
    case_index: int,
    market: MarketSpec,
) -> dict[str, Any]:
    """Generate one realistic, deterministic multi-pillar BOQ Cost Graph for a given discipline & market."""
    templates = DISCIPLINE_TEMPLATES[discipline]
    tpl = templates[case_index % len(templates)]

    use_ar = market.allow_ar and (case_index % 2 == 1)
    lang = "ar" if use_ar else "en"
    role_idx = case_index % 4
    asker_role = ROLES_AR[role_idx] if use_ar else ROLES_EN[role_idx]
    depth_level = DEPTHS[case_index % len(DEPTHS)]

    qty_lo, qty_hi = tpl["qty_range"]
    analysis_qty = round(rng.uniform(qty_lo, qty_hi), 2)
    if tpl["unit_en"] in ("set", "nr"):
        analysis_qty = float(max(1, int(round(analysis_qty))))

    fx = market.fx_per_usd
    dec = market.decimals
    item_unit = tpl["unit_ar"] if use_ar else tpl["unit_en"]
    eng_unit = tpl["eng_unit_ar"] if use_ar else tpl["eng_unit_en"]
    eng_factor = float(tpl["eng_factor"])
    has_conv = abs(eng_factor - 1.0) > 1e-9
    basis_u = "engineering" if has_conv else "boq"
    out_u = eng_unit if has_conv else item_unit

    # Pick upstream actor strictly below Asker role (never Asker self-margin)
    if role_idx == 0:
        exec_actor = "مقاول باطن متخصص" if use_ar else "Specialist Trade Subcontractor"
        include_exec_margin = True
    elif role_idx == 1:
        exec_actor = "مقاول باطن متخصص" if use_ar else "Specialist Subcontractor"
        include_exec_margin = False
    elif role_idx == 2:
        exec_actor = "المقاول العام للتنفيذ" if use_ar else "Main Contractor"
        include_exec_margin = True
    else:
        exec_actor = "المصنع" if use_ar else "Manufacturer / Fabricator"
        include_exec_margin = False

    # Mix native & USD FX imports on L2/L3 non-USD markets
    use_fx_import = (market.currency != "USD") and (depth_level in ("L2_INDUSTRIAL", "L3_DEEP_RAW"))
    fx_rates: dict[str, Any] = {}
    if use_fx_import:
        fx_rates["USD"] = {
            "rate": round(fx * rng.uniform(0.995, 1.005), 4),
            "as_of": "2026-12-28",
            "source_url": "https://example.com/fx-official",
        }

    # For US/CA non-recoverable input sales tax: keep prices tax-inclusive non-recoverable
    inc_tax_pct = market.non_rec_input_tax_pct
    tax_rec_flag = False if inc_tax_pct > 0 else True
    price_tax_basis = "vat_inclusive" if inc_tax_pct > 0 else "ex_vat"

    mat_native_base = tpl["mat_usd"] * (1.0 if use_fx_import else fx) * rng.uniform(0.88, 1.15)
    mat_cur = "USD" if use_fx_import else market.currency
    mat_dec = 2 if use_fx_import else dec

    mat2_native = tpl["mat2_usd"] * fx * rng.uniform(0.90, 1.12)
    acc_native = tpl["acc_usd"] * fx * rng.uniform(0.90, 1.15)
    eq_daily_native = tpl["equip_daily_usd"] * fx * rng.uniform(0.90, 1.12)
    crew_daily_native = tpl["crew_daily_usd"] * fx * rng.uniform(0.90, 1.12)
    daily_out = round(tpl["daily_out"] * rng.uniform(0.85, 1.18), 2)

    s1_comps: list[dict[str, Any]] = [
        {
            "id": "primary_material",
            "pillar": 1,
            "name": f"خامة رئيسية ({tpl['slug']})" if use_ar else f"Primary Engineered Material ({tpl['slug']})",
            "category": "material",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "quantity_per_unit": 1.0,
            "unit": out_u,
            "market_quotes": _make_quotes(rng, mat_native_base, mat_dec),
            "currency": mat_cur,
            "price_tax_basis": price_tax_basis,
            "includes_tax_pct": inc_tax_pct,
            "tax_recoverable": tax_rec_flag,
            "loss_breakdown": [
                {"reason": "Cutting and fabrication scrap", "pct": round(rng.uniform(0.02, 0.05), 3)},
                {"reason": "Site handling and breakage waste", "pct": round(rng.uniform(0.015, 0.035), 3)},
            ],
            "loss_mode": "compounding" if (case_index % 2 == 0) else "additive",
            "delivery_basis": "ex_factory",
            "source_tier": "b2b_wholesale",
            "confidence": "verified_quote",
            "source_url": "https://example.com/supplier-primary",
            "as_of": "2026-12-26",
        },
        {
            "id": "secondary_material",
            "pillar": 1,
            "name": "مواد مساعدة ومكملات توريد" if use_ar else "Secondary System Material & Insulation",
            "category": "material",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "quantity_per_unit": float(tpl.get("duct_insul_m2_per_kg", 1.0)),
            "unit": ("م2" if use_ar else "m2") if "duct_insul_m2_per_kg" in tpl else out_u,
            "market_quotes": _make_quotes(rng, mat2_native, dec),
            "currency": market.currency,
            "price_tax_basis": price_tax_basis,
            "includes_tax_pct": inc_tax_pct,
            "tax_recoverable": tax_rec_flag,
            "delivery_basis": "site_delivered",
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/supplier-secondary",
            "as_of": "2026-12-26",
        },
        {
            "id": "material_freight",
            "pillar": 1,
            "name": "نولون نقل وتفريغ الخامات إلى الموقع" if use_ar else "Material Freight Haulage & Site Unloading",
            "category": "logistics",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "unit": "نقلة" if use_ar else "trip",
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": True,
            "delivery_basis": "site_delivered",
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/haulage-rate",
            "as_of": "2026-12-26",
            "buildup": {
                "type": "freight_trip",
                "material_qty_per_output": 1.0,
                "payload_capacity": round(max(10.0, daily_out * 0.8), 2),
                "payload_unit": out_u,
                "output_unit": out_u,
                "trip_cost_quotes": _make_quotes(rng, 220.0 * fx, dec),
                "unloading_cost_per_trip": _round_price(35.0 * fx, dec),
            },
        },
    ]

    s2_comps: list[dict[str, Any]] = [
        {
            "id": "trade_accessories",
            "pillar": 2,
            "name": "إكسسوارات ومثبتات ومواد تثبيت التخصص" if use_ar else "Trade Fixings, Fasteners, Flanges & Joint Accessories",
            "category": "consumable",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "quantity_per_unit": 1.0,
            "unit": out_u,
            "market_quotes": _make_quotes(rng, acc_native, dec),
            "currency": market.currency,
            "price_tax_basis": price_tax_basis,
            "includes_tax_pct": inc_tax_pct,
            "tax_recoverable": tax_rec_flag,
            "source_tier": "b2b_wholesale",
            "confidence": "verified_quote",
            "source_url": "https://example.com/trade-accessories",
            "as_of": "2026-12-26",
        },
        {
            "id": "execution_plant",
            "pillar": 3,
            "name": "معدات التنفيذ الرئيسية (إيجار جاف + وقود)" if use_ar else "Primary Execution Plant & Equipment (Dry Rental + Fuel)",
            "category": "equipment",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "unit": "equip-day",
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": True,
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/plant-rental",
            "as_of": "2026-12-26",
            "buildup": {
                "type": "equipment_productivity",
                "equipment_count": 1.0,
                "market_quotes": _make_quotes(rng, eq_daily_native, dec),
                "daily_fuel_liters": round(rng.uniform(25.0, 90.0), 1),
                "fuel_price_per_liter": _round_price(1.1 * fx, dec),
                "daily_operator_cost": _round_price(75.0 * fx, dec),
                "daily_output": daily_out,
                "output_unit": out_u,
            },
        },
        {
            "id": "mob_and_qc_tests",
            "pillar": 3,
            "name": "تعبئة ومعدات واختبارات الجودة والاعتماد (TAB / Megger / Hydro / Lab)" if use_ar else "Equipment Mobilization & Accredited Testing / Commissioning QC",
            "category": "other",
            "cost_basis": "lump_sum_amortized",
            "basis_unit": "boq",
            "quantity_per_unit": 1.0,
            "unit": "مقطوعية" if use_ar else "lot",
            "market_quotes": _make_quotes(rng, rng.uniform(1200.0, 4800.0) * fx, dec),
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": True,
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/lab-commissioning",
            "as_of": "2026-12-26",
        },
        {
            "id": "install_crew",
            "pillar": 4,
            "name": "طاقم التركيب والتنفيذ الميداني (مع كفاءة ساعات الموقع)" if use_ar else "Specialist Trade Installation Crew (Site-Hours Adjusted)",
            "category": "labor",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "unit": "crew-day",
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": False,
            "source_tier": "subcontractor_quote",
            "confidence": "verified_quote",
            "source_url": "https://example.com/labor-rates",
            "as_of": "2026-12-26",
            "buildup": {
                "type": "crew_productivity",
                "output_unit": out_u,
                "daily_output": daily_out,
                "site_hours": {
                    "paid_shift_hours": 8.0,
                    "net_productive_hours": 6.5,
                    "loss_reason": "Site gate security, toolbox talk, and permit clearance",
                },
                "productivity_source": "Trade field norm",
                "productivity_source_url": "https://example.com/productivity-norm",
                "crew": [
                    {
                        "role": "فني متخصص" if use_ar else "Lead Trade Technician",
                        "count": 2.0,
                        "market_quotes": _make_quotes(rng, crew_daily_native * 0.30, dec),
                        "source_url": "https://example.com/labor-rates",
                        "as_of": "2026-12-26",
                    },
                    {
                        "role": "عامل مساعد" if use_ar else "Trade Helper",
                        "count": 3.0,
                        "market_quotes": _make_quotes(rng, crew_daily_native * 0.133, dec),
                        "source_url": "https://example.com/labor-rates",
                        "as_of": "2026-12-26",
                    },
                ],
            },
        },
        {
            "id": "worker_housing_shuttle",
            "pillar": 4,
            "name": "سكن ومواصلات وإعاشة الطاقم ومهمات السلامة PPE" if use_ar else "Crew Housing, Daily Shuttle & PPE Allowance",
            "category": "labor",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "unit": "يوم" if use_ar else "day",
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": False,
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/crew-allowances",
            "as_of": "2026-12-26",
            "buildup": {
                "type": "worker_allowance",
                "allowance_kind": "housing",
                "period_unit": "يوم" if use_ar else "day",
                "output_unit": out_u,
                "period_cost_quotes": _make_quotes(rng, 110.0 * fx, dec),
                "extra_period_cost": _round_price(20.0 * fx, dec),
                "extra_label": "utilities",
                "workers_shared": 5.0,
                "days_per_period": 1.0,
                "crews": [{"count": 5.0, "daily_output": daily_out}],
                "site_hours": {"paid_shift_hours": 8.0, "net_productive_hours": 6.5},
            },
        },
        {
            "id": "site_supervision",
            "pillar": 5,
            "name": "إشراف مباشر وضبط جودة موقعي" if use_ar else "Direct Gang Foreman Supervision & QA/QC Setting-Out",
            "category": "labor",
            "cost_basis": "per_unit",
            "basis_unit": basis_u,
            "unit": "crew-day",
            "currency": market.currency,
            "price_tax_basis": "ex_vat",
            "includes_tax_pct": 0.0,
            "tax_recoverable": False,
            "source_tier": "b2b_wholesale",
            "confidence": "benchmark",
            "source_url": "https://example.com/supervision-rates",
            "as_of": "2026-12-26",
            "buildup": {
                "type": "crew_productivity",
                "output_unit": out_u,
                "daily_output": daily_out,
                "productivity_source": "Direct gang supervision",
                "productivity_source_url": "https://example.com/supervision-rates",
                "crew": [
                    {
                        "role": "مشرف طاقم مباشر" if use_ar else "Direct Trade Foreman",
                        "count": 0.5,
                        "market_quotes": _make_quotes(rng, crew_daily_native * 0.42, dec),
                        "source_url": "https://example.com/supervision-rates",
                        "as_of": "2026-12-26",
                    }
                ],
            },
        },
    ]

    if tpl.get("use_reuses"):
        s2_comps.append(
            {
                "id": "shuttering_reuses",
                "pillar": 3,
                "name": "إهلاك الشدة الخشبية والسقالات (6 مرات استخدام)" if use_ar else "Formwork / Scaffolding Depreciation (6 Reuses)",
                "category": "material",
                "cost_basis": "per_unit",
                "basis_unit": basis_u,
                "unit": out_u,
                "market_quotes": _make_quotes(rng, 28.0 * fx, dec),
                "currency": market.currency,
                "price_tax_basis": "ex_vat",
                "includes_tax_pct": 0.0,
                "tax_recoverable": True,
                "source_tier": "b2b_wholesale",
                "confidence": "benchmark",
                "source_url": "https://example.com/formwork-rates",
                "as_of": "2026-12-26",
                "buildup": {
                    "type": "reuses",
                    "material_qty_per_use": 1.0,
                    "reuses_count": 6.0,
                    "output_unit": out_u,
                },
            }
        )

    if tpl.get("use_overtime"):
        s2_comps.append(
            {
                "id": "evening_overtime",
                "pillar": 5,
                "name": "ساعات إضافية مسائية لاستكمال الأعمال" if use_ar else "Off-Hours Evening Continuation Overtime Shift",
                "category": "labor",
                "cost_basis": "per_unit",
                "basis_unit": basis_u,
                "unit": "shift",
                "currency": market.currency,
                "price_tax_basis": "ex_vat",
                "includes_tax_pct": 0.0,
                "tax_recoverable": False,
                "source_tier": "b2b_wholesale",
                "confidence": "benchmark",
                "source_url": "https://example.com/overtime-rules",
                "as_of": "2026-12-26",
                "buildup": {
                    "type": "overtime_shift",
                    "output_unit": out_u,
                    "crew_daily_wage_quotes": _make_quotes(rng, crew_daily_native, dec),
                    "standard_shift_hours": 8.0,
                    "overtime_hours": 2.0,
                    "overtime_multiplier": 1.5,
                    "crew_headcount": 5.0,
                    "evening_meal_per_worker": _round_price(8.0 * fx, dec),
                    "occurrence_share": 0.3,
                    "daily_output": daily_out,
                },
            }
        )

    s2_stage: dict[str, Any] = {
        "id": "s2_site_execution",
        "name": "أعمال التنفيذ الميداني والتركيب والاختبار" if use_ar else "Site Execution, Installation, Plant, Supervision & Testing",
        "actor": exec_actor,
        "stage_type": "site_execution",
        "depends_on": ["s1_supply_and_logistics"],
        "components": s2_comps,
        "percentage_adders": [
            {
                "name": "تمويل رأس المال العامل ومحجوز الضمان" if use_ar else "Retention & Progress-Billing Financing Cost",
                "pct": round(rng.uniform(0.015, 0.03), 4),
                "basis": "cumulative_cost",
                "pillar": 6,
                "confidence": "benchmark",
                "source_url": "https://example.com/financing-benchmark",
                "as_of": "2026-12-26",
            }
        ],
    }

    if include_exec_margin:
        s2_stage["margin"] = {
            "label": "هامش مقاول الباطن المتخصص" if use_ar else "Upstream Execution Contractor Margin",
            "mode": "margin" if (case_index % 3 == 0) else "markup",
            "basis": "cumulative_cost",
            "pct": round(rng.uniform(0.08, 0.14), 3),
            "pillar": 6,
            "confidence": "benchmark",
            "source_url": "https://example.com/subcon-margin",
            "as_of": "2026-12-26",
        }

    # Note: for CA dual-tax (7% non-rec PST embedded + 5% rec GST output), only include stage GST
    # when compatible or test explicitly in Torture T10
    if market.vat_pct > 0 and market.code != "CA":
        s2_stage["tax"] = {
            "name": market.vat_name_ar if use_ar else market.vat_name_en,
            "pct": market.vat_pct,
            "basis": "cumulative_cost",
            "recoverable": market.vat_recoverable,
            "confidence": "official_index",
            "source_url": market.statute_url,
            "as_of": "2026-12-26",
        }
    elif market.code in ("US", "QA", "KW"):
        s2_stage["tax"] = {
            "name": market.vat_name_ar if use_ar else market.vat_name_en,
            "pct": 0.0,
            "basis": "cumulative_cost",
            "recoverable": market.vat_recoverable,
            "confidence": "official_index",
            "source_url": market.statute_url,
            "as_of": "2026-12-26",
        }

    project: dict[str, Any] = {
        "item_name": tpl["ar"] if use_ar else tpl["en"],
        "asker_role": asker_role,
        "item_unit": item_unit,
        "analysis_quantity": analysis_qty,
        "location": market.city_ar if use_ar else market.city_en,
        "target_currency": market.currency,
        "analysis_date": "2026-12-30",
        "depth_level": depth_level,
        "strict_primary_buildup": True,
        "enforce_six_pillars": True,
        "language": lang,
        "direct_labor_social_insurance_pct": market.social_ins_pct,
        "direct_labor_social_insurance_label": f"Statutory employer social insurance ({round(market.social_ins_pct * 100, 2)}%)",
        "direct_labor_social_insurance_source_url": "https://example.com/social-insurance",
        "specification_summary": (tpl["ar"] if use_ar else tpl["en"]) + f" ({market.code} {depth_level}).",
    }
    if has_conv:
        project["engineering_unit"] = eng_unit
        project["engineering_to_boq_factor"] = eng_factor

    graph = {
        "schema_version": "1.0",
        "project": project,
        "fx_rates": fx_rates,
        "stages": [
            {
                "id": "s1_supply_and_logistics",
                "name": "توريد الخامات الأساسية ونولون النقل" if use_ar else "Primary Material Supply & Logistics Haulage",
                "actor": "الموردون والمصانع" if use_ar else "Material Manufacturers & Distributors",
                "stage_type": "raw_material" if depth_level == "L3_DEEP_RAW" else "intermediary",
                "depends_on": [],
                "components": s1_comps,
            },
            s2_stage,
        ],
    }

    return {
        "case_id": f"{discipline[:4].upper()}-{case_index + 1:02d}-{market.code}-{lang.upper()}",
        "discipline": discipline,
        "slug": tpl["slug"],
        "market": market.code,
        "currency": market.currency,
        "currency_decimals": dec,
        "language": lang,
        "asker_role": asker_role,
        "depth_level": depth_level,
        "expected_visual": tpl["expected_visual"],
        "graph": graph,
    }


def generate_multi_discipline_corpus(
    seed: int = 20270101,
    cases_per_discipline: int = 12,
) -> list[dict[str, Any]]:
    """Generate deterministic randomized multi-discipline BOQ cases across all 6 trade disciplines."""
    rng = random.Random(seed)
    disciplines = list(DISCIPLINE_TEMPLATES.keys())
    cases: list[dict[str, Any]] = []
    market_cursor = 0
    for disc in disciplines:
        for idx in range(cases_per_discipline):
            market = MARKETS[market_cursor % len(MARKETS)]
            market_cursor += 1
            cases.append(build_randomized_discipline_case(rng, disc, idx, market))
    return cases
