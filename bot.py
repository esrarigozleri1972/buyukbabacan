import telebot
from telebot import types
from telebot import apihelper
import requests
from requests.adapters import HTTPAdapter
from urllib.parse import quote
import html
import os
import io
import time
import gc
import threading

TOKEN = os.getenv("BOT_TOKEN", "8968096720:AAHLtf1sEJMreXWJRf2tOChaCGeg_yiM5A8")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8770418133"))

ZORUNLU_KANAL_USERNAME = "yucetanrim1972"
ZORUNLU_KANAL_CHAT = f"@{ZORUNLU_KANAL_USERNAME}"
ZORUNLU_KANAL_URL = f"https://t.me/{ZORUNLU_KANAL_USERNAME}"

PROXY_URL = os.getenv("PROXY_URL") or None

if PROXY_URL:
    apihelper.proxy = {
        "http": PROXY_URL,
        "https": PROXY_URL
    }

REQUESTS_PROXIES = {
    "http": PROXY_URL,
    "https": PROXY_URL
} if PROXY_URL else None

# Tek oturum (connection pooling) ile gereksiz soket ve CPU yükünü azalt
HTTP_SESSION = requests.Session()
_adapter = HTTPAdapter(pool_connections=4, pool_maxsize=8, max_retries=0)
HTTP_SESSION.mount("http://", _adapter)
HTTP_SESSION.mount("https://", _adapter)
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Connection": "close"
}

bot = telebot.TeleBot(TOKEN, threaded=False)
engellenenler = set()
kullanici_verileri = {}
MAX_KULLANICI_BELLEK = 200
MAX_SONUC_KAYIT = 1500
UYELIK_CACHE_SURESI = 30.0
uyelik_cache = {}


def bellek_temizle(aktif_user_id=None):
    if len(kullanici_verileri) > MAX_KULLANICI_BELLEK:
        silinecekler = [
            uid for uid in kullanici_verileri
            if uid != aktif_user_id
        ][:len(kullanici_verileri) - MAX_KULLANICI_BELLEK]
        for uid in silinecekler:
            kullanici_verileri.pop(uid, None)
    if len(uyelik_cache) > MAX_KULLANICI_BELLEK * 2:
        uyelik_cache.clear()


def kanal_uyesi_mi(user_id):
    if user_id == ADMIN_ID:
        return True
    simdi = time.monotonic()
    cached = uyelik_cache.get(user_id)
    if cached and (simdi - cached[1]) < UYELIK_CACHE_SURESI:
        return cached[0]
    try:
        member = bot.get_chat_member(ZORUNLU_KANAL_CHAT, user_id)
        durum = member.status in ["member", "administrator", "creator"]
        uyelik_cache[user_id] = (durum, simdi)
        return durum
    except Exception:
        return False


def kanal_zorunlu_markup():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("📢 Kanala Katıl (@yucetanrim1972)", url=ZORUNLU_KANAL_URL),
        types.InlineKeyboardButton("✅ Katıldım, Kontrol Et", callback_data="kanal_kontrol")
    )
    return markup


def kanal_uyarisi_gonder(chat_id, message_id=None):
    metin = (
        "🔒 <b>Botu kullanabilmek için kanalımıza abone olmalısınız!</b>\n\n"
        f"👉 Kanal: <b>@{ZORUNLU_KANAL_USERNAME}</b>\n"
        "Katıldıktan sonra <b>✅ Katıldım, Kontrol Et</b> butonuna basın."
    )
    if message_id:
        try:
            bot.edit_message_text(metin, chat_id, message_id, reply_markup=kanal_zorunlu_markup(), parse_mode="HTML")
            return message_id
        except Exception:
            pass
    sent = bot.send_message(chat_id, metin, reply_markup=kanal_zorunlu_markup(), parse_mode="HTML")
    return sent.message_id


