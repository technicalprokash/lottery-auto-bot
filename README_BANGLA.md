# লটারি অটো ভিডিও বট (ব্যাকএন্ড ড্যাশবোর্ডসহ)

এই প্যাকেজে সম্পূর্ণ অটোমেটিক বট এবং একটি লাইভ ব্যাকএন্ড ড্যাশবোর্ড আছে।

## ফাইল তালিকা
- `bot.py` — মূল অটোমেশন বট (PDF ডাউনলোড → Google Docs আপডেট → Gemini TTS অডিও → FFmpeg ভিডিও → YouTube আপলোড + `status.json` লগ)
- `.github/workflows/lottery_bot.yml` — প্রতিদিন ১:১৫ PM, ৬:১৫ PM ও ৮:১৫ PM (IST) অটো রান এবং `status.json` অটো সেভ
- `dashboard/index.html` — আপনার লাইভ ব্যাকএন্ড ড্যাশবোর্ড (মোবাইল ও ল্যাপটপ থেকে দেখার জন্য)
- `status.json` — বটের লাইভ স্ট্যাটাস ও হিস্ট্রি ডেটা
- `requirements.txt` — প্রয়োজনীয় Python প্যাকেজ

## সেটআপ ধাপ
1. এই ZIP ফাইলটি Extract করে সব ফাইল (`.github` ফোল্ডারসহ) আপনার GitHub রিপোজিটরিতে আপলোড করুন।
2. GitHub রিপোজিটরির **Settings → Secrets and variables → Actions → New repository secret**-এ গিয়ে নিচের ৫টি Secret যোগ করুন:
   - `GEMINI_API_KEY`
   - `DOC_ID` (`1mLxzNuLTaXMrQe4nBppAaFtMRKWBg2Ppy8K-euuGqHc`)
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `GOOGLE_REFRESH_TOKEN`
3. ব্যাকএন্ড ড্যাশবোর্ড অন করতে: **Settings → Pages → Branch: `main` (`/root`) → Save** করুন।
4. এরপর আপনার ড্যাশবোর্ড লিংক হবে:
   `https://আপনার-ইউজারনেম.github.io/রিপোজিটরি-নাম/dashboard/`
5. একবার **Actions → Daily Lottery Auto Video Bot → Run workflow** ক্লিক করে টেস্ট করুন।
