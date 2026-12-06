#!/usr/bin/env python3
"""Build the Persian handwriting dataset with up to 1,100 prompts.

Python 3.12.12, regex==2025.11.3. No ML dependencies.
    python -m pip install regex==2025.11.3
    python generate_dataset.py --output-dir .
    python generate_dataset.py --test
By default, downloads and verifies three pinned public inputs. For offline
runs, put the unmodified inputs named in SOURCES in --input-dir (default
.farsi_inputs next to this script). --weights accepts a JSON object of numeric
overrides. The production size is 1,100 and the production seed is 7162026.
The primary filename is retained for application compatibility. All output indices are zero-based
logical Unicode code-point indices, except collection IDs which start at 1.
"""
import argparse
import hashlib
import heapq
import itertools
import json
import math
import random
import re
import statistics
import sys
import unicodedata as ud
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen

import regex

DEFAULT_SIZE = 1100
MINIMUM_SIZE = 1000
SEED = 7162026
FREQUENCY_RANK_LIMIT = 14000
STANDARD = "ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
SUPPLEMENTARY = "آءأإؤئٕٔٓۀً"
HAMZEH = "ءأإؤئٕٔ"
LETTERS = STANDARD + "آءأؤئ"
ZWNJ = "\u200c"
ALLOWED = frozenset(LETTERS + "ً" + ZWNJ)
ORTHOGRAPHY = "https://www.parsianjoman.org/wp-content/uploads/2015/12/Writing-Persian.pdf"
UCD = "https://www.unicode.org/Public/17.0.0/ucd/extracted/DerivedJoiningType.txt"
SOURCES = {
    "joining.txt": (UCD, "f39ebe974825d6736aee15582250307aa532b2cfab3caf3f86bd23fddc9c5c4d"),
    "persian.dic": (
        "https://raw.githubusercontent.com/wooorm/dictionaries/f2eb4def89619b2ebc260fe6cf42a9df2270bf9f/dictionaries/fa/index.dic",
        "314f31e059994f26e8016c834b14dfd10f74834b3f623a6040265b8f2a9dddab",
    ),
    "persian_frequency.txt": (
        "https://raw.githubusercontent.com/hermitdave/FrequencyWords/bd9e23103f0a7f89b4c604ecf8638e6f62ee0211/content/2018/fa/fa_50k.txt",
        "96ea178f77022cdb2d358feb75a4fc474754daa224a4beba296ad777a514bdf7",
    ),
}
WARMUP = ("کتاب", "دست", "گل", "نان", "پدر", "ماه")
REQUIRED_CATEGORIES = ("glyph", "supplementary_glyph", "character", "supplementary")
CHECKPOINTS = (25, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)
JOIN_TYPES = dict(D="dual_joining", R="right_joining", L="left_joining",
                  U="non_joining", T="transparent", C="join_causing")
THEORETICAL = {
    "D": ("isolated", "initial", "medial", "final"), "R": ("isolated", "final"),
    "L": ("isolated", "initial"), "U": ("isolated",), "C": (), "T": (),
}
FORMS = {(False, False): "isolated", (False, True): "initial",
         (True, False): "final", (True, True): "medial"}
