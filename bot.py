import os
import json
import base64
import datetime
import subprocess
import traceback
from zoneinfo import ZoneInfo

import requests
import fitz  # PyMuPDF
from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# ---------- কনফিগারেশন ----------
IST = ZoneInfo("Asia/Kolkata")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
DOC_ID = os.environ.get("DOC_ID", "1mLxzNuLTaXMrQe4nBppAaFtMRKWBg2Ppy8K-euuGqHc")
CLIENT_ID = os.environ["YOUTUBE_CLIENT_ID"]
CLIENT_SECRET = os.environ["YOUTUBE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["GOOGLE_REFRESH_TOKEN"]

TEXT_MODEL = "gemini-3.6-flash"
TTS_MODEL = "gemini-3.8-flash-tts"
VOICE_NAME = "Algenib"
STATUS_FILE = "status.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36"
}


def now_ist():
    return datetime.datetime.now(IST)


def load_status():
    if os.path.exists(STATUS_FILE):
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "last_updated": "",
        "overall_status": "idle",
        "current_slot": "",
        "current_date": "",
        "current_step": "",
        "latest_pdf_url": "",
        "latest_doc_url": f"https://docs.google.com/document/d/{DOC_ID}/edit",
        "latest_video_url": "",
        "latest_title": "",
        "latest_first_prize": "",
        "steps": [],
        "history": [],
        "error": ""
    }


def save_status(status):
    status["last_updated"] = now_ist().strftime("%Y-%m-%d %I:%M:%S %p IST")
    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=2)


def log_step(status, step_name, state, detail=""):
    ts = now_ist().strftime("%I:%M:%S %p")
    status["current_step"] = step_name
    status["steps"].append({
        "time": ts,
        "step": step_name,
        "state": state,  # running / ok / error
        "detail": detail
    })
    print(f"[{ts}] [{state.upper()}] {step_name} - {detail}")
    save_status(status)


def get_current_slot():
    now = now_ist()
    hour = now.hour
    if hour < 15:
        slot, slot_bn = "1PM", "দুপুর ১টা"
    elif hour < 19:
        slot, slot_bn = "6PM", "সন্ধ্যা ৬টা"
    else:
        slot, slot_bn = "8PM", "রাত ৮টা"
    return now.strftime("%d-%m-%Y"), now.strftime("%d%m%y"), slot, slot_bn


def download_lottery_pdf(date_str, short_date, slot):
    sources = [
        "https://www.lotterysambad.com/today.php",
        "https://lotterysangbad.com/today-pdf/",
    ]
    slot_tokens = {
        "1PM": ["1pm", "1-pm", "md", "morning", "13"],
        "6PM": ["6pm", "6-pm", "ev", "day", "evening", "18"],
        "8PM": ["8pm", "8-pm", "ni", "night", "20"],
    }[slot]

    pdf_path = f"lottery_{slot}.pdf"

    for url in sources:
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                text = (a.get_text() or "").lower()
                if ".pdf" not in href.lower():
                    continue
                combined = (href + " " + text).lower()
                if any(tok in combined for tok in slot_tokens) and (
                    short_date in href or date_str.replace("-", "") in href or slot.lower() in combined
                ):
                    pdf_url = href if href.startswith("http") else requests.compat.urljoin(url, href)
                    pdf_resp = requests.get(pdf_url, headers=HEADERS, timeout=30)
                    if pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF"):
                        with open(pdf_path, "wb") as f:
                            f.write(pdf_resp.content)
                        return pdf_path, pdf_url
        except Exception as e:
            print(f"⚠️ {url} চেক করতে সমস্যা: {e}")

    raise RuntimeError(f"Valid %PDF not found for {date_str} {slot}")


def extract_pdf_text(pdf_path):
    doc = fitz.open(pdf_path)
    return "\n".join(page.get_text("text") for page in doc)


def convert_pdf_to_jpg(pdf_path):
    doc = fitz.open(pdf_path)
    img_paths = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=200)
        out = f"page_{i+1}.jpg"
        pix.save(out)
        img_paths.append(out)
    return img_paths


def get_google_creds():
    return Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        scopes=[
            "https://www.googleapis.com/auth/documents",
            "https://www.googleapis.com/auth/youtube.upload",
        ],
    )