def ana_menu_markup():
    markup = types.InlineKeyboardMarkup(row_width=2)
    butonlar = [
        types.InlineKeyboardButton("🔍 TC", callback_data="menu_tc"),
        types.InlineKeyboardButton("⭐ TC PRO", callback_data="menu_tcpro"),
        types.InlineKeyboardButton("📝 AD SOYAD", callback_data="menu_adsoyad"),
        types.InlineKeyboardButton("👨‍👩‍👧‍👦 AİLE", callback_data="menu_aile"),
        types.InlineKeyboardButton("⭐ AİLE PRO", callback_data="menu_ailepro"),
        types.InlineKeyboardButton("🌳 SÜLALE", callback_data="menu_sulale"),
        types.InlineKeyboardButton("📱 TC -> GSM", callback_data="menu_tcgsm"),
        types.InlineKeyboardButton("📞 GSM -> TC", callback_data="menu_gsmtc"),
        types.InlineKeyboardButton("🎓 E-OKUL", callback_data="menu_eokul"),
        types.InlineKeyboardButton("🏠 ADRES", callback_data="menu_adres"),
        types.InlineKeyboardButton("📄 TAPU", callback_data="menu_tapu"),
        types.InlineKeyboardButton("🗺️ ADA PARSEL", callback_data="menu_adaparsel")
    ]
    markup.add(*butonlar)
    return markup


def iptal_markup():
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("❌ İPTAL", callback_data="iptal"))
    return markup


def guvenli_duzenle(chat_id, message_id, text, reply_markup=None):
    if message_id:
        try:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=reply_markup, parse_mode="HTML")
            return message_id
        except Exception:
            pass
    sent = bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode="HTML")
    return sent.message_id


@bot.callback_query_handler(func=lambda call: call.data == "kanal_kontrol")
def callback_kanal_kontrol(call):
    user_id = call.from_user.id
    if user_id in engellenenler:
        bot.answer_callback_query(call.id, "🚫 Botu kullanmanız engellenmiştir.", show_alert=True)
        return

    uyelik_cache.pop(user_id, None)
    if kanal_uyesi_mi(user_id):
        bot.answer_callback_query(call.id, "✅ Abonelik doğrulandı!")
        yeni_id = guvenli_duzenle(call.message.chat.id, call.message.message_id, "✨ <b>Ana Menü:</b>", ana_menu_markup())
        kullanici_verileri[user_id] = {"aktif_mesaj_id": yeni_id}
        bellek_temizle(user_id)
    else:
        bot.answer_callback_query(call.id, "❌ Henüz kanala katılmadınız!", show_alert=True)


@bot.message_handler(commands=['start'])
def send_start(message):
    user_id = message.from_user.id
    if user_id in engellenenler:
        bot.reply_to(message, "🚫 Botu kullanmanız engellenmiştir.")
        return

    try:
        bot.delete_message(message.chat.id, message.message_id)
    except Exception:
        pass

    if not kanal_uyesi_mi(user_id):
        sent_id = kanal_uyarisi_gonder(message.chat.id)
        kullanici_verileri[user_id] = {"aktif_mesaj_id": sent_id}
        bellek_temizle(user_id)
        return

    sent = bot.send_message(message.chat.id, "✨ <b>Ana Menü:</b>", reply_markup=ana_menu_markup(), parse_mode="HTML")
    kullanici_verileri[user_id] = {"aktif_mesaj_id": sent.message_id}
    bellek_temizle(user_id)


@bot.message_handler(commands=['admin'])
def admin_paneli(message):
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "❌ Bu komutu kullanmaya yetkiniz yok.")
        return

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🚫 Kullanıcı Engelle", callback_data="admin_ban"),
        types.InlineKeyboardButton("✅ Engel Kaldır", callback_data="admin_unban"),
        types.InlineKeyboardButton("📊 Engellenenler Listesi", callback_data="admin_list"),
        types.InlineKeyboardButton("❌ Paneli Kapat", callback_data="iptal")
    )
    bot.send_message(message.chat.id, "👑 <b>Admin Paneline Hoş Geldiniz</b>\n\nLütfen bir işlem seçin:", reply_markup=markup, parse_mode="HTML")


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_"))
def admin_islem(call):
    if call.from_user.id != ADMIN_ID:
        bot.answer_callback_query(call.id, "❌ Yetkiniz yok!", show_alert=True)
        return

    action = call.data.split("_")[1]
    chat_id = call.message.chat.id

    if action == "ban":
        msg = bot.send_message(chat_id, "✏️ Engellemek istediğiniz kullanıcının <b>ID</b> numarasını yazın:", parse_mode="HTML")
        bot.register_next_step_handler(msg, ban_uygula)
    elif action == "unban":
        msg = bot.send_message(chat_id, "✏️ Engelini kaldırmak istediğiniz kullanıcının <b>ID</b> numarasını yazın:", parse_mode="HTML")
        bot.register_next_step_handler(msg, unban_uygula)
    elif action == "list":
        if not engellenenler:
            bot.answer_callback_query(call.id, "ℹ️ Engellenen kimse yok.", show_alert=True)
        else:
            txt = "🚫 <b>Engellenen Kullanıcılar:</b>\n" + "\n".join([f"• <code>{uid}</code>" for uid in engellenenler])
            bot.send_message(chat_id, txt, parse_mode="HTML")
    bot.answer_callback_query(call.id)