WEIGHTS = dict(
    character=5, supplementary=15, glyph=15, supplementary_glyph=26,
    neighbor=1.0, supplementary_environment=3, mark_environment=4, zwnj=3.2,
    connected=2.0, disconnected=1.6, contextual_pair=0.85, triplet=0.16,
    contextual_triplet=0.13, connected_triplet=0.5, connected_four=0.14,
    supplementary_triplet=0.6, ligature=6, ligature_context=2.4, complex=0.75,
    geometry=0.8, dots=0.85, component_layout=0.55, position=0.3,
    component_length=0.85, shortest=5.0, anchor=1.8, contrast=0.52,
    contrast_carrier=4.8, contrast_body=0.8,
    shared_context=0.35, shared_text=0.25, prefix=0.18, suffix=0.18,
    familiarity=2.6, writing_cost=0.33,
)
# Marginal rewards by distinct word count. Repeated tokens inside a word
# contribute to occurrence reporting and do not increase selection utility.
GLYPH_REWARDS = (6,) + (1,) * 9 + (0.24,) * 10 + (0.08,) * 20
SUP_REWARDS = (7,) + (1,) * 9 + (0.30,) * 10 + (0.12,) * 20
REWARDS = {
    "glyph": GLYPH_REWARDS, "supplementary_glyph": SUP_REWARDS,
    "connected": (2, 0.6, 0.32, 0.18, 0.10),
    "disconnected": (2, 0.55, 0.25, 0.12),
    "contextual_pair": (1, 0.18), "ligature": (3, 1, 0.8, 0.6, 0.4, 0.3, 0.2, 0.1),
    "supplementary": (5,) + (0.4,) * 9 + (0.1,) * 10,
    "contrast": (1, 1, 0.22, 0.1), "contrast_carrier": (1, 1),
    "contrast_body": (1, 1), "shared_context": (1, 1, 0.24),
    "shared_text": (1, 1, 0.2), "prefix": (1, 1, 0.2), "suffix": (1, 1, 0.2),
    "character": (8,), "zwnj": (1, 0.45, 0.2), "shortest": (2, 0.25, 0.1),
    "anchor": (1, 0.35, 0.12),
}
# A conservative list for punctuation-like hamzeh spellings, overt tanwin,
# and ZWNJ compounds or inflections. Ordinary letters and آ otherwise use
# the dictionary-and-corpus path. Entries here receive explicit lexical review.
REVIEWED = """
آب آش آتش آفتاب آسمان آواز آرامش آغاز آینده آموزش آگاهی آزادی آفرینش آینه آشنایی
آشپزخانه درآمد برآمدن قرآن دانش‌آموز فرایند می‌رود خانه‌دار کتاب‌ها بهره‌برداری مسئولیت‌پذیر علی‌رغم همین‌طور
مسئول مسئولیت مسئولانه مسئولان مسئله مسائل سائل سؤال سؤالات مؤسسه مؤسسات مؤثر مؤلف
مؤمن مؤدب مؤید رؤیا رؤیت رؤسا مؤذن مؤاخذه مؤانست مؤتلفه مؤخّر مؤنث مؤلفه مؤسس تأثیر
تأثیرگذار تأکید تأسیس تألیف تأمین تأخیر تأیید تأمل تأهل تأسیسات تأمین‌کننده تأثیرپذیر متأثر
متأسف تأسف تأثر تأدیب تأویل تأخیرپذیر متأهل مستأجر مستأصل استیصال مأمور مأموریت مأخذ
مأمن مأیوس مأوا مأکول مألوف مأنوس مأمول رأی رأی‌گیری رأی‌دهنده رأس شأن توأم توأمان
قرائت قرائت‌خانه برائت جرئت هیئت هیئت‌مدیره رئوس رئیس رئیسه ریاست رئالیسم رئالیست
جزئیات جزئی جزء شیء سوء سوءتفاهم سوءاستفاده سوءتغذیه سوءظن سوءپیشینه منشأ مبدأ خلأ ملأ
ملجأ لؤلؤ تلألؤ متلألئ منشأشناسی مبدأشناسی مطمئن اطمینان ائتلاف زائده زائد ضایع
ضایعات ذائقه ذائقه‌شناسی عائله عائله‌مند قائل قائل‌شدن زائر زائران زیارت نائل
وائل تئاتر تئاتری نئون نئونی لئیم دنائت بائره یائسه یائسگی ایدئال ایدئالیسم
ایدئولوژی ایدئولوژیک سوئیت مسئولیت‌ناپذیر مسئله‌دار مسئله‌محور مسئله‌گشا
سؤال‌برانگیز سؤالم مؤدبانه مؤمنانه مؤلفان مؤثرتر تأییدیه تأییدشده تأکیدی
شأنیت شئون شیئی اشیاء اجزاء جزئی‌نگری مطمئناً متأسفانه استثنائاً جزئاً ابتدائاً
حتماً لطفاً واقعاً معمولاً تقریباً قطعاً مثلاً اصلاً اتفاقاً کاملاً عمداً حقیقتاً
موقتاً شخصاً شرعاً قانوناً ظاهراً باطناً رسماً عملاً کلاً فعلاً اخیراً اساساً غالباً
خصوصاً عموماً قبلاً بعداً ضمناً الزاماً احتمالاً یقیناً منحصراً انحصاراً صرفاً
اصطلاحاً عرفاً عقلاً منطقاً طبیعتاً نسبتاً تدریجاً سابقاً مستقیماً تلویحاً صریحاً
به‌تدریج بی‌صدا بی‌حوصله بی‌انصاف بی‌فایده بی‌پایان بی‌نظیر بی‌خانمان بی‌طرف
به‌هم‌ریختگی کتاب‌خوان کتاب‌فروشی کتاب‌خانه خانه‌نشین خانه‌نشینی هم‌نشین هم‌کلاسی
هم‌خانه هم‌زمان هم‌صدا هم‌قدم هم‌سو هم‌دست هم‌نشینی هم‌فکر هم‌نام هم‌دل کم‌حرف
کم‌کم کم‌خون کم‌رنگ نیم‌رخ نیم‌کره نیم‌ساعت نیم‌روز خوش‌حال خوش‌اخلاق خوش‌مزه
خوش‌نویس خوش‌نویسی خوش‌لباس خوش‌صدا خوش‌آهنگ دست‌نویس دست‌بند دست‌کم دست‌ساز
آب‌میوه آب‌وهوا آب‌انبار آب‌نبات راه‌آهن راه‌حل راه‌رو راه‌پله راه‌اندازی
گفت‌وگو جست‌وجو شست‌وشو رفت‌وآمد دادوستد زدوخورد خریدوفروش بازگشت پیش‌بینی
پیش‌نویس پیش‌آمد پیش‌دستی پیش‌پرداخت پس‌زمینه دانش‌نامه دانش‌پژوه دانش‌بنیان
روان‌شناسی جامعه‌شناسی زبان‌شناسی زیست‌شناسی زمین‌شناسی جانورشناسی خودآگاه
خودآموز خودآرایی خودآزمایی تلفن‌همراه چشم‌انداز چشم‌پوشی بهره‌مند پشت‌بام پشت‌صحنه
پیام‌رسان پیام‌رسانی خون‌گرم گرم‌خانه گرم‌کردن برق‌گرفتگی سرماخوردگی هواپیما
صبحانه‌خوری شیرینی‌پزی شیرینی‌فروشی گره‌خوردگی شن‌زار گل‌فروش گل‌خانه گل‌برگ
سنگ‌فرش سنگ‌نوشته نورپردازی نورافشانی نام‌نویسی دسته‌بندی گروه‌بندی شماره‌گذاری
نقطه‌گذاری نشانه‌گذاری ارزش‌گذاری واژه‌نامه واژه‌سازی بین‌المللی فوق‌العاده
بالأخره ملآن لآلی لآلئ بالاتر بالاخره لااقل لاأقل الآن الان لأجل
قرآن‌خوان قرآن‌پژوه آژیر ژرف ژرفا ژله ژلاتین مژه پژواک پژمرده پژمردن کژ کژدم
کژفهمی دژ دژبان اژدها اژدرافکن گاراژ مونتاژ ماساژ پانسمان کبریت قژقژ مژگان
ظل ظلم ظلمات مظلوم مظلومیت ظرافت ظریف نظیف ظاهر ظاهری ظهور منتظر انتظار حفظ
حافظه محافظ محفظه ملاحظه لحظه غلیظ لفظ واعظ وعظ حافظان محظوظ منظره ناظم نظارت
ظرف ظرفیت ظرف‌شویی هذیان جذاب جذابیت جذب مجذوب جذبه گذر گذرا گذرگاه گذار
گذارگاه گذشت گذاشتن گذشتن گذاشت پذیرفتن پذیرش پذیرایی پذیرنده پذیرا نفوذ منفذ نافذ
لذت لذت‌بخش بذل بذر عذر معذرت معذور مذاکره مذکر مذکور تذکر تذکره تذکره‌نویسی
ذره ذرات ذاتی ذائقه ذکاوت آذرخش آذرخش‌گون کاغذ کاغذبازی کاغذی کاغذفروش
مثل مثلث ممثل تمثیل امثال مثال تمثال تتمه اثاث اثاثیه وارث وراث وراثت میراث
تراث باعث بعث انبعاث برانگیختن بعثت ثابت ثبات ثبوت اثبات مثبت مثمر ثمربخش ثمر
ثمره ثروت ثروتمند ثروت‌اندوز کثیر تکثیر کثرت اکثریت اکثر کثیف کثافت غیاث استغاثه
مبعوث موروث موروثی مؤثر تأثیر ثانی ثانوی ثانیه ثلث ثلثی ثنایی نثر نثری نثار
ثواب ثوابکار موثق وثوق وثیقه میثاق استثنا استثنایی مستثنا حیث حیثیت مکث لبث
مکث‌کردن فیلم‌ها چترها خانه‌ها نقشه‌ها سایه‌ها گربه‌ها تازه‌تر ساده‌تر ساده‌ترین
روشن‌تر روشن‌ترین می‌نویسد می‌نویسم می‌خواند می‌خوانم می‌بینم می‌بیند می‌خواهد
می‌سازد می‌گوید می‌ماند می‌دانم می‌داند می‌دود می‌روم می‌روند می‌دانند نمی‌دانم
نمی‌خواهد نمی‌رود نمی‌توانم می‌توانم می‌توانند می‌شود می‌شد می‌گذرد می‌گذارد
می‌پذیرد می‌پرسد می‌چرخد می‌خندد می‌لرزد می‌درخشد می‌افزاید می‌آید می‌آورم
دیده‌ام دیده‌ای دیده‌اند گفته‌ام گفته‌اند آمده‌اند آمده‌ام نوشته‌ام نوشته‌اند بوده‌ام
بهانه‌گیر خانه‌ای نامه‌ای بسته‌ای قطره‌ای لحظه‌ای پاره‌ای نقطه‌ای شیوه‌ای دوره‌ای
الآن مآل مآلاً مآخذ مآب مال آفت افت آجر اجر آمر امر ملا رأفت
حفظ‌شده غلیظ‌تر لفظ‌ها لحاظ‌شده حفاظ‌دار بحث‌برانگیز ارث‌بری ارث‌بر میراث‌دار میراث‌ها وارث‌ها حادث
مثلث‌ها مکث‌ها هفتگی شنبه آب‌پاش رقصنده جابه‌جایی
 دأب رأی‌دهی سوءهاضمه سوءرفتار سوءجذب سوءمدیریت
رؤیایی رؤیاپردازی رؤیابافی رؤیابین ایشان کتاب دست گل نان پدر ماه بار پار مار سر شر شاد یاد باد
محفوظ ملحوظ ملفوظ بی‌حفاظ حفاظ‌ها حفاظ‌کشی محافظت‌شده محفوظ‌تر عیظ تلخیص انقباض منقبض
قابض مقبض تناقض متناقض فیض فیض‌بخش حیض بغض نقض قبض صرفه‌جویی
مغ صمغ تیغ‌دار بی‌تیغ بی‌دریغ جیغ‌کش تیغ‌ها
کاپ چاپ‌خانه چاپ‌گر چاپ‌پذیر چاپ‌ها سوپ‌ها سوپ‌خوری
هیچ‌کس هیچ‌چیز هیچ‌کدام هیچ‌گاه هیچ‌وقت گچ‌بری گچ‌کاری گچ‌بر مچ‌بند مچ‌گیری
پیچ‌گوشتی پیچ‌خوردگی پوچ‌گرایی پوچ‌انگاری کوچ‌نشین قارچ‌شناسی قارچ‌ها کوچ قاچ
پی‌درپی قرائت قرائت‌پذیر اظهارکردن حتماً واقعاً بی‌هوش گم‌شده غلط‌گیر لباس‌شویی امپراتور
ذره‌بین زغال زغال‌سنگ دعوت‌نامه صورت‌حساب بیت‌المال روان‌پزشک قبضه
غلتک بهره‌وری سازوکار فرسایش ژرف‌نگری پویش شگفت‌انگیز زیست‌بوم ژن ژنتیک فراگیر
"""
# Exclusions from the first-pass review and lexical policy. Proper-name
# homographs are retained only when the ordinary meaning is familiar.
EXCLUDED = """
مؤخّر وائل بائره قائل‌شدن تأخیرپذیر مؤخّر غیاث محظوظ لبث تراث ملآن لآلی لآلئ
بالأخره لاأقل لأجل الان منشأشناسی مبدأشناسی گذارگاه آذرخش‌گون مکث‌کردن
تلفن‌همراه کتاب‌خانه راه‌رو خوش‌حال خوش‌مزه گل‌خانه دست‌بند ذائقه‌شناسی عیظ اظهارکردن قرائت‌پذیر
شأنه شئونات اجزاء تاحدودی بخاطر بخوبی بنظر بدنبال بخصوص بطور بطریق برروی
درحال درمورد درصورت هیچوقت هیچکس هیچکدام همهچیز همه‌چیز بلافاصله‌ای بوسیله
محمد علی حسن حسین احمد رضا مهدی امیرحسین تهران ایران ایرانی عراق افغانستان افغانی
ترکیه روسیه آمریکا امریکا چین ژاپن آلمان فرانسه انگلیس لندن پاریس اروپا آسیا هند پاکستان
مشهد اصفهان تبریز شیراز کرمان کرمانشاه کردستان خراسان یزد رشت مازندران سمنان اهواز
اراک قزوین زنجان سنندج ارومیه خوزستان همدان هرمزگان کویت قطر عمان سوئد نروژ
اسرائیل اسراییل فلسطین سوریه لبنان فلسطینی سعودی عربستان افغانستانی افریقا آفریقا
فرانسوی ژاپنی پاکستانی آلمانی آمریکایی ترکی عربی چینی هندی بریتانیا انگلستان
فاطمه زهرا زینب مریم سارا ساره نرگس‌خانم ابراهیم اسماعیل اسحاق یوسف یونس
ابوالفضل جمشید کیانوش بیژن اردشیر کوروش داریوش آریا آریایی سام سیاوش سهراب
رستم گشتاسب فردوسی مولوی سعدی حافظ‌شیرازی نیما سپهری فروغ‌فرخزاد
اینستاگرام گوگل یوتیوب واتساپ فیسبوک توییتر ویندوز اندروید آیفون تلگرام اسکایپ
آنلاینشون واسه واسش نمیخوام نمیدونم میخوام میدونم میشه میتونم نمیشه میگه میکنم
اون اینا اونا همینجا اینجاها اونجا اونم اونو اونی چیه کیه چطوره کجاست مگه دیگه یه
قرآن لندن‌نشین
فلیپ هاوکینز گنجی رینولدز کیج بتسی آتلانتیک وایکینگ فرانکشتاین آنجل جنیس
نلسون داوینچی میشیگان میچل کلمبیا گلن مکزیک جف بروس واشنگتن کلارک ریچارد جیمز
رجب مارس راس ان ست بش بریم برم تریپ مل منتظره بلیط درحقیقت زیرنظر علیاحضرت
میلیونها امپراطور آنفولانزا بیسکوییت ضعیفه جناب‌عالی سکس خودبخود
بنجامین الیزابت اندرو دیوید مایکل مایک جک جانسون دنیل آلن لوئیس لویی هری رابرت دن
ویلیام توماس استیو استیون دنی چارلی جیمی کنعان کانادا برلین مادرید بارسلونا ایتالیا
سیاتل شیکاگو آمستردام هلند استرالیا نیوزیلند هنگ‌کنگ سنگاپور اندونزی مالزی فیلیپین
افغان یمنی مراکش مصر تونس الجزایر لیبی سودان غنا آفریقایی باربارا سوزان سوزی ماریا
بانکوک جنکینز هاوکینگ ریچاردز نیکلاس منچستر ممفیس کمبریج ژاک ریچموند پراگ بلژیک میگل
هافمن چونگ زوریخ گیتس بغداد مصطفی سیندرلا واشینگتن پنسیلوانیا آیزاک طهماسبی مارچ لهستان
گیبسون همیلتون هولمز آکسفورد بهشتی شکسپیر داگلاس المپیک گیلبرت اسپنسر منهتن سیمپسون
سپتامبر لینکلن تگزاس جوزف اسپارتاکوس وینسنت فیلیپ جرج جورج استیفن آنجلس کریسمس ری
منتظری القاعده مکزیکو آلکس الکس آنجلا جکسون مارک پت رن ین پن یک برن تون
فیلیپس فرانسیسکو جسیکا مکس روس یحتمل متاهل تاسف اسکینر جفرسون هلمز چونکه اعلیحضرت جفری آلبرت شلدون شرلوک امرسون ویلسن مدیسون
اریک اریکا کریستوفر کریستین کریستینا کریستال‌برند جنیفر لیزا الیوت آرتور ادوارد
اسکات آدام آلن‌برند آدامز ریچاردسون فورد رابین مارتین نیک مکسول کلارنس آنتونی
تونی دانکن نورمن جرمی ژانویه فوریه اکتبر دسامبر نوامبر آگوست اوت ژوئن ژوئیه
آوریل ژان‌پل کارولینا کارول پولند منچستر‌یونایتد بارسلون بنگلادش سریلانکا نپال
علیرغم همینطور علیرضا فیلادلفیا فیلادلفی نیس نیسن لیام آنتونیو دیگو سباستین
لوکاس مارکو پابلو پدرو کارلوس ریکاردو دیانا مارگارت فرانک فرانکی استن تایلر
هیو گراهام هاروی هاوارد جردن جونز راسل رابرتز تامس دیویس براون گرین میلر
ویلر بیلی جفری پاتریک مارتا فرانسوا رومئو ژولیت آندره آندری ناتالی
سیسیل سوزانا امیلی کاترین کاترینا لورن لورنس آلفرد پیتر جفرسون
پیت پیتربرگ پترزبورگ کیپ‌تاون هوستون سانفرانسیسکو سان‌فرانسیسکو سن‌دیگو
سانتیاگو بلفاست لنینگراد تل‌آویو رام‌الله دمشق قاهره دوبی دبی ابوظبی دوبروونیک
بهرحال آف وینستون تانگ تایمز رون میشل هیتلر سزار هلن لوک کلاوس مت سنجی خانمها
راجر جرج‌ کلینت ری براد برت برنت برندا برندن برندون جیمی‌ سمی سم سامی جیمی
توبی دیو جیمی‌کارتر فرانسیس فرانسیسکا فرانس کایل کایلن ریچل راس رایان رایان‌
ششم هفتم هشتم نهم دهم یازدهم دوازدهم بیستم نخست‌وزیران
هاپکینز هریسون همیلتن واتسون ویلسون موریسون هندرسون رابینسون پیترسون اندرسون
رابرتسون نیکلسون تامپسون تامسون جانستون سامسون الیس الیز الیسا هانس نیکول
استنلی مارشال الکساندر ناپلئون کلینتون واشینگتن روزولت چرچیل کارتر کندی نیوتن
بیرمنگام لیورپول ادینبورگ مارسی لیون منهتن بروکلین برانکس ونکوور هامبورگ مونیخ
پراگ بوداپست ورشو بلگراد بخارست دوبلین لیسبون بوئنوس ریو ریوژانیرو هاوانا آلاسکا
والاحضرت تروریستها برعهده لباسشویی مطمئنم متاسف رای نوکیا سونی سامسونگ
لورا آلیس نانسی دایانا دیانا کلر کلارا ایزابل اِما اماسون هانا الا ایرلند اسکاتلند
ولز مسکو کی‌یف صربستان کرواسی پرتغال اسپانیا کالیفرنیا فلوریدا میامی اورلاندو بوستون
ساکرامنتو لس‌آنجلس بالتیمور دیترویت دنور نوادا ویرجینیا کانزاس کنتاکی آتلانتا
سنه مکه مدینه واتیکان اورشلیم بیت‌المقدس هرات کابل تاجیکستان ترکمنستان آذربایجان
دانمارک فنلاند ایسلند مجارستان رومانی بلغارستان یونان آتن سوئیس سوییس استکهلم
نیویورک قزل ژان ژول لس‌آنجلس لوس‌آنجلس اسکار هالیوود مونترال تورنتو نامیبیا
آبجی آبجیم آخ آهان آی اوخ کنن نده بتمرگ کسخل دیوث جنتلمن لن پوپ جی ون
ذغال لشگر امپراطوری مونث بمحض بطرف بصورت عشق‌بازی عشقبازی بیخودی هیچگونه
فک کنم یهجورایی جستجوگر جستجوگری جستجو شستشو زندگیش غیرطبیعی غیرمنتظره غیرنظامی
آدمکش دعوتنامه صورتحساب روانپزشک میلیمتری گلدون مثبتی مخفیگاه مقبل مقصره فتوشاپ
آمریکاش اونارو آنارو همش تنهاش یجور بیشترش اینجوری هرجوری اونجوری گناهکاره انگلیسی
ترکیه‌ای روسیه‌ای ایرانیان عراقی اروپایی آسیایی اسرائیلی اسماعیلی علی‌اکبر علی‌رضا
دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده
نوزده بیست سی چهل پنجاه شصت هفتاد هشتاد نود صد دویست سیصد چهارصد پانصد ششصد هزار
هزاران میلیون میلیارد رئیسه مؤتلفه قرائت‌خانه ریال قسمت‌بندی
دیگرو چیزیه چندتا یکم اگه برام براش برات بهم بهش بهت میرم نکنه میاد میام
"""

