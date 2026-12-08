"""Fixed, seeded evaluation text suites."""

from __future__ import annotations

import random

from .data import load_samples, split

LETTERS = list("ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی")
NON_JOINING = set("ادذرزژوآأؤء")

# Natural Persian text for showcase / general legibility (not in the prompt list as phrases).
SENTENCES = [
    "بنی‌آدم اعضای یک پیکرند که در آفرینش ز یک گوهرند",
    "چو عضوی به درد آورد روزگار دگر عضوها را نماند قرار",
    "توانا بود هر که دانا بود ز دانش دل پیر برنا بود",
    "امروز هوا آفتابی است و باد خنکی از سمت کوه می‌وزد",
    "کتابخانه‌ی شهر از ساعت هشت صبح تا شش عصر باز است",
    "لطفاً پیش از ورود به جلسه تلفن همراه خود را خاموش کنید",
    "خوشنویسی فارسی هنری کهن است که با صبر و تمرین آموخته می‌شود",
    "دوستان عزیزم، از همراهی صمیمانه‌ی شما سپاسگزارم",
    "باران بهاری روی شیشه‌ی پنجره نقش‌های زیبایی کشیده بود",
    "پژوهشگران جوان با شوق فراوان درباره‌ی ستاره‌ها گفتگو کردند",
    "ظهر جمعه خانواده دور سفره نشستند و غذای گرم خوردند",
    "قایق کوچک آرام آرام از ساحل دور شد و در مه ناپدید گشت",
]

MIXED = [
    "سال ۱۴۰۳ با ۱۲ ماه و ۳۶۵ روز",
    "نسخه‌ی 2.5 این برنامه روی iPad Pro اجرا می‌شود",
    "قیمت این کتاب ۲۵۰ هزار تومان است!",
    "ایمیل من hello@example.com است؛ لطفاً بنویسید.",
    "آیا ساعت ۸:۳۰ مناسب است؟ «بله»",
    "دمای هوا 21 درجه و رطوبت ۴۵٪ است",
]


def pseudo_words(n=300, seed=7, lo=3, hi=8):
    """Random letter strings obeying Persian joining naturally, no language prior."""
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        L = rnd.randint(lo, hi)
        w = "".join(rnd.choice(LETTERS) for _ in range(L))
        out.append(w)
    return out


def phrases(n=300, seed=11, lo=2, hi=5, pool="all"):
    ss = load_samples()
    harvest, hold = split()
    ids = {"all": [s.id for s in ss], "holdout": hold, "harvest": harvest}[pool]
    words = {s.id: s.text for s in ss}
    rnd = random.Random(seed)
    return [" ".join(words[i] for i in rnd.sample(ids, rnd.randint(lo, hi))) for _ in range(n)]


def pangram_lines(seed=3):
    """Lines that cover every letter in initial, medial, final and isolated position."""
    rnd = random.Random(seed)
    lines = []
    letters = LETTERS[:]
    rnd.shuffle(letters)
    for i in range(0, len(letters), 4):
        group = letters[i:i + 4]
        words = []
        for ch in group:
            a, b = rnd.choice("بمسن"), rnd.choice("تکلی")
            words.append(f"{ch}{a}{ch}{b}{ch} {ch}")
        lines.append(" ".join(words))
    return lines


def suites():
    ss = {s.id: s for s in load_samples()}
    _, hold = split()
    return {
        "db_holdout": [ss[i].text for i in hold],
        "phrases": phrases(120),
        "pseudo": pseudo_words(200),
        "sentences": SENTENCES,
        "mixed": MIXED,
        "pangrams": pangram_lines(),
    }
