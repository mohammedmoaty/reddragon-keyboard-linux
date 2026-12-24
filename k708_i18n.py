# Copyright © 2026 Mo3ty. All rights reserved.
"""Every text in the window, in English and Arabic."""
import json, os
from pathlib import Path

FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "k708ctl/settings.json"
lang = "ar"
T = {
    "app": ("RedDragon Keyboard", "RedDragon Keyboard"),
    "screen": ("Screen", "الشاشة"), "light": ("Lighting", "الإضاءة"),
    "colors": ("Key colors", "ألوان المفاتيح"),
    "remap": ("Key functions", "وظائف المفاتيح"), "macros": ("Macros", "وحدات الماكرو"),
    "profile_pick": ("Keyboard profile", "الملف النشط"),
    "keys": ("Keys & clock", "المفاتيح والساعة"), "about": ("Keyboard info", "معلومات اللوحة"),
    "refresh": ("Reload from keyboard", "إعادة القراءة من لوحة المفاتيح"), "language": ("Language", "اللغة"),
    # screen
    "pick_hint": ("Choose a picture or GIF to see how it will look", "اختر صورة أو ملف GIF لمعاينة شكلها على الشاشة"),
    "pick": ("Choose picture or GIF…", "اختيار صورة أو GIF…"), "pick_title": ("Choose a picture", "اختر صورة"),
    "images": ("Pictures and GIFs", "الصور وملفات GIF"), "fit": ("Fit", "الملاءمة"),
    "cover": ("Fill (crops edges)", "ملء مع قص الحواف"),
    "contain": ("Show the whole picture", "عرض الصورة كاملة"), "stretch": ("Stretch", "تمديد الصورة"),
    "upload": ("Upload to keyboard", "رفع إلى لوحة المفاتيح"),
    "upload_note": ("Uploading replaces the picture stored in the keyboard. Keep the cable connected until it finishes.",
                    "يستبدل الرفع الصورة المخزنة في لوحة المفاتيح. لا تفصل الكابل حتى يكتمل الرفع."),
    "on_keyboard": ("Now on the keyboard", "المعروض حاليًا على لوحة المفاتيح"),
    "not_known": ("The picture now on the keyboard was not uploaded by this version of the app, so it can't be shown. "
                  "Upload it once and it will appear here.",
                  "الصورة الحالية لم تُرفع من هذا الإصدار من البرنامج، لذا يتعذّر عرضها. ارفعها مرة واحدة وستظهر هنا دائمًا."),
    "preparing": ("Preparing…", "جارٍ تجهيز الصورة…"), "bad_file": ("Can't open this file: {}", "تعذّر فتح الملف: {}"),
    "frames": ("{} · {} frames, {} ms each", "\u200f\u2068{}\u2069 · عدد الصور: {}، مدة كل صورة: {} مللي ثانية"),
    "uploaded": ("Picture uploaded", "تم رفع الصورة"), "wait": ("Wait for the upload to finish", "يرجى الانتظار حتى يكتمل الرفع"),
    # lighting
    "look": ("Look", "المظهر"), "motion": ("Motion", "الحركة"), "mode": ("Mode", "الوضع"), "color": ("Color", "اللون"),
    "random": ("Random colors", "ألوان عشوائية"), "brightness": ("Brightness", "السطوع"), "speed": ("Speed", "السرعة"),
    "reverse": ("Reverse direction", "عكس الاتجاه"), "reverse_sub": ("For moving effects", "للأوضاع المتحركة"),
    "apply": ("Apply", "تطبيق"), "undo": ("Back to first settings", "استعادة الإعدادات الأولى"),
    "undo_tip": ("Restores the lighting found when the app opened", "يستعيد الإضاءة كما كانت عند فتح البرنامج"),
    "applied": ("Applied", "تم التطبيق"), "undone": ("First settings restored", "تمت استعادة الإعدادات الأولى"),
    # key colors
    "paint_hint": ("Pick a color, then click or drag over the keys. Right-click turns a key off.",
                   "اختر لونًا، ثم انقر على المفاتيح أو اسحب المؤشر فوقها. النقر بالزر الأيمن يطفئ المفتاح."),
    "paint_color": ("Paint color", "لون التلوين"), "all": ("All keys", "كل المفاتيح"), "arrows": ("Arrows", "الأسهم"),
    "all_off": ("All off", "إطفاء الكل"), "first_colors": ("First colors", "استعادة الألوان الأولى"),
    "first_colors_tip": ("Brings back the colors found when the app opened; press Apply after it",
                         "يستعيد الألوان كما كانت عند فتح البرنامج، ثم اضغط «تطبيق»"),
    # key functions
    "map_hint": ("Click a key, then choose what it does. Changed keys are red.",
                 "انقر على مفتاح، ثم اختر وظيفته. تظهر المفاتيح المعدّلة باللون الأحمر."),
    "pick_key": ("Choose a key above", "اختر مفتاحًا من الأعلى"), "does": ("Key {} does", "وظيفة المفتاح {}"),
    "original": ("Its original function", "الوظيفة الأصلية"), "key": ("Another key or shortcut", "مفتاح آخر أو اختصار"),
    "media": ("Sound, media and apps", "الصوت والوسائط والبرامج"), "macro": ("Macro", "ماكرو"), "nothing": ("Nothing", "بلا وظيفة"),
    "with": ("Together with", "مع"), "key_row": ("Key", "المفتاح"), "media_row": ("Function", "الوظيفة"),
    "times": ("Times to play", "عدد مرات التنفيذ"), "no_macros": ("No macros yet. Record one in Macros.", "لا توجد وحدات ماكرو بعد. سجّل واحدة من صفحة «وحدات الماكرو»."),
    "map_reset": ("All keys to original", "استعادة كل الوظائف الأصلية"),
    "map_reset_tip": ("Press Apply after it", "ثم اضغط «تطبيق»"), "empty_slot": ("Macro {} (empty)", "ماكرو {} (فارغ)"),
    "play": ("Play / pause", "تشغيل / إيقاف مؤقت"), "stop": ("Stop", "إيقاف"), "prev": ("Previous track", "المقطع السابق"),
    "next": ("Next track", "المقطع التالي"), "vol_down": ("Volume down", "خفض الصوت"), "vol_up": ("Volume up", "رفع الصوت"),
    "mute": ("Mute", "كتم الصوت"), "player": ("Media player", "مشغّل الوسائط"), "calc": ("Calculator", "الآلة الحاسبة"),
    "files": ("Files", "الملفات"), "mail": ("Mail", "البريد"), "web": ("Browser", "المتصفح"),
    "web_search": ("Web search", "بحث في الويب"), "web_back": ("Browser back", "المتصفح: رجوع"),
    "web_forward": ("Browser forward", "المتصفح: تقدّم"), "web_refresh": ("Browser refresh", "المتصفح: تحديث"),
    "sleep": ("Sleep", "وضع السكون"), "power": ("Power off", "إيقاف تشغيل الجهاز"),
    # macros
    "macro_hint": ("Record a series of key presses, then give the macro to a key in Key functions.",
                   "سجّل سلسلة من ضغطات المفاتيح، ثم عيّن الماكرو لأحد المفاتيح من صفحة «وظائف المفاتيح»."),
    "new_macro": ("New macro", "ماكرو جديد"), "macro_name": ("Name", "الاسم"), "macro_n": ("Macro {}", "ماكرو {}"),
    "timing": ("Keep my timing", "الاحتفاظ بتوقيت الكتابة"), "timing_sub": ("Off plays it as fast as possible", "عند إيقافه يُنفَّذ الماكرو بأقصى سرعة"),
    "record": ("Record", "تسجيل"), "recording": ("Recording… {} — click to finish", "جارٍ التسجيل… {} — انقر للإنهاء"),
    "saved_macros": ("Macros on the keyboard", "وحدات الماكرو المحفوظة على اللوحة"), "presses": ("{} key presses", "عدد الضغطات: {}"),
    "delete": ("Delete", "حذف"), "macro_saved": ("Macro saved on the keyboard", "تم حفظ الماكرو على لوحة المفاتيح"),
    "macro_full": ("No room for more macros; delete one first", "لا توجد مساحة لماكرو جديد، احذف واحدًا أولًا"),
    "macro_none": ("No keys were pressed", "لم يُضغط أي مفتاح"),
    # sound lights
    "audio": ("Lights follow the sound", "تفاعل الإضاءة مع الصوت"),
    "audio_sub": ("Works while the app is open, then your lighting comes back", "يعمل ما دام البرنامج مفتوحًا، ثم تعود إضاءتك السابقة"),
    "profile_now": ("Profile {}", "الملف {}"),
    # keys and clock
    "key_settings": ("Keys", "المفاتيح"), "winlock": ("Lock the Windows key", "قفل مفتاح Windows"),
    "winlock_sub": ("Avoids leaving a game by accident", "لتجنب الخروج من اللعبة عن طريق الخطأ"),
    "swap": ("Swap WASD with the arrows", "تبديل WASD مع الأسهم"), "nkro": ("N-key rollover", "الضغط المتعدد (N-Key)"),
    "nkro_sub": ("Registers many keys pressed together", "يسجّل ضغط عدة مفاتيح في الوقت نفسه"),
    "rate": ("Polling rate", "معدل الاستجابة"), "rate_sub": ("Higher responds faster", "القيمة الأعلى استجابتها أسرع"),
    "clock": ("Screen clock", "ساعة الشاشة"), "sync_row": ("Set from this computer", "ضبطها على وقت الحاسوب"),
    "sync": ("Sync now", "ضبط الآن"), "synced": ("Clock set to {}", "تم ضبط الساعة على {}"),
    # info
    "identity": ("Identity", "الهوية"), "status": ("Status", "الحالة"), "model": ("Model", "الطراز"),
    "maker": ("Manufacturer", "الشركة المصنّعة"), "type": ("Type", "النوع"),
    "type_v": ("Keyboard with color screen", "لوحة مفاتيح بشاشة ملونة"), "usb_id": ("USB ID", "معرّف USB"),
    "firmware": ("Firmware", "إصدار البرنامج الثابت"),
    "battery": ("Battery", "البطارية"),
    "charging": ("{}%, charging", "{}%، قيد الشحن"),
    "connection": ("Connection", "الاتصال"), "wired": ("USB cable (port {})", "كابل USB (منفذ {})"),
    "receiver": ("Wireless receiver", "المستقبِل اللاسلكي"), "receiver_v": ("Connected, firmware {}", "متصل، الإصدار {}"),
    "none": ("Not connected", "غير متصل"), "screen_v": ("{}×{}, up to {} frames", "{}×{}، الحد الأقصى للصور: {}"),
    "profile": ("Active profile", "الملف النشط"), "unknown": ("Unknown", "غير معروف"),
    # errors
    "e_perm": ("No permission for the keyboard. Install 70-k708.rules and reconnect the cable.",
               "لا توجد صلاحية للوصول إلى لوحة المفاتيح. ثبّت ملف 70-k708.rules ثم أعد توصيل الكابل."),
    "e_missing": ("Keyboard not connected. Plug in the cable and press reload.", "لوحة المفاتيح غير متصلة. وصّلها بالكابل ثم اضغط زر إعادة القراءة."),
    "e_other": ("Something went wrong: {}", "حدث خطأ: {}"),
}
MODES = {
    "static": ("Static", "ثابت"), "breathing": ("Breathing", "تنفّس"), "spectrum": ("Spectrum", "ألوان متغيرة"),
    "traverse": ("Traverse", "عبور"), "rain": ("Rain", "مطر"), "ripples": ("Ripples on key press", "تموّج عند الضغط"),
    "stars": ("Stars", "نجوم"), "reaction": ("Reaction to key press", "تفاعل مع الضغط"), "stream": ("Stream", "تيار"),
    "corrugated": ("Corrugated", "تعرّج"), "cartoon": ("Cartoon", "رسوم متحركة"), "wave": ("Wave", "موجة"),
    "serpentine": ("Serpentine", "متعرّج كالأفعى"), "roll": ("Roll", "دوران"), "flowers": ("Flowers", "زهور"),
    "scan": ("Scan", "مسح"), "surmount": ("Surmount", "تخطّي"), "speed": ("Speed", "سرعة"),
    "custom": ("Custom", "مخصّص"), "off": ("Off", "مطفأة"),
}


def t(key, *args):
    return T[key][lang == "ar"].format(*args)


def mode(name):
    return MODES[name][lang == "ar"]


def load():
    global lang
    try:
        lang = "en" if json.loads(FILE.read_text()).get("language") == "en" else "ar"
    except (OSError, ValueError, AttributeError):
        lang = "ar"


def choose(new):
    global lang
    lang = new
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"language": new}))
