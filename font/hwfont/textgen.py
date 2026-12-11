"""Fixed, seeded text suites the OCR has never seen in the databases.

All suites use only characters that the font contains (the database charset) and
are checked to be disjoint from all 2,200 prompts. Words used in phrases are
also not prompts themselves.
"""

from __future__ import annotations

import random
from functools import lru_cache

from .charset import EXPECTED_DB_CHARSET

LETTERS = list("ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی")

CURATED_WORDS = """
آسمان دریا جنگل کوهستان رودخانه باغچه پنجره دیوار سقف حیاط کوچه خیابان میدان بازار
مدرسه دانشگاه کتابخانه بیمارستان فرودگاه ایستگاه قطار اتوبوس دوچرخه ماشین هواپیما کشتی
صبحانه ناهار شام نان پنیر گردو خرما انار سیب پرتقال انگور هندوانه خربزه گیلاس زردآلو
چای قهوه شیر عسل کره مربا برنج خورش کباب سبزی ماست دوغ شربت بستنی شیرینی
مادر پدر خواهر برادر پدربزرگ مادربزرگ عمو خاله دایی همسایه دوست مهمان معلم شاگرد پزشک
نقاش نویسنده شاعر خواننده کشاورز نانوا آشپز راننده خلبان مهندس دانشمند پرستار
قرمز آبی سبز زرد سفید سیاه بنفش نارنجی صورتی خاکستری قهوه‌ای
بزرگ کوچک بلند کوتاه گرم سرد تازه کهنه زیبا زشت شاد غمگین آرام شلوغ تمیز روشن تاریک
نوشتن خواندن رفتن آمدن دیدن شنیدن گفتن خوابیدن دویدن پریدن خندیدن گریستن ساختن پختن
امروز دیروز فردا امشب همیشه هرگز گاهی اکنون بعدها زود دیر نزدیک دور بالا پایین
پاییز زمستان بهار تابستان باران برف تگرگ طوفان آفتاب مهتاب ستاره ابرها نسیم
قلم دفتر مداد پاک‌کن تخته صندلی میز کیف کفش کلاه لباس پیراهن شلوار دستکش
گربه سگ اسب گاو گوسفند خروس مرغ کبوتر گنجشک عقاب ماهی لاک‌پشت خرگوش آهو
شطرنج فوتبال والیبال کشتی‌گیر شنا کوهنوردی ورزشگاه مسابقه برنده جایزه
موسیقی ترانه نقاشی عکاسی سینما تئاتر داستان افسانه شعر نامه روزنامه مجله
خوشحال مهربان باهوش شجاع صبور دانا کوشا فروتن راستگو بخشنده
ساعت دقیقه ثانیه هفته ماه سال قرن تقویم جشن تولد عروسی سفر
""".split()

SENTENCES = [
    "بنی‌آدم اعضای یک پیکرند",
    "که در آفرینش ز یک گوهرند",
    "توانا بود هر که دانا بود",
    "ز دانش دل پیر برنا بود",
    "امروز هوا آفتابی است و باد خنکی می‌وزد",
    "کتابخانه از ساعت هشت صبح باز است",
    "خوشنویسی هنری کهن و زیباست",
    "باران بهاری روی شیشه نقش کشیده بود",
    "پژوهشگران جوان درباره ستاره‌ها گفتگو کردند",
    "ظهر جمعه خانواده دور سفره نشستند",
    "قایق کوچک آرام از ساحل دور شد",
    "گنجشک‌ها روی شاخه درخت آواز می‌خوانند",
    "مادربزرگ برای نوه‌هایش قصه گفت",
    "دانش‌آموزان با شوق به مدرسه رفتند",
    "در فصل پاییز برگ‌ها زرد می‌شوند",
    "او هر روز صبح ورزش می‌کند",
    "شهر ما پر از درختان چنار است",
    "نامه‌ای از دوست قدیمی‌ام رسید",
    "چراغ‌های خیابان یکی یکی روشن شدند",
    "ژاله روی گلبرگ‌ها می‌درخشید",
]

NUMERIC_TEMPLATES = [
    "{n}", "{n}٪", "{a}٫{b}", "{a}٬{c}", "{n} تومان", "ساعت {h}", "{n} نفر", "چرا؟",
    "سال {y}", "{a}٫{b}٪", "آیا {n} کافی است؟", "{w}، {w2}؛ {w3}",
]


@lru_cache(maxsize=1)
def _prompt_texts():
    from .data import load_samples
    texts = {s.text for s in load_samples()}
    words = {w for t in texts for w in t.split()}
    return texts, words


def _ok(text):
    texts, _ = _prompt_texts()
    return set(text) <= EXPECTED_DB_CHARSET and text not in texts


def unseen_words():
    texts, words = _prompt_texts()
    return [w for w in dict.fromkeys(CURATED_WORDS)
            if w not in texts and w not in words and set(w) <= EXPECTED_DB_CHARSET]


def pseudo_words(n=80, seed=7, lo=3, hi=7):
    rnd = random.Random(seed)
    out = []
    while len(out) < n:
        w = "".join(rnd.choice(LETTERS) for _ in range(rnd.randint(lo, hi)))
        if _ok(w) and w not in out:
            out.append(w)
    return out


def phrases(n=50, seed=11):
    rnd = random.Random(seed)
    words = unseen_words()
    out = []
    while len(out) < n:
        p = " ".join(rnd.sample(words, rnd.randint(2, 5)))
        if _ok(p) and p not in out:
            out.append(p)
    return out


def sentences():
    out = [s for s in SENTENCES if _ok(s)]
    assert len(out) == len(SENTENCES), "a sentence collides with a prompt or the charset"
    return out


def numeric(n=30, seed=5):
    rnd = random.Random(seed)
    d = lambda k: "".join(rnd.choice("۰۱۲۳۴۵۶۷۸۹") for _ in range(k))
    words = unseen_words()
    out = []
    while len(out) < n:
        t = rnd.choice(NUMERIC_TEMPLATES).format(
            n=d(rnd.randint(1, 4)).lstrip("۰") or "۷", a=d(rnd.randint(1, 2)).lstrip("۰") or "۳",
            b=d(rnd.randint(1, 2)), c=d(3), h=f"{rnd.randint(1, 12)}:{rnd.randint(10, 59)}",
            y=d(4).lstrip("۰") or "۱۴۰۳", w=rnd.choice(words), w2=rnd.choice(words), w3=rnd.choice(words))
        t = t.translate(str.maketrans("0123456789:", "۰۱۲۳۴۵۶۷۸۹٫"))
        if _ok(t) and t not in out:
            out.append(t)
    return out


MIXED = [
    "نسخه 2.5 روی iPad Pro اجرا می‌شود",
    "ایمیل من hello@example.com است",
    "دمای هوا 21 درجه و رطوبت ۴۵٪ است",
    "قیمت: ۲۵۰ هزار تومان (تخفیف 10%)",
    "Heli Matn Hand + Vazirmatn",
]


def suites() -> dict[str, list[str]]:
    """OCR-scored unseen suites."""
    return {"pseudo": pseudo_words(), "phrases": phrases(), "sentences": sentences(), "numeric": numeric()}