def normalize(word):
    # NFC first preserves precomposed ئ when the input uses decomposed Arabic
    # yeh + hamza. Normalize ordinary keyboard kaf/yeh only after composition.
    return ud.normalize("NFC", ud.normalize("NFC", word).translate(str.maketrans("كي", "کی")))


def source_bytes(input_dir, filename):
    url, digest = SOURCES[filename]
    path = input_dir / filename
    if not path.exists():
        with urlopen(url, timeout=45) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected SHA-256 from {url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected SHA-256 in {path}")
    return data.decode("utf-8")


def load_joining(text):
    joining = {}
    for line in text.splitlines():
        data = line.split("#", 1)[0].strip()
        if not data:
            continue
        interval, kind = map(str.strip, data.split(";"))
        endpoints = interval.split("..")
        for number in range(int(endpoints[0], 16), int(endpoints[-1], 16) + 1):
            joining[chr(number)] = kind
    return joining


def codepoint(char):
    return f"U+{ord(char):04X}"


def legal_word(word):
    if not word or not set(word) <= ALLOWED:
        return False
    return bool(re.fullmatch(f"[{LETTERS}]+(?:{ZWNJ}[{LETTERS}]+)*(?<=ا)ً|"
                             f"[{LETTERS}]+(?:{ZWNJ}[{LETTERS}]+)*", word))


def load_candidates(dictionary_text, frequency_text):
    entries = dictionary_text.splitlines()
    dictionary = {normalize(line.split("/", 1)[0].split("\t", 1)[0]) for line in entries[1:] if line}
    frequency = Counter()
    raw_frequency = frequency_text.splitlines()
    for line in raw_frequency:
        word, count = line.rsplit(maxsplit=1)
        frequency[normalize(word)] += int(count)
    ranked = sorted(frequency, key=lambda word: (-frequency[word], word))
    reviewed = set(REVIEWED.split()) - set(EXCLUDED.split())
    excluded = set(EXCLUDED.split())
    preferred_breaks = {word.replace(ZWNJ, "") for word in reviewed if ZWNJ in word}
    preferred_marks = {word.replace("ً", "") for word in reviewed if "ً" in word}
    preferred_variants = {
        "آئین": "آیین", "آئینه": "آینه", "آئینی": "آیینی", "آئیننامه": "آیین‌نامه",
        "مسأله": "مسئله", "مساله": "مسئله", "مسول": "مسئول", "مسوول": "مسئول",
        "موثر": "مؤثر", "مولف": "مؤلف", "موسسه": "مؤسسه", "تاثیر": "تأثیر",
        "تاکید": "تأکید", "تاسیس": "تأسیس", "تامین": "تأمین", "تایید": "تأیید",
        "تالیف": "تألیف", "تاخیر": "تأخیر", "مامور": "مأمور", "هیات": "هیئت",
        "جرأت": "جرئت", "جرات": "جرئت", "سوال": "سؤال", "رییس": "رئیس",
        "رویا": "رؤیا", "روسا": "رؤسا", "قران": "قرآن", "فرآیند": "فرایند",
        "شیئ": "شیء", "خلا": "خلأ", "منشا": "منشأ", "مبدا": "مبدأ", "الان": "الآن",
        "اشیا": "اشیاء", "ذغال": "زغال", "راس": "رأس", "توام": "توأم",
        "شان": "شأن", "متاسف": "متأسف", "متاهل": "متأهل", "تاسف": "تأسف", "رای": "رأی", "تلألو": "تلألؤ",
    }
    preferred_variants = {old: new for old, new in preferred_variants.items() if old != new}
    candidates = {}
    for word in sorted(set(ranked[:FREQUENCY_RANK_LIMIT]) | reviewed):
        if not legal_word(word) or word in excluded:
            continue
        if word not in reviewed and (word not in dictionary or
                any(char in "ءأؤئً" + ZWNJ for char in word) or
                word in preferred_variants or word in preferred_breaks or word in preferred_marks):
            continue
        length = sum(char in LETTERS for char in word)
        if not 2 <= length <= (13 if word in reviewed else 10):
            continue
        candidates[word] = dict(
            lilak_dictionary=word in dictionary,
            orthography_review_list=word in reviewed,
            corpus_exact_normalized_count=frequency[word],
            corpus_frequency_proxy=frequency[word],
        )
    # Familiarity for reviewed spellings with an unambiguous keyboard or
    # orthographic alias. Keep actual exact spelling counts independently.
    aliases = defaultdict(set)
    for old, new in preferred_variants.items():
        aliases[new].add(old)
    for word in candidates:
        spellings = {word, word.replace(ZWNJ, "").replace("ً", "")} | aliases[word]
        candidates[word]["corpus_frequency_proxy"] = sum(frequency[alias] for alias in spellings)
    return candidates, dict(dictionary_raw_entries=len(entries) - 1,
                            frequency_raw_entries=len(raw_frequency),
                            dictionary_normalized_unique=len(dictionary),
                            corpus_normalized_unique=len(frequency),
                            corpus_rank_window=min(len(ranked), FREQUENCY_RANK_LIMIT),
                            review_list_unique=len(reviewed),
                            candidate_union_before_filters=len(set(ranked[:FREQUENCY_RANK_LIMIT]) | reviewed),
                            filtered_candidates=len(candidates),
                            filtered_lilak=sum(row["lilak_dictionary"] for row in candidates.values()),
                            filtered_corpus_exact=sum(bool(row["corpus_exact_normalized_count"])
                                                      for row in candidates.values()),
                            filtered_review_list=sum(row["orthography_review_list"]
                                                     for row in candidates.values()))


def analyze_characters(word, joining):
    kinds = [joining.get(char, "U") for char in word]
    relevant = [i for i, kind in enumerate(kinds) if kind != "T"]
    edges = {(left, right) for left, right in itertools.pairwise(relevant)
             if kinds[left] in "DLC" and kinds[right] in "DRC"}
    previous = {right: left for left, right in itertools.pairwise(relevant)}
    following = dict(itertools.pairwise(relevant))
    rows = []
    components = []
    base_indices = []
    for index, (char, kind) in enumerate(zip(word, kinds)):
        role = ("combining_mark" if ud.category(char).startswith("M") else
                "control" if ud.category(char) == "Cf" else "base")
        before = (previous.get(index), index) in edges
        after = (index, following.get(index)) in edges
        row = dict(index=index, character=char, code_point=codepoint(char), unicode_name=ud.name(char),
                   joining_type=JOIN_TYPES[kind], role=role, joins_previous=before,
                   joins_next=after, previous_relevant_index=previous.get(index),
                   next_relevant_index=following.get(index), contextual_form=None,
                   component=None, position_in_component=None, mark_carrier_index=None)
        if role == "base":
            if kind not in "CT":
                row["contextual_form"] = FORMS[before, after]
            if not base_indices or (base_indices[-1], index) not in edges:
                components.append([])
            row["component"] = len(components) - 1
            row["position_in_component"] = len(components[-1])
            components[-1].append(index)
            base_indices.append(index)
        elif role == "combining_mark" and base_indices:
            carrier = base_indices[-1]
            row["mark_carrier_index"] = carrier
            row["component"] = rows[carrier]["component"]
            row["position_in_component"] = rows[carrier]["position_in_component"]
        rows.append(row)
    return rows, components, base_indices


TOOTH = "بپتثنئیسش"
ASCENDER = "اآأإدلظطکگ"
BOWL = "جچحخعغصضفقسنشقی"
LOOP = "مهوؤفقطعغ"
CURVED = "درذزژوؤجچحخعغصضقنهیم"
BODY_CLASSES = ("بپتثنیئ", "جچحخ", "دذ", "رزژ", "سش", "صض",
                "طظ", "عغ", "فق", "کگ", "وؤ", "اآأإ")
CARRIER = {"أ": "ا", "إ": "ا", "ئ": "ی", "ؤ": "و", "آ": "ا"}
DOTS_ABOVE = {**dict.fromkeys("نفخذزضظغ", 1), **dict.fromkeys("تق", 2),
              **dict.fromkeys("ثشژ", 3)}
DOTS_BELOW = {**dict.fromkeys("بج", 1), **dict.fromkeys("پچ", 3)}


def glyph(row):
    return row["character"], row["contextual_form"]


def dot_signature(char, form):
    return (DOTS_ABOVE.get(char, 0), 2 if char == "ی" and form in ("initial", "medial")
            else DOTS_BELOW.get(char, 0))


def geometric_shape(char, form):
    return tuple(label for label, chars in (
        ("ascender_or_tall_body", ASCENDER), ("bowl_or_descender_candidate", BOWL),
        ("loop_candidate", LOOP), ("curved_body_candidate", CURVED),
        ("tooth_candidate", TOOTH), ("vertical_stem_candidate", "اآأإلطظکگ"),
        ("horizontal_body_candidate", "بپتثسشصضکگ"), ("hamzeh", HAMZEH),
        ("madda", "آ"), ("stroke_above_body", "گ"),
    ) if char in chars and (label != "tooth_candidate" or
                            char in "سش" or form in ("initial", "medial")))


def position(index, size):
    return "single" if size == 1 else "start" if index == 0 else "end" if index == size - 1 else "inside"


def classify_word(word, joining):
    rows, components, indices = analyze_characters(word, joining)
    bases = [rows[i] for i in indices]
    chars = tuple(row["character"] for row in bases)
    states = tuple(glyph(row) for row in bases)
    breaks = [index for index, char in enumerate(word) if char == ZWNJ]
    features = defaultdict(list)

    features["character"].extend(char for char in word if char in STANDARD)
    features["supplementary"].extend(char for char in word if char in SUPPLEMENTARY)
    features["component_layout"].append(tuple(map(len, components)))
    feature_rows = []
    pairs = []
    marks = []
    for rank, row in enumerate(bases):
        char, form = states[rank]
        prev = states[rank - 1] if rank else None
        following = states[rank + 1] if rank + 1 < len(bases) else None
        size = len(components[row["component"]])
        prev_break = bool(rank and any(indices[rank - 1] < i < indices[rank] for i in breaks))
        next_break = bool(rank + 1 < len(bases) and
                          any(indices[rank] < i < indices[rank + 1] for i in breaks))
        environment = (prev, following, prev_break, next_break)
        feature_rows.append(dict(index=row["index"], preceding_glyph=prev, following_glyph=following,
                                 preceding_zwnj=prev_break, following_zwnj=next_break,
                                 word_position=position(rank, len(bases)), component_length=size))
        features["glyph" if char in STANDARD else "supplementary_glyph"].append((char, form))
        features["neighbor"].append(((char, form), environment))
        features["component_length"].append(((char, form), size))
        features["position"].append(((char, form), position(rank, len(bases))))
        if size <= 3:
            features["anchor"].append(((char, form), size))
        shape = geometric_shape(char, form)
        dots = dot_signature(char, form)
        features["geometry"].extend((label, form) for label in shape)
        features["dots"].append((dots, form))
        if char in SUPPLEMENTARY:
            features["supplementary_environment"].append(
                (char, form, environment, position(rank, len(bases)), size,
                 tuple(dot_signature(*neighbor) if neighbor else None for neighbor in (prev, following))))
        if not following:
            continue
        next_row = bases[rank + 1]
        next_char, next_form = following
        connected = row["joins_next"] and row["component"] == next_row["component"]
        pair = (char, next_char)
        interruption = next_break and joining.get(char, "U") in "DLC" and joining.get(next_char, "U") in "DRC"
        relationship = "connected" if connected else "zwnj_blocked" if interruption else "natural_gap"
        signature = (states[rank], following, relationship)
        pairs.append(dict(letters=pair, glyphs=(states[rank], following), connected=connected,
                          relationship=relationship, crosses_zwnj=next_break,
                          indices=(row["index"], next_row["index"]),
                          positions_in_components=(row["position_in_component"],
                                                   next_row["position_in_component"])))
        features["adjacent"].append(pair)
        features["connected" if connected else "disconnected"].append(pair)
        features["contextual_pair"].append(signature)
        context_kind = "contextual_connected" if connected else "contextual_disconnected"
        features[context_kind].append(signature)
        if next_break:
            features["zwnj"].append((pair, interruption))
        if connected:
            if any(c in "عغمهنجچحخکگسشئ" for c in pair):
                features["complex"].append(("complex_body_transition", signature))
            if all(c in TOOTH for c in pair):
                features["complex"].append(("successive_teeth", signature))
            if all(sum(dot_signature(*s)) for s in (states[rank], following)) or any(c in HAMZEH for c in pair):
                features["complex"].append(("potential_dot_or_mark_interference", signature))
        if connected and char == "ل" and next_char in "اآأإ":
            features["ligature"].append(pair)
            features["ligature_context"].append((signature, prev,
                                                     states[rank + 2] if rank + 2 < len(bases) else None))
    for row in rows:
        if row["role"] == "combining_mark":
            carrier = row["mark_carrier_index"]
            environment = feature_rows[indices.index(carrier)]
            mark = (row["character"], glyph(rows[carrier]),
                    environment["preceding_glyph"], environment["following_glyph"],
                    environment["word_position"])
            features["mark_environment"].append(mark)
            marks.append(dict(index=row["index"], character=row["character"],
                              carrier_index=carrier, environment=mark))
    for start in range(len(bases) - 2):
        seq = chars[start:start+3]
        relationships = tuple(pair["relationship"] for pair in pairs[start:start+2])
        features["triplet"].append(seq)
        features["contextual_triplet"].append((states[start:start+3], relationships))
        if relationships == ("connected", "connected"):
            features["connected_triplet"].append(seq)
        if any(char in SUPPLEMENTARY for char in seq):
            features["supplementary_triplet"].append(seq)
    for component in components:
        sequence = tuple(glyph(rows[i]) for i in component)
        if len(component) >= 5:
            features["complex"].append(("long_connected_component", len(component)))
        for width in (2, 3, 4):
            for offset in range(len(sequence) - width + 1):
                part = sequence[offset:offset+width]
                features["shared_context"].append(part)
                features["shared_text"].append(tuple(char for char, _ in part))
                if width == 4:
                    features["connected_four"].append(tuple(char for char, _ in part))
    for width in (2, 3):
        if len(chars) > width:
            features["prefix"].append(chars[:width])
            features["suffix"].append(chars[-width:])
    complexity = (len(bases) + 0.42 * max(map(len, components)) + 0.24 * len(components)
                  + 0.28 * sum(sum(dot_signature(*state)) for state in states)
                  + 0.65 * sum(char in HAMZEH + "آً" for char in word)
                  + 0.19 * len(breaks))
    return dict(word=word, rows=rows, components=components, bases=bases, chars=chars, states=states,
                pairs=pairs, environments=feature_rows, marks=marks, breaks=breaks,
                complexity=round(complexity, 3), graphemes=len(regex.findall(r"\X", word)),
                features=dict(features))


def contrast_kind(left, right):
    if left == right:
        return "same_character"
    if CARRIER.get(left, left) == CARRIER.get(right, right):
        return "carrier_and_mark"
    if any(left in group and right in group for group in BODY_CLASSES):
        return "similar_body"
    return "substitution"


def add_groups(analyses):
    substitutions = defaultdict(list)
    insertions = defaultdict(list)
    by_bases = defaultdict(list)
    for word, analysis in analyses.items():
        chars = analysis["chars"]
        by_bases[chars].append(word)
        for i in range(len(chars)):
            substitutions[i, chars[:i] + chars[i+1:]].append(word)
            insertions[chars[:i] + chars[i+1:]].append((word, i))
    groups = {}
    seen_insertions = set()
    for (offset, context), words in sorted(substitutions.items()):
        if len({analyses[word]["chars"][offset] for word in words}) < 2:
            continue
        identifier = f"S:{offset}:{''.join(context)}"
        groups[identifier] = ("substitution", tuple(sorted(words)), offset)
    for chars in sorted(by_bases.keys() & insertions.keys()):
        for longer, offset in sorted(insertions[chars]):
            for shorter in by_bases[chars]:
                pair = shorter, longer
                if pair in seen_insertions:
                    continue
                seen_insertions.add(pair)
                identifier = f"I:{shorter}:{longer}"
                groups[identifier] = ("insertion", pair, offset)
    for identifier, (kind, words, offset) in groups.items():
        for word in words:
            analyses[word]["features"].setdefault("contrast", []).append(identifier)
        if kind != "substitution":
            continue
        for left, right in itertools.combinations(words, 2):
            one, two = analyses[left]["states"], analyses[right]["states"]
            label = contrast_kind(one[offset][0], two[offset][0])
            if label not in ("carrier_and_mark", "similar_body"):
                continue
            if one[:offset] + one[offset+1:] != two[:offset] + two[offset+1:]:
                continue
            category = "contrast_carrier" if label == "carrier_and_mark" else "contrast_body"
            for word in (left, right):
                analyses[word]["features"].setdefault(category, []).append((identifier, left, right))
    return groups


def evaluate_groups(groups, words, analyses, joining):
    selected = set(words)
    result = {}
    for identifier, (kind, words, offset) in groups.items():
        members = sorted(selected.intersection(words)) if kind == "substitution" else [
            word for word in words if word in selected]
        if len(members) < 2:
            continue
        comparisons = []
        for left, right in itertools.combinations(members, 2):
            first, second = analyses[left], analyses[right]
            one, two = first["states"], second["states"]
            if kind == "substitution":
                old, new = one[offset][0], two[offset][0]
                if old == new:
                    continue
                aligned = zip(one[:offset] + one[offset+1:], two[:offset] + two[offset+1:])
                label = contrast_kind(old, new)
                changed_join_type = joining.get(old, "U") != joining.get(new, "U")
                changes = [old, new]
            else:
                aligned = zip(one, two[:offset] + two[offset+1:])
                label = "insertion"
                changed_join_type = None
                changes = [two[offset][0]]
            matched = [a == b for a, b in aligned]
            comparisons.append(dict(words=(left, right), type=label, changed_letters=changes,
                                    changed_joining_type=changed_join_type,
                                    unchanged_letters=len(matched), stable_glyphs=sum(matched),
                                    stability=sum(matched) / len(matched)))
        if comparisons:
            result[identifier] = dict(kind=kind, offset_in_longer_or_both=offset,
                                      words=members, comparisons=comparisons)
    return result


def make_model(analyses, candidates, weights, shortest):
    by_word = {}
    parameters = {}
    bonuses = {}
    for word, analysis in analyses.items():
        observations = analysis["features"]
        observations["shortest"] = [key for key, size in observations["component_length"]
                                    if size == shortest[key]]
        features = []
        for category, keys in observations.items():
            if category not in weights or (not weights[category] and category not in REQUIRED_CATEGORIES):
                continue
            for key in sorted(set(keys), key=repr):
                feature = category, key
                if feature not in parameters:
                    parameters[feature] = tuple(weights[category] * value
                                                for value in REWARDS.get(category, (1,)))
                features.append(feature)
        by_word[word] = tuple(features)
        familiarity = min(1, math.log1p(candidates[word]["corpus_frequency_proxy"]) / 10)
        length_cost = analysis["complexity"] + abs(len(analysis["chars"]) - 5) * 0.3
        bonuses[word] = weights["familiarity"] * familiarity - weights["writing_cost"] * length_cost
    return by_word, parameters, bonuses


def marginal(feature, count, parameters):
    curve = parameters[feature]
    return curve[count] if count < len(curve) else 0.0


def gain(word, model, counts):
    by_word, parameters, bonuses = model
    return bonuses[word] + sum(marginal(feature, counts[feature], parameters)
                               for feature in by_word[word])


def greedy(words, model, analyses, essential, size):
    # Lazy priority queue is exact for non-increasing marginal rewards.
    # The seeding step explicitly covers every attainable glyph and allowed
    # observed character before filling the remaining fixed-size budget.
    by_word, _, _ = model
    counts = Counter()
    selected = [word for word in WARMUP if word in words]
    available = set(words) - set(selected)
    for word in selected:
        counts.update(by_word[word])
    essential.difference_update(counts)
    while essential:
        def seed_score(word):
            new = essential & set(by_word[word])
            return (len(new), sum(feature[0].startswith("supplementary") for feature in new),
                    gain(word, model, counts), -analyses[word]["complexity"], word)
        word = max(available, key=seed_score)
        new = essential & set(by_word[word])
        if not new:
            raise ValueError("Required character/glyph feature is unavailable in the score model")
        selected.append(word)
        available.remove(word)
        essential -= new
        counts.update(by_word[word])
    heap = [(-gain(word, model, counts), word, len(selected)) for word in available]
    heapq.heapify(heap)
    while len(selected) < size:
        _, word, iteration = heapq.heappop(heap)
        if iteration != len(selected):
            heapq.heappush(heap, (-gain(word, model, counts), word, len(selected)))
            continue
        selected.append(word)
        counts.update(by_word[word])
    return selected


def local_optimize(words, selected, model, protected):
    by_word, parameters, bonuses = model
    selected = set(selected)
    available = set(words) - selected
    counts = Counter(feature for word in selected for feature in by_word[word])
    swaps = 0
    # The neighborhood combines the 24 least costly removals
    # with the top 128 additions by current marginal value. Each
    # pass uses the actual combined delta and preserves all hard constraints.
    for _ in range(60):
        losses = sorted((bonuses[word] + sum(marginal(f, counts[f] - 1, parameters)
                                            for f in by_word[word]), word)
                        for word in selected if word not in WARMUP)[:24]
        additions = heapq.nlargest(128, ((gain(word, model, counts), word) for word in available))
        best = (1e-8, "", "")
        for loss, old in losses:
            last = {f for f in by_word[old] if f in protected and counts[f] == 1}
            count_delta = {f: marginal(f, counts[f] - 1, parameters) -
                           marginal(f, counts[f], parameters) for f in by_word[old]}
            for value, new in additions:
                new_features = by_word[new]
                if not last.issubset(new_features):
                    continue
                delta = value - loss + sum(count_delta.get(f, 0) for f in new_features)
                if (delta, old, new) > best:
                    best = delta, old, new
        _, old, new = best
        if not old:
            break
        selected.remove(old)
        selected.add(new)
        available.remove(new)
        available.add(old)
        counts.subtract(by_word[old])
        counts.update(by_word[new])
        swaps += 1
    return sorted(selected), swaps


def order_words(words, analyses, candidates):
    remaining = set(words)
    ordered = []
    seen = Counter()
    supplementary_seen = Counter()
    for word in WARMUP:
        if word in remaining:
            ordered.append(word)
            remaining.remove(word)
            seen.update(set(analyses[word]["states"]))
    all_states = {state for word in words for state in analyses[word]["states"]}
    unique_supplementary = {c for word in words for c in word if c in SUPPLEMENTARY}
    is_supplementary = {word: bool(set(word) & unique_supplementary) for word in words}
    total_supplementary = sum(is_supplementary.values())
    used_supplementary = sum(is_supplementary[word] for word in ordered)
    while remaining:
        step = len(ordered)
        preceding = ordered[-1] if ordered else ""
        def priority(word):
            data = analyses[word]
            states = set(data["states"])
            special = set(word) & unique_supplementary
            missing = sum(not seen[state] for state in states)
            rare = math.fsum(1 / (1 + seen[state]) for state in states)
            anchors = len(set(data["features"].get("anchor", ())))
            familiarity = math.log1p(candidates[word]["corpus_frequency_proxy"])
            similar = bool(preceding and (
                word[:3] == preceding[:3] or (word[-3:] == preceding[-3:] and len(word) > 3)))
            new_special = sum(not supplementary_seen[char] for char in special)
            spacing = 1.8 * max(-1, min(1, total_supplementary * (step + 1) / len(words) - used_supplementary))
            if special and preceding and is_supplementary[preceding]:
                spacing -= 2.7
            previous_difficult = preceding and analyses[preceding]["complexity"] >= 11
            consecutive_cost = 1.6 if previous_difficult and data["complexity"] >= 11 else 0
            short_start_cost = max(0, len(data["chars"]) - 5) * 2.5 if step < 25 else 0
            return ((8 if step >= 12 else 2) * missing + 2.0 * new_special +
                    (0.6 if len(seen) < len(all_states) else 0.21) * rare +
                    (0.22 if step < 100 else 0.06) * anchors + 0.17 * familiarity
                    - (0.75 if step < 12 else 0.14 if step < 45 else 0.055) * data["complexity"]
                    - similar * 2.1 + spacing * bool(special) - consecutive_cost - short_start_cost, word)
        eligible = remaining
        if step < 12:
            eligible = {word for word in remaining if len(analyses[word]["chars"]) <= 5
                        and candidates[word]["corpus_frequency_proxy"] >= 1000} or remaining
        word = max(eligible, key=priority)
        ordered.append(word)
        remaining.remove(word)
        seen.update(set(analyses[word]["states"]))
        special = set(word) & unique_supplementary
        if special:
            used_supplementary += 1
            supplementary_seen.update(special)
    return ordered


def simple_coverage(words, analyses, categories, rng, size):
    # Pure set coverage with seeded tie-breaking and seeded fill after saturation.
    priorities = list(words)
    rng.shuffle(priorities)
    index = {word: i for i, word in enumerate(priorities)}
    features = {word: {key for category in categories
                       for key in analyses[word]["features"].get(category, ())} for word in words}
    heap = [(-len(features[word]), index[word], word, 0) for word in words]
    heapq.heapify(heap)
    selected = []
    seen = set()
    while len(selected) < size:
        _, i, word, iteration = heapq.heappop(heap)
        if iteration != len(selected):
            heapq.heappush(heap, (-len(features[word] - seen), i, word, len(selected)))
            continue
        selected.append(word)
        seen.update(features[word])
    return selected


def aggregate(words, analyses):
    occurrences = defaultdict(Counter)
    distinct = defaultdict(Counter)
    for word in words:
        for category, keys in analyses[word]["features"].items():
            occurrences[category].update(keys)
            distinct[category].update(set(keys))
    return occurrences, distinct


def numeric_summary(values):
    values = list(values)
    if not values:
        return dict(minimum=None, median=None, maximum=None, mean=None)
    return dict(minimum=min(values), median=statistics.median(values), maximum=max(values),
                mean=round(statistics.mean(values), 6))


def coverage_count(selected, available):
    return dict(selected=len(selected), candidate=len(available),
                percent=round(len(selected) / len(available) * 100, 3) if available else None)


def objective(words, model, distinct):
    _, parameters, bonuses = model
    contributions = [sum(curve[:distinct[category][key]])
                     for (category, key), curve in parameters.items()]
    return round(math.fsum(contributions) + math.fsum(bonuses[word] for word in words), 6)


def repeated_ids(distinct, category):
    return {key for key, count in distinct[category].items() if count >= 2}


def overview(words, analyses, groups, joining, model, precomputed=None):
    _, counts = precomputed or aggregate(words, analyses)
    standard = counts["glyph"]
    supplemental = counts["supplementary_glyph"]
    group_data = evaluate_groups(groups, words, analyses, joining)
    lengths = [len(analyses[word]["chars"]) for word in words]
    spaces = counts["anchor"]
    return dict(
        word_count=len(words), standard_letters=len(counts["character"]),
        supplementary_characters=len(counts["supplementary"]),
        standard_glyphs=len(standard), supplementary_glyphs=len(supplemental),
        standard_glyph_minimum_words=min(standard.values(), default=0),
        standard_glyph_median_words=statistics.median(standard.values()) if standard else 0,
        standard_glyph_maximum_words=max(standard.values(), default=0),
        standard_glyphs_with_10_words=sum(count >= 10 for count in standard.values()),
        standard_glyphs_with_20_words=sum(count >= 20 for count in standard.values()),
        supplementary_glyph_median_words=statistics.median(supplemental.values()) if supplemental else 0,
        contextual_neighbor_environments=len(counts["neighbor"]),
        distinct_preceding_environments=len({(state, env[0], env[2]) for state, env in counts["neighbor"]}),
        distinct_following_environments=len({(state, env[1], env[3]) for state, env in counts["neighbor"]}),
        hamzeh_representations=sum(char in HAMZEH for char in counts["supplementary"]),
        hamzeh_word_counts={char: counts["supplementary"][char] for char in HAMZEH},
        hamzeh_words=sum(any(char in HAMZEH for char in word) for word in words),
        madda_words=counts["supplementary"]["آ"],
        combining_marks=len({key[0] for key in counts["mark_environment"]}),
        combining_mark_words=sum(bool(analyses[word]["marks"]) for word in words),
        mark_environments=len(counts["mark_environment"]),
        adjacent_pairs=len(counts["adjacent"]), connected_pairs=len(counts["connected"]),
        non_connecting_pairs=len(counts["disconnected"]), contextual_pairs=len(counts["contextual_pair"]),
        contextual_connected_pairs=len(counts["contextual_connected"]),
        contextual_non_connecting_pairs=len(counts["contextual_disconnected"]),
        triplets=len(counts["triplet"]), contextual_triplets=len(counts["contextual_triplet"]),
        continuously_connected_triplets=len(counts["connected_triplet"]),
        four_letter_connections=len(counts["connected_four"]),
        ligature_types=len(counts["ligature"]), ligature_contexts=len(counts["ligature_context"]),
        contrastive_groups=len(group_data),
        fully_stable_contrastive_pairs=sum(pair["stability"] == 1 for group in group_data.values()
                                           for pair in group["comparisons"]),
        shared_contextual_substrings=len(repeated_ids(counts, "shared_context")),
        shared_letter_substrings=len(repeated_ids(counts, "shared_text")),
        anchors=len(spaces), anchor_words=sum(bool(analyses[word]["features"].get("anchor")) for word in words),
        short_component_glyphs=len({state for state, _ in spaces}),
        shortest_component_glyphs=len(counts["shortest"]),
        average_visible_word_length=round(statistics.mean(lengths), 6),
        total_code_points=sum(map(len, words)), visible_base_observations=sum(lengths),
        objective_score=objective(words, model, counts),
    )


def baseline_report(words, ordered, analyses, groups, joining, candidates, model, seed):
    size = len(ordered)
    rng = random.Random(seed)
    selections = {
        "frequency": sorted(words, key=lambda w: (-candidates[w]["corpus_exact_normalized_count"], w))[:size],
        "contextual_glyph_only": simple_coverage(words, analyses, ("glyph", "supplementary_glyph"), rng, size),
        "adjacent_pair_only": simple_coverage(words, analyses, ("adjacent",), rng, size),
    }
    def evaluate(items):
        if len(items) != size or len(set(items)) != size or any(word not in candidates for word in items):
            raise ValueError("Baseline used a different vocabulary or sample size")
        return overview(items, analyses, groups, joining, model)
    result = {name: evaluate(items) for name, items in selections.items()}
    runs = [evaluate(rng.sample(words, size)) for _ in range(20)]
    def variability(series):
        return dict(mean=round(statistics.mean(series), 6), sd=round(statistics.stdev(series), 6),
                    minimum=min(series), maximum=max(series))
    result["random"] = dict(trials=len(runs), runs=runs, summary={
        key: variability([run[key] for run in runs]) if not isinstance(value, dict) else
        {char: variability([run[key][char] for run in runs]) for char in value}
        for key, value in runs[0].items()
    })
    result["optimized"] = overview(ordered, analyses, groups, joining, model)
    return result


DECISIONS = {
    "آ": "Included as the NFC madda carrier. Decomposed alef plus U+0653 composes to آ.",
    "ء": "Included as a spacing standalone hamzeh, particularly in words such as جزء and سوء.",
    "أ": "Included as the above-alef carrier in accepted spellings such as تأکید and منشأ. Word-initial Arabic-style marking was excluded.",
    "إ": "No reviewed standalone word in contemporary Persian required this carrier. Arabic quotations and Arabic-style initial pointing were excluded.",
    "ؤ": "Included as the waw carrier in established spellings such as مؤثر and سؤال.",
    "ئ": "Included as the yeh-shaped hamzeh carrier in spellings such as رئیس and مسئله. Identity is preserved independently of Persian ی.",
    "ٔ": "No independent standalone word licensed final-heh ezafe. With an eligible canonical carrier, NFC composes the mark into a precomposed character.",
    "ٕ": "No licensed standalone example was found. With alef it composes to إ in NFC.",
    "ٓ": "No separate NFC madda-above example was found. Alef plus combining madda composes to آ.",
    "ۀ": "Excluded as a convention for final-heh ezafe, a construction requiring a following constituent here. U+06C0 canonically decomposes to U+06D5 plus U+0654, distinct from Persian ه plus U+0654.",
    "ً": "Included as transparent fathatan after final alef in established Persian adverbs.",
    ZWNJ: "Only reviewed lexical compounds or inflectional forms. Interrupts joining when surrounding glyphs could otherwise connect and does not create a component or base glyph.",
}


def redundancy(occurrences, counts, keys):
    return [dict(feature=key, occurrences=occurrences[key], distinct_words=counts[key])
            for key in sorted(keys, key=repr)]


def state_details(words, analyses, candidate_counts, shortest):
    data = defaultdict(lambda: dict(occurrences=0, words=set(), preceding=set(), following=set(),
                                    contexts=set(), component_lengths=Counter(),
                                    shortest_example=None))
    for word in words:
        analysis = analyses[word]
        for state, row in zip(analysis["states"], analysis["environments"]):
            item = data[state]
            item["occurrences"] += 1
            item["words"].add(word)
            prev = row["preceding_glyph"], row["preceding_zwnj"]
            following = row["following_glyph"], row["following_zwnj"]
            item["preceding"].add(prev)
            item["following"].add(following)
            item["contexts"].add((prev, following))
            size = row["component_length"]
            item["component_lengths"][size] += 1
            if size == shortest[state] and item["shortest_example"] is None:
                item["shortest_example"] = word
    return [
        dict(character=state[0], form=state[1], occurrences=row["occurrences"],
             distinct_words=len(row["words"]), candidate_distinct_words=candidate_counts[state],
             preceding_environment_count=len(row["preceding"]), following_environment_count=len(row["following"]),
             neighbor_combination_count=len(row["contexts"]),
             distinct_preceding_contexts=sorted(row["preceding"], key=repr),
             distinct_following_contexts=sorted(row["following"], key=repr),
             distinct_neighbor_combinations=sorted(row["contexts"], key=repr),
             component_length_counts=dict(sorted(row["component_lengths"].items())),
             occurrences_in_short_components=sum(count for size, count in row["component_lengths"].items()
                                                 if size <= 3),
             occurrences_in_long_components=sum(count for size, count in row["component_lengths"].items()
                                                if size >= 4),
             shortest_candidate_component_length=shortest[state],
             shortest_component_represented=row["shortest_example"] is not None,
             shortest_selected_example=row["shortest_example"])
        for state, row in sorted(data.items())]


def summary(words, analyses):
    lengths = [len(analyses[word]["chars"]) for word in words]
    complexity = [analyses[word]["complexity"] for word in words]
    return dict(total_selected_words=len(words), total_unique_words=len(set(words)),
                unicode_code_point_observations=sum(map(len, words)),
                visible_base_character_observations=sum(lengths),
                grapheme_cluster_observations=sum(analyses[word]["graphemes"] for word in words),
                visible_word_length=numeric_summary(lengths),
                word_length_distribution=dict(sorted(Counter(lengths).items())),
                relative_writing_complexity=numeric_summary(complexity),
                complexity_distribution_by_floor=dict(sorted(Counter(map(math.floor, complexity)).items())),
                words_between_3_and_8_visible_bases=sum(3 <= x <= 8 for x in lengths))


def supplementary_report(words, candidate_words, analyses, joining, selected, available, details):
    results = []
    for char, explanation in DECISIONS.items():
        kind = joining.get(char, "U")
        possible = (() if char == ZWNJ else THEORETICAL[kind])
        candidates = [word for word in candidate_words if char in word]
        attested_words = [word for word in words if char in word]
        glyphs = [row for row in details if row["character"] == char]
        attainable = {form for (ch, form) in available["supplementary_glyph"] if ch == char}
        selected_forms = {form for (ch, form) in selected["supplementary_glyph"] if ch == char}
        results.append(dict(
            character=char, code_point=codepoint(char), unicode_name=ud.name(char), joining_type=JOIN_TYPES[kind],
            role="control" if char == ZWNJ else "combining_mark" if ud.combining(char) else "base",
            theoretical_contextual_forms=possible, candidate_contextual_forms=sorted(attainable),
            selected_contextual_forms=sorted(selected_forms),
            unavailable_in_candidate_vocabulary=sorted(set(possible) - attainable),
            attainable_but_not_selected=sorted(attainable - selected_forms),
            missing_contextual_forms=sorted(set(possible) - selected_forms),
            underrepresented_forms=[row["form"] for row in glyphs if row["distinct_words"] < 10],
            total_occurrences=sum(word.count(char) for word in attested_words),
            candidate_distinct_words=len(candidates), distinct_words=len(attested_words),
            supported_in_standalone_policy=char in ALLOWED,
            word_redundancy_below_10=bool(candidates) and len(attested_words) < 10,
            representative_words=attested_words[:12],
            word_positions=dict(sorted(Counter(row["word_position"] for word in attested_words
                for row in analyses[word]["environments"]
                if word[row["index"]] == char).items())),
            contextual_glyphs=glyphs, decision=explanation))
    return results


def make_metadata(words, candidates, analyses, groups, counts):
    memberships = defaultdict(list)
    for identifier, group in groups.items():
        for word in {word for pair in group["comparisons"] for word in pair["words"]}:
            memberships[word].append(identifier)
    shared_categories = ("shared_context", "shared_text", "prefix", "suffix")
    shared = {category: repeated_ids(counts, category) for category in shared_categories}
    metadata = []
    for number, word in enumerate(words, 1):
        item = analyses[word]
        f = item["features"]
        pairs = item["pairs"]
        components = [
            dict(indices=indices, text="".join(word[i] for i in indices),
                 glyphs=[glyph(item["rows"][i]) for i in indices],
                 combining_mark_indices=[row["index"] for row in item["rows"]
                                         if row["role"] == "combining_mark" and row["mark_carrier_index"] in indices])
            for indices in item["components"]
        ]
        metadata.append(dict(
            id=number, word=word, unicode_code_point_count=len(word),
            grapheme_cluster_count=item["graphemes"], grapheme_clusters=regex.findall(r"\X", word),
            visible_base_character_count=len(item["chars"]), characters=item["rows"],
            unique_character_counts=dict(sorted(Counter(word).items())),
            standard_persian_letters=[char for char in word if char in STANDARD],
            supplementary_orthographic_characters=[char for char in word if char in SUPPLEMENTARY],
            hamzeh_bearing_characters=[char for char in word if char in HAMZEH],
            combining_marks=item["marks"], contextual_neighbors=item["environments"],
            adjacent_letter_pairs=f.get("adjacent", []), connected_letter_pairs=f.get("connected", []),
            non_connected_letter_pairs=f.get("disconnected", []), contextual_letter_pairs=pairs,
            connected_components=components, connected_component_lengths=[len(x["indices"]) for x in components],
            zwnj_positions=item["breaks"], character_triplets=f.get("triplet", []),
            contextual_triplets=f.get("contextual_triplet", []),
            continuously_connected_triplets=f.get("connected_triplet", []),
            connected_four_letter_sequences=f.get("connected_four", []),
            standard_ligature_opportunities=f.get("ligature_context", []),
            complex_connection_proxies=f.get("complex", []), geometric_feature_proxies=f.get("geometry", []),
            dot_configuration_proxies=f.get("dots", []),
            supplementary_character_environments=f.get("supplementary_environment", []),
            contrastive_word_group_ids=sorted(memberships[word]),
            shared_contextual_substring_ids={category: sorted(shared[category] & set(f.get(category, ())), key=repr)
                                             for category in shared_categories},
            segmentation_friendly_anchors=f.get("anchor", []),
            shortest_component_anchors=f.get("shortest", []),
            relative_writing_complexity=item["complexity"],
            provenance=candidates[word]))
    return metadata


def build_report(words, ordered, analyses, candidates, source_counts, joining, contrasts,
                 model, shortest, weights, seed, swaps, available, selected_stats, metadata, test_count):
    occurrences, counts = selected_stats
    all_glyphs = available["glyph"] + available["supplementary_glyph"]
    details = state_details(ordered, analyses, all_glyphs, shortest)
    standard = [row for row in details if row["character"] in STANDARD]
    theoretical = {(char, form) for char in STANDARD for form in THEORETICAL[joining.get(char, "U")]}
    supplement = supplementary_report(ordered, words, analyses, joining, counts, available, details)
    connection_categories = ("adjacent", "connected", "disconnected", "contextual_pair",
                             "contextual_connected", "contextual_disconnected", "zwnj", "component_layout")
    triplet_categories = ("triplet", "contextual_triplet", "connected_triplet", "connected_four",
                          "supplementary_triplet", "ligature", "ligature_context", "complex")
    geometry_categories = ("geometry", "dots", "supplementary_environment", "mark_environment",
                           "component_length", "position", "anchor", "shortest")
    contrast_groups = evaluate_groups(contrasts, ordered, analyses, joining)
    candidate_groups = evaluate_groups(contrasts, words, analyses, joining)
    comparison_rows = [p for group in contrast_groups.values() for p in group["comparisons"]]
    pair_keys = set(counts["connected"])
    relevant_features = ("shared_context", "shared_text", "prefix", "suffix")
    selected_shared = {category: repeated_ids(counts, category) for category in relevant_features}
    base_to_forms = defaultdict(set)
    for sequence in selected_shared["shared_context"]:
        base_to_forms[tuple(char for char, _ in sequence)].add(sequence)

    def category_coverages(categories):
        return {cat: coverage_count(counts[cat], available[cat]) for cat in categories}

    def ligature_summary(pair):
        return dict(letters="".join(pair), occurrences=occurrences["ligature"][pair],
                    distinct_words=counts["ligature"][pair], candidate_words=available["ligature"][pair],
                    contextual_environments=sum(key[0][0][0] == pair[0] and key[0][1][0] == pair[1]
                                                for key in counts["ligature_context"]))

    def component_stats():
        return dict(sorted(Counter(length for row in metadata for length in row["connected_component_lengths"]).items()))

    return dict(
        dataset_summary=summary(ordered, analyses),
        standard_alphabet_and_glyph_coverage=dict(
            letters=list(STANDARD), unique_letters_covered=len(counts["character"]),
            letter_occurrences={char: occurrences["character"][char] for char in STANDARD},
            theoretical_contextual_glyph_count=len(theoretical),
            candidate_contextual_glyph_count=len(available["glyph"]),
            covered_contextual_glyph_count=len(counts["glyph"]),
            percent_of_theoretical=round(100 * len(counts["glyph"]) / len(theoretical), 3),
            percent_of_attainable=coverage_count(counts["glyph"], available["glyph"])["percent"],
            unavailable_in_candidate_vocabulary=sorted(theoretical - available["glyph"].keys()),
            attainable_but_not_selected=sorted(available["glyph"].keys() - counts["glyph"].keys()),
            missing_forms=sorted(theoretical - counts["glyph"].keys()),
            underrepresented_forms=[row for row in standard if row["distinct_words"] < 10],
            counts_and_neighbor_environments=standard,
            distinct_word_redundancy=numeric_summary(counts["glyph"].values())),
        supplementary_orthographic_coverage=dict(
            theoretical_spacing_glyphs=sum(len(row["theoretical_contextual_forms"]) for row in supplement),
            candidate_spacing_glyphs=len(available["supplementary_glyph"]),
            selected_spacing_glyphs=len(counts["supplementary_glyph"]),
            chars=supplement, hamzeh_representations=[row["code_point"] for row in supplement
                                                    if row["character"] in HAMZEH and row["distinct_words"]],
            combining_mark_environments=redundancy(occurrences["mark_environment"],
                                                   counts["mark_environment"], counts["mark_environment"]),
            representative_madda_and_carrier_words=[word for word in ordered if "آ" in word][:16]),
        connection_coverage=dict(
            categories=category_coverages(connection_categories),
            connecting_pairs=redundancy(occurrences["connected"], counts["connected"], pair_keys),
            non_connecting_pairs=redundancy(occurrences["disconnected"], counts["disconnected"],
                                            counts["disconnected"]),
            connecting_pair_redundancy=numeric_summary(counts["connected"].values()),
            non_connecting_pair_redundancy=numeric_summary(counts["disconnected"].values()),
            supplementary_connections=redundancy(occurrences["connected"], counts["connected"],
                                                 {key for key in pair_keys if set(key) & set(SUPPLEMENTARY)}),
            hamzeh_connections=redundancy(occurrences["connected"], counts["connected"],
                                         {key for key in pair_keys if set(key) & set(HAMZEH)}),
            zwnj_boundaries=sum(occurrences["zwnj"].values()),
            zwnj_blocked_connections=sum(n for (_, blocked), n in occurrences["zwnj"].items() if blocked),
            zwnj_boundaries_already_naturally_disconnected=sum(n for (_, blocked), n in
                                                               occurrences["zwnj"].items() if not blocked),
            connected_component_length_distribution=component_stats(),
            rare_attainable_pairs={cat: redundancy(occurrences[cat], counts[cat],
                                                 [key for key, n in available[cat].items() if n <= 3])
                                   for cat in ("connected", "disconnected")},
            missing_features={cat: sorted(available[cat].keys() - counts[cat].keys(), key=repr)
                              for cat in connection_categories}),
        triplet_and_ligature_coverage=dict(
            categories=category_coverages(triplet_categories),
            lam_alef_variants=[ligature_summary(("ل", char)) for char in "اآأإ"],
            ligature_contexts=redundancy(occurrences["ligature_context"], counts["ligature_context"],
                                        counts["ligature_context"]),
            missing_ligature_contexts=sorted(available["ligature_context"].keys() -
                                             counts["ligature_context"].keys(), key=repr)),
        geometry_and_segmentation_coverage=dict(
            categories=category_coverages(geometry_categories),
            dot_configuration_features=redundancy(occurrences["dots"], counts["dots"], counts["dots"]),
            hamzeh_carriers=sorted({CARRIER[char] for char in "أإؤئ"
                                   if char in counts["supplementary"]}),
            stand_alone_hamzeh_present=bool(counts["supplementary"]["ء"]),
            anchor_words=sum(bool(row["segmentation_friendly_anchors"]) for row in metadata),
            anchor_word_examples=[row["word"] for row in metadata if row["segmentation_friendly_anchors"]][:20],
            short_component_glyphs=sorted({state for state, size in counts["component_length"] if size <= 3}),
            long_component_glyphs=sorted({state for state, size in counts["component_length"] if size >= 4}),
            shortest_environment_per_attainable_glyph=[
                dict(glyph=state, candidate_length=shortest[state],
                     represented=state in counts["shortest"],
                     selected_shortest_words=counts["shortest"][state]) for state in sorted(shortest)],
            shared_structures={category: coverage_count(selected_shared[category], repeated_ids(available, category))
                               for category in relevant_features},
            shared_letters_with_multiple_contextual_realizations=[
                dict(letters=key, contextual_sequences=sorted(forms)) for key, forms in sorted(base_to_forms.items())
                if len(forms) > 1],
            contrastive_group_counts=coverage_count(contrast_groups, candidate_groups),
            contrastive_pair_count=len(comparison_rows),
            contrastive_pair_types=dict(sorted(Counter(p["type"] for p in comparison_rows).items())),
            mean_contextual_stability=round(statistics.mean(p["stability"] for p in comparison_rows), 6),
            fully_stable_comparisons=sum(p["stability"] == 1 for p in comparison_rows),
            groups=contrast_groups,
            proxy_limitations="Shape tags are letter/form heuristics. Pen lifts, baseline, stroke order, descender depth, overlap, and all actual geometry require written samples."),
        cumulative_coverage={str(n): overview(ordered[:n], analyses, contrasts, joining, model)
                             for n in sorted({*CHECKPOINTS, len(ordered)})},
        optimization_methodology=dict(
            candidate_sources=[
                dict(name="Lilak via wooorm/dictionaries", url=SOURCES["persian.dic"][0],
                     sha256=SOURCES["persian.dic"][1], license="Apache-2.0",
                     license_url="https://github.com/wooorm/dictionaries/blob/main/dictionaries/fa/license",
                     limitations="Headwords only, includes proper names, marked forms and lexical variants."),
                dict(name="Hermit Dave FrequencyWords, Persian 2018, OpenSubtitles",
                     url=SOURCES["persian_frequency.txt"][0], sha256=SOURCES["persian_frequency.txt"][1],
                     license="CC BY-SA 4.0 for frequency data",
                     attribution_url="https://github.com/hermitdave/FrequencyWords",
                     limitations="Subtitle counts are familiarity proxies and can overrepresent colloquial words and names."),
                dict(name="Reviewed additions and exclusions embedded in generator", spelling_reference=ORTHOGRAPHY,
                     supplementary_references=[
                           "https://vajehyab.com/amid/%D8%A7%D9%84%D8%A2%D9%86",
                         "https://vajehyab.com/amid/%D9%85%D8%A2%D8%A8",
                         "https://vajehyab.com/?q=%D9%85%D8%A2%D9%84",
                         "https://vajehyab.com/?q=%D9%85%D8%A2%D8%AE%D8%B0&t=ava"],
                     limitations="Review by the generating agent. The candidate vocabulary as a whole is not exhaustively manually audited."),
            ],
            source_counts=source_counts,
            candidate_filters=["NFC plus ordinary keyboard kaf/yeh mapping after composition",
                               "Corpus rank window and Lilak headword intersection, plus reviewed additions",
                               "Reviewed spelling list for hamzeh, tanwin and ZWNJ tokens",
                               "Allowlist, structural word checks, spelling preferences and lexical exclusions",
                               "2–10 visible bases for general corpus candidates and 2–13 for reviewed additions"],
            allowlist=[dict(character=char, code_point=codepoint(char), name=ud.name(char))
                       for char in sorted(ALLOWED)],
            unicode_joining_source=dict(url=UCD, version="17.0.0", sha256=SOURCES["joining.txt"][1]),
            grapheme_library=dict(package="regex", version="2025.11.3", engine_version=regex.__version__),
            runtime=dict(python=sys.version.split()[0], normalization_ucd=ud.unidata_version),
            algorithm="Hard character/glyph-covering seed, lazy greedy marginal selection, deterministic single-word swaps, then collection ordering.",
            formula="Sum across features of weight times the sum of rewards for each distinct selected word count, plus per-word familiarity and minus per-word writing effort. Categories without a listed curve receive one reward on first coverage.",
            weights=weights, marginal_reward_curves=REWARDS,
            redundancy_thresholds=dict(minimum_words=10, preferred_min=20, preferred_max=40,
                                       short_component_maximum=3),
            relative_writing_complexity_formula="bases + 0.42*longest component + 0.24*components + 0.28*dots + 0.65*marks or precomposed hamzeh/madda + 0.19*ZWNJs",
            score_word_bonus="2.6 * min(1, log1p(frequency_proxy)/10) − 0.33 * (complexity + 0.3*abs(bases−5)) under default weights.",
            production_target_word_count=len(ordered),
            random_seed=seed,
            local_optimization=dict(method="24 low-loss removals × 128 high-gain insertions per best improvement, capped at 60 passes",
                                    accepted_swaps=swaps, optimality="Heuristic search with no global optimality claim."),
            ordering="Six fixed short warm-up prompts, then new glyphs and early anchors, with familiarity, writing effort, supplementary spacing, and consecutive similarity penalties.",
            warmup_words=WARMUP,
            frequency_baseline="Rank by exact corpus counts after NFC and Persian keyboard mapping, then logical Unicode order. Unattested spellings receive zero.",
            random_baseline_trials=20,
            final_objective_score=objective(ordered, model, counts),
            baseline_comparisons=baseline_report(words, ordered, analyses, contrasts, joining, candidates, model, seed)),
        validation_and_limitations=dict(
            unit_tests_passed=test_count, independent_validator="Recomputes joining using regex Unicode Joining_Type properties, verifies token pairs, components, grapheme counts and data/report consistency.",
            utf8_without_bom=True, json_parsed_round_trip=True, unique_nfc=True, invalid_characters=[],
            all_32_standard_letters=True, all_attainable_candidate_character_and_glyph_features_selected=True,
            tests_include_nfc_glyph_roles_hamzeh_madda_tanwin_zwnj_and_lam_alef=True,
            vocabulary_validation="Every selected entry is a Lilak headword with subtitle attestation or an explicitly reviewed addition. Selected spellings and suspicious candidates inspected by the generating agent. No independent native-speaker review occurred.",
            without_lilak_headword=[word for word in ordered if not candidates[word]["lilak_dictionary"]],
            without_exact_corpus_attestation=[word for word in ordered if not candidates[word]["corpus_exact_normalized_count"]],
            unverified_under_stated_method=[word for word in ordered if not (candidates[word]["orthography_review_list"]
                                                                            or candidates[word]["lilak_dictionary"])],
            excluded_orthographic_characters={codepoint(char): reason for char, reason in DECISIONS.items()
                                               if char not in ALLOWED},
            other_exclusions="Arabic kaf/yeh are normalized to their Persian keyboard counterparts. Presentation forms, spaces, tatweel, ZWJ, optional pronunciation marks, Arabic-only letters, digits, punctuation and unrelated controls are rejected.",
            unmet_objectives=[
                "Ten distinct words per glyph wherever possible. Exact deficits and candidate availability are listed per glyph.",
                "Initial standalone hamzeh and Arabic-style initial alef hamzeh were not forced. Standard initial glottal onset is normally written with plain alef or madda.",
                "Ezafe on final heh needs a two-token supplemental collection. Capture ه plus U+0654 and documented alternative conventions in their own orthographic contexts.",
                "Attainability is measured against the filtered candidate vocabulary. An absent type does not prove global linguistic impossibility.",
                "Joining is Unicode logical shaping. Handwritten physical connectivity and reconstruction quality require actual samples.",
            ],
            assumptions=["Immediate base-letter neighbors are recorded across ZWNJ with an explicit boundary flag.",
                         "Components link consecutive base letters through Unicode edges and attach each mark to its carrier.",
                         "Shared structure counts require at least two distinct words, while the concave objective also rewards a first occurrence.",
                         "Contrast groups use exact one-base-letter substitutions or insertions/deletions in logical order. Unchanged aligned glyphs are scored by their contextual shape. Two-edit groups are not used.",
                         "Contextual forms remain pre-ligature joining states. OpenType feature substitution is font-specific."],
        ),
    )


def verify_dataset(words, metadata, report, joining, expected_size):
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    require(len(words) == len(set(words)) == len(metadata) == expected_size, "Wrong size or duplicate words")
    require(all(word == ud.normalize("NFC", word) and legal_word(word) for word in words),
            "A word violates NFC or the allowlist")
    require(set(STANDARD) <= set("".join(words)), "Incomplete standard alphabet")
    # Independent UCD implementation. Regex looks up Unicode property values
    # and independently gives grapheme counts. Whole-word regular expressions
    # derive each left/right edge by ignoring only transparent code points.
    property_types = {char: next(kind for kind in JOIN_TYPES
                      if regex.fullmatch(rf"\p{{Joining_Type={kind}}}", char))
                      for char in set("".join(words)) | set(SUPPLEMENTARY) | {ZWNJ}}
    for char, kind in property_types.items():
        require(kind == joining.get(char, "U"), f"UCD property mismatch for {codepoint(char)}")
    reported_forms = Counter()
    reported_pairs = defaultdict(Counter)
    for identifier, (word, item) in enumerate(zip(words, metadata), 1):
        require(item["id"] == identifier and item["word"] == word, "Metadata order mismatch")
        require(item["unicode_code_point_count"] == len(word), f"Bad code-point length in {word}")
        require(item["grapheme_cluster_count"] == len(list(regex.finditer(r"\X", word))),
                f"Bad grapheme count in {word}")
        bases = [i for i, char in enumerate(word) if char in LETTERS]
        require(item["visible_base_character_count"] == len(bases), f"Bad base length in {word}")
        require(item["zwnj_positions"] == [i for i, c in enumerate(word) if c == ZWNJ],
                f"Bad ZWNJ positions in {word}")
        previous = r"[\p{jt=D}\p{jt=L}\p{jt=C}]\p{jt=T}*$"
        following = r"^\p{jt=T}*[\p{jt=D}\p{jt=R}\p{jt=C}]"
        connected = []
        for index in bases:
            row = item["characters"][index]
            char = word[index]
            kind = property_types[char]
            incoming = kind in "DRC" and bool(regex.search(previous, word[:index]))
            outgoing = kind in "DLC" and bool(regex.search(following, word[index+1:]))
            state = "medial" if incoming and outgoing else "final" if incoming else "initial" if outgoing else "isolated"
            require(row["role"] == "base" and row["character"] == char and row["code_point"] == codepoint(char)
                    and row["contextual_form"] == state and row["joins_previous"] == incoming and
                    row["joins_next"] == outgoing, f"Bad joining metadata in {word} at {index}")
            reported_forms[char, state] += 1
            if not incoming:
                connected.append([])
            connected[-1].append(index)
        require(connected == [part["indices"] for part in item["connected_components"]],
                f"Bad component indices in {word}")
        require(item["connected_component_lengths"] == list(map(len, connected)),
                f"Bad component lengths in {word}")
        for pair, (left, right) in zip(item["contextual_letter_pairs"], itertools.pairwise(bases), strict=True):
            joined = any(left in component and right in component for component in connected)
            crossing = ZWNJ in word[left+1:right]
            blocked = crossing and property_types[word[left]] in "DLC" and property_types[word[right]] in "DRC"
            reason = "connected" if joined else "zwnj_blocked" if blocked else "natural_gap"
            held = (word[left], word[right])
            require(tuple(pair["indices"]) == (left, right) and tuple(pair["letters"]) == held and
                    pair["connected"] == joined and pair["crosses_zwnj"] == crossing and
                    pair["relationship"] == reason, f"Bad connection pair in {word}")
            reported_pairs["connected" if joined else "disconnected"][held] += 1
        for index, char in enumerate(word):
            role = item["characters"][index]["role"]
            if char == ZWNJ:
                require(role == "control", f"ZWNJ treated as a glyph in {word}")
            elif char == "ً":
                require(role == "combining_mark" and word[index - 1] == "ا" and
                        item["characters"][index]["mark_carrier_index"] == index - 1,
                        f"Bad tanwin carrier in {word}")
        for (char, form), size in item["segmentation_friendly_anchors"]:
            expected = any(len(component) == size <= 3 and any(
                word[index] == char and item["characters"][index]["contextual_form"] == form
                for index in component) for component in connected)
            require(expected, f"Incorrect segmentation anchor in {word}")
    glyph_report = report["standard_alphabet_and_glyph_coverage"]["counts_and_neighbor_environments"]
    glyph_report = glyph_report + [form for row in report["supplementary_orthographic_coverage"]["chars"]
                     for form in row["contextual_glyphs"]]
    require(reported_forms == Counter({(row["character"], row["form"]): row["occurrences"]
                                       for row in glyph_report}), "Coverage report glyph counts disagree")
    for category, label in (("connected", "connecting_pairs"), ("disconnected", "non_connecting_pairs")):
        actual = Counter({tuple(row["feature"]): row["occurrences"]
                          for row in report["connection_coverage"][label]})
        require(reported_pairs[category] == actual, f"Coverage report {label} disagree")
    for row in report["supplementary_orthographic_coverage"]["chars"]:
        char = row["character"]
        require(row["total_occurrences"] == sum(word.count(char) for word in words) and
                row["distinct_words"] == sum(char in word for word in words), f"Coverage mismatch for {char}")
    summary_report = report["dataset_summary"]
    require(summary_report["unicode_code_point_observations"] == sum(map(len, words)) and
            summary_report["visible_base_character_observations"] ==
            sum(item["visible_base_character_count"] for item in metadata) and
            summary_report["grapheme_cluster_observations"] ==
            sum(item["grapheme_cluster_count"] for item in metadata), "Dataset summary count mismatch")
    for number, row in report["cumulative_coverage"].items():
        prefix = words[:int(number)]
        require(row["word_count"] == len(prefix) and
                row["standard_letters"] == len(set("".join(prefix)) & set(STANDARD)) and
                row["supplementary_characters"] == len(set("".join(prefix)) & set(SUPPLEMENTARY)),
                f"Wrong cumulative statistics at checkpoint {number}")
    for row in report["optimization_methodology"]["baseline_comparisons"].values():
        samples = row.get("runs", [row])
        require(all(sample["word_count"] == expected_size for sample in samples), "Wrong baseline size")


class JoiningTests(unittest.TestCase):
    joining = {}

    def test_representative_contextual_forms(self):
        examples = {
            "کتاب": "imfx", "سلام": "imfx", "مسئولیت": "immfimf",
            "مسئله": "immmf", "مؤثر": "ifif", "سؤال": "ifxx", "تأثیر": "ifimf",
            "رئیس": "ximf", "جزئیات": "ifimfx", "جزء": "ifx", "شیء": "ifx",
            "آرامش": "xxxif", "درآمد": "xxxif", "می‌رود": "ifxxx",
            "خانه‌دار": "ififxxx", "دانش‌آموز": "xxifxifx",
            "مسئولیت‌پذیر": "immfimfifif", "حتماً": "immf", "واقعاً": "xximf",
        }
        initials = {"initial": "i", "medial": "m", "final": "f", "isolated": "x"}
        for word, expected in examples.items():
            with self.subTest(word=word):
                rows, _, indices = analyze_characters(word, self.joining)
                self.assertEqual("".join(initials[rows[i]["contextual_form"]] for i in indices), expected)

    def test_nfc_equivalent_encodings(self):
        for word in ("آرامش", "تأثیر", "مسئولیت", "مؤثر", "واقعاً", "إ"):
            decomposed = ud.normalize("NFD", word)
            self.assertEqual(ud.normalize("NFC", decomposed), word)
            self.assertEqual(len({normalize(word), normalize(decomposed)}), 1)
        self.assertEqual(normalize("مي‌رود"), "می‌رود")
        self.assertEqual(normalize("كتاب"), "کتاب")
        self.assertNotEqual(normalize("خانهٔ"), normalize("خانۀ"))
        self.assertFalse(legal_word("خانهٔ"))
        self.assertFalse(legal_word("خانۀ"))

    def test_transparent_marks_and_neighbors(self):
        rows, parts, _ = analyze_characters("بٔت", self.joining)
        self.assertEqual(parts, [[0, 2]])
        self.assertEqual(rows[1]["joining_type"], "transparent")
        self.assertEqual(rows[1]["mark_carrier_index"], 0)
        self.assertEqual(rows[0]["next_relevant_index"], 2)
        self.assertEqual(rows[2]["previous_relevant_index"], 0)
        test = classify_word("واقعاً", self.joining)
        self.assertEqual(test["graphemes"], 5)
        self.assertEqual(test["marks"][0]["carrier_index"], 4)

    def test_joining_interruptions(self):
        tests = (("خانه‌دار", 3, "zwnj_blocked"), ("می‌رود", 1, "zwnj_blocked"),
                 ("دانش‌آموز", 3, "zwnj_blocked"), ("راه‌آهن", 2, "zwnj_blocked"),
                 ("رأی‌گیری", 2, "zwnj_blocked"))
        for word, pair_index, kind in tests:
            with self.subTest(word=word):
                test = classify_word(word, self.joining)
                pair = test["pairs"][pair_index]
                self.assertEqual(pair["relationship"], kind)
                self.assertTrue(pair["crosses_zwnj"])
                self.assertFalse(pair["connected"])
        natural = next(pair for pair in classify_word("رفت‌وآمد", self.joining)["pairs"]
                       if pair["crosses_zwnj"])
        self.assertEqual(natural["relationship"], "zwnj_blocked")
        natural = next(pair for pair in classify_word("بهره‌برداری", self.joining)["pairs"]
                       if pair["crosses_zwnj"])
        self.assertEqual(natural["relationship"], "zwnj_blocked")
        natural = next(pair for pair in classify_word("پیش‌آمد", self.joining)["pairs"]
                       if pair["crosses_zwnj"])
        self.assertTrue(natural["crosses_zwnj"])
        natural_gap_fixture = classify_word("کار‌کرد", self.joining)
        boundary = next(pair for pair in natural_gap_fixture["pairs"] if pair["crosses_zwnj"])
        self.assertEqual(boundary["relationship"], "natural_gap")
        self.assertTrue(natural_gap_fixture["environments"][2]["following_zwnj"])
        self.assertNotIn("ligature", classify_word("دل‌آرام", self.joining)["features"])
        self.assertFalse(legal_word("می\u200dرود"))

    def test_ligature_and_carriers(self):
        for word, pair in (("سلام", ("ل", "ا")), ("الآن", ("ل", "آ")), ("ملأ", ("ل", "أ"))):
            test = classify_word(word, self.joining)
            self.assertIn(pair, test["features"]["ligature"])
        test = classify_word("مسئولیت", self.joining)
        self.assertIn(("ئ", "medial"), test["states"])
        self.assertEqual(test["rows"][2]["code_point"], "U+0626")
        self.assertEqual(test["rows"][2]["joining_type"], "dual_joining")
        for word in ("شيء", "جزء"):
            rows, _, _ = analyze_characters(normalize(word), self.joining)
            self.assertEqual(rows[-1]["code_point"], "U+0621")
            self.assertEqual(rows[-1]["contextual_form"], "isolated")
        self.assertEqual(self.joining["\u200d"], "C")
        self.assertEqual(self.joining.get(ZWNJ, "U"), "U")
        self.assertEqual(self.joining.get("إ", "U"), "R")

    def test_geometry_segmentation_and_contrast_alignment(self):
        analyses = {word: classify_word(word, self.joining) for word in ("بار", "پار", "مار", "کتاب", "کتابی")}
        groups = add_groups(analyses)
        result = evaluate_groups(groups, analyses, analyses, self.joining)
        self.assertTrue(any(pair["type"] == "similar_body" and pair["stability"] == 1
                            for pair in result["S:0:ار"]["comparisons"]))
        self.assertLess(result["I:کتاب:کتابی"]["comparisons"][0]["stability"], 1)
        self.assertIn((("ا", "final"), 2), analyses["بار"]["features"]["anchor"])
        self.assertIn((("ر", "isolated"), 1), analyses["بار"]["features"]["anchor"])

    def test_alphabet_and_allowlist(self):
        self.assertEqual(len(set(STANDARD)), 32)
        self.assertEqual(sum(len(THEORETICAL[self.joining.get(char, "U")]) for char in STANDARD), 114)
        for word in ("خانه‌دار", "می‌رود", "مؤثر", "حتماً", "شیء"):
            self.assertTrue(legal_word(word))
        for word in ("خانه دار", "خانه  ", "​خانه", "ﻛتاب", "کتاب۱", "حتًما", "‌خانه", "می‌‌رود"):
            self.assertFalse(legal_word(word))


def run_tests(joining):
    JoiningTests.joining = joining
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(JoiningTests))
    if not result.wasSuccessful():
        raise SystemExit(1)
    return result.testsRun