def ban_uygula(message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        uid = int(message.text.strip())
        engellenenler.add(uid)
        bot.reply_to(message, f"✅ <code>{uid}</code> ID'li kullanıcı engellendi.", parse_mode="HTML")
    except Exception:
        bot.reply_to(message, "❌ Geçersiz ID.")


def unban_uygula(message):
    if message.from_user.id != ADMIN_ID:
        return
    try:
        uid = int(message.text.strip())
        if uid in engellenenler:
            engellenenler.remove(uid)
            bot.reply_to(message, f"✅ <code>{uid}</code> ID'li kullanıcının engeli kaldırıldı.", parse_mode="HTML")
        else:
            bot.reply_to(message, "⚠️ Bu kullanıcı zaten engelli değil.")
    except Exception:
        bot.reply_to(message, "❌ Geçersiz ID.")


@bot.callback_query_handler(func=lambda call: call.data == "iptal")
def callback_iptal(call):
    user_id = call.from_user.id
    if not kanal_uyesi_mi(user_id):
        bot.answer_callback_query(call.id, "❌ Önce kanala katılmalısınız!", show_alert=True)
        kanal_uyarisi_gonder(call.message.chat.id, call.message.message_id)
        return

    if user_id in kullanici_verileri:
        for k in ["islem", "ad", "soyad", "il", "sonuclar", "aktif_sayfa"]:
            kullanici_verileri[user_id].pop(k, None)
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    bot.answer_callback_query(call.id, "❌ İşlem iptal edildi.")
    yeni_id = guvenli_duzenle(call.message.chat.id, call.message.message_id, "✨ <b>Ana Menü:</b>", ana_menu_markup())
    kullanici_verileri.setdefault(user_id, {})["aktif_mesaj_id"] = yeni_id
    gc.collect()


@bot.callback_query_handler(func=lambda call: call.data.startswith("menu_"))
def callback_menu(call):
    user_id = call.from_user.id
    if user_id in engellenenler:
        bot.answer_callback_query(call.id, "🚫 Botu kullanmanız engellenmiştir.", show_alert=True)
        return

    if not kanal_uyesi_mi(user_id):
        bot.answer_callback_query(call.id, "❌ Önce @yucetanrim1972 kanalına katılın!", show_alert=True)
        kanal_uyarisi_gonder(call.message.chat.id, call.message.message_id)
        return

    islem = call.data.replace("menu_", "")
    chat_id = call.message.chat.id
    msg_id = call.message.message_id

    bot.clear_step_handler_by_chat_id(chat_id)
    kullanici_verileri[user_id] = {
        "aktif_mesaj_id": msg_id,
        "islem": islem
    }
    bellek_temizle(user_id)

    if islem == "adsoyad":
        guvenli_duzenle(chat_id, msg_id, "✏️ Lütfen <b>AD</b> giriniz (Örn: ROKET):", iptal_markup())
        bot.register_next_step_handler_by_chat_id(chat_id, ad_girildi)
    elif islem == "gsmtc":
        guvenli_duzenle(chat_id, msg_id, "✏️ Lütfen <b>GSM</b> numarası giriniz (Örn: 5550000000):", iptal_markup())
        bot.register_next_step_handler_by_chat_id(chat_id, gsm_girildi)
    elif islem == "adaparsel":
        guvenli_duzenle(chat_id, msg_id, "✏️ Lütfen <b>İL</b> giriniz (Örn: İSTANBUL):", iptal_markup())
        bot.register_next_step_handler_by_chat_id(chat_id, adaparsel_il_girildi)
    else:
        guvenli_duzenle(chat_id, msg_id, "✏️ Lütfen <b>TC Kimlik Numarası</b> giriniz:", iptal_markup())
        bot.register_next_step_handler_by_chat_id(chat_id, tc_girildi)

    bot.answer_callback_query(call.id)


def ad_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    ad = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    kullanici_verileri[user_id]["ad"] = ad
    msg_id = kullanici_verileri[user_id].get("aktif_mesaj_id")
    guvenli_duzenle(chat_id, msg_id, f"✏️ <b>{html.escape(ad)}</b> için <b>SOYAD</b> giriniz (Örn: ATAR):", iptal_markup())
    bot.register_next_step_handler_by_chat_id(chat_id, adsoyad_soyad_girildi)


def adsoyad_soyad_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    soyad = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    ad_en = quote(kullanici_verileri[user_id].get("ad", ""))
    soyad_en = quote(soyad)
    url = f"https://api.ajaxsystems.fun/adsoyad.php?ad={ad_en}&soyad={soyad_en}"
    sorgu_baslat(chat_id, url, user_id)


def gsm_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    gsm = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    gsm_en = quote(gsm)
    url = f"https://api.ajaxsystems.fun/gsmtc.php?gsm={gsm_en}&auth=fire"
    sorgu_baslat(chat_id, url, user_id)


def adaparsel_il_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    il = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    kullanici_verileri[user_id]["il"] = il
    msg_id = kullanici_verileri[user_id].get("aktif_mesaj_id")
    guvenli_duzenle(chat_id, msg_id, f"✏️ <b>{html.escape(il)}</b> için <b>İLÇE</b> giriniz (Örn: KADIKÖY):", iptal_markup())
    bot.register_next_step_handler_by_chat_id(chat_id, adaparsel_ilce_girildi)


def adaparsel_ilce_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    ilce = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    il_en = quote(kullanici_verileri[user_id].get("il", ""))
    ilce_en = quote(ilce)
    url = f"https://api.ajaxsystems.fun/adaparsel.php?il={il_en}&ilce={ilce_en}"
    sorgu_baslat(chat_id, url, user_id)


def tc_girildi(message):
    if not message.text or message.text.startswith("/"):
        return
    user_id = message.from_user.id
    if user_id in engellenenler or user_id not in kullanici_verileri:
        return
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(message.chat.id, kullanici_verileri[user_id].get("aktif_mesaj_id"))
        return

    chat_id = message.chat.id
    tc = message.text.strip()
    try:
        bot.delete_message(chat_id, message.message_id)
    except Exception:
        pass

    islem = kullanici_verileri[user_id].get("islem", "tc")
    tc_en = quote(tc)

    endpoints = {
        "tc": "tc.php",
        "tcpro": "tcpro.php",
        "aile": "aile.php",
        "ailepro": "ailepro.php",
        "sulale": "sulale.php",
        "tcgsm": "tcgsm.php",
        "eokul": "eokul.php",
        "adres": "adres.php",
        "tapu": "tapu.php"
    }

    dosya = endpoints.get(islem, "tc.php")
    url = f"https://api.ajaxsystems.fun/{dosya}?tc={tc_en}"
    sorgu_baslat(chat_id, url, user_id)


def kayit_yok_mu(kayit):
    if not isinstance(kayit, dict):
        return False
    msg_val = str(kayit.get("message", kayit.get("error", ""))).strip().lower()
    if any(x in msg_val for x in ["no records found", "not found", "kayit bulunamadi", "kayıt bulunamadı", "error"]):
        return True
    if kayit.get("success") is False and len(kayit) <= 2:
        return True
    return False


def sorgu_baslat(chat_id, url, user_id):
    # Polling döngüsünü bloklamadan sonuç gelene kadar beklemek için arka planda çalıştır
    t = threading.Thread(target=api_sorgu_calistir, args=(chat_id, url, user_id), daemon=True)
    t.start()


def api_sorgu_calistir(chat_id, url, user_id):
    if not kanal_uyesi_mi(user_id):
        kanal_uyarisi_gonder(chat_id, kullanici_verileri.get(user_id, {}).get("aktif_mesaj_id"))
        return

    msg_id = kullanici_verileri.get(user_id, {}).get("aktif_mesaj_id")
    if msg_id:
        try:
            bot.edit_message_text("⏳ Sonuçlar bekleniyor, lütfen bekleyin...", chat_id, msg_id)
        except Exception:
            pass

    try:
        # timeout=None: yanıt gelene kadar zaman aşımı olmadan bekle
        yanit = HTTP_SESSION.get(url, headers=HTTP_HEADERS, proxies=REQUESTS_PROXIES, timeout=None)
        if yanit.status_code == 200:
            try:
                jdata = yanit.json()
                gercek_veriler = []
                if isinstance(jdata, dict):
                    if kayit_yok_mu(jdata):
                        gercek_veriler = []
                    else:
                        res_data = None
                        for key in ["results", "data", "records", "sonuc", "sonuclar"]:
                            if key in jdata and isinstance(jdata[key], (list, dict)):
                                res_data = jdata[key]
                                break
                        if res_data is None:
                            res_data = jdata

                        if isinstance(res_data, list):
                            gercek_veriler = [x for x in res_data[:MAX_SONUC_KAYIT] if not kayit_yok_mu(x)]
                        elif isinstance(res_data, dict):
                            gercek_veriler = [] if kayit_yok_mu(res_data) else [res_data]
                        else:
                            gercek_veriler = [res_data]
                elif isinstance(jdata, list):
                    gercek_veriler = [x for x in jdata[:MAX_SONUC_KAYIT] if not kayit_yok_mu(x)]
            except Exception:
                gercek_veriler = []

            yanit.close()
            jdata = None

            if not gercek_veriler:
                markup = types.InlineKeyboardMarkup()
                markup.add(types.InlineKeyboardButton("🔙 Ana Menü", callback_data="iptal"))
                yeni_id = guvenli_duzenle(chat_id, msg_id, "❌ Kayıt bulunamadı.", markup)
                if user_id in kullanici_verileri:
                    kullanici_verileri[user_id]["aktif_mesaj_id"] = yeni_id
                return

            formatted_results = []
            for kayit in gercek_veriler:
                if isinstance(kayit, dict):
                    satirlar = []
                    for k, v in kayit.items():
                        if k in ["id", "success", "developer", "version"]:
                            continue
                        if isinstance(v, list):
                            v_str = ", ".join(map(str, v))
                        elif v is None:
                            v_str = "YOK"
                        else:
                            v_str = str(v)
                        satirlar.append(f"├─ {html.escape(str(k).upper())}: {html.escape(v_str)}")
                    satirlar.append("├─ DEVELOPER: @lanetliymis")
                    satirlar.append("└─ VERSION: 4.0")
                    metin = "\n".join(satirlar).strip()
                    if metin:
                        formatted_results.append(metin)
                else:
                    formatted_results.append(f"├─ SONUÇ: {html.escape(str(kayit))}\n├─ DEVELOPER: @lanetliymis\n└─ VERSION: 4.0")

            gercek_veriler = None

            if not formatted_results:
                markup = types.InlineKeyboardMarkup()
                markup.add(types.InlineKeyboardButton("🔙 Ana Menü", callback_data="iptal"))
                yeni_id = guvenli_duzenle(chat_id, msg_id, "❌ Kayıt bulunamadı.", markup)
                if user_id in kullanici_verileri:
                    kullanici_verileri[user_id]["aktif_mesaj_id"] = yeni_id
                return

            if user_id not in kullanici_verileri:
                kullanici_verileri[user_id] = {}
            kullanici_verileri[user_id]["sonuclar"] = formatted_results
            kullanici_verileri[user_id]["aktif_sayfa"] = 0
            sonuclari_goster(chat_id, msg_id, user_id)
            gc.collect()
        else:
            yanit.close()
            yeni_id = guvenli_duzenle(chat_id, msg_id, f"❌ Sunucu Hatası (Kod: {yanit.status_code})", iptal_markup())
            if user_id in kullanici_verileri:
                kullanici_verileri[user_id]["aktif_mesaj_id"] = yeni_id
    except Exception as e:
        yeni_id = guvenli_duzenle(chat_id, msg_id, f"⚠️ Bağlantı Hatası: {html.escape(str(e))}", iptal_markup())
        if user_id in kullanici_verileri:
            kullanici_verileri[user_id]["aktif_mesaj_id"] = yeni_id


def sonuclari_goster(chat_id, message_id, user_id):
    veri = kullanici_verileri.get(user_id, {})
    sonuclar = veri.get("sonuclar", [])
    sayfa = veri.get("aktif_sayfa", 0)
    toplam = len(sonuclar)

    if not sonuclar:
        return

    sonuc_metni = sonuclar[sayfa]
    baslik = f"📄 Sonuçlar — Sayfa {sayfa + 1}/{toplam} (1 kayıt)\n\n👤 KİŞİ #{sayfa + 1}\n{sonuc_metni}"

    markup = types.InlineKeyboardMarkup(row_width=2)
    gecis_butonlari = []
    if sayfa > 0:
        gecis_butonlari.append(types.InlineKeyboardButton("◀️ Önceki", callback_data=f"sayfa_{sayfa - 1}"))
    if sayfa < toplam - 1:
        gecis_butonlari.append(types.InlineKeyboardButton("Sonraki ▶️", callback_data=f"sayfa_{sayfa + 1}"))
    if gecis_butonlari:
        markup.row(*gecis_butonlari)

    markup.add(
        types.InlineKeyboardButton("📄 TXT İndir", callback_data="txt_olarak_gonder"),
        types.InlineKeyboardButton("🔙 Ana Menü", callback_data="iptal")
    )

    yeni_id = guvenli_duzenle(chat_id, message_id, baslik, markup)
    if user_id in kullanici_verileri:
        kullanici_verileri[user_id]["aktif_mesaj_id"] = yeni_id


@bot.callback_query_handler(func=lambda call: call.data.startswith("sayfa_"))
def callback_sayfa_degis(call):
    user_id = call.from_user.id
    if user_id in engellenenler:
        return
    if not kanal_uyesi_mi(user_id):
        bot.answer_callback_query(call.id, "❌ Önce @yucetanrim1972 kanalına katılın!", show_alert=True)
        kanal_uyarisi_gonder(call.message.chat.id, call.message.message_id)
        return
    if user_id not in kullanici_verileri or "sonuclar" not in kullanici_verileri[user_id]:
        bot.answer_callback_query(call.id, "❌ Sonuç bulunamadı!", show_alert=True)
        return

    kullanici_verileri[user_id]["aktif_sayfa"] = int(call.data.split("_")[1])
    sonuclari_goster(call.message.chat.id, call.message.message_id, user_id)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data == "txt_olarak_gonder")