def generate_script_and_seo(client, pdf_text, date_str, slot, slot_bn):
    prompt = f"""
তুমি একজন প্রফেশনাল বাংলা লটারি রেজাল্ট ইউটিউব নিউজ প্রেজেন্টার ও SEO এক্সপার্ট।
নিচে {date_str} তারিখের {slot_bn} ({slot}) ড্র-এর অফিশিয়াল PDF থেকে পাওয়া টেক্সট দেওয়া হলো:

\"\"\"
{pdf_text[:12000]}
\"\"\"

এই PDF ডেটা ব্যবহার করে শুধুমাত্র নিচের JSON ফরম্যাটে উত্তর দাও (অন্য কোনো লেখা নয়):
{{
  "first_prize": "প্রথম পুরস্কারের নম্বর ও রাশি",
  "doc_update_text": "Google Docs-এ বসানোর জন্য সুন্দরভাবে সাজানো সম্পূর্ণ ফলাফলের সারসংক্ষেপ (১ম থেকে ৫ম পুরস্কার)",
  "voiceover_script": "বাংলায় ৪০-৬০ সেকেন্ডের স্পষ্ট ও প্রাণবন্ত ভয়েসওভার স্ক্রিপ্ট, যা শুনে দর্শক রেজাল্ট বুঝতে পারবেন। কোনো ব্র্যাকেট বা নির্দেশনা রাখবে না।",
  "youtube_title": "আকর্ষণীয় SEO টাইটেল (সর্বোচ্চ ৯৫ অক্ষর, তারিখ ও সময়সহ)",
  "youtube_description": "প্রফেশনাল বাংলা ও ইংরেজি মিক্সড ডেসক্রিপশন, ডিসক্লেইমার ও হ্যাশট্যাগসহ",
  "youtube_tags": ["lottery sambad", "dear lottery result", "nagaland state lottery"]
}}
"""
    resp = client.models.generate_content(
        model=TEXT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(resp.text)


def update_google_doc(creds, doc_id, date_str, slot_bn, data):
    docs = build("docs", "v1", credentials=creds)
    doc = docs.documents().get(documentId=doc_id).execute()
    body_content = doc["body"]["content"]
    end_index = body_content[-1]["endIndex"] - 1

    new_content = (
        f"লটারি রেজাল্ট আপডেট: {date_str} | {slot_bn}\n"
        f"প্রথম পুরস্কার: {data['first_prize']}\n\n"
        f"{data['doc_update_text']}\n\n"
        f"--- ভয়েসওভার স্ক্রিপ্ট ---\n{data['voiceover_script']}\n"
    )

    requests_body = []
    if end_index > 1:
        requests_body.append({
            "deleteContentRange": {"range": {"startIndex": 1, "endIndex": end_index}}
        })
    requests_body.append({
        "insertText": {"location": {"index": 1}, "text": new_content}
    })
    docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests_body}).execute()


def generate_tts_audio(client, script_text, out_wav="voiceover.wav"):
    resp = client.models.generate_content(
        model=TTS_MODEL,
        contents=script_text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE_NAME)
                )
            ),
        ),
    )
    for part in resp.candidates[0].content.parts:
        if getattr(part, "inline_data", None) and part.inline_data.data:
            audio_bytes = part.inline_data.data
            if isinstance(audio_bytes, str):
                audio_bytes = base64.b64decode(audio_bytes)
            with open(out_wav, "wb") as f:
                f.write(audio_bytes)
            return out_wav
    raise RuntimeError("TTS থেকে কোনো অডিও ডেটা পাওয়া যায়নি।")