def json_bytes(data, *, pretty):
    if pretty:
        return (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    # Keep each word's nested metadata together and random-access friendly.
    if isinstance(data, list):
        return ("[\n" + ",\n".join(json.dumps(row, ensure_ascii=False, allow_nan=False,
                                             separators=(",", ":")) for row in data) + "\n]\n").encode("utf-8")
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input-dir", type=Path, default=Path(__file__).resolve().parent / ".farsi_inputs")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, metavar="1000–1100")
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--review-list", type=Path, help="Write a quick ranked lexical review TSV to this path")
    args = parser.parse_args()
    if not MINIMUM_SIZE <= args.size <= DEFAULT_SIZE:
        parser.error("--size must be between 1000 and 1100")
    joining = load_joining(source_bytes(args.input_dir, "joining.txt"))
    test_count = run_tests(joining)
    if args.test:
        return
    weights = WEIGHTS.copy()
    if args.weights:
        changes = json.loads(args.weights.read_text(encoding="utf-8"))
        if not isinstance(changes, dict) or any(key not in weights or not isinstance(value, (int, float))
                                             or not math.isfinite(value) or value < 0
                                             for key, value in changes.items()):
            parser.error("--weights must map known feature names to finite nonnegative numbers")
        weights.update(changes)
    candidates, source_counts = load_candidates(source_bytes(args.input_dir, "persian.dic"),
                                                source_bytes(args.input_dir, "persian_frequency.txt"))
    words = sorted(candidates)
    print(f"Analyzing {len(words)} filtered vocabulary items", file=sys.stderr, flush=True)
    analyses = {word: classify_word(word, joining) for word in words}
    contrasts = add_groups(analyses)
    shortest = {}
    for key, size in (item for analysis in analyses.values()
                      for item in analysis["features"]["component_length"]):
        shortest[key] = min(shortest.get(key, size), size)
    model = make_model(analyses, candidates, weights, shortest)
    _, available = aggregate(words, analyses)
    protected = {(category, key) for category in REQUIRED_CATEGORIES
                 for key in available[category]}
    print("Selecting words and improving the weighted score", file=sys.stderr, flush=True)
    initial = greedy(words, model, analyses, protected.copy(), args.size)
    selected, swaps = local_optimize(words, initial, model, protected)
    ordered = order_words(selected, analyses, candidates)
    if args.review_list:
        args.review_list.write_text("\n".join(f"{candidates[word]['corpus_frequency_proxy']}\t{word}"
                                                for word in sorted(ordered, key=lambda word: (
                                                    candidates[word]["corpus_frequency_proxy"], word))) + "\n",
                                    encoding="utf-8")
    print("Calculating coverage and matched-size baselines", file=sys.stderr, flush=True)
    selected_stats = aggregate(ordered, analyses)
    missing_required = {(category, key) for category, key in protected if not selected_stats[1][category][key]}
    if missing_required:
        raise ValueError(f"Lost required features: {sorted(missing_required, key=repr)}")
    groups = evaluate_groups(contrasts, ordered, analyses, joining)
    metadata = make_metadata(ordered, candidates, analyses, groups, selected_stats[1])
    report = build_report(words, ordered, analyses, candidates, source_counts, joining, contrasts,
                          model, shortest, weights, args.seed, swaps, available, selected_stats,
                          metadata, test_count)
    serialized = {
        "farsi_words_1000.json": json_bytes(ordered, pretty=True),
        "farsi_words_metadata.json": json_bytes(metadata, pretty=False),
        "coverage_report.json": json_bytes(report, pretty=False),
    }
    decoded = {}
    for filename, data in serialized.items():
        if data.startswith(b"\xef\xbb\xbf"):
            raise ValueError(f"Unexpected BOM in {filename}")
        decoded[filename] = json.loads(data.decode("utf-8"))
    verify_dataset(decoded["farsi_words_1000.json"], decoded["farsi_words_metadata.json"],
                   decoded["coverage_report.json"], joining, args.size)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for filename, data in serialized.items():
        (args.output_dir / filename).write_bytes(data)
    print(f"Wrote and validated {len(ordered)} words in {args.output_dir}", file=sys.stderr)


if __name__ == "__main__":
    main()