def callback_txt_gonder(call):
    user_id = call.from_user.id
    if user_id in engellenenler:
        return
    if not kanal_uyesi_mi(user_id):
        bot.answer_callback_query(call.id, "❌ Önce @yucetanrim1972 kanalına katılın!", show_alert=True)
        kanal_uyarisi_gonder(call.message.chat.id, call.message.message_id)
        return
    if user_id not in kullanici_verileri or "sonuclar" not in kullanici_verileri[user_id]:
        bot.answer_callback_query(call.id, "❌ Sonuçlar bulunamadı!", show_alert=True)
        return

    sonuclar = kullanici_verileri[user_id]["sonuclar"]
    parcalar = []
    for idx, sonuc in enumerate(sonuclar[:MAX_SONUC_KAYIT], 1):
        temiz_sonuc = html.unescape(sonuc)
        parcalar.append(f"👤 KİŞİ #{idx}\n{temiz_sonuc}\n\n{'=' * 50}\n")
    txt_icerik = "".join(parcalar)
    parcalar.clear()

    dosya = io.BytesIO(txt_icerik.encode("utf-8"))
    dosya.name = "sorgu_sonuclari.txt"
    bot.send_document(call.message.chat.id, dosya, caption=f"📊 Toplam {len(sonuclar)} kayıt")
    dosya.close()
    txt_icerik = None
    gc.collect()
    bot.answer_callback_query(call.id, "✅ TXT hazırlandı.")


print("🤖 Telegram botu çalışıyor...")
while True:
    try:
        # timeout ve long_polling_timeout parametresi verilmedi: kütüphane/sunucu yanıtı gelene kadar bekler
        bot.infinity_polling(skip_pending=True)
    except Exception as e:
        print(f"⚠️ Polling hatası: {e}")
        time.sleep(2)
sleep(2)
