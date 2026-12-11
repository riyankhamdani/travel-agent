import html
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
import requests
from google import genai
from google.genai import types

# --- KONFIGURASI API ---
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TAVILY_API_KEY = os.environ["TAVILY_API_KEY"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")

SEEN_FILE = "seen_alerts.json"
APPLICATION_FILE = "travel_tracker.json"

WIB = timezone(timedelta(hours=7))
NOW_WIB = datetime.now(WIB)
CURRENT_YEAR = NOW_WIB.strftime("%Y")
NEXT_YEAR = str(NOW_WIB.year + 1)
CURRENT_MONTH_YEAR = NOW_WIB.strftime("%B %Y")

# --- KATEGORI RADAR KELILING DUNIA GRATIS (100% UPFRONT / TANPA TALANGAN) ---
TRAVEL_QUERIES = [
    {
        "category": "UPFRONT_TECH_CLOUD_GRANTS",
        "label": "💻 Tech & Cloud Upfront Travel Grant / Fellowship (No Reimbursement)",
        "query": (
            '("fully funded" OR "airfare provided" OR "flights and accommodation provided" OR "visa support") '
            '("AWS" OR "Google" OR "GitHub" OR "Mozilla" OR "Wikimedia" OR "Internet Society" OR "ICANN") '
            '("fellowship" OR "grant" OR "summit" OR "developer") '
            f'("apply" OR "deadline" OR "applications open") {NEXT_YEAR} -reimbursement -reimbursed -closed'
        ),
        "days": 30,
    },
    {
        "category": "UPFRONT_GOV_UN_SHORT_COURSES",
        "label": "🌍 Upfront Gov, UN & International Short Course / Exchange (0 Modal)",
        "query": (
            '("fully funded" OR "round-trip airfare" OR "return airfare") '
            '("visa fees" OR "stipend" OR "living allowance") '
            '("Australia Awards" OR "KOICA" OR "JICA" OR "Erasmus" OR "United Nations" OR "fellowship") '
            f'("apply" OR "deadline") {NEXT_YEAR} -reimbursement -closed -ended'
        ),
        "days": 30,
    },
]

# Blokir domain media sosial & portal agregator spam/clickbait
BLOCKED_DOMAINS = (
    "instagram.com",
    "facebook.com",
    "tiktok.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "pinterest.com",
    "linkedin.com",
    "opportunitiescorners",
    "youthopportunitieshub",
    "opportunitydesk",
    "scholars4dev",
    "webuildvalue",
)

# Filter regex lokal untuk membuang program berbayar & skema talangan (reimbursement)
PAID_PROGRAM_PATTERN = re.compile(
    r"\b("
    r"reimbursement|"
    r"reimbursed|"
    r"reimburse|"
    r"proof\s+of\s+attendance|"
    r"self[- ]funded|"
    r"partial(ly)?\s+funded|"
    r"program\s+fee|"
    r"registration\s+fee|"
    r"application\s+fee|"
    r"delegate\s+fee|"
    r"participation\s+fee|"
    r"accommodation\s+fee|"
    r"processing\s+fee|"
    r"non[- ]refundable\s+fee|"
    r"early[- ]bird\s+ticket|"
    r"aged?\s+1[5-8]\s*[-–to]+\s*4[0-9]"
    r")\b",
    re.IGNORECASE,
)


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def load_tracker() -> dict:
    """Melacak program perjalanan yang sedang dilamar agar bot mengingatkan progresnya."""
    default_state = {
        "active_application": {
            "program_name": None,
            "destination": None,
            "deadline": None,
            "status": None,
        }
    }
    if not os.path.exists(APPLICATION_FILE):
        save_json(APPLICATION_FILE, default_state)
        return default_state
    return load_json(APPLICATION_FILE, default_state)


def normalize_url(raw_url: str) -> str:
    try:
        parsed = urlparse(raw_url.strip())
        if "google." in parsed.netloc.lower() and parsed.path == "/url":
            qs = parse_qs(parsed.query)
            target = qs.get("q", [None])[0] or qs.get("url", [None])[0]
            if target:
                parsed = urlparse(target)
        qs = parse_qs(parsed.query)
        clean_qs = {
            k: v
            for k, v in qs.items()
            if not k.lower().startswith(("utm_", "fbclid", "gclid", "mc_", "ref"))
        }
        return urlunparse((
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            parsed.path.rstrip("/"),
            "",
            urlencode(clean_qs, doseq=True),
            "",
        ))
    except Exception:
        return raw_url.strip().rstrip("/")


def is_recently_alerted(url_key: str, seen_data: dict, cooldown_hours: int = 168) -> bool:
    last_ts = seen_data.get(url_key)
    if not last_ts:
        return False
    return (time.time() - last_ts) < (cooldown_hours * 3600)


def check_active_application(tracker_data: dict):
    app = tracker_data.get("active_application", {})
    name = app.get("program_name")
    if not name:
        return None
    dest = app.get("destination") or "Global"
    deadline = app.get("deadline") or "Cek jadwal"
    status = app.get("status") or "Dalam Proses"
    return (
        f"📌 <b>APLIKASI AKTIF: {html.escape(name)} ({html.escape(dest)})</b>\n"
        f"⏳ Deadline: <code>{html.escape(deadline)}</code> | Status: <b>{html.escape(status)}</b>"
    )


def search_travel_opportunities(seen_data: dict) -> list:
    candidates = []
    batch_urls = set()
    tavily_endpoint = "https://" + "api.tavily.com/search"

    for cfg in TRAVEL_QUERIES:
        try:
            res = requests.post(
                tavily_endpoint,
                json={
                    "api_key": TAVILY_API_KEY,
                    "query": cfg["query"],
                    "search_depth": "advanced",
                    "max_results": 8,
                    "days": cfg["days"],
                    "exclude_domains": list(BLOCKED_DOMAINS),
                },
                timeout=15,
            )
            if res.status_code != 200:
                print(f"[WARN] Tavily status {res.status_code} pada {cfg['category']}")
                continue

            for r in res.json().get("results", []):
                raw_url = r.get("url", "")
                clean_url = normalize_url(raw_url)
                if not clean_url or clean_url in batch_urls:
                    continue

                domain = urlparse(clean_url).netloc.lower()
                if any(bad in domain for bad in BLOCKED_DOMAINS):
                    continue

                if is_recently_alerted(clean_url, seen_data):
                    continue

                title = r.get("title", "No Title")
                snippet = re.sub(r"\s+", " ", r.get("content", "")).strip()
                combined_text = f"{title} {snippet}"

                if PAID_PROGRAM_PATTERN.search(combined_text):
                    continue

                batch_urls.add(clean_url)
                candidates.append({
                    "category": cfg["label"],
                    "title": title,
                    "url": raw_url,
                    "clean_url": clean_url,
                    "snippet": snippet[:700],
                })
        except Exception as e:
            print(f"[WARN] Gagal scan {cfg['category']}: {e}")

    return candidates[:10]


def generate_with_fallback(client, prompt: str, temperature: float = 0.35) -> str:
    preferred = [
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3-flash",
    ]
    excluded = ("embedding", "image", "tts", "audio", "video", "veo", "imagen", "robotics", "computer-use")
    candidate_models = []

    try:
        active = [m.name.replace("models/", "") for m in client.models.list()]
        for pref in preferred:
            if pref in active:
                candidate_models.append(pref)
        for m in active:
            if "gemini" in m and not any(k in m for k in excluded) and m not in candidate_models:
                candidate_models.append(m)
    except Exception as e:
        print(f"[WARN] Gagal list model dinamis ({e}), memakai fallback default.")

    if not candidate_models:
        candidate_models = preferred

    config = types.GenerateContentConfig(
        temperature=temperature,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    for model_name in candidate_models:
        print(f"🔄 Mencoba model: {model_name}")
        for attempt in range(1, 3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
                if response and response.text:
                    print(f"✅ Sukses generate dengan {model_name}")
                    return response.text.strip()
            except Exception as e:
                err_msg = str(e)
                print(f"[WARN] {model_name} percobaan {attempt}/2 gagal: {err_msg[:150]}")
                if any(k in err_msg.lower() for k in ("404", "not found", "deprecated", "limit: 0", "no longer available")):
                    break
                time.sleep((6 * attempt) + random.uniform(1.0, 2.5))

    raise Exception("Seluruh kandidat model Gemini gagal merespons.")


def analyze_with_gemini(candidates: list) -> str:
    client = genai.Client(api_key=GEMINI_API_KEY)
    today_str = datetime.now(WIB).strftime("%d %B %Y")

    prompt = f"""
Kamu adalah kurator spesialis perjalanan 100% GRATIS DI MUKA (UPFRONT ZERO-MODAL / NO REIMBURSEMENT) & sponsor internasional untuk kandidat asal Jakarta, Indonesia (berlatar belakang Data & Cloud/DevOps Engineer, terbuka untuk SEMUA jalur resmi baik umum maupun tech: short course/pertukaran pemerintah & PBB, fellowship/grant vendor cloud, summit profesional gratis daftar, conference speaker direct travel booking, dan hackathon bersponsor).
Tanggal hari ini: {today_str}.

Evaluasi daftar kandidat berikut:
{json.dumps(candidates, indent=2)}

Tugas & Aturan Ketat:
1. ZERO-MODAL & ANTI-REIMBURSEMENT FILTER: Tolak keras semua program yang menggunakan sistem REIMBURSEMENT (peserta wajib beli tiket/hotel dulu baru diganti setelah acara, seperti Linux Foundation/CNCF Travel Fund), program yang tidak menanggung biaya visa, program dengan biaya pendaftaran/delegasi sekecil apa pun, "self-funded"/"partially funded", konferensi umum dengan rentang usia tidak masuk akal (misal 17–47 tahun), serta tautan media sosial/blog agregator tidak resmi. Hanya loloskan halaman resmi penyelenggara yang menanggung dan membelikan tiket pesawat PP + akomodasi DI MUKA (upfront / direct booking).
2. Buang semua program yang deadline-nya sudah lewat sebelum {today_str}.
3. Jika TIDAK ADA peluang 100% gratis di muka (upfront fully funded) yang valid dan masih buka hari ini, jawab persis satu kalimat:
"HOLD / WAIT — Belum ada peluang travel 100% gratis di muka (upfront fully funded) yang valid hari ini."
4. Jika ADA peluang valid:
  - Pilih **1 Target Utama Terbaik** (baik jalur umum maupun tech yang benar-benar gratis daftar & tiket pesawat + akomodasinya dibelikan/ditanggung langsung di muka).
  - Racik **Draf Essay / Motivational Pitch / CFP Abstract (Tap-to-Copy)** dalam bahasa Inggris yang tulus, persuasif, dan natural (maksimal 115 kata) disesuaikan dengan jenis acaranya (jika acara tech/konferensi, tonjolkan pengalaman Data/Cloud/K8s/AI infra; jika acara umum/short course/exchange, tonjolkan dampak komunitas & kolaborasi lintas budaya). Tempatkan murni di dalam tag <code>...</code>.
  - Berikan **3 Langkah Eksekusi Cepat** (dokumen, tenggat, dan tips lolos seleksi).
  - Rangkum maksimal **2–3 peluang cadangan** yang juga 100% gratis di muka di bagian Radar Singkat.
5. WAJIB gunakan ONLY URL persis dari data di atas (jangan mengarang URL).
6. Format output murni memakai tag HTML Telegram (<b>, <i>, <code>). DILARANG memakai Markdown (** atau ```). Escape '<' dan '>' mentah menjadi &lt; atau &gt;.

Gunakan struktur persis ini:

🎯 <b>TARGET UTAMA (100% UPFRONT / FULLY FUNDED)</b>
- <b>[Nama Program / Konferensi / Destinasi]</b>
  💰 <b>Fasilitas Ditanggung:</b> [Tiket PP / Hotel / Visa / Uang Saku — Direct Booking]
  ⏳ <b>Deadline &amp; Syarat:</b> [Info singkat]
  🔗 <b>Link Resmi:</b> [URL persis dari data]

📋 <b>DRAF ESSAY / PITCH APLIKASI (TAP-TO-COPY)</b>
<code>[Isi draf bahasa Inggris siap copas tanpa tanda kutip]</code>

🛠️ <b>LANGKAH EKSEKUSI CEPAT</b>
1. [Langkah 1]
2. [Langkah 2]
3. [Langkah 3]

⚡ <b>RADAR PELUANG CADANGAN (UPFRONT ZERO-FEE)</b>
- <b>[Judul]</b> — [1 kalimat ringkas] ([URL persis dari data])
"""
    return generate_with_fallback(client, prompt, temperature=0.35)


def send_telegram(message: str) -> bool:
    token = TELEGRAM_BOT_TOKEN.strip()
    url = "https://" + "api.telegram.org/bot" + token + "/sendMessage"
    targets = list(
        dict.fromkeys([c.strip() for c in [TELEGRAM_CHAT_ID, TELEGRAM_CHANNEL_ID] if c and c.strip()])
    )
    chunks = [message[i : i + 3800] for i in range(0, len(message), 3800)]
    any_success = False

    for chat_id in targets:
        target_ok = True
        for chunk in chunks:
            payload = {
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            r = requests.post(url, json=payload, timeout=15)
            if r.status_code != 200:
                print(f"[WARN] Gagal kirim HTML ({r.text[:120]}), fallback teks biasa...")
                payload.pop("parse_mode")
                payload["text"] = re.sub(r"<[^>]+>", "", chunk)
                r = requests.post(url, json=payload, timeout=15)
                if r.status_code != 200:
                    target_ok = False
            time.sleep(0.4)
        if target_ok:
            any_success = True

    return any_success


def main():
    seen = load_json(SEEN_FILE, {})
    tracker = load_tracker()

    status_messages = []
    active_app_msg = check_active_application(tracker)
    if active_app_msg:
        status_messages.append(active_app_msg)

    hits = search_travel_opportunities(seen)
    if not hits and not status_messages:
        print("Tidak ada peluang travel 100% gratis di muka baru hari ini.")
        return

    body_parts = []
    if status_messages:
        body_parts.append("\n\n".join(status_messages))

    if hits:
        analysis = analyze_with_gemini(hits)
        if analysis:
            body_parts.append(analysis)
            for item in hits:
                seen[item["clean_url"]] = time.time()
            if len(seen) > 1500:
                sorted_items = sorted(seen.items(), key=lambda kv: kv[1], reverse=True)[:1500]
                seen = dict(sorted_items)
            save_json(SEEN_FILE, seen)
    else:
        body_parts.append(
            "💤 <b>RADAR TRAVEL:</b> HOLD / WAIT — Belum ada program 100% gratis di muka (upfront fully funded) baru hari ini."
        )

    now_wib = datetime.now(WIB).strftime("%d %b %Y %H:%M WIB")
    header = f"✈️ <b>WORLD TRAVEL &amp; SPONSORSHIP RADAR</b>\n📅 {now_wib}\n\n"
    if send_telegram(header + "\n\n---\n\n".join(body_parts)):
        print("✅ Laporan travel & sponsorship berhasil dikirim ke Telegram.")
    else:
        print("[WARN] Gagal mengirim laporan ke Telegram.")


if __name__ == "__main__":
    main()
