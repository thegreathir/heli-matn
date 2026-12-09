#!/usr/bin/env python3
"""Build the extended Persian handwriting dataset v2 (1,100 prompts).

Standard library only (Python 3.10+). Zero external dependencies.
    python3 generate_dataset_v2.py --test
    python3 generate_dataset_v2.py --output-dir .

Outputs alongside v1 (without touching v1 files and with zero prompt overlap with v1):
    farsi_words_v2.json
    farsi_words_v2_metadata.json
    coverage_report_v2.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata as ud
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
V1_WORDS_PATH = ROOT / "farsi_words_1000.json"

TARGET_SIZE = 1100
MIN_SIZE = 1000
MAX_SIZE = 1100

STANDARD = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
SUPPLEMENTARY_BASE = "آءأؤئ"
TANWIN = "\u064b"
ZWNJ = "\u200c"
SPACE = " "
NUMERALS = "۰۱۲۳۴۵۶۷۸۹"
PUNCTUATION = "،؛؟٪٫٬"
TATWEEL = "\u0640"

ALLOWED = frozenset(STANDARD + SUPPLEMENTARY_BASE + TANWIN + ZWNJ + SPACE + NUMERALS + PUNCTUATION + TATWEEL)
FORBIDDEN_NON_FARSI = frozenset("ۀإكيىة\u0654\u0655\u0653.!?:")

DUAL_JOINING = frozenset("بپتثجچحخسشصضطظعغفقکگلمنهیئ")
RIGHT_JOINING = frozenset("اآأدذرزژوؤ")
JOIN_CAUSING = frozenset(TATWEEL)
TRANSPARENT = frozenset(TANWIN)

FORMS = {
    (False, False): "isolated",
    (False, True): "initial",
    (True, False): "final",
    (True, True): "medial",
}

DOTS = {
    "ب": (0, 1), "پ": (0, 3), "ت": (2, 0), "ث": (3, 0),
    "ج": (0, 1), "چ": (0, 3), "ح": (0, 0), "خ": (1, 0),
    "د": (0, 0), "ذ": (1, 0), "ر": (0, 0), "ز": (1, 0), "ژ": (3, 0),
    "س": (0, 0), "ش": (3, 0), "ص": (0, 0), "ض": (1, 0),
    "ط": (0, 0), "ظ": (1, 0), "ع": (0, 0), "غ": (1, 0),
    "ف": (1, 0), "ق": (2, 0), "ک": (0, 0), "گ": (0, 0),
    "ل": (0, 0), "م": (0, 0), "ن": (1, 0), "و": (0, 0),
    "ه": (0, 0), "ی": (0, 0),
    "ا": (0, 0), "آ": (0, 0), "ء": (0, 0), "أ": (0, 0), "ؤ": (0, 0), "ئ": (0, 0),
}

# Conservative single-line width budget for the 1000x420 collector canvas.
MAX_VISIBLE_CHARS = 24
MAX_WORDS = 5
MAX_ESTIMATED_P75_PX = 700.0
PX_PER_CHAR_P75 = 28.3
PX_PER_SPACE = 35.0
PX_PER_TATWEEL = 40.0

# ---------------------------------------------------------------------------
# Curated Persian prompt pools (strictly disjoint from farsi_words_1000.json)
# ---------------------------------------------------------------------------

BUCKETS: list[tuple[str, list[str]]] = [
    # 1. Warm-up (20 prompts, all fresh and not in v1)
    ("warmup", [
        "رود", "ابر", "نور", "دشت", "سنگ", "چای", "بهار", "باران", "دوست", "آب",
        "رفت و آمد", "صبح بخیر", "۱۲۳", "۴۵٪", "چرا؟", "نان، پنیر",
        "سـلام", "آرام آرام", "هوا خوب است", "ممنون",
    ]),

    # 2. Core & Scarce Contextual Forms, Supplementary Letters & Ligatures
    ("forms", [
        # ئ (isol, fina, init, medi)
        "قارئ", "مبادئ", "طوارئ", "بارئ", "مبتدئ", "مستهزئ", "هادئ", "دافئ",
        "قارئ قرآن", "مبادئ علم", "طوارئ شب", "مبتدئ جوان", "هادئ آرام", "بارئ جهان",
        "ممتلئ", "منشئ", "ناشئ", "مکافئ", "ملتجئ", "متکئ", "مطفئ",
        "نور متلألئ", "ظرف ممتلئ", "منشئ اثر", "ناشئ از", "متکئ بر",
        "رئیس جلسه", "رئیس گروه", "رئوس مطالب", "هیئت علمی", "مسئله تازه", "مسئول کار",
        "قرائت متن", "برائت جست", "جرئت زیاد", "جزئی‌تر", "مطمئن باش", "زائر حرم",
        "تئاتر شهر", "ذائقه خوب", "مرئی شد", "نامرئی", "شیئی کهن", "قائل بود",
        "مسئولیت مهم", "سوئیت بزرگ", "ائتلاف نو",

        # لآ (isol, fina), آ (fina, isol)
        "بالآخره", "لآلی", "ملآن", "تآلف", "مآثر", "تآنی",
        "تا الآن", "از الآن", "همین الآن", "بالآخره آمد", "بالآخره شد", "بالآخره رفت",
        "لآلی زیبا", "جام ملآن", "مآخذ کهن", "مآل کار", "خوش‌مآب", "مآب نیک",
        "مآلاً درست", "تآلف دل‌ها", "آفتاب", "آسمان", "آزادی", "آگاهی",
        "آشپز", "آژیر", "آینه", "آوا", "آلو", "آهنگ شاد", "آینده روشن",

        # لأ, أ (isol, fina), ؤ (isol, fina), ء (isol)
        "لأجل", "لاأقل", "در خلأ", "ملأ عام", "تلألؤ نور", "خالی از خلأ", "در ملأ",
        "رأی مردم", "رأی مثبت", "رأی نهایی", "رأس ساعت", "رأس کوه", "مبدأ سفر",
        "مبدأ حرکت", "منشأ نور", "ملجأ امن", "رأفت دل", "شأن بالا", "توأم با",
        "تأسیس شد", "تألیف نو", "تأمین شد", "تأخیر کرد", "تأمل کن", "تأکید کرد",
        "تأیید نهایی", "تأثیر زیاد", "مأمور شهر", "مأمن امن", "مأیوس نشد", "تأسف خورد",
        "سؤال تازه", "سؤال مهم", "مؤمن واقعی", "مؤدب بود", "مؤثر است", "مؤلف کتاب",
        "مؤسس گروه", "مؤید آن", "رؤیای شیرین", "رؤیای شب", "رؤیای دور", "رؤیت ماه",
        "رؤیت هلال", "رؤسای جمع", "در رؤیا", "مؤذن شهر", "تنبؤ آینده", "لؤلؤ ناب",
        "شیء کهن", "شیء عجیب", "جزء اول", "جزء کوچک", "سوء نیت", "سوء قصد",
        "سوء برداشت", "اشیاء قیمتی", "اجزاء بدن", "سوء رفتار", "سوء مدیریت",

        # لاً (isol, fina), اً (isol, fina)
        "اولاً", "اصولاً", "قولاً", "طولاً", "بدلاً", "عدلاً", "اجمالاً", "کمالاً",
        "حلالاً", "دلالاً", "زلالاً", "مثالاً", "استقلالاً", "ارتجالاً", "اولاً بگو",
        "مفصلاً", "مستقلاً", "منفصلاً", "اصلاً نرفت", "مثلاً اینجا", "فعلاً بمان",
        "کاملاً درست", "کلاً خوب", "قبلاً گفتم", "عملاً شد", "عقلاً درست", "معمولاً صبح",
        "احتمالاً فردا", "فوراً", "ابداً", "مجدداً", "جداً", "قصداً", "شدیداً", "حدوداً",
        "اصراراً", "تکراراً", "اجباراً", "اختیاراً", "اکثراً", "مکرراً", "مختصراً", "نادراً",
        "فوراً بیا", "ابداً نرفت", "عمداً گفت", "بعداً ببین", "اخیراً آمد", "ظاهراً درست",
        "حتماً بیا", "لطفاً بگو", "واقعاً خوب", "قطعاً می‌آید", "تقریباً آماده",

        # لا (isol, fina)
        "لاله", "لاغر", "لایق", "لایه", "لانه‌سازی", "لابد", "لازم است", "لااقل کمی",
        "سلامت", "کلاس", "طلا", "بلا", "جلا", "حلاوت", "خلاصه", "صلاح",
        "فلاح", "غلاف", "علاقه", "ملایم", "سلاح", "هلال", "تلاش کن", "علاج درد",

        # ث (all 4 forms)
        "ارث", "بعث", "ثلث", "ثمر", "ثنا", "ثقل", "ثبت", "ثاقب",
        "ثمین", "مبحث", "ورثه", "مثنوی", "موروث", "ارث پدری", "بحث تازه", "مکث کوتاه",
        "ثلث اول", "اثر کهن", "آثار هنری", "نثر فارسی", "مثال ساده", "مثلث کوچک",
        "وارث خانه", "میراث کهن", "ثابت ماند", "ثانیه شمار", "ثروت زیاد", "مثبت بود",
        "کثیر است", "اثبات شد", "باعث شد", "حادث شد", "اثاث خانه", "حدیث کهن",
        "تثبیت شد", "وثیقه بانکی", "میثاق ملی", "استثنا دارد",

        # ش (fina, isol, init, medi)
        "دوش", "گوش", "موش", "نوش", "جوش", "تپش", "جهش", "روش",
        "منش", "دانش", "بینش", "تابش", "بارش", "رویش", "آفرینش", "خاموش",
        "فراموش", "سرپوش", "ورزش", "ارزش", "آش داغ", "آتش تند", "هوش بالا",
        "شمع", "شاخ", "شهر", "شیر", "شوق", "شعر", "شکل", "شغل",
        "رشته", "پشت", "کشتی", "خشت", "گمشده", "آشنا", "پوشش گرم", "کوشش زیاد",

        # ظ & ط (all 4 forms)
        "وعظ", "واعظ", "حفاظ", "ملحوظ", "ظفر", "ظن", "ظلمت", "ظاهر خوب",
        "حفظ کردن", "لفظ زیبا", "غلیظ شد", "محفوظ ماند", "ظرف آبی", "ظریف بود", "ظهور کرد",
        "نظم خوب", "ناظم مدرسه", "منظوم", "عظیم است", "عظمت کوه", "لحظه ناب", "نظارت دقیق",
        "تنظیم شد", "انتظار طولانی", "حافظه قوی", "محافظ در", "ملاحظه کن",
        "شط", "حط", "نقطه", "شرط", "ربط", "سقط", "خط راست", "ضبط صدا",
        "طرح نو", "طلب خیر", "طعم خوش", "طول راه", "طور دیگر", "طفل خردسال", "طوفان سرد",
        "طب سنتی", "طبع لطیف", "طبل بزرگ", "طبق معمول", "طلایی", "طلوع صبح", "طنین صدا",
        "سطر اول", "عطر گل", "قطر دایره", "مطبخ گرم", "مطلب مهم", "مطلقاً",
        "اطلاع داد", "اطراف شهر", "محیط آرام", "بسیط است", "حیاط بزرگ", "خیاط ماهر", "نشاط صبح",

        # ح / ج / چ / خ (all 4 forms, high-entry joins & finals/isolated)
        "صلح", "مدح", "قدح", "شرح", "لوح", "روح", "سطح", "فتح",
        "نوح", "ساحل", "صحن", "صحت", "محل", "محور", "محبت", "محکم",
        "صبح زود", "حکم عادل", "حس خوب", "حرف راست", "صحبت گرم",
        "کاج", "تاج", "موج", "اوج", "برج", "درج", "خرج", "مرج",
        "کنج", "رنج", "گنج", "پنج", "برنج", "فلج", "حج", "مهیج بود",
        "نجات یافت", "انجام شد", "سنجش دقیق", "جنگل سبز", "جواب داد", "جوان بود",
        "پیچ", "هیچ", "گچ", "مچ", "آچار", "چتر", "چشم", "چرخ",
        "چمن", "چوب", "چاه", "کوچ کرد", "قاچ هندوانه", "قارچ تازه", "باغچه سبز",
        "کوچه باریک", "غنچه گل", "پارچه نخی", "قیچی تیز", "پرچم بالا", "بچه گربه",
        "کچل", "چالاک", "چاقو", "چاپخانه", "پیچیده", "کوچک‌تر", "می‌چرخد", "می‌چیند",
        "میخ", "بیخ", "ملخ", "نرخ", "پخت", "تخت", "سخت", "بخت",
        "درخت", "نسخه", "یخ سرد", "کاخ سفید", "شاخ بلند", "پاسخ داد", "خواب آرام",
        "خاک نرم", "خانه گرم", "خورشید تابان", "خنده بلند", "ذخیره کرد",

        # ژ, پ, ذ
        "ژاله", "ژرفا", "مژگان", "کژ", "رژه", "شوفاژ", "تیراژ", "ژرف است",
        "ژله میوه", "پژواک کوه", "اژدهای سرخ", "دژ بلند", "گاراژ نو", "ماساژ دست", "واژه نو",
        "توپ", "سوپ", "چاپ", "پاپ", "چپ", "پسر", "پرنده", "پوست",
        "پول", "پله", "کاپ طلا", "کیپ شد", "تیپ ساده", "سوپ داغ", "توپ رنگی", "چاپ رنگی",
        "سپاه", "سپر", "سپس", "تپه", "کپه", "سپید", "تپیدن", "چاپیدن", "پوپک",
        "آذر", "لذیذ", "بذر", "گذر", "مذکر", "جاذبه", "ذره کوچک", "ذهن باز",
        "ذکر خیر", "ذات پاک", "کاغذ نو", "نفوذ کرد", "لذت برد", "عذر خواست", "گذشت زمان",

        # ص / ض / ع / غ / ق / ک / گ / ت / س / م / ل
        "شخص", "نقص", "رقص", "حرص", "قرص", "فصیح", "قصه", "فصل",
        "اصل", "صدا", "صفحه", "صورت", "صندوق", "صبر کن", "خلاص شد", "خاص بود",
        "مخصوصاً", "قفس", "نفس", "هوس", "مرس", "درس", "ترس", "خرس", "مس", "بس", "پس",
        "عرض", "قرض", "فرض", "مرض", "حوض آب", "قبض برق", "نقض شد", "بغض کرد",
        "ضرب زد", "ضبط کرد", "ضلع راست", "ضمیر پاک", "ضعیف شد", "حضور داشت", "فضای باز",
        "مضمون", "مضراب", "مضطرب", "تضمین", "مضحک", "ارضی", "عرضی", "قرضی", "بعضی",
        "شمع", "جمع", "وضع", "نوع", "منبع", "مربع", "وسیع", "طمع نکرد",
        "رعایت", "شروع", "طلوع", "موضوع", "متنوع", "مجموع", "فروع", "دروع", "منوع",
        "داغ", "زاغ", "تیغ", "میغ", "جیغ", "فروغ", "سراغ", "مبلغ",
        "مغز", "بغل", "باغ بزرگ", "دروغ نگفت", "چراغ آبی", "صمغ درخت", "مغناطیس",
        "تغییر داد", "مغلوب", "مشغول", "مغفرت", "بغچه", "تغذیه", "آغاز شد",
        "برق", "شرق", "غرق", "فرق", "عمق", "افق", "اتاق", "براق",
        "ساق", "طاق", "قلم", "قلب", "رفیق", "مقدار", "مقصد", "توقف",
        "کوه", "کفش", "کلاه", "کمر", "کد", "نمک", "تک", "فکر",
        "شکر", "مکتب", "کودک شاد", "کیک تازه", "گرگ", "گام", "گروه", "گندم",
        "گیاه", "رنگ", "جنگ", "چنگ", "زنگ", "تنگ", "گیلاس سرخ",
        "سوت", "درست", "عزت", "عادت", "راحت", "قدرت", "ساعت نو", "فطرت پاک",
        "قسم", "اسم", "خشم", "پشم", "رسم", "جسم", "قدم", "قلم نو",
        "اصیل", "جمیل", "وکیل", "کفیل", "سبیل", "عسل", "عمل", "حمل", "نقل",
    ]),

    # 3. Persian Numerals (۰-۹) & Numeric Separators (٬ ٫ ٪)
    ("numerals", [
        "۰", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹",
        "۱۰", "۱۱", "۱۲", "۱۳", "۱۴", "۱۵", "۱۶", "۱۷", "۱۸", "۱۹",
        "۲۰", "۲۱", "۲۳", "۲۴", "۲۵", "۲۶", "۲۷", "۲۸", "۲۹", "۳۰",
        "۳۲", "۳۴", "۳۵", "۳۶", "۳۷", "۳۸", "۳۹", "۴۰", "۴۲", "۴۵",
        "۴۶", "۴۷", "۴۸", "۴۹", "۵۰", "۵۱", "۵۳", "۵۶", "۵۸", "۵۹",
        "۶۰", "۶۲", "۶۴", "۶۷", "۶۸", "۶۹", "۷۰", "۷۳", "۷۴", "۷۸",
        "۷۹", "۸۰", "۸۱", "۸۴", "۸۶", "۸۷", "۸۹", "۹۰", "۹۲", "۹۵",
        "۹۶", "۹۷", "۹۸", "۰۱", "۰۵", "۰۷", "۰۹",
        "۱۰۰", "۱۰۵", "۱۲۰", "۱۳۴", "۱۵۰", "۲۰۰", "۲۳۴", "۲۵۶", "۳۰۸", "۳۶۵",
        "۴۰۴", "۴۶۸", "۵۱۲", "۶۰۹", "۶۷۸", "۷۲۵", "۷۸۹", "۸۰۲", "۸۹۰", "۹۴۷",
        "۱۳۹۸", "۱۴۰۰", "۱۴۰۳", "۱۴۰۵", "۱۴۰۶", "۲۰۲۶", "۹۸۷۶", "۵۴۳۲", "۱۰۲۴",

        # Thousands separator ٬ (U+066C)
        "۱٬۰۰۰", "۱٬۲۰۰", "۱٬۵۰۰", "۲٬۳۵۰", "۳٬۴۰۰", "۴٬۶۷۰", "۵٬۰۰۰", "۶٬۸۹۰",
        "۷٬۲۵۰", "۸٬۹۰۰", "۹٬۵۴۰", "۱۰٬۰۰۰", "۱۲٬۵۰۰", "۱۵٬۷۵۰", "۲۴٬۶۰۰", "۳۸٬۹۲۰",
        "۴۷٬۲۹۰", "۵۶٬۰۰۰", "۶۹٬۸۱۰", "۷۵٬۴۳۰", "۸۳٬۱۵۰", "۹۹٬۹۰۰",
        "۱۲۰٬۰۰۰", "۲۵۰٬۰۰۰", "۳۸۰٬۵۰۰", "۴۹۵٬۰۰۰", "۶۷۲٬۸۹۰", "۸۴۰٬۰۰۰",
        "۱٬۲۵۰٬۰۰۰", "۳٬۹۸۰٬۰۰۰", "۷٬۶۵۴٬۳۲۱", "۱۲٬۳۴۵٬۶۷۸",
        "۱۲٬۵۰۰ تومان", "۲۵۰٬۰۰۰ تومان", "۳٬۴۰۰ ریال", "۴۷٬۲۹۰ نفر",
        "۱٬۴۰۵ کیلومتر", "۸۵٬۰۰۰ کتاب",

        # Decimal separator ٫ (U+066B)
        "۰٫۱", "۰٫۲", "۰٫۵", "۰٫۷۵", "۰٫۹۵", "۱٫۲", "۱٫۵", "۱٫۸۵",
        "۲٫۳", "۲٫۶۸", "۳٫۱۴", "۳٫۷۵", "۴٫۰۹", "۴٫۵", "۵٫۲۵", "۶٫۴",
        "۷٫۸", "۸٫۹۲", "۹٫۶", "۱۰٫۵", "۱۲٫۷۵", "۱۵٫۳", "۱۹٫۸۵", "۲۳٫۴",
        "۳۶٫۷", "۳۷٫۵", "۴۲٫۰۸", "۵۸٫۹", "۶۴٫۲۵", "۷۹٫۶", "۸۵٫۳۲", "۹۸٫۶",
        "۳۷٫۵ درجه", "۱۲٫۷۵ متر", "۴٫۰۹ کیلو", "۲٫۵ لیتر", "۰٫۸ گرم", "۹٫۸ ثانیه",

        # Arabic percent ٪ (U+066A)
        "۰٪", "۱٪", "۵٪", "۱۰٪", "۱۲٪", "۱۵٪", "۲۰٪", "۲۵٪",
        "۳۰٪", "۳۵٪", "۴۰٪", "۴۵٪", "۵۰٪", "۶۰٪", "۶۵٪", "۷۵٪",
        "۸۰٪", "۸۵٪", "۹۰٪", "۹۵٪", "۱۰۰٪",
        "٪۵", "٪۱۵", "٪۲۵", "٪۳۸", "٪۴۵", "٪۶۲", "٪۷۳", "٪۸۹", "٪۹۶",
        "۰٫۵٪", "۲٫۴٪", "۷٫۸٪", "۱۲٫۵٪", "۳۳٫۳٪", "۶۸٫۹٪", "۹۹٫۵٪",
        "۴۵٪ تخفیف", "رطوبت ۶۵٪ است", "سود ۱۸٫۵٪ شد",

        # Numerals in compact Persian phrases
        "سال ۱۴۰۵", "ساعت ۸ و ۳۰", "روز ۱۵ بهمن", "صفحه ۲۴۷",
        "طبقه ۴", "پلاک ۶۸", "شماره ۹۳", "کلاس ۱۲", "اتاق ۳۰۵", "وزن ۷۴ کیلو",
        "طول ۶٫۵ متر", "دمای ۲۱ درجه", "فاصله ۱۲۰ متر", "ساعت ۷ صبح",
    ]),

    # 4. Arabic/Persian Punctuation (، ؛ ؟) in Expressions & Compact Sentences
    ("punctuation", [
        # Arabic comma ، (U+060C)
        "سیب، هلو و انار", "نان، پنیر و سبزی", "صبح، ظهر و شب", "بهار، تابستان و پاییز",
        "اول، دوم و سوم", "قلم، کاغذ و دفتر", "کوه، دشت و دریا", "آب، باد و خاک",
        "سرخ، سبز و آبی", "شیر، عسل و خامه", "چای، قهوه و شربت", "برنج، نان و آش",
        "پدر، مادر و خواهر", "گربه، سگ و پرنده", "ماه، خورشید و ستاره", "طلا، نقره و مس",
        "صبر، تلاش و امید", "علم، هنر و ادب", "نظم، دقت و سرعت", "شعر، نثر و داستان",
        "ثروت، شهرت و قدرت", "حفظ، ضبط و ثبت", "ظرف، قاشق و چنگال", "میز، صندلی و تخت",
        "کتاب، مجله و دفتر", "کیف، کفش و کلاه", "پیچ، مهره و آچار", "سنگ، آجر و گچ",
        "توت، گیلاس و زردآلو", "پیاز، سیر و فلفل", "بادام، پسته و گردو", "شمع، چراغ و فانوس",
        "بله، حق با توست", "نه، هنوز زود است", "دوست من، خوش آمدی", "عزیزم، مراقب باش",
        "ببین، هوا ابری است", "ببخشید، راه کجاست؟", "لطفاً، کمی صبر کن", "واقعاً، کار سختی بود",
        "حتماً، فردا می‌آیم", "راستی، خبرت چیست؟", "امروز، هوا گرم است", "دیروز، باران بارید",
        "پشت بام، باد سرد است", "در خانه، همه آرامند", "سر کوچه، نانوایی است", "توی باغ، گل زیاد است",
        "اگر آمدی، خبرم کن", "وقتی رسید، شب بود", "هرچند دیر، اما رسید", "با این حال، خوشحالیم",
        "به نظر من، خوب است", "البته، ممکن است", "خلاصه، همه رفتند", "سرانجام، موفق شدیم",
        "آری، درست گفتی", "خیر، اشتباه شده", "یک، دو، سه، چهار", "۵، ۱۰، ۱۵ و ۲۰",
        "۱۲٫۵، ۱۶٫۳ و ۲۴٫۸", "تهران، شیراز و یزد", "شمال، جنوب و شرق", "راست، چپ و جلو",

        # Arabic semicolon ؛ (U+061B)
        "باران آمد؛ هوا خنک شد", "شب رسید؛ چراغ روشن شد", "وقت تنگ است؛ زودتر برو",
        "آفتاب رفت؛ سایه پهن شد", "تلاش کرد؛ سرانجام برد", "برف بارید؛ راه بسته شد",
        "زنگ زد؛ کسی جواب نداد", "خسته بود؛ زود خوابید", "صبر کن؛ عجله نکن",
        "سرد است؛ لباس بپوش", "دیر شده؛ باید برویم", "کار تمام شد؛ استراحت کن",
        "باد وزید؛ برگ‌ها ریختند", "کتاب را خواند؛ لذت برد", "در باز شد؛ مهمان آمد",
        "شمع خاموش شد؛ شب شد", "صبح شد؛ پرنده‌ها خواندند", "قلم شکست؛ دیگری آورد",
        "دعا کرد؛ دلش آرام شد", "بار سنگین است؛ کمک کن", "آب سرد است؛ دست نزن",
        "غذا پخت؛ سفره پهن شد", "قطار رسید؛ مسافر آمد", "قیمت بالاست؛ ارزان بخر",
        "نور کم است؛ چراغ بزن", "راه دور است؛ آب ببر", "درس سخت است؛ بخوان",
        "حرف زد؛ همه گوش دادند", "تند رفت؛ زودتر رسید", "پنجره باز است؛ باد آمد",
        "خورشید تابید؛ برف آب شد", "سفر تمام شد؛ بازگشت", "پول کم بود؛ کتاب نخرید",
        "زنگ زد؛ گوشی برداشت", "آب جوشید؛ چای دم کشید", "ظرف شکست؛ ناراحت شد",
        "باغ سبز است؛ گل شکفت", "ابر رفت؛ آسمان صاف شد", "سود کم است؛ ریسک زیاد",
        "رطوبت ۴۵٪؛ دما ۲۸ درجه", "ساعت ۸ صبح؛ هوا عالی", "بهایش ۱۲٬۵۰۰؛ نقد بپرداز",
        "وزنش ۲٫۵ کیلو؛ سبک است", "اینجا خلوت؛ آنجا شلوغ", "او خندید؛ من سکوت کردم",

        # Arabic question mark ؟ (U+061F)
        "چطور؟", "کجا؟", "چه وقت؟", "کی؟", "چند؟", "کدام؟", "واقعاً؟", "راستی؟",
        "حالت چطور است؟", "ساعت چند است؟", "اسمت چیست؟", "کجا می‌روی؟", "از کجا آمدی؟",
        "چرا دیر کردی؟", "چه خبر داری؟", "آیا آماده هستی؟", "آیا هوا سرد است؟",
        "آیا باران می‌آید؟", "آیا کتاب را خواندی؟", "آیا این درست است؟", "آیا وقت داری؟",
        "قیمت این چقدر است؟", "چند نفر آمدند؟", "کدام راه بهتر است؟", "چه کسی در زد؟",
        "کلید کجاست؟", "دفتر من کو؟", "چای می‌خوری؟", "غذا آماده است؟", "فردا می‌آیی؟",
        "چرا ساکت هستی؟", "چرا می‌خندی؟", "چرا در باز است؟", "چقدر مانده است؟",
        "تا کی اینجا هستی؟", "از چه چیزی می‌ترسی؟", "این شعر از کیست؟", "معنی این واژه چیست؟",
        "سؤال دیگری داری؟", "حفظش کردی؟", "ظرف را شستی؟", "ثبت شد؟", "تأیید شد؟",
        "مطمئن هستی؟", "موافق نیستی؟", "خوشت آمد؟", "درد دارد؟", "سخت بود؟",
        "آیا ۱۲٬۵۰۰ تومان است؟", "آیا ۲۵٪ تخفیف دارد؟", "دما ۳۷٫۵ درجه است؟",
        "ساعت ۹ مناسب است؟", "چند کیلو خریدی؟", "چند درصد رشد کرد؟",
        "بله، فردا صبح؛ مگر نه؟", "سیب، انار یا هلو؟", "صبح، ظهر یا شب؟",
        "حالا، چه باید کرد؟", "ببخشید، شما کیستید؟", "عجب، چطور ممکن است؟",
    ]),

    # 5. Tatweel / Kashida ـ (U+0640)
    ("tatweel", [
        "بـاران", "پـدر", "تـو", "ثـمر", "جـان", "چـشم", "حـرف", "خـوب",
        "سـال", "شـب", "صـبح", "ضـرب", "طـلا", "ظـفر", "عـشق", "غـم",
        "فـردا", "قـلم", "کـتاب", "گـل", "لـطف", "مـهر", "نـور", "هـوا",
        "یـار", "ئـین", "بـهار", "تـابستان", "پـاییز", "زمـستان",
        "دوسـت", "وطـن", "خـانه", "مـادر", "زیـبا", "عـالی", "شـاد", "آرامـش",
        "مهـربان", "دریـا", "ساحـل", "جنـگل", "ستـاره", "خورشـید", "پرنـده", "نغـمه",
        "حقیـقت", "سعـادت", "سـلامت", "موفـق", "صـبر", "امـید", "تـلاش", "دانـش",

        "خیلـــی خوب", "بسیـــار عالی", "ســـلام بر تو", "آهســـته برو", "صـــبر کن",
        "زیبـــا بود", "چقـــدر طولانی", "مهربـــان من", "تـــا فردا", "هـــیچ چیز",
        "عجـــب هوایی", "خـــوش آمدی", "شـــب بخیر", "صـــبح بخیر", "ممنـــون از تو",
        "دوســـتت دارم", "بـــاور نکردنی", "آفریـــن بر تو", "چـــه خوب شد", "وای چـــقدر سرد",
        "بــرو", "بـیـا", "شــاد باش", "زود بـاش", "کـمـی صبر",

        "ـها", "ـتر", "ـترین", "ـستان", "ـگاه", "ـمند", "ـپذیر", "ـگر",
        "ـوار", "ـانه", "می‌ـ", "نمی‌ـ",
    ]),

    # 6. Contextual Character Repetitions (covering all 32 standard letters + digits)
    ("repetitions", [
        "با آب", "ما آمدیم", "اینجا آباد",
        "ببینیم", "ببندید", "تسبب", "ببین", "ببخشید آقا",
        "توپ‌پرانی", "چاپ‌پارچه", "سوپ‌پزی", "چاپ‌پذیر شد",
        "تتبع", "متتالی", "تتمه", "هشت‌تایی", "افتتاح شد",
        "مثلث‌ثابت", "بحث‌ثانویه", "مکث‌ثانیه‌ای", "ثابت ثابت",
        "حجج", "لجاجت", "تاج‌جواهر", "کنج‌جنگل", "برج‌جنوبی",
        "پیچ‌چرخ", "قارچ‌چینی", "گچ‌چسب", "مچ‌چپ", "هیچ‌چیز نیست",
        "مصحح", "صحاح", "طرح‌حیاط", "شرح‌حال", "صبح‌حسابی",
        "شاخ‌خشک", "چرخ‌خیاطی", "نرخ‌خرید", "ملخ‌خوار", "یخ‌خرد",
        "تردد", "تعدد", "تشدید", "تجدید", "تمدید", "تهدید", "مجدد", "متعدد", "شدید", "صد دانه",
        "تذبذب", "کاغذ ذخیره", "نفوذ ذهن", "لذت ذوق",
        "مکرر", "مقرر", "محرر", "مصور", "شرر", "در راه", "سر راه", "بر روی", "ضرر کرد",
        "معزز", "تعزیز", "عزیز", "از زمین", "از زمان", "باز زنده",
        "ژاژ", "ژاژخایی", "ماساژ ژرف", "دژ ژرف", "صدای قژقژ",
        "حساس", "مسلسل", "سلسله", "وسوسه", "درس سخت", "تجسس کرد",
        "شش", "ششم", "شش شب", "شش‌ضلعی", "تشویش", "شیشه‌ای", "کشش", "بخشش بزرگ",
        "قصص", "تخصیص", "مخصوص", "نقص صدا", "تخصص دارد",
        "حوض ضلع", "قبض ضامن", "نقض ضوابط", "عرض ضلع", "متضاد", "تضاد",
        "خطط", "مخطط", "تخطیط", "خط طولی", "حیاط طبقه", "طوطی",
        "حظوظ", "محظوظ", "حفظ ظاهر", "لفظ ظریف", "لحظه ظهور", "حفاظ ظریف",
        "شعاع", "مقعر", "تعهد", "جمع عمومی", "وضع عجیب", "نوع عمل", "منبع علم",
        "باغ غربی", "تیغ غلیظ", "چراغ غروب", "دروغ غلیظ", "دغدغه", "جغجغه",
        "تخفیف", "شفاف", "صفوف", "سقف فلزی", "ظرف فلزی", "حرف فوری", "مخفف شد",
        "تدقیق", "دقیق", "رقیق", "شقیقه", "مقلق", "اتاق قرمز", "محقق جوان",
        "کک‌ومک", "تک‌تک", "کوچک", "کیک", "کاکائو", "نمک کم", "بانک کشور",
        "سنگ‌گرانیت", "رنگ‌گرم", "جنگ‌گسترده", "زنگ‌گوشی", "گنگ", "گرگ گرسنه",
        "معلل", "ملل", "خلل", "گل لاله", "لالایی", "لولو", "کاخ مجلل",
        "ممکن", "ممتاز", "مماس", "ممهور", "مکمل", "تصمیم", "ترمیم", "مهم", "موم", "ممنوع شد",
        "ننه", "نینوا", "نون", "دندان", "مانند", "من نمی‌دانم", "ننگ است",
        "طاووس", "داوود", "کاووس", "وعده و وعید", "رو به رو", "آهو و گوزن",
        "بدیهه", "به‌هم", "قهقهه", "قاه‌قاه", "همهمه", "به‌به", "چه‌چه", "هق‌هق", "هلهله", "تهیه",
        "پاییز", "تغییر", "تعیین", "تزیین", "زیبایی", "شیرینی",

        # Reduplicatives, onomatopoeia, multi-tooth & alliterative context
        "پچ‌پچ", "خش‌خش", "تق‌تق", "شرشر", "جرجر", "وزوز", "غرغر", "خرخر",
        "سوسو", "سرسره", "کرکره", "قرقره", "فرفره", "قلقلک", "ولوله", "زلزله",
        "کوکو", "نی‌نی", "بی‌بی", "توت", "دود", "پک‌پک", "تیک‌تاک", "چک‌چک",
        "نمی‌بینیم", "می‌بیند", "ببینیمت", "می‌نویسیم", "ببینیدش", "متزلزل", "متخلخل", "مذبذب",
        "تشبث", "مشتعل", "مستعمل", "شیرین‌ترین", "سخت‌ترین", "چهل‌چراغ", "سه‌شنبه",
        "گام‌به‌گام", "قدم‌به‌قدم", "شب‌به‌شب", "روز‌به‌روز", "در‌به‌در", "یک‌به‌یک", "دوبه‌دو",
        "ذره ذره", "قطره قطره", "دانه دانه", "تکه تکه", "پاره پاره", "یواش یواش", "تند تند", "کم‌کم",
        "نرم‌نرم", "چکه چکه", "دسته دسته", "گروه گروه", "پشت سر هم",
        "سه سیر سرشیر", "لوله روی لوله", "تاک روی تاک", "حرف به حرف", "دست در دست",
        "چشم در چشم", "سر تا پا", "یک دو سه چهار پنج", "دو دو تا چهار تا",

        # Repeated digits
        "۱۱۱", "۲۲۲", "۳۳۳", "۴۴۴", "۵۵۵", "۶۶۶", "۷۷۷", "۸۸۸", "۹۹۹", "۰۰۰",
        "۱٬۰۰۰٬۰۰۰", "۲٬۲۲۲", "۵۵٫۵۵٪", "۹۹٫۹٪", "۱۰٬۰۰۱", "۳۳٬۳۳۳", "۷۷٫۷۷",
    ]),

    # 7. Multi-Word Expressions (ensuring full pre-space and post-space letter coverage)
    ("expressions", [
        "گفت و گو", "گفت‌وگو", "جست و جو", "جست‌وجو", "شست و شو", "شست‌وشو",
        "داد و ستد", "خرید و فروش", "سود و زیان", "شب و روز", "صبح و شب", "زیر و رو",
        "پیش و پس", "کم و بیش", "دور و بر", "سر و صدا", "آب و هوا", "نان و نمک",
        "دست و پا", "چشم و گوش", "دل و جان", "پدر و مادر", "خواهر و برادر", "حرف و حدیث",
        "نظم و ترتیب", "صبر و حوصله", "شور و شوق", "گرم و سرد", "تلخ و شیرین", "سیاه و سفید",
        "خشک و تر", "پشت و رو", "تار و پود", "تیر و کمان", "برگ و بار", "باد و باران",
        "رعد و برق", "کوه و دشت", "دریا و ساحل", "ماه و ستاره", "آفتاب و مهتاب", "ساز و آواز",
        "شعر و ادب", "علم و دانش", "کار و تلاش", "فکر و خیال", "خواب و بیداری", "راست و دروغ",
        "زشت و زیبا", "پیر و جوان", "کوچک و بزرگ", "پاییز و زمستان", "بهار و تابستان",
        "می رود", "کتاب ها", "خانه دار", "رفت‌وآمد زیاد",

        "باب اول", "چاپ دوم", "تخت چوبی", "کاج بلند", "پیچ جاده",
        "شاخ درخت", "باد ملایم", "کاغذ سفید", "شیر گرم", "راز کهن",
        "دژ محکم", "درس امروز", "کفش نو", "نقص فنی", "حوض آبی", "شمع روشن",
        "باغ سبز", "برف سفید", "اتاق گرم", "نمک دریا", "سنگ سیاه", "فصل بهار",
        "قلم آبی", "نان تازه", "آهو دوید", "چای داغ", "هوا صاف", "گچ سفید",
        "موج دریا", "لوح زرین", "قصص کهن", "عرض جاده", "شرط اول", "لفظ خوش",
        "جمع دوستان", "تیغ تیز", "سقف بلند", "ذوق هنری", "پلاک آبی", "رنگ روشن",
        "طول مسیر", "اسم نیک", "بحث مهم", "گوش تیز", "موش کوچک",
        "گاراژ بزرگ", "پژواک صدا", "غار تاریک", "آتش گرم", "پنجره باز", "درخت سیب",
    ]),

    # 8. Compact Natural Sentences (3-5 words, <= 24 visible chars, <= 700 px)
    ("sentences", [
        "امروز هوا آفتابی است", "باد خنکی می‌وزد", "باران بهاری می‌بارد", "آسمان پر از ستاره است",
        "پرنده روی شاخه نشست", "گربه کنار بخاری خوابید", "کودک با توپ بازی کرد", "مادر نان تازه پخت",
        "پدر روزنامه می‌خواند", "دوست من از سفر آمد", "قطار سر ساعت حرکت کرد", "کشتی به ساحل رسید",
        "گل‌های باغ شکفته شدند", "برگ‌های پاییزی ریختند", "برف روی کوه نشست", "رودخانه آرام جاری است",
        "صدای آب آرامش می‌دهد", "چراغ کوچه روشن است", "در حیاط باز مانده است", "کلید روی میز است",
        "کتاب را روی قفسه گذاشت", "قلم آبی خوب می‌نویسد", "دفتر نقاشی پر شد", "نامه را امروز فرستاد",
        "خبر خوبی به ما رسید", "همه با دیدنش شاد شدند", "مهمان با لبخند وارد شد", "چای تازه دم کشیده است",
        "بوی نان کوچه را گرفت", "سفره شام پهن شده است", "غذای امروز خوشمزه بود", "میوه‌ها تازه و شیرینند",
        "قیمت میوه ارزان شده است", "بازار امروز شلوغ بود", "مغازه ساعت ۹ باز می‌شود", "جلسه تا ظهر طول کشید",
        "کار ما خوب پیش رفت", "نتیجه آزمون فردا می‌آید", "دانش‌آموز خوب درس خواند", "معلم با حوصله توضیح داد",
        "داستان پایان خوشی داشت", "شعر حافظ دلنشین است", "خوشنویسی هنر زیبایی است", "موسیقی روح را تازه کرد",
        "ورزش بسیار مفید است", "صبح زود پیاده‌روی کردم", "آب کافی بنوشید", "خواب شب بسیار مهم است",
        "درختان شهر سایه دارند", "پنجره را کمی باز کن", "اتاق خیلی گرم شده است", "نسیم ملایمی از شرق وزید",
        "طرح جدید تصویب شد", "ثبت‌نام تا فردا باز است", "ظرف‌ها را در قفسه چید", "گزارش کار آماده شده است",
        "پژوهشگر به نتیجه رسید", "مسئله با گفتگو حل شد", "پاسخ سؤال واضح بود", "حقیقت روشن خواهد شد",
        "وقت طلاست قدرش را بدان", "صبر تلخ است اما شیرین", "با تلاش ممکن می‌شود", "امید در دل ما زنده",
        "بهار با عطر گل آمد", "تابستان روزهای بلند دارد", "پاییز فصل برگ‌ریزان است", "زمستان هوای سردی دارد",
        "ژاله روی برگ‌ها نشست", "گنجشک دانه برمی‌چیند", "آهوی دشت تند دوید", "شیر در جنگل غرید",
        "قایق کوچک آرام حرکت کرد", "موج به صخره کوبید", "ماهی در آب شنا کرد", "خورشید پشت کوه پنهان شد",
        "مهتاب حیاط را روشن کرد", "شب آرام و ساکت است", "صبح نو آغاز شده است", "روز خوبی پیش رو داریم",
        "سلام بر دوستان عزیز", "سپاس از همراهی شما", "موفق و پیروز باشید", "تا دیدار بعدی خدانگهدار",
    ]),
]

BUCKET_QUOTAS = {
    "warmup": 20,
    "forms": 280,
    "numerals": 180,
    "punctuation": 165,
    "tatweel": 90,
    "repetitions": 185,
    "expressions": 100,
    "sentences": 80,
}

PRIORITY_FORMS = frozenset({
    "ئ.isol", "ئ.fina", "ئ.init", "ئ.medi",
    "آ.fina", "آ.isol", "أ.fina", "أ.isol", "ؤ.isol", "ؤ.fina", "ء.isol",
    "ث.fina", "ث.isol", "ث.init", "ث.medi",
    "ش.fina", "ش.isol", "ش.init", "ش.medi",
    "ظ.fina", "ظ.medi", "ظ.init", "ظ.isol",
    "ط.init", "ط.fina", "ط.isol", "ط.medi",
    "ص.medi", "ص.isol", "ص.fina", "ض.init", "ض.medi", "ض.fina", "ض.isol",
    "ح.fina", "ح.isol", "خ.fina", "خ.isol", "ج.fina", "ج.isol", "ج.medi",
    "چ.fina", "چ.medi", "چ.init", "چ.isol", "ژ.isol", "ژ.fina",
    "پ.fina", "پ.medi", "پ.isol", "ع.isol", "ع.medi", "غ.medi", "غ.fina", "غ.isol",
    "ک.init", "ک.isol", "ک.medi", "گ.init", "گ.isol", "گ.fina",
    "ت.isol", "ذ.isol", "ذ.fina", "ق.isol", "ق.fina", "ق.medi", "س.fina", "م.fina", "ل.fina",
})


def load_v1_words(path: Path = V1_WORDS_PATH) -> set[str]:
    return {normalize(w) for w in json.loads(path.read_bytes())}


def normalize(text: str) -> str:
    return ud.normalize("NFC", text)


def visible_length(text: str) -> int:
    return len(text.replace(ZWNJ, ""))


def word_count(text: str) -> int:
    return len(text.split(SPACE))


def estimate_width_p75(text: str) -> float:
    total = 0.0
    for ch in text:
        if ch == ZWNJ:
            continue
        elif ch == SPACE:
            total += PX_PER_SPACE
        elif ch == TATWEEL:
            total += PX_PER_TATWEEL
        else:
            total += PX_PER_CHAR_P75
    return round(total, 1)


def joining_type(ch: str) -> str:
    if ch in DUAL_JOINING:
        return "dual_joining"
    if ch in RIGHT_JOINING:
        return "right_joining"
    if ch in JOIN_CAUSING:
        return "join_causing"
    if ch in TRANSPARENT:
        return "transparent"
    return "non_joining"


def char_role(ch: str) -> str:
    if ch == SPACE:
        return "space"
    if ch == ZWNJ:
        return "format"
    if ch in TRANSPARENT:
        return "combining_mark"
    if ch in NUMERALS:
        return "numeral"
    if ch in PUNCTUATION:
        return "punctuation"
    if ch == TATWEEL:
        return "tatweel"
    return "base"


def legal_prompt(text: str) -> tuple[bool, str]:
    if not text:
        return False, "empty"
    if text != normalize(text):
        return False, "not NFC"
    if text != text.strip():
        return False, "leading/trailing whitespace"
    if "  " in text:
        return False, "double space"
    if ZWNJ + ZWNJ in text or text.startswith(ZWNJ) or text.endswith(ZWNJ):
        return False, "invalid ZWNJ placement"
    if f"{SPACE}{ZWNJ}" in text or f"{ZWNJ}{SPACE}" in text:
        return False, "ZWNJ adjacent to space"
    bad = [ch for ch in text if ch not in ALLOWED]
    if bad:
        return False, f"disallowed chars: {bad!r}"
    if any(ch in FORBIDDEN_NON_FARSI for ch in text):
        return False, "contains forbidden non-Farsi char"
    if visible_length(text) > MAX_VISIBLE_CHARS:
        return False, f"visible_length {visible_length(text)} > {MAX_VISIBLE_CHARS}"
    if word_count(text) > MAX_WORDS:
        return False, f"word_count {word_count(text)} > {MAX_WORDS}"
    if estimate_width_p75(text) > MAX_ESTIMATED_P75_PX:
        return False, f"estimated_p75_px {estimate_width_p75(text)} > {MAX_ESTIMATED_P75_PX}"
    return True, ""


def analyze_prompt(text: str) -> dict:
    """Compute Unicode joining, contextual forms, components, and dot proxies."""
    n = len(text)
    roles = [char_role(ch) for ch in text]
    jtypes = [joining_type(ch) for ch in text]

    rows = []
    comp_id = -1
    pos_in_comp = 0
    in_comp = False
    dot_proxies = []

    for i, ch in enumerate(text):
        r = roles[i]
        jt = jtypes[i]

        prev_idx = None
        for j in range(i - 1, -1, -1):
            if jtypes[j] != "transparent":
                prev_idx = j
                break
        next_idx = None
        for j in range(i + 1, n):
            if jtypes[j] != "transparent":
                next_idx = j
                break

        joins_prev = False
        joins_next = False
        if jt in ("dual_joining", "right_joining", "join_causing"):
            if prev_idx is not None and jtypes[prev_idx] in ("dual_joining", "join_causing"):
                joins_prev = True
        if jt in ("dual_joining", "join_causing"):
            if next_idx is not None and jtypes[next_idx] in ("dual_joining", "right_joining", "join_causing"):
                joins_next = True

        carrier_idx = None
        if r == "combining_mark":
            carrier_idx = prev_idx
            c_comp = rows[carrier_idx]["component"] if carrier_idx is not None else None
            c_pos = rows[carrier_idx]["position_in_component"] if carrier_idx is not None else None
            cform = None
        elif r in ("base", "tatweel"):
            if not joins_prev or not in_comp:
                comp_id += 1
                pos_in_comp = 0
                in_comp = True
            else:
                pos_in_comp += 1
            c_comp = comp_id
            c_pos = pos_in_comp
            cform = FORMS[(joins_prev, joins_next)] if r == "base" else "join_causing"
            if r == "base":
                d = DOTS.get(ch, (0, 0))
                dot_proxies.append([list(d), ch])
        else:
            in_comp = False
            c_comp = None
            c_pos = None
            cform = None

        rows.append({
            "index": i,
            "character": ch,
            "code_point": f"U+{ord(ch):04X}",
            "unicode_name": ud.name(ch, f"U+{ord(ch):04X}"),
            "joining_type": jt,
            "role": r,
            "joins_previous": joins_prev,
            "joins_next": joins_next,
            "previous_relevant_index": prev_idx,
            "next_relevant_index": next_idx,
            "contextual_form": cform,
            "component": c_comp,
            "position_in_component": c_pos,
            "mark_carrier_index": carrier_idx,
        })

    tags = []
    if SPACE in text:
        tags.append("multi_word")
    if ZWNJ in text:
        tags.append("has_zwnj")
    if any(ch in NUMERALS for ch in text):
        tags.append("has_numeral")
    if "،" in text:
        tags.append("has_comma")
    if "؛" in text:
        tags.append("has_semicolon")
    if "؟" in text:
        tags.append("has_question")
    if "٪" in text:
        tags.append("has_percent")
    if "٫" in text:
        tags.append("has_decimal")
    if "٬" in text:
        tags.append("has_thousands")
    if TATWEEL in text:
        tags.append("has_tatweel")
    clean = text.replace(ZWNJ, "").replace(SPACE, "")
    if any(a == b for a, b in zip(clean, clean[1:])):
        tags.append("has_adjacent_repetition")

    return {
        "unicode_code_point_count": len(text),
        "visible_character_count": visible_length(text),
        "word_count": word_count(text),
        "estimated_width_p75_px": estimate_width_p75(text),
        "visible_base_character_count": sum(1 for r in rows if r["role"] == "base"),
        "characters": rows,
        "dot_configuration_proxies": dot_proxies,
        "tags": tags,
    }


def prompt_features(text: str) -> Counter[str]:
    """Extract weighted coverage features for deterministic greedy selection."""
    analysis = analyze_prompt(text)
    chars = analysis["characters"]
    bases = [c for c in chars if c["role"] == "base"]
    feats: Counter[str] = Counter()

    for c in bases:
        key = f"{c['character']}.{c['contextual_form'][:4]}"
        feats[f"form:{key}"] += 1
        if key in PRIORITY_FORMS:
            feats[f"priority:{key}"] += 1

    for i in range(len(bases) - 1):
        a, b = bases[i], bases[i + 1]
        if a["joins_next"] and a["component"] == b["component"]:
            feats[f"pair:{a['character']}{b['character']}"] += 1
            if a["character"] == "ل" and b["character"] in ("ا", "آ", "أ"):
                form = "isol" if a["contextual_form"] in ("isolated", "initial") else "fina"
                has_tanwin = any(
                    m["role"] == "combining_mark" and m["mark_carrier_index"] == b["index"]
                    for m in chars
                )
                lig = "ل" + b["character"] + (TANWIN if has_tanwin else "")
                feats[f"lig:{lig}.{form}"] += 1

    for ch in text:
        if ch in NUMERALS or ch in PUNCTUATION or ch == TATWEEL:
            feats[f"ext:{ch}"] += 1
        if ch == TANWIN:
            feats["ext:tanwin"] += 1

    for i, ch in enumerate(text):
        if ch == SPACE:
            if i > 0 and text[i - 1] in STANDARD:
                feats[f"pre_space:{text[i - 1]}"] += 1
            if i + 1 < len(text) and text[i + 1] in STANDARD:
                feats[f"post_space:{text[i + 1]}"] += 1

    clean = text.replace(ZWNJ, "").replace(SPACE, "")
    for a, b in zip(clean, clean[1:]):
        if a == b and (a in STANDARD or a in NUMERALS):
            feats[f"rep:{a}"] += 1
        if a in NUMERALS and b in NUMERALS:
            feats[f"numpair:{a}{b}"] += 1

    return feats


def feature_weight(feat: str, current_count: int) -> float:
    if feat.startswith("lig:"):
        return (75.0 if current_count < 12 else 10.0) / (1.0 + current_count * 0.35)
    if feat.startswith("priority:"):
        sup = feat.split(":", 1)[1][0] in SUPPLEMENTARY_BASE
        boost = (55.0 if sup else 30.0) if current_count < 12 else 10.0
        return boost / (1.0 + current_count * 0.4)
    if feat.startswith("ext:"):
        return 12.0 / (1.0 + current_count * 0.25)
    if feat.startswith("rep:"):
        return 22.0 / (1.0 + current_count * 1.2)
    if feat.startswith("pre_space:") or feat.startswith("post_space:"):
        return 18.0 / (1.0 + current_count * 1.1)
    if feat.startswith("form:"):
        boost = 22.0 if current_count < 8 else 4.0
        return boost / (1.0 + current_count * 0.5)
    if feat.startswith("numpair:"):
        return 6.0 / (1.0 + current_count * 1.5)
    if feat.startswith("pair:"):
        return 2.5 / (1.0 + current_count * 1.2)
    return 1.0 / (1.0 + current_count)


def collect_prompts(v1_words: set[str]) -> list[tuple[str, str]]:
    """Validate candidates, exclude any prompt present in v1, and select TARGET_SIZE prompts."""
    seen: set[str] = set()
    pools: dict[str, list[str]] = {}
    for category, raw_list in BUCKETS:
        pool = []
        for raw in raw_list:
            text = normalize(raw.strip())
            if text in seen or text in v1_words:
                continue
            ok, reason = legal_prompt(text)
            if not ok:
                raise ValueError(f"Invalid prompt in {category!r}: {text!r} ({reason})")
            seen.add(text)
            pool.append(text)
        pools[category] = pool

    feat_cache = {text: prompt_features(text) for pool in pools.values() for text in pool}
    covered: Counter[str] = Counter()
    selected: list[tuple[str, str]] = []

    for category, _ in BUCKETS:
        pool = pools[category]
        quota = BUCKET_QUOTAS[category]
        if len(pool) < quota:
            raise ValueError(f"Bucket {category!r} has only {len(pool)} v1-disjoint prompts (need {quota}).")
        if category == "warmup" or len(pool) == quota:
            chosen = pool[:quota]
            for text in chosen:
                selected.append((category, text))
                covered.update(feat_cache[text])
            continue

        remaining = list(pool)
        chosen = []
        if category == "numerals":
            for d in NUMERALS:
                if d in remaining:
                    remaining.remove(d)
                    chosen.append(d)
                    covered.update(feat_cache[d])

        while len(chosen) < quota and remaining:
            best_idx = 0
            best_score = -1.0
            for idx, text in enumerate(remaining):
                feats = feat_cache[text]
                score = sum(feature_weight(f, covered[f]) for f in feats)
                if score > best_score:
                    best_score = score
                    best_idx = idx
            pick = remaining.pop(best_idx)
            chosen.append(pick)
            covered.update(feat_cache[pick])

        order = {t: i for i, t in enumerate(pool)}
        chosen.sort(key=order.__getitem__)
        for text in chosen:
            selected.append((category, text))

    return selected


def build_dataset(v1_path: Path = V1_WORDS_PATH) -> tuple[list[str], list[dict], dict]:
    v1_words = load_v1_words(v1_path)
    items = collect_prompts(v1_words)
    if not (MIN_SIZE <= len(items) <= MAX_SIZE):
        raise ValueError(f"Expected {MIN_SIZE}..{MAX_SIZE} unique prompts, got {len(items)}")

    words = [text for _, text in items]
    overlap = set(words) & v1_words
    if overlap:
        raise ValueError(f"v2 must be strictly disjoint from v1; found {len(overlap)} overlaps.")

    metadata = []
    std_form_counts: Counter[str] = Counter()
    sup_form_counts: Counter[str] = Counter()
    ext_char_counts: Counter[str] = Counter()
    ligature_counts: Counter[str] = Counter()
    category_counts: Counter[str] = Counter()
    pre_space_letters: Counter[str] = Counter()
    post_space_letters: Counter[str] = Counter()
    adj_rep_letters: Counter[str] = Counter()
    adj_rep_all_letters: Counter[str] = Counter()

    for idx, (category, text) in enumerate(items, start=1):
        analysis = analyze_prompt(text)
        category_counts[category] += 1
        meta_row = {
            "id": idx,
            "word": text,
            "category": category,
            **analysis,
        }
        metadata.append(meta_row)

        chars = analysis["characters"]
        bases = [c for c in chars if c["role"] == "base"]
        for c in bases:
            key = f"{c['character']}.{c['contextual_form'][:4]}"
            if c["character"] in STANDARD:
                std_form_counts[key] += 1
            else:
                sup_form_counts[key] += 1

        for i in range(len(bases) - 1):
            a, b = bases[i], bases[i + 1]
            if a["character"] == "ل" and b["character"] in ("ا", "آ", "أ") and a["joins_next"] and a["component"] == b["component"]:
                form = "isol" if a["contextual_form"] in ("isolated", "initial") else "fina"
                has_tanwin = any(
                    m["role"] == "combining_mark" and m["mark_carrier_index"] == b["index"]
                    for m in chars
                )
                lig = "ل" + b["character"] + (TANWIN if has_tanwin else "")
                ligature_counts[f"{lig}.{form}"] += 1

        for ch in text:
            if ch in NUMERALS or ch in PUNCTUATION or ch == TATWEEL:
                ext_char_counts[ch] += 1

        for i, ch in enumerate(text):
            if ch == SPACE:
                if i > 0 and text[i - 1] in STANDARD:
                    pre_space_letters[text[i - 1]] += 1
                if i + 1 < len(text) and text[i + 1] in STANDARD:
                    post_space_letters[text[i + 1]] += 1

        no_zwnj = text.replace(ZWNJ, "")
        for a, b in zip(no_zwnj, no_zwnj[1:]):
            if a == b and a in STANDARD:
                adj_rep_letters[a] += 1
        no_sep = no_zwnj.replace(SPACE, "")
        for a, b in zip(no_sep, no_sep[1:]):
            if a == b and a in STANDARD:
                adj_rep_all_letters[a] += 1

    prompts_canonical = [{"id": m["id"], "text": m["word"]} for m in metadata]
    version = "sha256-" + hashlib.sha256(
        json.dumps(prompts_canonical, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()

    vis_lens = [m["visible_character_count"] for m in metadata]
    est_widths = [m["estimated_width_p75_px"] for m in metadata]
    w_counts = [m["word_count"] for m in metadata]

    missing_ext = [ch for ch in (NUMERALS + PUNCTUATION + TATWEEL) if ext_char_counts[ch] < 30]
    if missing_ext:
        raise ValueError(f"Extended characters below 30 occurrences: {[(c, ext_char_counts[c]) for c in missing_ext]}")

    missing_pre_space = [ch for ch in STANDARD if pre_space_letters[ch] == 0]
    missing_post_space = [ch for ch in STANDARD if post_space_letters[ch] == 0]
    missing_rep = [ch for ch in STANDARD if adj_rep_all_letters[ch] == 0]

    report = {
        "dataset_version": version,
        "dataset_summary": {
            "total_prompts": len(words),
            "unique_prompts": len(set(words)),
            "overlap_with_v1": 0,
            "category_counts": dict(category_counts),
            "visible_length": {
                "min": min(vis_lens),
                "max": max(vis_lens),
                "mean": round(sum(vis_lens) / len(vis_lens), 2),
            },
            "word_count": {
                "min": min(w_counts),
                "max": max(w_counts),
                "multi_word_prompts": sum(1 for c in w_counts if c > 1),
            },
            "estimated_width_p75_px": {
                "min": min(est_widths),
                "max": max(est_widths),
                "budget_cap": MAX_ESTIMATED_P75_PX,
            },
        },
        "extended_character_coverage": {
            ch: {"code_point": f"U+{ord(ch):04X}", "name": ud.name(ch, ""), "occurrences": ext_char_counts[ch]}
            for ch in (NUMERALS + PUNCTUATION + TATWEEL)
        },
        "contextual_form_coverage": {
            "supplementary_forms": dict(sorted(sup_form_counts.items())),
            "ligatures": dict(sorted(ligature_counts.items())),
            "standard_forms_total_covered": len(std_form_counts),
            "standard_forms": dict(sorted(std_form_counts.items())),
        },
        "spacing_and_repetition_coverage": {
            "pre_space_letters_covered": len(pre_space_letters),
            "missing_pre_space_letters": missing_pre_space,
            "post_space_letters_covered": len(post_space_letters),
            "missing_post_space_letters": missing_post_space,
            "adjacent_repetition_strict_letters": len(adj_rep_letters),
            "adjacent_repetition_contextual_letters": len(adj_rep_all_letters),
            "missing_contextual_repetition_letters": missing_rep,
            "contextual_repetition_counts": dict(sorted(adj_rep_all_letters.items())),
        },
    }
    return words, metadata, report


def json_bytes(data, *, pretty: bool) -> bytes:
    if pretty:
        return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if isinstance(data, list):
        return (
            "[\n"
            + ",\n".join(json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")) for row in data)
            + "\n]\n"
        ).encode("utf-8")
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")


class DatasetV2Tests(unittest.TestCase):
    def test_joining_and_tatweel(self):
        a = analyze_prompt("قارئ")
        self.assertEqual(a["characters"][-1]["contextual_form"], "isolated")
        b = analyze_prompt("ممتلئ")
        self.assertEqual(b["characters"][-1]["contextual_form"], "final")
        c = analyze_prompt("سـلام")
        self.assertEqual(c["characters"][0]["contextual_form"], "initial")
        self.assertEqual(c["characters"][1]["role"], "tatweel")
        self.assertTrue(c["characters"][1]["joins_previous"])
        self.assertTrue(c["characters"][1]["joins_next"])
        self.assertEqual(c["characters"][2]["contextual_form"], "medial")

    def test_forbids_non_farsi_and_long_prompts(self):
        for bad in ("خانۀ من", "إلا", "سلام.", "کتاب!", "كتاب", "مي‌رود", "یک دو سه چهار پنج شش"):
            ok, _ = legal_prompt(bad)
            self.assertFalse(ok, f"Should reject {bad!r}")

    def test_full_dataset_invariants(self):
        v1_words = load_v1_words()
        words, metadata, report = build_dataset()
        self.assertGreaterEqual(len(words), MIN_SIZE)
        self.assertLessEqual(len(words), MAX_SIZE)
        self.assertEqual(len(words), len(set(words)))
        self.assertTrue(set(words).isdisjoint(v1_words))
        self.assertEqual(report["dataset_summary"]["overlap_with_v1"], 0)
        self.assertEqual([m["word"] for m in metadata], words)
        self.assertEqual([m["id"] for m in metadata], list(range(1, len(words) + 1)))
        self.assertEqual(report["contextual_form_coverage"]["standard_forms_total_covered"], 114)
        self.assertEqual(report["spacing_and_repetition_coverage"]["missing_pre_space_letters"], [])
        self.assertEqual(report["spacing_and_repetition_coverage"]["missing_post_space_letters"], [])
        self.assertEqual(report["spacing_and_repetition_coverage"]["missing_contextual_repetition_letters"], [])
        sup = report["contextual_form_coverage"]["supplementary_forms"]
        lig = report["contextual_form_coverage"]["ligatures"]
        self.assertGreaterEqual(sup.get("ئ.isol", 0), 8)
        self.assertGreaterEqual(sup.get("ئ.fina", 0), 8)
        self.assertGreaterEqual(sup.get("ء.isol", 0), 6)
        self.assertGreaterEqual(sup.get("أ.isol", 0), 6)
        self.assertGreaterEqual(sup.get("ؤ.isol", 0), 6)
        self.assertGreaterEqual(lig.get("لآ.isol", 0), 6)
        self.assertGreaterEqual(lig.get("لاً.isol", 0), 10)
        self.assertGreaterEqual(lig.get("لاً.fina", 0), 8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    if args.test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(DatasetV2Tests)
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(0 if res.wasSuccessful() else 1)

    words, metadata, report = build_dataset()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "farsi_words_v2.json").write_bytes(json_bytes(words, pretty=True))
    (args.output_dir / "farsi_words_v2_metadata.json").write_bytes(json_bytes(metadata, pretty=False))
    (args.output_dir / "coverage_report_v2.json").write_bytes(json_bytes(report, pretty=True))
    print(f"Wrote {len(words)} prompts ({report['dataset_version']}) to {args.output_dir}", file=sys.stderr)


if __name__ == "__main__":
    main()
