# بهنام مدرن — Behnam Modern

تک‌فایل قلم فارسی/انگلیسی **بهنام مدرن** (`BehnamModern.ttf`) — بر پایهٔ **وزیرمتن**
(ساختار ساده و خوانا، اثر صابر راستی‌کردار، SIL OFL 1.1) با نقطه‌های **مربعِ گردِ**
بازطراحی‌شده به‌عنوان امضای بصری قلم.

## نصب

روی ویندوز: روی `BehnamModern.ttf` راست‌کلیک → **Install**
(یا کپی در `C:\Windows\Fonts`). روی مک/لینوکس هم با Font Book / `fc-cache` نصب می‌شود.

## محتوا

- الفبای کامل فارسی و عربی با هر چهار شکل چسبان (ابتدایی، میانی، پایانی، جدا)
- لاتین کامل (A–Z، a–z) هم‌خانواده با فارسی
- ارقام **هم‌عرض** (tabular) در هر سه رسم‌الخط: `0123456789`، `۰۱۲۳۴۵۶۷۸۹`، `٠١٢٣٤٥٦٧٨٩`
- نشانه‌گذاری کامل رایج، نیم‌فاصله (ZWNJ)، کشیده و حرکات با جای‌گذاری درست (GSUB/GPOS وزیرمتن)
- برگ نمونه: [`samples/specimens/behnam-modern.png`](samples/specimens/behnam-modern.png)
  و صفحهٔ نمایشی تعاملی در [`samples/index.html`](samples/index.html)

## بازسازی

```bash
pip install --target .venv fonttools shapely pillow uharfbuzz brotli
# فایل پایهٔ وزیرمتن استاتیک را از ریپوی وزیرمتن بگیرید:
#   github.com/rastikerdar/vazirmatn → fonts/ttf/Vazirmatn-Regular.ttf
PYTHONPATH=.venv python3 tools/build_modern.py --base /path/to/Vazirmatn-Regular.ttf
```

سازنده فقط دورخط نقطه‌ها را با شکل پارامتریک جایگزین می‌کند؛ بقیهٔ دورخط‌ها،
فاصله‌گذاری و قابلیت‌های OpenType دست‌نخورده از پایه می‌آیند تا فایل روی همهٔ
سیستم‌ها (از جمله ویندوز) بی‌عیب نصب شود.

## مجوز

SIL OFL 1.1 — متن کامل در [`OFL.txt`](OFL.txt). این قلم مشتق از وزیرمتن است؛
اعتبار طراحی پایه با صابر راستی‌کردار و پروژهٔ وزیرمتن است.