def build_video(img_paths, audio_path, out_mp4="final_video.mp4"):
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", audio_path
    ]).decode().strip()
    total_dur = max(float(probe), 10.0)
    per_img = total_dur / len(img_paths)

    with open("images.txt", "w", encoding="utf-8") as f:
        for img in img_paths:
            f.write(f"file '{os.path.abspath(img)}'\n")
            f.write(f"duration {per_img:.2f}\n")
        f.write(f"file '{os.path.abspath(img_paths[-1])}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", "images.txt",
        "-i", audio_path,
        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", out_mp4
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def upload_to_youtube(creds, video_path, data):
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": data["youtube_title"][:98],
            "description": data["youtube_description"],
            "tags": data.get("youtube_tags", [])[:20],
            "categoryId": "22",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    res = req.execute()
    return f"https://youtu.be/{res['id']}"


def main():
    status = load_status()
    date_str, short_date, slot, slot_bn = get_current_slot()
    status["overall_status"] = "running"
    status["current_slot"] = f"{slot} ({slot_bn})"
    status["current_date"] = date_str
    status["steps"] = []
    status["error"] = ""
    save_status(status)

    try:
        log_step(status, "১. PDF ডাউনলোড", "running", f"{date_str} {slot_bn} রেজাল্ট খোঁজা হচ্ছে...")
        pdf_path, pdf_url = download_lottery_pdf(date_str, short_date, slot)
        status["latest_pdf_url"] = pdf_url
        log_step(status, "১. PDF ডাউনলোড", "ok", f"ডাউনলোড সফল: {pdf_url}")

        log_step(status, "২. PDF টেক্সট ও ছবি তৈরি", "running", "পৃষ্ঠাগুলো JPG-তে রূপান্তর হচ্ছে...")
        pdf_text = extract_pdf_text(pdf_path)
        img_paths = convert_pdf_to_jpg(pdf_path)
        log_step(status, "২. PDF টেক্সট ও ছবি তৈরি", "ok", f"{len(img_paths)} টি পেজ প্রস্তুত")

        log_step(status, "৩. Gemini AI স্ক্রিপ্ট ও SEO", "running", f"{TEXT_MODEL} দিয়ে বিশ্লেষণ চলছে...")
        client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})
        data = generate_script_and_seo(client, pdf_text, date_str, slot, slot_bn)
        status["latest_title"] = data.get("youtube_title", "")
        status["latest_first_prize"] = data.get("first_prize", "")
        log_step(status, "৩. Gemini AI স্ক্রিপ্ট ও SEO", "ok", f"১ম পুরস্কার: {data.get('first_prize', '')}")

        log_step(status, "৪. Google Docs আপডেট", "running", "ডক্স টেম্পলেট আপডেট হচ্ছে...")
        creds = get_google_creds()
        update_google_doc(creds, DOC_ID, date_str, slot_bn, data)
        log_step(status, "৪. Google Docs আপডেট", "ok", "টেম্পলেট আপডেট সম্পন্ন")

        log_step(status, "৫. বাংলা ভয়েসওভার তৈরি", "running", f"{TTS_MODEL} ({VOICE_NAME}) দিয়ে অডিও তৈরি...")
        audio_path = generate_tts_audio(client, data["voiceover_script"])
        log_step(status, "৫. বাংলা ভয়েসওভার তৈরি", "ok", "voiceover.wav প্রস্তুত")

        log_step(status, "৬. ভিডিও রেন্ডার (FFmpeg)", "running", "1920x1080 ফুল এইচডি ভিডিও তৈরি হচ্ছে...")
        video_path = build_video(img_paths, audio_path)
        log_step(status, "৬. ভিডিও রেন্ডার (FFmpeg)", "ok", "final_video.mp4 প্রস্তুত")

        log_step(status, "৭. YouTube পাবলিশ", "running", "ভিডিও আপলোড হচ্ছে...")
        video_url = upload_to_youtube(creds, video_path, data)
        status["latest_video_url"] = video_url
        log_step(status, "৭. YouTube পাবলিশ", "ok", f"পাবলিশ সম্পন্ন: {video_url}")

        status["overall_status"] = "success"
        status["history"].insert(0, {
            "time": now_ist().strftime("%d-%m-%Y %I:%M %p IST"),
            "slot": f"{slot} ({slot_bn})",
            "status": "success",
            "title": data.get("youtube_title", ""),
            "video_url": video_url,
            "error": ""
        })
        status["history"] = status["history"][:25]
        save_status(status)

    except Exception as e:
        err_msg = str(e)
        status["overall_status"] = "error"
        status["error"] = err_msg
        log_step(status, "ত্রুটি (Error)", "error", err_msg)
        status["history"].insert(0, {
            "time": now_ist().strftime("%d-%m-%Y %I:%M %p IST"),
            "slot": f"{slot} ({slot_bn})",
            "status": "error",
            "title": "",
            "video_url": "",
            "error": err_msg
        })
        status["history"] = status["history"][:25]
        save_status(status)
        traceback.print_exc()
        raise


if __name__ == "__main__":
    main()
