import json
import os
import time
import random
from flask import Flask, request, render_template, jsonify, send_file, session, redirect, url_for
import requests as req
from log_in import giris_yap
import requests
import re
from donustur import donustur

from datetime import datetime, timedelta, timezone
from io import BytesIO
from profil_sorgula import profili_sorgula

# Veritabanı modülü
import database as db

from token_manager import token_manager
import uuid

# ╔══════════════════════════════════════════════════════════════════════════════╗
# ║                    🧠 TAM İNSANSI MOD - SON SEVİYE GÜVENLİK                   ║
# ║                                                                              ║
# ║  Instagram'ın ASLA algılayamayacağı, gerçek insan davranışını                ║
# ║  tamamen taklit eden sistem. Token ömrü: SONSUZA KADAR                       ║
# ╚══════════════════════════════════════════════════════════════════════════════╝

import math

# ═══════════════════════════════════════════════════════════════════════════════
# TEMEL BEKLEME SÜRELERİ - Optimize edilmiş (Hız + Güvenlik dengesi)
# ═══════════════════════════════════════════════════════════════════════════════
RATE_LIMIT_MIN = 4.0    # Min bekleme - dengeli
RATE_LIMIT_MAX = 8.0    # Max bekleme - dengeli

PAGE_LIMIT_MIN = 5.0    # Sayfa arası min - optimal
PAGE_LIMIT_MAX = 12.0   # Sayfa arası max - optimal

# ═══════════════════════════════════════════════════════════════════════════════
# SAYFA LİMİTLERİ
# ═══════════════════════════════════════════════════════════════════════════════
MAX_PAGES_THREAD = 20   # Thread okuma limiti
MAX_PAGES_FEED = 4      # Feed okuma limiti

# ═══════════════════════════════════════════════════════════════════════════════
# DM VE MESAJ GÜVENLİĞİ
# ═══════════════════════════════════════════════════════════════════════════════
DM_WAIT_MIN = 18.0      # DM arası minimum - hızlı ama güvenli
DM_WAIT_MAX = 35.0      # DM arası maksimum
GROUP_WAIT_MIN = 60.0   # Grup işlemleri arası minimum
GROUP_WAIT_MAX = 120.0  # Grup işlemleri arası maksimum

# ═══════════════════════════════════════════════════════════════════════════════
# GÜNLÜK VE HAFTALIK İSTEK LİMİTİ
# ═══════════════════════════════════════════════════════════════════════════════
DAILY_REQUEST_LIMIT = 350      # Günlük maksimum API isteği (artırıldı)
HOURLY_REQUEST_LIMIT = 50      # Saatlik maksimum API isteği
_request_count = 0
_hourly_count = 0
_request_date = None
_request_hour = None

# ═══════════════════════════════════════════════════════════════════════════════
# YARDIMCI FONKSİYONLAR
# ═══════════════════════════════════════════════════════════════════════════════
def get_android_id(token_data):
    """Token verisinden android_id al (hem android_id hem android_id_yeni desteklenir)"""
    return token_data.get('android_id') or token_data.get('android_id_yeni', '')

# ═══════════════════════════════════════════════════════════════════════════════
# 🧠 İNSANSI DAVRANIŞ AYARLARI
# ═══════════════════════════════════════════════════════════════════════════════

# Düşünme Molası (kısa duraksama - birisi mesajı okuyor gibi)
THINKING_PAUSE_CHANCE = 0.25   # %25 ihtimalle
THINKING_PAUSE_MIN = 2.0       # 2-6 saniye
THINKING_PAUSE_MAX = 6.0

# Dikkat Dağınıklığı (telefonu bırakıp başka bir şey yapıyor)
DISTRACTION_CHANCE = 0.08      # %8 ihtimalle
DISTRACTION_MIN = 15.0         # 15-45 saniye
DISTRACTION_MAX = 45.0

# Uzun Mola (kahve, tuvalet, telefon çaldı vb.)
LONG_BREAK_CHANCE = 0.03       # %3 ihtimalle
LONG_BREAK_MIN = 60.0          # 1-3 dakika
LONG_BREAK_MAX = 180.0

# Session Molası (45 dk çalışmadan sonra)
SESSION_DURATION = 2700        # 45 dakika
SESSION_BREAK_MIN = 300        # 5 dakika mola
SESSION_BREAK_MAX = 900        # 15 dakika mola
_session_start = None
_session_requests = 0

# ═══════════════════════════════════════════════════════════════════════════════
# 🌙 GECE/GÜNDÜZ MODU - Günün saatine göre aktivite
# ═══════════════════════════════════════════════════════════════════════════════
# Gece (00:00-07:00): Çok yavaş veya dur
# Sabah (07:00-09:00): Yavaş başla
# Gündüz (09:00-22:00): Normal hız
# Akşam (22:00-00:00): Yavaşla

def get_time_multiplier():
    """Günün saatine göre hız çarpanı döndür"""
    hour = datetime.now().hour
    
    if 0 <= hour < 7:      # Gece - çok yavaş
        return 3.0          # 3x yavaş
    elif 7 <= hour < 9:    # Sabah - yavaş
        return 1.8          # 1.8x yavaş
    elif 9 <= hour < 12:   # Sabah - normal+
        return 1.0          # Normal hız
    elif 12 <= hour < 14:  # Öğle - biraz yavaş (yemek saati)
        return 1.3
    elif 14 <= hour < 18:  # Öğleden sonra - en aktif
        return 0.9          # Biraz hızlı
    elif 18 <= hour < 22:  # Akşam - normal
        return 1.1
    else:                  # Gece - yavaşla
        return 2.0          # 2x yavaş

def get_human_typing_delay(text_length):
    """İnsan yazma hızını simüle et (mesaj uzunluğuna göre bekleme)"""
    # Ortalama insan dakikada 40 kelime yazar = saniyede ~3.3 karakter
    typing_time = text_length / 3.3
    # Rastgele varyasyon ekle (%70-130)
    variation = random.uniform(0.7, 1.3)
    return typing_time * variation

def human_sleep(min_sec=None, max_sec=None, action_type="default"):
    """
    🧠 TAM İNSANSI BEKLEME - Gerçek insan davranışını simüle eder
    
    Özellikler:
    - Günün saatine göre hız ayarı
    - Rastgele düşünme molaları
    - Dikkat dağınıklığı simülasyonu
    - Session bazlı uzun molalar
    - Saatlik/günlük limit kontrolü
    """
    global _request_count, _hourly_count, _request_date, _request_hour
    global _session_start, _session_requests
    
    from datetime import date
    
    # ─── Tarih/Saat Kontrolü ───
    today = date.today()
    current_hour = datetime.now().hour
    
    # Günlük sayaç sıfırla
    if _request_date != today:
        _request_date = today
        _request_count = 0
        print(f"📅 Yeni gün başladı - Sayaçlar sıfırlandı")
    
    # Saatlik sayaç sıfırla
    if _request_hour != current_hour:
        _request_hour = current_hour
        _hourly_count = 0
    
    # ─── Session Kontrolü ───
    current_time = time.time()
    if _session_start is None:
        _session_start = current_time
        _session_requests = 0
    
    _session_requests += 1
    session_duration = current_time - _session_start
    
    # 45 dakika çalıştıysa mola ver
    if session_duration > SESSION_DURATION:
        break_time = random.uniform(SESSION_BREAK_MIN, SESSION_BREAK_MAX)
        print(f"🛋️ Session molası: {break_time/60:.1f} dakika dinleniliyor...")
        time.sleep(break_time)
        _session_start = time.time()
        _session_requests = 0
    
    # ─── Limit Kontrolleri ───
    _request_count += 1
    _hourly_count += 1
    
    # Saatlik limit
    if _hourly_count > HOURLY_REQUEST_LIMIT:
        wait_time = random.uniform(300, 600)  # 5-10 dakika bekle
        print(f"⏰ Saatlik limit ({HOURLY_REQUEST_LIMIT}) - {wait_time/60:.1f} dk bekleniyor...")
        time.sleep(wait_time)
        _hourly_count = 0
    
    # Günlük limit
    if _request_count > DAILY_REQUEST_LIMIT:
        print(f"🌙 Günlük limit ({DAILY_REQUEST_LIMIT}) aşıldı - Yarına kadar bekleniyor...")
        # Gece yarısına kadar bekle
        now = datetime.now()
        tomorrow = now.replace(hour=0, minute=0, second=0) + timedelta(days=1)
        wait_seconds = (tomorrow - now).total_seconds()
        time.sleep(min(wait_seconds, 3600))  # En fazla 1 saat bekle
        _request_count = 0
    
    # ─── Temel Bekleme Süresi ───
    min_s = min_sec if min_sec else RATE_LIMIT_MIN
    max_s = max_sec if max_sec else RATE_LIMIT_MAX
    
    # Gün saatine göre çarpan uygula
    time_mult = get_time_multiplier()
    min_s *= time_mult
    max_s *= time_mult
    
    base_sleep = random.uniform(min_s, max_s)
    total_sleep = base_sleep
    
    # ─── İnsansı Davranış Eklemeleri ───
    behavior_log = []
    
    # 1. Düşünme molası (%25)
    if random.random() < THINKING_PAUSE_CHANCE:
        pause = random.uniform(THINKING_PAUSE_MIN, THINKING_PAUSE_MAX)
        total_sleep += pause
        behavior_log.append(f"💭 düşünme: {pause:.1f}s")
    
    # 2. Dikkat dağınıklığı (%8)
    if random.random() < DISTRACTION_CHANCE:
        distraction = random.uniform(DISTRACTION_MIN, DISTRACTION_MAX)
        total_sleep += distraction
        behavior_log.append(f"📱 dikkat dağıldı: {distraction:.1f}s")
    
    # 3. Uzun mola (%3)
    if random.random() < LONG_BREAK_CHANCE:
        long_break = random.uniform(LONG_BREAK_MIN, LONG_BREAK_MAX)
        total_sleep += long_break
        behavior_log.append(f"☕ uzun mola: {long_break:.1f}s")
    
    # Log yazdır (sadece ekstra davranış varsa)
    if behavior_log:
        print(f"🧠 İnsansı davranış: {' + '.join(behavior_log)}")
    
    # Bekle
    time.sleep(total_sleep)
    return total_sleep

# Geriye uyumluluk için alias
def safe_sleep(min_sec=None, max_sec=None, allow_human_break=True):
    """Geriye uyumluluk için - human_sleep'i çağırır"""
    return human_sleep(min_sec, max_sec)

def get_daily_request_count():
    """Günlük istek sayısını döndür"""
    global _request_count
    return _request_count

def get_session_info():
    """Session bilgilerini döndür"""
    global _session_start, _session_requests
    if _session_start:
        duration = time.time() - _session_start
        return {
            "requests": _session_requests,
            "duration_minutes": duration / 60,
            "remaining_minutes": max(0, (SESSION_DURATION - duration) / 60)
        }
    return {"requests": 0, "duration_minutes": 0, "remaining_minutes": 45}

app = Flask(__name__)
app.secret_key = 'seho_admin_panel_secret_key_2024'  # Session için gerekli


ADMIN_PASSWORD = 'seho'  # Admin şifresi

# Not: Artık veritabanı kullanılıyor (database.py)
# Eski JSON dosya yolları (geriye uyumluluk için)
TOKEN_FILE = os.path.join(os.path.dirname(__file__), 'token.json')
TOKENS_FILE = os.path.join(os.path.dirname(__file__), 'tokens.json')

def load_tokens():
    """Tüm tokenleri yükle - Hem yeni format {"accounts": [...]} hem eski format [...] destekler"""
    try:
        with open(TOKENS_FILE, 'r', encoding='utf-8') as dosya:
            data = json.load(dosya)
            
            tokens = []
            # Yeni format: {"accounts": [...]}
            if isinstance(data, dict) and 'accounts' in data:
                tokens = data['accounts']
            # Eski format: [...]
            elif isinstance(data, list):
                tokens = data
            else:
                # Beklenmeyen format
                print(f"Uyarı: tokens.json formatı tanınmıyor: {type(data)}")
                return []
            
            # Eğer token'larda id field'ı yoksa ekle (index + 1)
            for i, token in enumerate(tokens):
                if 'id' not in token:
                    token['id'] = i + 1
            
            return tokens
    except FileNotFoundError:
        return []
    except Exception as e:
        print(f"Tokenler yükleme hatası: {e}")
        return []

def save_tokens(tokens):
    """Tüm tokenleri kaydet - Yeni format {"accounts": [...]} ile kaydeder"""
    try:
        # Eğer tokens bir list ise, id field'larını kontrol et ve ekle
        if isinstance(tokens, list):
            for i, token in enumerate(tokens):
                if 'id' not in token:
                    token['id'] = i + 1
            data = {'accounts': tokens}
        elif isinstance(tokens, dict) and 'accounts' in tokens:
            # Dict format - accounts dizisindeki id'leri kontrol et
            for i, token in enumerate(tokens['accounts']):
                if 'id' not in token:
                    token['id'] = i + 1
            data = tokens
        else:
            # Beklenmeyen format, yine de list olarak kaydet
            token_list = tokens if isinstance(tokens, list) else [tokens]
            for i, token in enumerate(token_list):
                if 'id' not in token:
                    token['id'] = i + 1
            data = {'accounts': token_list}
        
        with open(TOKENS_FILE, 'w', encoding='utf-8') as dosya:
            json.dump(data, dosya, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Tokenler kaydetme hatası: {e}")
        return False

def get_active_token():
    """
    Sıradaki aktif tokeni getir (validasyon YAPMADAN).
    Validasyon işlem sırasında yapılacak.
    """
    tokens = load_tokens()
    for token_data in tokens:
        if token_data.get('is_active', False):
            return token_data
    return None

def validate_token(token_data):
    """
    Token'ın geçerli olup olmadığını LOKAL olarak kontrol et.
    NOT: API çağrısı YAPMIYOR - oturum kapanmasını önlemek için.
    Sadece token formatını kontrol eder.
    """
    try:
        token = token_data.get('token', '')
        # Sadece format kontrolü - API çağrısı yok!
        if token and token.startswith('Bearer IGT:'):
            return True
        return False
    except:
        return False

def load_token_data():
    """Geriye uyumluluk için - aktif tokeni döndür"""
    token_data = get_active_token()
    if token_data:
        return token_data
    return {"token": "", "android_id_yeni": "", "user_agent": ""}

def save_token_data(data):
    """Geriye uyumluluk için - eski token.json kaydetmeyi destekle"""
    try:
        with open(TOKEN_FILE, 'w', encoding='utf-8') as dosya:
            json.dump(data, dosya, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Token kaydetme hatası: {e}")
        return False

# Global değişkenler yok - her zaman dosyadan yükle


def get_comment_usernames(media_id, min_id=None):
    """
    Yorumları çekerken otomatik token failover ile çalışır.
    Geçersiz token bulunursa otomatik olarak diğer tokenları dener.
    Token Manager kullanır.
    """
    # TOKEN MANAGER ile aktif token al
    current_account = token_manager.get_active_token()
    if not current_account:
        print("HATA: Aktif token bulunamadı! Lütfen admin panelinden hesap ekleyin.")
        return set()
    
    max_retries = len(token_manager.get_all_accounts())
    retry_count = 0
    usernames = set()
    
    while retry_count < max_retries:
        current_token = current_account.get('token', '')
        android_id = current_account.get('android_id') or current_account.get('android_id_yeni', '')
        current_user_agent = current_account.get('user_agent', '')
        current_username = current_account.get('username', 'bilinmeyen')
        
        print(f"Yorum çekme - Token kullanılıyor: @{current_username}")
        
        headers = {
            'authorization': current_token,
            'user-agent': current_user_agent,
            'x-ig-app-locale': 'tr_TR',
            'x-ig-device-locale': 'tr_TR',
            'x-ig-mapped-locale': 'tr_TR',
            'x-ig-android-id': f'android-{android_id}',
            'x-ig-app-id': '567067343352427',
            'x-ig-capabilities': '3brTv10=',
            'x-ig-connection-type': 'WIFI',
            'x-fb-connection-type': 'WIFI',
            'accept-language': 'tr-TR, en-US',
            'x-fb-http-engine': 'Liger',
            'x-fb-client-ip': 'True',
            'x-fb-server-cluster': 'True',
        }

        params = {
            'min_id': min_id,
            'sort_order': 'popular',
            'analytics_module': 'comments_v2_feed_contextual_profile',
            'can_support_threading': 'true',
            'is_carousel_bumped_post': 'false',
            'feed_position': '0',
        }

        token_valid = True

        try:
            while True:
                # HTTP isteği gönder
                response = requests.get(
                    f'https://i.instagram.com/api/v1/media/{media_id}/stream_comments/',
                    params=params,
                    headers=headers,
                    timeout=10
                )

                # Token geçersiz mi kontrol et
                if response.status_code in [401, 403]:
                    print(f"✗ Token geçersiz: @{current_username} (HTTP {response.status_code})")
                    token_valid = False
                    
                    # Token Manager ile token'ı geçersiz olarak işaretle
                    token_manager.validate_token(current_account['id'])
                    print(f"Token otomatik pasif yapıldı: @{current_username}")
                    
                    break  # Dış döngüye çık, yeni token dene
                
                # Diğer hataları kontrol et
                if response.status_code != 200:
                    print(f"API Hatası: HTTP {response.status_code}")
                    token_valid = False
                    break

                # Yanıtı satır satır ayır
                lines = response.text.splitlines()

                # Her bir satırı JSON olarak çözümle
                json_data = None
                for line in lines:
                    try:
                        json_data = json.loads(line)
                        # Kullanıcı adlarını topla
                        for comment in json_data.get('comments', []):
                            username = comment.get('user', {}).get('username')
                            if username:
                                usernames.add(username)
                    except json.JSONDecodeError:
                        continue

                # Daha fazla veri var mı?
                if json_data:
                    next_min_id = json_data.get('next_min_id')
                    if not next_min_id:
                        break
                    params['min_id'] = next_min_id
                    # GÜVENLİK: Sayfa değişiminde rastgele bekleme
                    safe_sleep(PAGE_LIMIT_MIN, PAGE_LIMIT_MAX)
                else:
                    break
            
            # Eğer token geçerliyse ve veri çektiyse başarılı
            if token_valid:
                print(f"Başarı! Toplam {len(usernames)} kullanıcı bulundu.")
                return usernames
        
        except Exception as e:
            print(f"Hata oluştu: {e}")
            token_valid = False
        
        # Token geçersizse yeni token dene
        if not token_valid:
            retry_count += 1
            print(f"Sonraki token'a geçiliyor... ({retry_count}/{max_retries})")
            
            # Sonraki token'a geç
            current_account = token_manager.get_next_valid_token(current_account['id'])
            if not current_account:
                print("Tüm tokenlar denendi, hiçbiri çalışmıyor!")
                return usernames
            continue
        else:
            # Başarılı, döngüden çık
            break
    
    return usernames


def get_likers(media_id):
    """
    Beğenenleri çekerken otomatik token failover ile çalışır.
    Geçersiz token bulunursa otomatik olarak diğer tokenları dener.
    Token Manager kullanır.
    """
    # TOKEN MANAGER ile aktif token al
    current_account = token_manager.get_active_token()
    if not current_account:
        print("HATA: Aktif token bulunamadı! Lütfen admin panelinden hesap ekleyin.")
        return []
    
    max_retries = len(token_manager.get_all_accounts())
    retry_count = 0
    all_likers = []
    
    while retry_count < max_retries:
        current_token = current_account.get('token', '')
        android_id = current_account.get('android_id') or current_account.get('android_id_yeni', '')
        current_user_agent = current_account.get('user_agent', '')
        current_username = current_account.get('username', 'bilinmeyen')
        
        print(f"Beğeni çekme - Token kullanılıyor: @{current_username}")
        
        headers = {
            'accept-language': 'tr-TR, en-US',
            'authorization': current_token,
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f'android-{android_id}',
            'user-agent': current_user_agent,
            'x-fb-http-engine': 'Liger',
            'accept-encoding': 'gzip, deflate',
        }
        
        next_max_id = None
        page = 0
        token_valid = True
        
        try:
            while True:
                page += 1
                url = f'https://i.instagram.com/api/v1/media/{media_id}/likers/'
                
                params = {}
                if next_max_id:
                    params['max_id'] = next_max_id
                
                response = requests.get(url, headers=headers, params=params, timeout=15)
                
                # Token geçersiz mi kontrol et
                if response.status_code in [401, 403]:
                    print(f"✗ Token geçersiz: @{current_username} (HTTP {response.status_code})")
                    token_valid = False
                    
                    # Token Manager ile token'ı geçersiz olarak işaretle
                    token_manager.validate_token(current_account['id'])
                    print(f"Token otomatik pasif yapıldı: @{current_username}")
                    
                    break  # Dış döngüye çık, yeni token dene
                
                if response.status_code != 200:
                    print(f"API Hatası: HTTP {response.status_code}")
                    token_valid = False
                    break
                
                data = response.json()
                users = data.get('users', [])
                
                if not users:
                    break
                
                # Kullanıcı bilgilerini ekle
                for user in users:
                    all_likers.append({
                        'username': user.get('username', ''),
                        'full_name': user.get('full_name', ''),
                        'is_private': user.get('is_private', False),
                        'is_verified': user.get('is_verified', False),
                        'profile_pic_url': user.get('profile_pic_url', ''),
                        'pk': user.get('pk', '')
                    })
                
                print(f"Sayfa {page}: {len(users)} kullanıcı alındı (Toplam: {len(all_likers)})")
                
                # Sonraki sayfa var mı?
                next_max_id = data.get('next_max_id')
                if not next_max_id:
                    break
                
                # GÜVENLİK: Rate limiting artırıldı (rastgele)
                safe_sleep(PAGE_LIMIT_MIN, PAGE_LIMIT_MAX)
            
            # Token geçerliyse başarılı
            if token_valid:
                print(f"Başarı! Toplam {len(all_likers)} beğeni bulundu.")
                return all_likers
        
        except Exception as e:
            print(f"Beğeni çekme hatası: {e}")
            token_valid = False
        
        # Token geçersizse yeni token dene
        if not token_valid:
            retry_count += 1
            print(f"Sonraki token'a geçiliyor... ({retry_count}/{max_retries})")
            
            # Sonraki token'a geç
            current_account = token_manager.get_next_valid_token(current_account['id'])
            if not current_account:
                print("Tüm tokenlar denendi, hiçbiri çalışmıyor!")
                return all_likers
            continue
        else:
            # Başarılı, döngüden çık
            break
    
    return all_likers



def get_current_user_info(token, user_agent="Instagram 123.0.0.21.114 Android"):
    """Token sahibinin kullanıcı bilgilerini (PK/ID) al"""
    try:
        # 🧠 İNSANSI MOD: API çağrısı öncesi bekleme
        human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
        
        headers = {
            'authorization': token,
            'user-agent': user_agent,
            'x-ig-app-id': '567067343352427',
        }
        response = req.get('https://i.instagram.com/api/v1/accounts/current_user/?edit=true', 
                          headers=headers, timeout=15)  # Timeout artırıldı
        
        if response.status_code == 200:
            data = response.json()
            return data.get('user', {})
        return None
    except Exception as e:

        print(f"Kullanıcı bilgisi alma hatası: {e}")
        return None


def get_media_info_from_code(code, token_data):
    """
    Shortcode (örn: Cxy...) verilip, postun detaylarını çeker.
    Native conversion yapar (donustur.py kullanmaz çünkü o URL bekliyor).
    """
    try:
        # 🧠 İNSANSI MOD: API çağrısı öncesi bekleme
        human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
        
        # shortcode -> media_id çevrimi (Native)
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_'
        media_id = 0
        for char in code:
            media_id = media_id * 64 + alphabet.index(char)
            
        print(f"DEBUG: Code Çevrildi: {code} -> {media_id}")
        
        url = f'https://i.instagram.com/api/v1/media/{media_id}/info/'
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        
        res = req.get(url, headers=headers, timeout=15)  # Timeout artırıldı
        if res.status_code == 200:
            data = res.json()
            item = data.get('items', [{}])[0]
            if item:
                # Bizim post formatına çevirelim

                return {
                    'id': item.get('id'),
                    'code': item.get('code'),
                    'media_type': item.get('media_type'),
                    'thumbnail_url': item.get('image_versions2', {}).get('candidates', [{}])[0].get('url'),
                    'caption': item.get('caption', {}).get('text', '') if item.get('caption') else '',


                    'like_count': item.get('like_count', 0),
                    'comment_count': item.get('comment_count', 0),
                    'taken_at_date': datetime.fromtimestamp(item.get('taken_at', 0)).strftime('%Y-%m-%d %H:%M:%S'),
                    'likes_hidden': item.get('like_and_view_counts_disabled', False),
                    'comments_disabled': item.get('comments_disabled', False)
                }
        else:
            print(f"Media Info Hatası: {res.status_code}")
            
    except Exception as e:
        print(f"Media Info Çekme Hatası: {e}")
    return None

def get_posts_by_date(user_id, target_date_str, token_data, username="Bilinmiyor"):
    """
    Belirtilen kullanıcının, belirtilen tarihteki gönderilerini bulur.
    target_date_str format: 'YYYY-MM-DD'
    """

    try:
        # HEDEF TARİH AYARI: GMT+3 (Türkiye Saati)
        trt_zone = timezone(timedelta(hours=3))
        
        # 1. String'i parse et (Naive)
        naive_date = datetime.strptime(target_date_str, "%Y-%m-%d")
        
        # 2. Bunu TRT olarak işaretle (Aware)
        start_date_trt = naive_date.replace(tzinfo=trt_zone)
        
        # 3. Bitiş tarihi (Ertesi gün 00:00 TRT)
        end_date_trt = start_date_trt + timedelta(days=1)
        
        # 4. UTC Timestamp'e çevir (Seconds)
        start_ts = start_date_trt.timestamp()
        end_ts = end_date_trt.timestamp()
        
        print(f"Post Tarihi Aranıyor (TRT): {target_date_str} - Hesap: @{username}")
        print(f"Aralık (UTC TS): {start_ts} - {end_ts}")
        
        # Token bilgilerini al
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
            'accept-language': 'tr-TR, en-US'
        }
        
        # Feed çek
        url = f'https://i.instagram.com/api/v1/feed/user/{user_id}/'
        params = {'exclude_comment': 'true'}
        
        matching_posts = []
        next_max_id = None
        more_available = True
        page_count = 0
        
        while more_available and page_count < MAX_PAGES_FEED: # Güvenlik için sınırlandırıldı
            page_count += 1
            if next_max_id:
                params['max_id'] = next_max_id
                
            print(f"   -> Feed Sayfa {page_count} çekiliyor... (MaxID: {next_max_id})")
            
            response = req.get(url, headers=headers, params=params, timeout=15)
            
            if response.status_code != 200:
                print(f"Feed hatası: {response.status_code}")
                break
                

            data = response.json()
            items = data.get('items', [])
            next_max_id = data.get('next_max_id')
            more_available = data.get('more_available', False)
            
            print(f"   -> API Yanıtı: {len(items)} adet post geldi. More: {more_available}, NextID: {next_max_id}")
            
            if not items and page_count == 1:
                # DEBUG: İlk sayfa boşsa, raw yanıtı görelim belki yapı farklıdır
                print(f"   !!! DİKKAT: İlk sayfa boş döndü. Yanıt: {str(data)[:500]}")
            
            if not items:
                print("   -> Bu sayfada item yok.")
                break

            for i, item in enumerate(items):
                taken_at = item.get('taken_at')
                taken_at_dt = datetime.fromtimestamp(taken_at)
                
                # Sadece ilk 3-5 postu detaylı basalım, spam olmasın
                if i < 5:
                    print(f"      [{i}] Post: {taken_at_dt} (TS: {taken_at}) | ID: {item.get('id')} | Pinned: {item.get('is_pinned', False)}")
                
                # DEBUG: Post zamanını göster
                # print(f"Post: {taken_at_dt} (TS: {taken_at})")
                

                


                # Eğer post aralıktan ÇOK YENİ ise (gelecek) -> Devam et
                if taken_at >= end_ts:
                    continue
                    
                # Eğer post aralıktan ÖNCE ise (eski) -> Döngüyü kırabiliriz (Feed genelde sıralıdır)
                # Ancak 'pinned' postlar sırayı bozabilir, o yüzden hemen kırmayalım.
                # Sadece çok çok eskiyse (örn 1 ay) kıralım.
                if taken_at < (start_ts - 2678400): # 1 ay tolerans
                     print("   -> Çok eski postlara gelindi, döngü kesiliyor.")
                     more_available = False
                     break

                # Zaman damgası kontrolü (TAM EŞLEŞME)
                if start_ts <= taken_at < end_ts:
                    print(f"   >>> POST BULUNDU! {taken_at_dt}")
                    matching_posts.append({
                        'id': item.get('id'), # Media ID (örn: 324234...)
                        'code': item.get('code'), # Shortcode (örn: Cxz23...)
                        'media_type': item.get('media_type'),
                        'thumbnail_url': item.get('image_versions2', {}).get('candidates', [{}])[0].get('url'),
                        'caption': item.get('caption', {}).get('text', '') if item.get('caption') else '',
                        'taken_at_date': datetime.fromtimestamp(taken_at).strftime('%Y-%m-%d %H:%M:%S')
                    })
            
            if not next_max_id:
                break
            
            # GÜVENLİK: Sayfa değişiminde rastgele bekleme
            safe_sleep(PAGE_LIMIT_MIN, PAGE_LIMIT_MAX)
        
        return matching_posts
        
    except Exception as e:
        print(f"Post çekme hatası: {e}")
        return []

def extract_usernames_from_text(text):
    """Metin içindeki kullanıcı adlarını (@kullanici veya düz liste) temizler"""
    usernames = set()
    # Satır satır, boşluklara ve @ işaretlerine göre ayır
    words = re.split(r'[\s\n,]+', text)
    for word in words:
        clean = word.strip().replace('@', '').lower()
        # Basit validasyon: çok kısa veya çok uzun, özel karakter içerenleri ele
        if clean and 2 < len(clean) < 30 and re.match(r'^[a-zA-Z0-9_.]+$', clean):
            usernames.add(clean)
    return usernames



    return usernames


def get_inbox(token_data, limit=20):
    """
    Aktif hesabın DM kutusundaki grupları (threads) getirir.
    """
    try:
        # android_id alanını kontrol et (hem android_id hem android_id_yeni desteklenir)
        android_id = token_data.get('android_id') or token_data.get('android_id_yeni', '')
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{android_id}",
            'accept-language': 'tr-TR, en-US'
        }
        
        # Inbox endpoint
        url = 'https://i.instagram.com/api/v1/direct_v2/inbox/'
        params = {
            'visual_message_return_type': 'unseen',
            'persistentBadging': 'true',
            'limit': limit
        }
        
        response = req.get(url, headers=headers, params=params, timeout=15)
        
        # GÜVENLİK: Inbox çekildikten sonra bekleme
        safe_sleep(2, 4)
        
        if response.status_code != 200:
            print(f"Inbox hatası: {response.status_code}")
            print(f"Response: {response.text[:500] if response.text else 'Boş'}")
            print(f"Android ID kullanıldı: {android_id}")
            return []
            
        data = response.json()
        threads = []
        
        for thread in data.get('inbox', {}).get('threads', []):
            # Sadece grup sohbetlerini veya isimlendirilmiş sohbetleri alabiliriz
            # thread_title varsa grup ismidir, yoksa kullanıcı adlarıdır
            thread_title = thread.get('thread_title')
            
            # Eğer başlık yoksa kullanıcı adlarını birleştir
            if not thread_title:
                users = thread.get('users', [])
                if users:
                    thread_title = ", ".join([u.get('username') for u in users[:3]])
                    if len(users) > 3:
                        thread_title += f" ve {len(users)-3} diğer kişi"
            
            threads.append({
                'thread_id': thread.get('thread_id'),
                'thread_title': thread_title,
                'is_group': thread.get('is_group', False),
                'participants_count': len(thread.get('users', []))
            })
            
        return threads
    except Exception as e:
        print(f"Inbox çekme hatası: {e}")
        return []



def get_user_info_simple(user_id, token_data):
    """Basit endpoint ile kullanıcı bilgisi al (Daha hızlı ve stabil)"""
    try:
        # 🧠 İNSANSI MOD: API çağrısı öncesi bekleme
        human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        res = req.get(f'https://i.instagram.com/api/v1/users/{user_id}/info/', headers=headers, timeout=15)
        if res.status_code == 200:
            return res.json().get('user', {})
        return None
    except:
        return None

def get_thread_participants_by_date(token_data, thread_id, target_date_str):
    """
    Belirtilen grupta (thread), belirtilen tarihte link/medya paylaşan kullanıcıları bulur.
    Sayfalama (cursor) yaparak o tarihe kadar geriye gider.
    """
    try:


        # HEDEF TARİH AYARI: GMT+3 (Türkiye Saati)
        # Kullanıcı 30.01.2026 girdiğinde, bu TRT'ye göre 00:00 demektir.
        
        trt_zone = timezone(timedelta(hours=3))
        
        # 1. String'i parse et (Naive)
        naive_date = datetime.strptime(target_date_str, "%Y-%m-%d")
        
        # 2. Bunu TRT olarak işaretle (Aware)
        start_date_trt = naive_date.replace(tzinfo=trt_zone)
        
        # 3. Bitiş tarihi (Ertesi gün 00:00 TRT)
        end_date_trt = start_date_trt + timedelta(days=1)
        
        # 4. UTC Timestamp'e çevir (Instagram API UTC kullanır)
        # .timestamp() metodu aware objelerde otomatik olarak UTC'ye çevirip epoch verir.
        start_ts_sec = start_date_trt.timestamp()
        end_ts_sec = end_date_trt.timestamp()
        
        # Mikrosaniye 
        start_ts_mic = start_ts_sec * 1000000
        end_ts_mic = end_ts_sec * 1000000
        
        # Logları basalım
        print(f"DEBUG: Tarih (TRT): {target_date_str}")
        print(f"DEBUG: Aralık (TRT): {start_date_trt} - {end_date_trt}")
        print(f"DEBUG: Aralık (UTC Timestamp): {start_ts_sec} - {end_ts_sec}")
        print(f"DEBUG: TS Aralık: {start_ts_mic} - {end_ts_mic}")
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
            'accept-language': 'tr-TR, en-US'
        }
        


        participants_map = {} # {user_id: timestamp}
        found_media_codes = [] # [(timestamp, code)]
        
        cursor = None
        has_more = True
        max_pages = MAX_PAGES_THREAD  # 100'den düşürüldü - güvenlik
        page = 0
        total_msg = 0

        while has_more and page < max_pages:
            page += 1
            print(f"-> Sayfa {page} taranıyor... (Cursor: {cursor})")
            
            url = f'https://i.instagram.com/api/v1/direct_v2/threads/{thread_id}/'
            params = {'limit': '50'} # Güvenli limit
            if cursor:
                params['cursor'] = cursor
                
            response = req.get(url, headers=headers, params=params, timeout=15)
            
            if response.status_code != 200:
                print(f"HATA: Thread çekilemedi ({response.status_code})")
                safe_sleep(3, 5)  # Hata durumunda daha uzun bekle
                continue
                
            data = response.json()
            thread = data.get('thread', {})
            messages = thread.get('items', [])
            
            if not messages:
                print("DEBUG: Mesaj listesi boş geldi.")
                break
                
            scan_finished = False # Bu turda bitirip bitirmeyeceğimiz
            
            for msg in messages:
                total_msg += 1
                ts = int(msg.get('timestamp', 0))
                msg_date = datetime.fromtimestamp(ts / 1000000)
                
                # Çok yeni (Aralıktan sonra) -> Atla
                if ts > end_ts_mic:
                    continue
                
                # Çok eski (Aralıktan önce) -> Dur
                if ts < start_ts_mic:
                    print(f"DEBUG: Eski mesajlara gelindi. ({msg_date} < Başlangıç)")
                    scan_finished = True
                    break
                    
                # ARALIK İÇİNDEYİZ
                item_type = msg.get('item_type', '')
                text = msg.get('text', '') or ''
                user_id = str(msg.get('user_id'))
                
                # Gereksiz tipleri atla
                if item_type == 'action_log':
                    continue

                # DEBUG: Her mesajı görelim ne geliyormuş
                print(f"MSG: {msg_date} | User: {user_id} | Type: {item_type} | Text: {text[:15]}")
                

                # TİP KONTROLÜ (Gevşek filtre)
                # generic_xma, xma_media_share, xma_clip, placeholder hepsini yakalamak için
                allowed_keywords = ['media', 'share', 'clip', 'link', 'video', 'image', 'felix', 'raven', 'reel', 'xma', 'placeholder']
                is_valid = False
                
                # 1. Tip isminde anahtar kelime var mı? (action_log hariç, yukarıda eledik)
                if any(k in item_type for k in allowed_keywords):
                    is_valid = True
                    
                # 2. Text içinde link var mı?
                if 'http' in text or 'www.' in text or '.com' in text:
                    is_valid = True
                    

                if is_valid:
                    # Zaman damgasını kaydet
                    participants_map[user_id] = ts
                    print(f"   >>> EKLENDİ! ({len(participants_map)}. kişi)")
                    
                    # 3. Medya Code Yakalama (Otomatik Analiz için)
                    found_code = None
                    
                    # A) Text içinde link
                    if 'instagram.com' in text:
                        match = re.search(r'instagram\.com\/(?:p|reel)\/([\w\-]+)', text)
                        if match: found_code = match.group(1)
                            

                    # B) Media Share / Clip / XMA
                    if not found_code:
                        if item_type == 'media_share':
                            found_code = msg.get('media_share', {}).get('code')
                        elif item_type == 'clip':
                             found_code = msg.get('clip', {}).get('clip', {}).get('code')
                        elif item_type in ['xma_media_share', 'xma_clip', 'generic_xma']:
                            # XMA İçinden URL bulmaya çalışalım
                            try:
                                xma_list = msg.get(item_type, [])
                                if isinstance(xma_list, list) and len(xma_list) > 0:
                                    target_url = xma_list[0].get('target_url', '')
                                    # URL'den code çıkar
                                    # pattern: /p/CODE/ veya /reel/CODE/
                                    match_url = re.search(r'(?:p|reel)\/([\w\-]+)', target_url)
                                    if match_url:
                                        found_code = match_url.group(1)
                            except: pass

                    if found_code:
                        print(f"   >>> POST LİNKİ BULUNDU: {found_code}")
                        found_media_codes.append((ts, found_code))

            if scan_finished:
                break

            # Sayfalama
            cursor = thread.get('oldest_cursor')
            has_more = thread.get('has_older', False)
            if not cursor:
                break
            
            # GÜVENLİK: Her sayfa arasında rastgele bekleme
            safe_sleep(PAGE_LIMIT_MIN, PAGE_LIMIT_MAX)
            
        print(f"Tarama bitti. Toplam {total_msg} mesaj kontrol edildi. {len(participants_map)} kişi bulundu.")
        
        # ID -> Username Çevirme (ZAMANA GÖRE SIRALI)
        
        # 1. Timestamp'e göre sırala (Eskiden yeniye)
        sorted_participants = sorted(participants_map.items(), key=lambda item: item[1])
        
        ordered_usernames = []
        user_map_cache = {}
        
        # Thread içindeki hazır kullanıcılar (Cache)
        for u in thread.get('users', []):
            user_map_cache[str(u.get('pk'))] = u.get('username')
            
        for uid, timestamp in sorted_participants:
            uname = None
            if uid in user_map_cache:
                uname = user_map_cache[uid]
            else:
                # GÜVENLİK: Her API çağrısı öncesi bekleme
                safe_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
                
                # 1. Basit info
                u_info = get_user_info_simple(uid, token_data)
                if u_info: uname = u_info.get('username')
                
                # 2. GraphQL info (Yedek)
                if not uname:
                    try:
                        u_info_2 = profili_sorgula(uid, token_data.get('token'))
                        if u_info_2: uname = u_info_2.get('username')
                    except: pass
            
            if uname:
                # Cachele
                user_map_cache[uid] = uname
                ordered_usernames.append(uname)
                print(f"  > ID Çözüldü: {uid} -> {uname} (TS: {timestamp})")
            else:
                print(f"  ! ID Çözülemedi: {uid}")
                ordered_usernames.append(f"id_{uid}") 
                        
        # En yeniden eskiye (veya tersi)
        # found_media_codes listesini sadece kodlar olarak dön
        # Set yaparak uniq hale getir
        unique_codes = list(set([c[1] for c in found_media_codes]))
        
        return ordered_usernames, unique_codes

    except Exception as e:
        print(f"Grup analizi hatası: {e}")
        return [], []


@app.route('/')
def index():
    """Ana sayfa - Modül seçimi"""
    return render_template('index.html')

@app.route('/get_user_groups', methods=['GET'])
def get_user_groups():
    """Ajax ile kullanıcının gruplarını döndür"""

    token_data = token_manager.get_active_token()
    if not token_data:
        return jsonify({'success': False, 'error': 'Aktif token yok'})
        
    # Sadece grup olanları getirmek için daha fazla çekip filtreleyelim
    all_threads = get_inbox(token_data, limit=100)
    groups = [t for t in all_threads if t.get('is_group')]
    
    return jsonify({'success': True, 'groups': groups})

@app.route('/get_group_participants', methods=['POST'])
def fetch_group_participants():
    """Seçilen tarihte paylaşım yapanları döndür (AJAX)"""
    data = request.json
    thread_id = data.get('thread_id')
    target_date = data.get('target_date')
    
    if not thread_id or not target_date:
        return jsonify({'success': False, 'error': 'Eksik parametre'})
        

    token_data = token_manager.get_active_token()
    
    # ARTIK TUPLE DÖNÜYOR: (Liste, Kodlar)
    result = get_thread_participants_by_date(token_data, thread_id, target_date)
    
    if isinstance(result, tuple):
        usernames = result[0]
        media_codes = result[1]
    else:
        usernames = result
        media_codes = []
            
    # Session'a kaydet (Listeyi JSON serializable yapalım)
    session['detected_group_posts'] = media_codes
    print(f"DEBUG: Session'a kaydedilen postlar: {media_codes}")
    
    # Kullanıcı adlarını metin olarak döndür (textarea için)
    text_content = "\n".join([f"@{u}" for u in usernames])
    
    return jsonify({
        'success': True, 
        'usernames': usernames, 
        'text_content': text_content,
        'count': len(usernames)
    })

@app.route('/otomatik_analiz', methods=['GET', 'POST'])
def otomatik_analiz():
    """
    Yeni Modül: Tarih bazlı otomatik kontrol
    1. Tarih seçimi
    2. Grup logları (kimlerin katıldığını bulmak için)
    3. Otomatik post bulma ve eksik tespiti
    """
    if request.method == 'POST':
        target_date = request.form.get('target_date')
        group_logs = request.form.get('group_logs') # Textarea
        # Thread ID formdan gelmeyebilir, sadece AJAX ile textarea doluyor
        
        if not target_date or not group_logs:
            return render_template('otomatik_result.html', error="Tarih ve Grup Üyeleri listesi boş olamaz.")
            
        # 1. Grup üyelerini loglardan çıkar (Beklenen Katılımcılar)
        expected_users = extract_usernames_from_text(group_logs)
        
        if not expected_users:
            return render_template('otomatik_result.html', error="Listeden hiç kullanıcı adı çıkarılamadı.")

        # 2. Aktif token ve kullanıcı ID bul
        token_data = token_manager.get_active_token()
        if not token_data:
            return render_template('otomatik_result.html', error="Aktif token bulunamadı. Lütfen hesap ekleyin.")
            

        user_info = get_current_user_info(token_data.get('token'), user_agent=token_data.get('user_agent'))
        if not user_info:
            return render_template('otomatik_result.html', error="Kullanıcı bilgileri alınamadı. Token geçersiz olabilir.")
            




        my_user_id = user_info.get('pk')
        my_username = user_info.get('username', 'Bilinmiyor')
        print(f"DEBUG: Otomatik Analiz için Aktif Hesap: @{my_username} (ID: {my_user_id})")
        
        # Seçenekleri al
        check_likes = request.form.get('check_likes')
        check_comments = request.form.get('check_comments')
        
        target_post = None
        
        # A) ÖNCE SESSION'DAKİ GRUP POSTLARINA BAK
        detected_posts = session.get('detected_group_posts', [])
        

        if detected_posts:
            print(f"DEBUG: Grupta {len(detected_posts)} adet link bulundu. Kriterlere uygun olan aranıyor...")
            
            # --- ÖNCEKİ SEÇİMİ HATIRLA ---
            cached_post_key = f"last_post_{target_date}"
            cached_code = session.get(cached_post_key)
            
            # Eğer önceden seçilmiş bir post varsa ve hala listedeyse, öncelik ver
            if cached_code and cached_code in detected_posts:
                print(f"DEBUG: Önceki seçim hatırlandı: {cached_code}, kontrol ediliyor...")
                info = get_media_info_from_code(cached_code, token_data)
                if info:
                    # Kriterleri tekrar kontrol et (Belki durum değişti ama yine de kullanıcı bunu istiyor olabilir)
                    # Şimdilik direkt atayıp geçebiliriz, ama güvenli olsun diye basit kontrol
                    # Eğer çok aykırı değilse kullan
                    target_post = info
                    print(f"   >>> HEDEF POST (ÖNCEKİ SEÇİM) KULLANILIYOR: {target_post['code']}")
                    
            
            # Önceki seçim yoksa veya geçersizse baştan tara
            if not target_post:
                # Tüm bulunan linkleri tek tek kontrol et
                for code in detected_posts:
                    # 1. Medya detaylarını çek
                    info = get_media_info_from_code(code, token_data)
                    
                    if not info:
                        print(f"   -> Post {code} bilgisi alınamadı, geçiliyor.")
                        continue

                    # YENİ: Gizlilik Kontrolü
                    if check_likes and info.get('likes_hidden', False):
                        print(f"   -> Post {code} ELENDİ (Beğeni sayısı gizli)")
                        continue
                    
                    if check_comments and info.get('comments_disabled', False):
                        print(f"   -> Post {code} ELENDİ (Yorumlar kapalı)")
                        continue
                        
                    # 2. Kriter Kontrolü (Beğeni Limiti 91)
                    is_suitable = True
                    
                    if check_likes:
                        l_count = info.get('like_count', 0)
                        if l_count > 91:
                            print(f"   -> Post {code} ELENDİ (Beğeni: {l_count} > 91)")
                            is_suitable = False
                        else:
                            print(f"   -> Post {code} UYGUN (Beğeni: {l_count})")
                    else:
                        # Beğeni seçili değilse her türlü uygundur
                        print(f"   -> Post {code} UYGUN (Beğeni kontrolü kapalı)")
                        
                    if is_suitable:
                        target_post = info
                        # Seçimi kaydet
                        session[cached_post_key] = target_post['code']
                        print(f"   >>> HEDEF POST SEÇİLDİ VE KAYDEDİLDİ: {target_post['code']}")
                        break # Uygun olanı bulduk, döngüden çık
        
        
        # B) (İPTAL EDİLDİ) PROFİL TARAMASI YAPMA
        # Kullanıcı isteği: Sadece grupta paylaşılan YABANCI linki analiz et.
        # Kendi profilimizi taramak yanlış sonuç veriyor.
        
        if not target_post:
            error_msg = f"{target_date} tarihinde GRUP İÇİNDE paylaşılmış uygun bir gönderi bulunamadı."
            if detected_posts and check_likes:
                error_msg += " (Bulunan tüm gönderilerin beğeni sayısı 91'den yüksekti)"
            elif not detected_posts:
                error_msg += " (Grupta hiç link bulunamadı)"
                
            return render_template('otomatik_result.html', error=error_msg)
            
        media_id = target_post['id']
        
        print(f"Analiz edilen post: {target_post['code']} ({media_id}) | Kontrol: Likes={check_likes}, Comments={check_comments}")
        
        # --- Beğeni Kontrolü zaten yukarıda yapıldı, tekrar etmeye gerek yok ---

        liker_usernames = set()
        commenters = set()
        
        # Beğenileri çek (Eğer seçildiyse)
        if check_likes:
            print("   -> Beğeniler çekiliyor...")
            likers = get_likers(media_id)
            liker_usernames = set(l['username'].lower() for l in likers)
            
        # Yorumları çek (Eğer seçildiyse)
        if check_comments:
            print("   -> Yorumlar çekiliyor...")
            commenters = get_comment_usernames(media_id) 
        
        # Etkileşim verenlerin birleşimi
        interacting_users = liker_usernames.union(commenters)
        

        # 5. Eksikleri bul
        exempt_users = load_exempt_users()
        missing_users = []
        for user in expected_users:
            # Muaf listesindeyse GEÇ
            if user in exempt_users:
                continue
                
            if user not in interacting_users:
                missing_users.append(user)
                
        return render_template('otomatik_result.html', 
                             missing_users=sorted(missing_users),
                             total_expected=len(expected_users),
                             total_interacting=len(interacting_users),

                             target_date=target_date,
                             post_info=target_post,
                             group_logs=group_logs,
                             check_likes=check_likes,
                             check_comments=check_comments)

    return render_template('otomatik_form.html')



@app.route('/yorum_analiz', methods=['GET', 'POST'])
def yorum_analiz():
    """Yorum analiz modülü"""
    if request.method == 'POST':
        link = request.form['post_link']
        als = donustur(link)
        media_id = als
        all_usernames = get_comment_usernames(media_id)

        grup_uye = request.form['grup_uye']
        grup_uye_kullanicilar = set(grup_uye.split())

        sponsor = []

        izinli_uye = request.form['izinliler']
        izinli_uyelerr = set(izinli_uye.split())

        updated_eksikler = grup_uye_kullanicilar - izinli_uyelerr - all_usernames - set(sponsor)

        return render_template('yorum_result.html', eksikler=updated_eksikler, toplam=len(grup_uye_kullanicilar))

    return render_template('yorum_form.html')

@app.route('/begeni_analiz', methods=['GET', 'POST'])
def begeni_analiz():
    """Beğeni analiz modülü"""
    if request.method == 'POST':
        try:
            # Form verilerini al
            url = request.form.get('url', '').strip()
            group_members_text = request.form.get('group_members', '').strip()
            
            if not url:
                return render_template('begeni_result.html', error='URL boş olamaz')
            
            if not group_members_text:
                return render_template('begeni_result.html', error='Grup üye listesi boş olamaz')
            
            # Media ID çıkar
            media_id = donustur(url)
            if not media_id:
                return render_template('begeni_result.html', error='Geçersiz Instagram URL\'si')
            
            # Beğenenleri al (çoklu token ile)
            likers = get_likers(media_id)
            
            if not likers:
                return render_template('begeni_result.html', error='Beğeni bulunamadı veya tüm tokenlar geçersiz')
            
            # Grup üyelerini satır satır al ve temizle
            group_members = []
            for line in group_members_text.split('\n'):
                username = line.strip().replace('@', '').lower()
                if username:
                    group_members.append(username)
            
            # Beğenenlerin kullanıcı adlarını al
            likers_usernames = set([liker['username'].lower() for liker in likers])
            
            # Beğenmeyenleri bul
            not_liked = []
            for member in group_members:
                if member not in likers_usernames:
                    not_liked.append(member)
            
            return render_template('begeni_result.html', 
                                 not_liked=not_liked,
                                 group_total=len(group_members),
                                 liked_count=len(group_members) - len(not_liked),
                                 total_likes=len(likers))
            
        except Exception as e:
            return render_template('begeni_result.html', error=str(e))
    
    return render_template('begeni_form.html')




@app.route('/token_al')
def ana_sayfa():
    return render_template('token.html')

@app.route('/giris_yaps', methods=['POST'])
def giris():
    if request.method == 'POST':
        kullanici_adi = request.form['kullanici_adi']
        sifre = request.form['sifre']
        token_degeri, androidid, user_agent = giris_yap(kullanici_adi, sifre)

        print("Sonuç:", token_degeri, androidid)
        
        # Token başarılıysa tokens.json'a ekle/güncelle
        if token_degeri:
            try:
                tokens = load_tokens()
                
                # Aynı kullanıcı adı varsa güncelle, yoksa ekle
                existing_token = None
                for token in tokens:
                    if token['username'] == kullanici_adi:
                        existing_token = token
                        break
                
                if existing_token:
                    # Mevcut token'ı güncelle
                    existing_token['password'] = sifre
                    existing_token['token'] = token_degeri
                    existing_token['android_id_yeni'] = androidid
                    existing_token['user_agent'] = user_agent
                    existing_token['is_active'] = True
                    # Logout bilgilerini temizle
                    existing_token.pop('logout_reason', None)
                    existing_token.pop('logout_time', None)
                    print(f"Token güncellendi: @{kullanici_adi}")
                else:
                    # Yeni token ekle
                    # Önce kullanıcı bilgilerini al
                    try:
                        # 🧠 İNSANSI MOD: Token doğrulama öncesi bekleme
                        human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
                        
                        headers = {
                            'authorization': token_degeri,
                            'user-agent': user_agent,
                            'x-ig-app-id': '567067343352427',
                        }
                        response = req.get('https://i.instagram.com/api/v1/accounts/current_user/?edit=true', 
                                          headers=headers, timeout=15)
                        full_name = ''
                        if response.status_code == 200:
                            user_data = response.json().get('user', {})
                            full_name = user_data.get('full_name', '')
                    except:
                        full_name = ''
                    
                    new_token = {
                        'username': kullanici_adi,
                        'full_name': full_name,
                        'password': sifre,
                        'token': token_degeri,
                        'android_id_yeni': androidid,
                        'user_agent': user_agent,
                        'is_active': True,
                        'added_at': str(datetime.now())
                    }
                    tokens.append(new_token)
                    print(f"Yeni token eklendi: @{kullanici_adi}")
                
                save_tokens(tokens)
            except Exception as e:
                print(f"Token kaydetme hatası: {e}")

        return jsonify({"token": token_degeri, "android_id_yeni": androidid, "user_agent": user_agent})

# ==================== ADMIN PANEL ROUTES ====================

@app.route('/admin')
def admin_panel():
    """Admin panel sayfası - Şifre korumalı"""
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    return render_template('admin.html')

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Admin giriş sayfası"""
    if request.method == 'POST':
        password = request.form.get('password')
        if password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_panel'))
        else:
            return render_template('admin_login.html', error=True)
    return render_template('admin_login.html', error=False)

@app.route('/admin/logout')
def admin_logout():
    """Admin çıkış"""
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))

@app.route('/admin/get_tokens', methods=['GET'])
def get_tokens():
    """Tüm tokenleri getir"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        tokens = load_tokens()
        # Yeni format: accounts array, eski format: direkt array - her ikisini de destekle
        return jsonify({
            'success': True,
            'accounts': tokens,  # Yeni format için
            'tokens': tokens     # Geriye dönük uyumluluk için
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Tokenler yüklenemedi: {str(e)}'
        }), 500

@app.route('/admin/add_token', methods=['POST'])
def add_token():
    """Yeni token ekle"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        
        # Sadece token, android_id ve user_agent gerekli
        required_fields = ['token', 'android_id', 'user_agent']
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'message': 'Eksik alan (token, android_id, user_agent gerekli)'
            }), 400
        
        # Token'dan kullanıcı adını çek
        try:
            # 🧠 İNSANSI MOD: Token doğrulama öncesi bekleme
            human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
            
            headers = {
                'authorization': data['token'],
                'user-agent': data['user_agent'],
                'x-ig-app-id': '567067343352427',
                'x-ig-android-id': f"android-{data['android_id']}"
            }
            response = req.get('https://i.instagram.com/api/v1/accounts/current_user/?edit=true', 
                              headers=headers, timeout=15)
            
            if response.status_code != 200:
                return jsonify({
                    'success': False,
                    'message': 'Token geçersiz! Lütfen geçerli bir token girin.'
                }), 400
            
            user_data = response.json().get('user', {})
            username = user_data.get('username')
            full_name = user_data.get('full_name', '')
            
            if not username:
                return jsonify({
                    'success': False,
                    'message': 'Token geçerli ama kullanıcı adı alınamadı'
                }), 400
                
        except Exception as e:
            return jsonify({
                'success': False,
                'message': f'Token doğrulanamadı: {str(e)}'
            }), 400
        
        tokens = load_tokens()
        
        # Aynı kullanıcı adına sahip token varsa güncelle
        existing_token_index = None
        for i, token in enumerate(tokens):
            if token['username'] == username:
                existing_token_index = i
                break
        
        new_token = {
            'username': username,
            'full_name': full_name,
            'password': data.get('password', ''),  # Şifre kaydediliyor
            'token': data['token'],
            'android_id_yeni': data['android_id'],
            'user_agent': data['user_agent'],
            'is_active': data.get('is_active', True),
            'added_at': data.get('added_at', str(datetime.now()))
            # logout_reason ve logout_time eklenmez - yeni token'da bu bilgiler yok
        }
        
        if existing_token_index is not None:
            tokens[existing_token_index] = new_token
            message = f'@{username} ({full_name}) için token güncellendi'
        else:
            tokens.append(new_token)
            message = f'@{username} ({full_name}) için token eklendi'
        
        save_tokens(tokens)
        
        return jsonify({
            'success': True,
            'message': message,
            'username': username,
            'full_name': full_name
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Token eklenemedi: {str(e)}'
        }), 500

@app.route('/admin/delete_token', methods=['POST'])
def delete_token():
    """Token sil"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        username = data.get('username')
        
        if not username:
            return jsonify({
                'success': False,
                'message': 'Kullanıcı adı belirtilmedi'
            }), 400
        
        tokens = load_tokens()
        tokens = [t for t in tokens if t['username'] != username]
        save_tokens(tokens)
        
        return jsonify({
            'success': True,
            'message': f'{username} için token silindi'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Token silinemedi: {str(e)}'
        }), 500

@app.route('/admin/toggle_token', methods=['POST'])
def toggle_token():
    """Token'ı aktif/pasif yap"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        username = data.get('username')
        
        if not username:
            return jsonify({
                'success': False,
                'message': 'Kullanıcı adı belirtilmedi'
            }), 400
        
        tokens = load_tokens()
        for token in tokens:
            if token['username'] == username:
                token['is_active'] = not token.get('is_active', False)
                
                # Aktif yapılıyorsa logout_reason'u temizle
                if token['is_active']:
                    token.pop('logout_reason', None)
                    token.pop('logout_time', None)
                
                save_tokens(tokens)
                status = 'aktif' if token['is_active'] else 'pasif'
                return jsonify({
                    'success': True,
                    'message': f'{username} için token {status} yapıldı',
                    'is_active': token['is_active']
                })
        
        return jsonify({
            'success': False,
            'message': 'Token bulunamadı'
        }), 404
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Token durumu değiştirilemedi: {str(e)}'
        }), 500

@app.route('/admin/update_token', methods=['POST'])
def update_token():
    """Mevcut token'ı manuel güncelle"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        
        required_fields = ['username', 'token', 'android_id', 'user_agent']
        if not all(field in data for field in required_fields):
            return jsonify({
                'success': False,
                'message': 'Eksik alan'
            }), 400
        
        username = data['username']
        tokens = load_tokens()
        
        # Token'ı bul ve güncelle
        token_found = False
        for token in tokens:
            if token['username'] == username:
                token['token'] = data['token']
                token['android_id_yeni'] = data['android_id']
                token['user_agent'] = data['user_agent']
                # Logout bilgilerini temizle (yeni token girildi)
                token.pop('logout_reason', None)
                token.pop('logout_time', None)
                token_found = True
                break
        
        if not token_found:
            return jsonify({
                'success': False,
                'message': 'Token bulunamadı'
            }), 404
        
        save_tokens(tokens)
        
        return jsonify({
            'success': True,
            'message': f'@{username} için token başarıyla güncellendi'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Token güncellenemedi: {str(e)}'
        }), 500

@app.route('/admin/relogin_token', methods=['POST'])
def relogin_token():
    """Kaydedilen şifre ile tekrar giriş yap ve token'ı yenile"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        username = data.get('username')
        
        if not username:
            return jsonify({
                'success': False,
                'message': 'Kullanıcı adı belirtilmedi'
            }), 400
        
        tokens = load_tokens()
        target_token = None
        
        for token in tokens:
            if token['username'] == username:
                target_token = token
                break
        
        if not target_token:
            return jsonify({
                'success': False,
                'message': 'Token bulunamadı'
            }), 404
        
        if not target_token.get('password'):
            return jsonify({
                'success': False,
                'message': 'Bu hesap için şifre kaydedilmemiş'
            }), 400
        
        # Tekrar giriş yap
        try:
            new_token, new_android_id, new_user_agent = giris_yap(username, target_token['password'])
            
            if not new_token:
                return jsonify({
                    'success': False,
                    'message': 'Giriş başarısız - Kullanıcı adı veya şifre hatalı'
                }), 400
            
            # Token'ı güncelle
            target_token['token'] = new_token
            target_token['android_id_yeni'] = new_android_id
            target_token['user_agent'] = new_user_agent
            target_token['is_active'] = True  # Otomatik aktif yap
            # Logout bilgilerini temizle
            target_token.pop('logout_reason', None)
            target_token.pop('logout_time', None)
            
            save_tokens(tokens)
            
            return jsonify({
                'success': True,
                'message': f'@{username} için token başarıyla yenilendi ve aktif yapıldı!'
            })
            
        except Exception as e:
            return jsonify({
                'success': False,
                'message': f'Giriş hatası: {str(e)}'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Tekrar giriş yapılamadı: {str(e)}'
        }), 500

@app.route('/admin/validate_token', methods=['POST'])
def validate_token_route():
    """Token'ı doğrula"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'message': 'Yetkisiz erişim'}), 401
    
    try:
        data = request.get_json()
        username = data.get('username')
        
        if not username:
            return jsonify({
                'success': False,
                'message': 'Kullanıcı adı belirtilmedi'
            }), 400
        
        tokens = load_tokens()
        for token in tokens:
            if token['username'] == username:
                is_valid = validate_token(token)
                
                # Token geçersizse otomatik deaktif et
                if not is_valid and token.get('is_active', False):
                    token['is_active'] = False
                    token['logout_reason'] = 'Bu hesabın oturumu Instagram\'dan çıkış yapıldı'
                    token['logout_time'] = str(datetime.now())
                    save_tokens(tokens)
                
                return jsonify({
                    'success': True,
                    'is_valid': is_valid,
                    'is_active': token.get('is_active', False)
                })
        
        return jsonify({
            'success': False,
            'message': 'Token bulunamadı'
        }), 404
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Token doğrulanamadı: {str(e)}'
        }), 500

# ==================== DM ANALİZ MODÜLÜ (İSİMALS) ====================

@app.route('/dm_analiz', methods=['GET', 'POST'])
def dm_analiz():
    """DM Grup Paylaşım Analizi - İsimals modülü"""
    if request.method == 'GET':
        return render_template('dm_form.html')
    
    try:
        date_str = request.form['date']
        time_str = request.form['time']
        maxo = request.form.get('max', '50')
        datetime_str = f"{date_str} {time_str}"
        datetime_obj = datetime.strptime(datetime_str, '%Y-%m-%d %H:%M')

        group = request.form['group']
        grup_ids = {
            'begeni1': '340282366841710301281159538622628703126',
            'begeni2': '340282366841710301281160514595477770576',
            'zirveyorum1': '340282366841710301281156982018321100464',
            'zirveyorum2': '340282366841710301281176651461280340717'
        }
        grup_id = grup_ids.get(group)
        if not grup_id:
            return render_template('dm_result.html', error='Geçersiz grup seçimi')

        timestamp_start = int(time.mktime((datetime_obj - timedelta(hours=3)).timetuple()) * 1_000_000)
        timestamp_end = int(time.mktime((datetime_obj + timedelta(days=1) - timedelta(hours=3)).timetuple()) * 1_000_000)

        params = {
            'min_timestamp': str(timestamp_start),
            'max_timestamp': str(timestamp_end),
            'limit': maxo,
            'media_type': 'media_shares',
        }

        # TOKEN MANAGER ile aktif token al
        current_account = token_manager.get_active_token()
        if not current_account:
            return render_template('dm_result.html', error='Aktif token bulunamadı! Lütfen admin panelinden hesap ekleyin.')
        
        max_retries = len(token_manager.get_all_accounts())
        retry_count = 0
        response = None
        
        while retry_count < max_retries:
            try:
                # Şu anki token ile headers oluştur
                android_id = current_account.get('android_id') or current_account.get('android_id_yeni', '')
                current_headers = {
                    'x-ig-app-locale': 'tr_TR',
                    'x-ig-device-locale': 'tr_TR',
                    'x-ig-mapped-locale': 'tr_TR',
                    'x-ig-device-id': '33337356-a663-4d42-9983-6a449cd6f963',
                    'x-ig-android-id': f'android-{android_id}',
                    'x-ig-timezone-offset': '10800',
                    'x-ig-nav-chain': 'MainFeedFragment:feed_timeline:1:cold_start:1717775982.957::',
                    'x-fb-connection-type': 'WIFI',
                    'x-ig-connection-type': 'WIFI',
                    'x-ig-capabilities': '3brTv10=',
                    'x-ig-app-id': '567067343352427',
                    'priority': 'u=3',
                    'user-agent': current_account['user_agent'],
                    'accept-language': 'tr-TR, en-US',
                    'authorization': current_account['token'],
                    'x-fb-http-engine': 'Liger',
                    'x-fb-client-ip': 'True',
                    'x-fb-server-cluster': 'True',
                }
                
                print(f"DM Analiz - Token kullanılıyor: @{current_account['username']}")
                
                response = requests.get(
                    f'https://i.instagram.com/api/v1/direct_v2/threads/{grup_id}/media/',
                    params=params,
                    headers=current_headers,
                    timeout=15
                )
                
                # Başarılı istek
                if response.status_code == 200:
                    print(f"✓ Token başarılı: @{current_account['username']}")
                    break
                
                # Token geçersiz (401, 403, etc.)
                if response.status_code in [401, 403]:
                    print(f"✗ Token geçersiz: @{current_account['username']} - Sonraki token'a geçiliyor")
                    # Token'ı geçersiz olarak işaretle
                    token_manager.validate_token(current_account['id'])
                    
                    # Sonraki token'a geç
                    current_account = token_manager.get_next_valid_token(current_account['id'])
                    if not current_account:
                        return render_template('dm_result.html', error='Tüm tokenlar geçersiz! Lütfen admin panelinden tokenları yenileyin.')
                    
                    retry_count += 1
                    continue
                else:
                    # Diğer hatalar için tekrar dene
                    response.raise_for_status()
                    break
                    
            except requests.RequestException as e:
                print(f"İstek hatası: {e}")
                # Sonraki token'a geç
                current_account = token_manager.get_next_valid_token(current_account['id'])
                if not current_account:
                    return render_template('dm_result.html', error='İstek başarısız ve yedek token bulunamadı.')
                retry_count += 1
                continue
        
        if not response or response.status_code != 200:
            return render_template('dm_result.html', error='API isteği başarısız oldu. Tüm tokenlar denendi.')

        json_data = response.json()

        # API yanıtını kontrol et
        if not json_data:
            return render_template('dm_result.html', error='API\'den boş yanıt alındı')

        items = json_data.get('items', [])
        if not items:
            return render_template('dm_result.html', error='Bu tarihte paylaşım bulunamadı', date_str=datetime_str)

        print(f"API'den {len(items)} öğe alındı")

        results = []

        for item in items:
            try:
                timestamp = item.get('timestamp')
                media = item.get('media', {})
                caption = media.get('caption') if media else None

                # Caption None ise boş dict kullan
                if caption is None:
                    caption = {}

                username = caption.get('user', {}).get('username') if caption and caption.get('user') else None
                profile_picture = caption.get('user', {}).get('profile_pic_url') if caption and caption.get('user') else None
                short_code = media.get('code') if media else None
                user_id_ = item.get('sender_id')
                original_user_id = caption.get('user', {}).get('pk') if caption and caption.get('user') else None

                timestamp = timestamp or "empty"
                username = username or "empty"
                profile_picture = profile_picture or "empty"
                short_code = short_code or "empty"
                user_id_ = user_id_ or "empty"
                original_user_id = original_user_id or "empty"

                # Timestamp güvenli kontrolü
                try:
                    if timestamp and timestamp != "empty":
                        timestamp_seconds = int(timestamp) / 1_000_000
                        item_date = datetime.fromtimestamp(timestamp_seconds)
                        item_date_tr = item_date + timedelta(hours=3)
                    else:
                        item_date_tr = datetime.now()
                except (ValueError, TypeError, OSError) as e:
                    print(f"Timestamp hatası: {e}, bugünün tarihi kullanılıyor")
                    item_date_tr = datetime.now()

                # AKILLI PROFİL SORGULAMA STRATEJİSİ
                if item_date_tr.date() == datetime_obj.date():
                    # Kendi postunu mu paylaşıyor?
                    if user_id_ == original_user_id:
                        # Kendi postu - Kullanıcı adı zaten var!
                        sender_username = str(username)
                        sender_info = "(Kendi postunu paylaştı)"
                        
                        if sender_username != "empty":
                            results.append({
                                'timestamp': timestamp,
                                'username': str(username),
                                'profile_picture': str(profile_picture),
                                'short_code': short_code,
                                'item_date': item_date_tr,
                                'sender_username': sender_username,
                                'sender_info': sender_info
                            })
                    else:
                        # Başkasının postu - Profil sorgulamalıyız
                        try:
                            sender_user_info = profili_sorgula(
                                str(user_id_),
                                current_account['token'],
                                user_agent=current_account.get('user_agent'),
                                ig_user_id=current_account.get('username')
                            )
                            
                            if sender_user_info and isinstance(sender_user_info, dict):
                                sender_username = sender_user_info.get('username', f'ID:{user_id_}')
                                sender_info = f"(@{sender_username} tarafından paylaşıldı)"
                                
                                if sender_username != "empty" and not sender_username.startswith('ID:'):
                                    results.append({
                                        'timestamp': timestamp,
                                        'username': str(username),
                                        'profile_picture': str(profile_picture),
                                        'short_code': short_code,
                                        'item_date': item_date_tr,
                                        'sender_username': sender_username,
                                        'sender_info': sender_info
                                    })
                            else:
                                print(f"Profil alınamadı, atlanıyor: {user_id_}")
                        except Exception as e:
                            print(f"Profil sorgulama hatası, atlanıyor ({user_id_}): {e}")

            except Exception as e:
                print(f"Item işleme hatası: {e}")
                continue

        return render_template('dm_result.html', results=results, date_str=datetime_str)

    except requests.RequestException as e:
        return render_template('dm_result.html', error=f'API isteği başarısız: {str(e)}')
    except Exception as e:
        return render_template('dm_result.html', error=f'Beklenmeyen bir hata oluştu: {str(e)}')

@app.route('/profile_picture')
def profile_picture():
    """Profil fotoğrafı proxy (CORS bypass)"""
    url = request.args.get('url')
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return send_file(BytesIO(response.content), mimetype='image/jpeg')
    except requests.RequestException as e:
        return jsonify({"error": "Resim isteği başarısız", "details": str(e)}), 404


def send_dm_to_user(user_id, text, token_data):
    """
    Belirtilen User ID'ye DM gönderir.
    Varsa mevcut sohbeti kullanır, yoksa yeni açar.
    """
    try:
        url = 'https://i.instagram.com/api/v1/direct_v2/threads/broadcast/text/'
        
        # UUID oluştur
        client_context = str(uuid.uuid4())
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        
        data = {
            'text': text,
            'recipient_users': f"[[{user_id}]]",
            'client_context': client_context,
            'action': 'send_item'
        }
        
        # URL Encoded form data olarak gönderilir genelde ama JSON da deneyelim, 
        # API genelde form-data ister. Requests data parametresi form-data yapar.
        res = req.post(url, headers=headers, data=data, timeout=10)
        
        if res.status_code == 200:
            return True, "Gönderildi"
        else:
            return False, f"Hata: {res.status_code} - {res.text[:100]}"
            
    except Exception as e:
        return False, str(e)

@app.route('/send_warning_messages', methods=['POST'])
def send_warning_messages():
    """Eksik kullanıcılara mesaj gönderir"""
    data_req = request.json
    usernames = data_req.get('usernames', [])
    message = data_req.get('message', '')
    
    if not usernames or not message:
        return jsonify({'success': False, 'error': 'Kullanıcı listesi veya mesaj boş.'})
        
    token_data = token_manager.get_active_token()
    if not token_data:
        return jsonify({'success': False, 'error': 'Aktif hesap bulunamadı.'})
    
    results = []
    success_count = 0
    
    print(f"DEBUG: {len(usernames)} kişiye mesaj gönderilecek...")
    
    for username in usernames:
        # Username -> ID Çevir
        user_id = None
        
        # 1. Basit yöntem (Önbellek vs varsa hızlı olurdu ama burada yok, direkt API)
        # Profil analiz fonksiyonlarını kullanabiliriz veya search
        
        # Search API kullanalım, en hızlı o
        search_url = 'https://i.instagram.com/api/v1/users/search/'
        params = {'q': username, 'count': 1}
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
             'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        
        try:
            # 🧠 İNSANSI MOD: Arama öncesi bekleme
            human_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
            
            s_res = req.get(search_url, headers=headers, params=params, timeout=15)
            if s_res.status_code == 200:
                s_data = s_res.json()
                users_list = s_data.get('users', [])

                if users_list:
                    # En üstteki sonuç username ile tam eşleşiyor mu?
                    first_user = users_list[0]
                    if first_user.get('username', '').lower() == username.lower():
                        user_id = first_user.get('pk')
        except: pass
        
        # GÜVENLİK: Arama sonrası bekleme
        safe_sleep(2, 4)
        
        if not user_id:
            # Bulunamadı
            results.append({'username': username, 'status': 'error', 'msg': 'Kullanıcı ID bulunamadı'})
            continue
        
        # Mesajı Gönder
        success, info = send_dm_to_user(user_id, message, token_data)
        if success:
            success_count += 1
            results.append({'username': username, 'status': 'success', 'msg': 'Gönderildi'})
            print(f"   -> {username}: Gönderildi")
        else:
            results.append({'username': username, 'status': 'error', 'msg': info})
            print(f"   -> {username}: HATA - {info}")
        
        # MAKSİMUM GÜVENLİK: Her arama + DM çiftinden sonra ÇOK uzun bekleme
        # Instagram'ın algılamaması için 25-45 saniye arası rastgele bekleme
        safe_sleep(DM_WAIT_MIN, DM_WAIT_MAX)
        
    return jsonify({
        'success': True, 
        'results': results, 
        'total': len(usernames), 
        'sent': success_count
    })



# --- MUAF TUTULANLAR YÖNETİMİ ---

def load_exempt_users():
    """Muaf kullanıcıları veritabanından yükle"""
    return db.get_exempt_users()

def save_exempt_users(users):
    """Muaf kullanıcıları veritabanına kaydet (sıfırla ve yeniden ekle)"""
    try:
        # Mevcut kullanıcıları al ve karşılaştır
        current_users = set(db.get_exempt_users())
        new_users = set([u.lower() for u in users])
        
        # Silinecekler
        for user in current_users - new_users:
            db.remove_exempt_user(user)
        
        # Eklenecekler
        for user in new_users - current_users:
            db.add_exempt_user(user)
        
        return True
    except Exception as e:
        print(f"Muaf kullanıcı kaydetme hatası: {e}")
        return False

@app.route('/admin/muaf')
def admin_muaf():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    
    exempt_users = load_exempt_users()
    return render_template('admin_exempt.html', users=exempt_users)

@app.route('/admin/muaf/ekle', methods=['POST'])
def admin_muaf_ekle():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
        
    username = request.form.get('username', '').strip().lower().replace('@', '')
    if username:
        users = load_exempt_users()
        if username not in users:
            users.append(username)
            save_exempt_users(users)
            
    return redirect(url_for('admin_muaf'))

@app.route('/admin/muaf/sil', methods=['POST'])
def admin_muaf_sil():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
        
    username = request.form.get('username')
    if username:
        users = load_exempt_users()
        if username in users:
            users.remove(username)
            save_exempt_users(users)
            
    return redirect(url_for('admin_muaf'))


# --- OTOMASYON ALTYAPISI ---

# Not: Artık veritabanı kullanılıyor (database.py)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# AUTO_CONFIG_FILE = os.path.join(BASE_DIR, 'automation_config.json')  # Eski - artık DB kullanılıyor

import threading
from collections import deque

# ═══════════════════════════════════════════════════════════════════════════════
# 📊 CANLI OTOMASYON TAKİP SİSTEMİ
# ═══════════════════════════════════════════════════════════════════════════════

# Log deposu (Son 500 log tutulur)
automation_logs = deque(maxlen=500)

# Günlük istatistikler
automation_stats = {
    'today_checks': 0,
    'total_missing': 0,
    'dm_sent': 0,
    'last_check_date': None,
    'completed_slots': []  # Bugün tamamlanan slot saatleri
}

# Mevcut görev durumu
current_task = {
    'active': False,
    'title': 'Boşta',
    'detail': 'Şu anda aktif görev yok',
    'progress': 0,
    'started_at': None
}

# Otomasyon çalışıyor mu?
is_automation_running = False

def add_automation_log(log_type, message):
    """Otomasyon log ekle"""
    type_labels = {
        'info': 'BİLGİ',
        'success': 'BAŞARI',
        'warning': 'UYARI',
        'error': 'HATA',
        'dm': 'DM'
    }
    
    log_entry = {
        'time': datetime.now().strftime('%H:%M:%S'),
        'type': log_type,
        'type_label': type_labels.get(log_type, log_type.upper()),
        'message': message,
        'timestamp': time.time()
    }
    
    automation_logs.append(log_entry)
    print(f"[{log_entry['type_label']}] {message}")

def update_task(active, title, detail, progress=None):
    """Mevcut görev durumunu güncelle"""
    global current_task
    current_task = {
        'active': active,
        'title': title,
        'detail': detail,
        'progress': progress,
        'started_at': datetime.now().isoformat() if active else None
    }

def reset_daily_stats():
    """Günlük istatistikleri sıfırla"""
    global automation_stats
    today = datetime.now().strftime('%Y-%m-%d')
    
    if automation_stats['last_check_date'] != today:
        automation_stats = {
            'today_checks': 0,
            'total_missing': 0,
            'dm_sent': 0,
            'last_check_date': today,
            'completed_slots': []
        }

def load_auto_config():
    """Otomasyon config'ini veritabanından yükle"""
    config = db.get_all_config()
    # report_admins'ı da ekle
    config['report_admins'] = db.get_report_admins()
    # last_message_map'i de ekle
    config['last_message_map'] = db.get_last_message_map()
    return config

def save_auto_config(data):
    """Otomasyon config'ini veritabanına kaydet"""
    try:
        for key, value in data.items():
            if key == 'report_admins':
                db.set_report_admins(value if isinstance(value, list) else [])
            elif key == 'last_message_map':
                for thread_id, item_id in value.items():
                    db.set_last_message(thread_id, item_id)
            else:
                db.set_config(key, value)
        return True
    except Exception as e:
        print(f"Config kaydetme hatası: {e}")
        return False

# ═══════════════════════════════════════════════════════════════════════════════
# 📊 GÜNLÜK DM TAKİP SİSTEMİ
# ═══════════════════════════════════════════════════════════════════════════════

def get_dm_sent_today():
    """Bugün DM gönderilen kullanıcıları getir"""
    config = load_auto_config()
    today = datetime.now().strftime('%Y-%m-%d')
    dm_data = config.get('dm_sent_history', {})
    
    # Eğer bugünün verisi yoksa veya tarih eskiyse boş döndür
    if dm_data.get('date') != today:
        return set()
    
    return set(dm_data.get('users', []))

def mark_dm_sent(username):
    """Kullanıcıya DM gönderildiğini işaretle"""
    config = load_auto_config()
    today = datetime.now().strftime('%Y-%m-%d')
    
    dm_data = config.get('dm_sent_history', {})
    
    # Eğer tarih değiştiyse sıfırla
    if dm_data.get('date') != today:
        dm_data = {'date': today, 'users': []}
    
    # Kullanıcıyı ekle
    if username.lower() not in [u.lower() for u in dm_data['users']]:
        dm_data['users'].append(username.lower())
    
    config['dm_sent_history'] = dm_data
    save_auto_config(config)

def send_dm_to_user(username, message, token_data):
    """Belirtilen kullanıcıya DM gönder"""
    try:
        # Önce kullanıcının user_id'sini bul
        user_info = profili_sorgula(username)
        if not user_info or not user_info.get('pk'):
            add_automation_log('error', f'❌ @{username} bulunamadı')
            return False
        
        user_id = user_info['pk']
        
        # DM thread oluştur veya mevcut olanı bul
        url = 'https://i.instagram.com/api/v1/direct_v2/threads/broadcast/text/'
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        
        data = {
            'text': message,
            'recipient_users': f"[[{user_id}]]",
            'client_context': str(uuid.uuid4()),
            'action': 'send_item'
        }
        
        res = req.post(url, headers=headers, data=data, timeout=15)
        
        if res.status_code == 200:
            return True
        else:
            add_automation_log('error', f'❌ @{username} DM hatası: {res.status_code}')
            return False
            
    except Exception as e:
        add_automation_log('error', f'❌ @{username} DM exception: {e}')
        return False

def send_report_to_admins(group_name, missing_users, total_participants, token_data, post_link=None):
    """Grup raporunu admin kullanıcılara gönder"""
    config = load_auto_config()
    report_admins = config.get('report_admins', [])
    
    if not report_admins:
        add_automation_log('warning', '⚠️ Rapor alıcı admin tanımlanmamış')
        return
    
    # Rapor mesajı oluştur
    now = datetime.now().strftime('%H:%M')
    today = datetime.now().strftime('%d.%m.%Y')
    
    # Post linki varsa ekle
    post_info = ""
    if post_link:
        post_info = f"\n🔗 Kontrol Edilen Post:\nhttps://instagram.com/p/{post_link}\n"
    
    if missing_users:
        missing_list = '\n'.join([f'• @{u}' for u in missing_users[:20]])
        if len(missing_users) > 20:
            missing_list += f'\n... ve {len(missing_users) - 20} kişi daha'
        
        report = f"""📊 OTOMASYON RAPORU
━━━━━━━━━━━━━━━━━━
📅 Tarih: {today}
🕐 Saat: {now}
👥 Grup: {group_name}
{post_info}
📈 İstatistikler:
• Toplam Üye: {total_participants}
• Eksik: {len(missing_users)}

❌ Eksik Listesi:
{missing_list}
━━━━━━━━━━━━━━━━━━
🤖 Otomatik Rapor"""
    else:
        report = f"""📊 OTOMASYON RAPORU
━━━━━━━━━━━━━━━━━━
📅 Tarih: {today}
🕐 Saat: {now}
👥 Grup: {group_name}
{post_info}
✅ Tüm üyeler tamamlamış!
📈 Toplam Üye: {total_participants}
━━━━━━━━━━━━━━━━━━
🤖 Otomatik Rapor"""
    
    # Her admin'e gönder
    for admin_username in report_admins:
        admin_username = admin_username.strip().replace('@', '')
        if not admin_username:
            continue
            
        add_automation_log('info', f'📤 @{admin_username} adresine rapor gönderiliyor...')
        
        if send_dm_to_user(admin_username, report, token_data):
            add_automation_log('success', f'✅ @{admin_username} rapor gönderildi')
        else:
            add_automation_log('error', f'❌ @{admin_username} rapor gönderilemedi')
        
        # Rate limit için bekle
        safe_sleep(DM_WAIT_MIN, DM_WAIT_MAX)

def unsend_message(thread_id, item_id, token_data):
    """Belirtilen mesajı (item_id) gruptan geri çeker (unsend)"""
    try:
        url = f'https://i.instagram.com/api/v1/direct_v2/threads/{thread_id}/items/{item_id}/delete/'
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        res = req.post(url, headers=headers, timeout=10)
        return res.status_code == 200
    except:
        return False

def send_message_to_thread(thread_id, text, token_data):
    """Belirtilen Thread ID'ye (Grup/DM) mesaj atar ve item_id döner"""
    try:
        url = 'https://i.instagram.com/api/v1/direct_v2/threads/broadcast/text/'
        client_context = str(uuid.uuid4())
        
        headers = {
            'authorization': token_data.get('token'),
            'user-agent': token_data.get('user_agent'),
            'x-ig-app-id': '567067343352427',
            'x-ig-android-id': f"android-{get_android_id(token_data)}",
        }
        
        data = {
            'text': text,
            'thread_ids': f"[{thread_id}]",
            'client_context': client_context,
            'action': 'send_item'
        }
        
        res = req.post(url, headers=headers, data=data, timeout=10)
        if res.status_code == 200:
            # item_id'yi dön (payload içinden)
            try:
                if 'payload' in res.json():
                    return res.json()['payload']['item_id']
                elif 'item_id' in res.json():
                    return res.json()['item_id']
            except: pass
            return "sent_but_no_id"
        return None
    except Exception as e:
        print(f"Grup mesaj hatası: {e}")
        return None

def run_daily_automation(current_time_slot):
    """
    Otomatik Analiz:
    current_time_slot: '00:00', '09:00', '13:00', '16:00'
    """
    global is_automation_running, automation_stats
    
    # Günlük istatistikleri sıfırla
    reset_daily_stats()
    
    add_automation_log('info', f'🚀 Otomasyon başlatılıyor... (Saat: {current_time_slot})')
    update_task(True, 'Başlatılıyor', f'{current_time_slot} kontrolü hazırlanıyor...', 0)
    is_automation_running = True
    
    config = load_auto_config()
    if not config.get('is_active', False):
        add_automation_log('warning', 'Otomasyon kapalı, işlem iptal.')
        update_task(False, 'Boşta', 'Otomasyon pasif durumda')
        is_automation_running = False
        return

    token_data = token_manager.get_active_token()
    if not token_data:
        add_automation_log('error', 'Aktif token yok, otomasyon çalışamadı.')
        update_task(False, 'Hata', 'Aktif token bulunamadı')
        is_automation_running = False
        return

    # 1. Dünün Tarihi (GMT+3)
    yesterday = datetime.now() - timedelta(days=1)
    target_date_str = yesterday.strftime('%Y-%m-%d')
    add_automation_log('info', f'📅 Hedef Tarih: {target_date_str}')
    
    # 2. Tüm grupları çek
    update_task(True, 'Gruplar Yükleniyor', 'DM grupları çekiliyor...', 5)
    all_threads = get_inbox(token_data, limit=50)
    groups = [t for t in all_threads if t.get('is_group')]
    add_automation_log('info', f'📂 {len(groups)} grup bulundu')
    
    exempt_users = load_exempt_users()
    
    # Kayıtlı mesaj ID'lerini yükle
    last_message_map = config.get('last_message_map', {})
    
    total_groups = len(groups)
    for idx, group in enumerate(groups):
        thread_id = group.get('thread_id')
        group_name = group.get('thread_title', 'Bilinmeyen Grup')
        
        progress = int(10 + (idx / max(total_groups, 1)) * 80)
        update_task(True, f'Grup Analizi', f'{group_name} taranıyor...', progress)
        add_automation_log('info', f'🔍 Grup taranıyor: {group_name}')
        
        # 3. Gruptaki postları ve üyeleri bul
        expected_usernames, detected_codes = get_thread_participants_by_date(token_data, thread_id, target_date_str)
        
        if not detected_codes:
            add_automation_log('warning', f'⚠️ {group_name} grubunda link bulunamadı')
            continue
            
        # 4. En uygun postu seç
        target_post = None
        for code in detected_codes:
            info = get_media_info_from_code(code, token_data)
            if not info: continue
            if info.get('likes_hidden', False): continue
            if info.get('comments_disabled', False): continue
            if info.get('like_count', 0) > 91: continue
            target_post = info
            break
            
        if not target_post: continue
        
        # 5. Eksikleri Bul (Analiz)
        media_id = target_post['id']
        likers_data = get_likers(media_id)
        commenters = get_comment_usernames(media_id)
        # likers_data dict listesi (username, full_name, ...), username'leri çıkar
        liker_usernames = {u.get('username', '').lower() for u in likers_data if u.get('username')}
        commenter_usernames = {u.lower() for u in commenters if u}
        interacting = liker_usernames.union(commenter_usernames)
        
        missing_users = []
        for u in expected_usernames:
            u_lower = u.lower()
            if u_lower in exempt_users: continue
            if u_lower not in interacting:
                missing_users.append(u)
        
        # İstatistikleri güncelle
        automation_stats['total_missing'] += len(missing_users)
        
        if missing_users:
            add_automation_log('warning', f'❌ {group_name}: {len(missing_users)} eksik tespit edildi')
        else:
            add_automation_log('success', f'✅ {group_name}: Herkes tamamlamış!')
        
        # Eksik yoksa bile, eğer liste paylaşılmışsa "Tebrikler herkes tamamladı" denebilir ama
        # şu an sadece sessizce geçelim veya eski mesajı silelim
        if not missing_users:
            # Eğer önceden mesaj attıysak silelim
            if thread_id in last_message_map:
                unsend_message(thread_id, last_message_map[thread_id], token_data)
                del last_message_map[thread_id]
                save_auto_config(config)
            continue

        # 6. Aksiyonlar
        
        # ÖNCEKİ MESAJI SİL (Varsa)
        if thread_id in last_message_map:
            add_automation_log('info', f'🗑️ Eski mesaj siliniyor: {group_name}')
            unsend_message(thread_id, last_message_map[thread_id], token_data)
            del last_message_map[thread_id]
        
        # A) Gruba Yeni Eksik Listesini At
        missing_text = "\n".join([f"[@]{u}" for u in missing_users])
        header_text = f"📢 {target_date_str} Tarihli Eksik Listesi ({current_time_slot} Kontrolü):"
        full_list_msg = f"{header_text}\n\n{missing_text}"
        
        new_item_id = send_message_to_thread(thread_id, full_list_msg, token_data)
        
        if new_item_id and new_item_id != "sent_but_no_id":
            last_message_map[thread_id] = new_item_id
            config['last_message_map'] = last_message_map
            save_auto_config(config) # Her adımda kaydet
            add_automation_log('success', f'📣 {group_name} grubuna eksik listesi gönderildi')
        
        # MAKSİMUM GÜVENLİK: Mesajlar arasında uzun bekleme
        safe_sleep(15, 30)
        
        # B) Gruba Uyarı Metnini At (Her seferinde atılır, kural böyle istendi)
        warning_tpl = config.get('group_warning_msg', '')
        if warning_tpl:
            send_message_to_thread(thread_id, warning_tpl, token_data)
            # MAKSİMUM GÜVENLİK: Uyarı mesajından sonra uzun bekleme
            safe_sleep(15, 30)
            
        # C) Kişilere DM At (SADECE SON KONTROLDE - 16:00)
        # Veya hepsinde mi? İstekte "16:00 da gruptan çıkarma" uyarısı var.
        # "4. kontrol akşama doğru 16:00 yapılacka bu sonra kontrol" dediğine göre
        # DM'ler muhtemelen son kontrolde veya her kontrolde?
        # Kullanıcı: "eksik listendeki herkes dm atılacak... grupta belirli bir sütede bu işlemelr otoamtik yapılacak"
        # Mantıken, her kontrolde DM atmak çok rahatsız edici olabilir.
        # Ama istekte "her zaman bir gün öncekiler kontrol yapılacak" diyor.
        # Varsayılan: Her kontrolde atalım (İstek öyle görünüyor), ama 00:00 da rahatsız etmeyelim?
        # Kullanıcı 00:00, 09:00, 13:00, 16:00 dedi.
        # Gece 00:00'da DM atmak riskli. 09:00, 13:00 ve 16:00'da atalım.
        

        # C) Kişilere DM At (TÜM KONTROLLERDE)
        # Kullanıcı isteği: Hepsi de DM var.
        
        dm_tpl = config.get('dm_template', '')
        final_dm_msg = dm_tpl.replace('{group_name}', group_name) if dm_tpl else ""
        
        if final_dm_msg:
            add_automation_log('dm', f'📨 ({current_time_slot}) {len(missing_users)} kişiye DM gönderiliyor...')
            dm_count = 0
            for missing_u in missing_users:
                try:
                    update_task(True, 'DM Gönderiliyor', f'@{missing_u} kullanıcısına DM gönderiliyor...', None)
                    
                    # MAKSİMUM GÜVENLİK: Arama öncesi uzun bekleme
                    safe_sleep(RATE_LIMIT_MIN, RATE_LIMIT_MAX)
                    
                    # ID bul
                    s_url = 'https://i.instagram.com/api/v1/users/search/'
                    s_params = {'q': missing_u, 'count': 1}
                    s_headers = {'authorization': token_data.get('token'), 'user-agent': token_data.get('user_agent'), 'x-ig-app-id': '567067343352427', 'x-ig-android-id': f"android-{get_android_id(token_data)}"}
                    s_res = req.get(s_url, headers=s_headers, params=s_params)
                    uid = None
                    if s_res.status_code == 200:
                        u_items = s_res.json().get('users', [])
                        if u_items and u_items[0].get('username') == missing_u:
                            uid = u_items[0].get('pk')
                    
                    if uid:
                        # Her kontrolde DM at (günlük değil, kontrol bazlı)
                        if send_dm_to_user(missing_u, final_dm_msg, token_data):
                            dm_count += 1
                            automation_stats['dm_sent'] += 1
                            add_automation_log('dm', f'✉️ DM gönderildi: @{missing_u}')
                        else:
                            add_automation_log('error', f'❌ DM gönderilemedi: @{missing_u}')
                        
                        # MAKSİMUM GÜVENLİK: DM aralarında çok uzun bekleme
                        safe_sleep(DM_WAIT_MIN, DM_WAIT_MAX)
                except Exception as dm_err:
                    add_automation_log('error', f'❌ DM hatası ({missing_u}): {dm_err}')
            
            add_automation_log('success', f'📬 {dm_count} DM başarıyla gönderildi')
        
        # 7. Admin'lere Rapor Gönder
        post_shortcode = target_post.get('code') if target_post else None
        add_automation_log('info', f'📊 Admin\'lere rapor gönderiliyor: {group_name}')
        send_report_to_admins(group_name, missing_users, len(expected_usernames), token_data, post_shortcode)
                    
        add_automation_log('success', f'✅ Grup tamamlandı: {group_name}')
        # MAKSİMUM GÜVENLİK: Gruplar arasında ÇOK uzun bekleme (90-150 saniye)
        safe_sleep(GROUP_WAIT_MIN, GROUP_WAIT_MAX)
    
    # Otomasyon tamamlandı
    automation_stats['today_checks'] += 1
    automation_stats['completed_slots'].append(current_time_slot)
    add_automation_log('success', f'🎉 {current_time_slot} kontrolü tamamlandı!')
    update_task(False, 'Boşta', 'Şu anda aktif görev yok')
    is_automation_running = False

# Arka plan zamanlayıcısı

# Arka plan zamanlayıcısı
def scheduler_loop():
    while True:
        try:
            config = load_auto_config()
            if config.get('is_active', False):
                now = datetime.now().strftime('%H:%M')
                
                # Dinamik Saatler
                t1 = config.get('time_1', '00:00')
                t2 = config.get('time_2', '09:00')
                t3 = config.get('time_3', '13:00')
                t4 = config.get('time_4', '16:00')
                
                target_times = [t1, t2, t3, t4]
                
                if now in target_times:
                    # Hangi slot olduğunu bul (DM atılıp atılmayacağını belirlemek için)
                    # Şu anki logic: sadece 1. slotta DM atılmıyor. Diğerlerinde atılıyor.
                    # run_daily_automation içinde current_time_slot buna göre kontrol ediliyor.
                    
                    run_daily_automation(now)
                    time.sleep(60) # Tekrar çalışmayı önle
        except Exception as e:
            print(f"Scheduler Hatası: {e}")
        
        time.sleep(30)

# Thread başlat
threading.Thread(target=scheduler_loop, daemon=True).start()

# --- ADMİN ROUTE ---
@app.route('/admin/automation', methods=['GET', 'POST'])
def admin_automation():
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
        
    if request.method == 'POST':
        # Mevcut configi yükle ki diğer (görünmeyen) veriler kaybolmasın (last_message_map gibi)
        current_data = load_auto_config()
        
        # report_admins'ı satırlara böl ve liste yap
        report_admins_raw = request.form.get('report_admins', '')
        report_admins_list = [a.strip().replace('@', '') for a in report_admins_raw.split('\n') if a.strip()]
        
        form_data = {
            'is_active': 'is_active' in request.form,
            'time_1': request.form.get('time_1'),
            'time_2': request.form.get('time_2'),
            'time_3': request.form.get('time_3'),
            'time_4': request.form.get('time_4'),
            'dm_template': request.form.get('dm_template'),
            'group_warning_msg': request.form.get('group_warning_msg'),
            'report_admins': report_admins_list
        }
        
        # Güncelle
        current_data.update(form_data)
        save_auto_config(current_data)
        
        return redirect(url_for('admin_automation'))
        
    config = load_auto_config()
    return render_template('admin_automation.html', config=config)


# ═══════════════════════════════════════════════════════════════════════════════
# 📊 CANLI OTOMASYON MONİTÖR ROUTE'LARI
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/admin/monitor')
def admin_monitor():
    """Canlı otomasyon takip sayfası"""
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))
    return render_template('admin_monitor.html')

@app.route('/admin/monitor/data')
def admin_monitor_data():
    """Monitör için JSON veri döndür"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Yetkisiz'}), 401
    
    config = load_auto_config()
    
    # Sonraki kontrol saatini hesapla
    now = datetime.now()
    current_time = now.strftime('%H:%M')
    
    schedule_times = [
        config.get('time_1', '00:00'),
        config.get('time_2', '09:00'),
        config.get('time_3', '13:00'),
        config.get('time_4', '16:00')
    ]
    
    # Sonraki saati bul
    next_check = None
    for t in sorted(schedule_times):
        if t > current_time:
            next_check = t
            break
    if not next_check:
        next_check = schedule_times[0]  # Yarının ilk kontrolü
    
    # Schedule durumlarını oluştur
    schedule = []
    for t in schedule_times:
        status = 'pending'
        completed_at = None
        
        if t in automation_stats.get('completed_slots', []):
            status = 'completed'
            completed_at = 'Tamamlandı'
        elif t == current_time and is_automation_running:
            status = 'active'
        elif t < current_time and t not in automation_stats.get('completed_slots', []):
            status = 'pending'
        
        schedule.append({
            'time': t,
            'label': f'Kontrol {schedule_times.index(t) + 1}',
            'status': status,
            'completed_at': completed_at
        })
    
    # Token listesini al
    tokens = token_manager.get_all_accounts()
    token_list = [{'username': t.get('username', 'unknown'), 'is_active': t.get('is_active', False)} for t in tokens]
    
    return jsonify({
        'success': True,
        'is_active': config.get('is_active', False),
        'is_running': is_automation_running,
        'next_check': next_check,
        'current_task': current_task,
        'stats': {
            'today_checks': automation_stats.get('today_checks', 0),
            'total_missing': automation_stats.get('total_missing', 0),
            'dm_sent': automation_stats.get('dm_sent', 0),
            'active_tokens': len([t for t in tokens if t.get('is_active', False)])
        },
        'logs': list(automation_logs),
        'schedule': schedule,
        'tokens': token_list
    })

@app.route('/admin/monitor/clear_logs', methods=['POST'])
def clear_monitor_logs():
    """Logları temizle"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Yetkisiz'}), 401
    
    automation_logs.clear()
    add_automation_log('info', '🧹 Loglar temizlendi')
    return jsonify({'success': True})

@app.route('/admin/monitor/test_run', methods=['POST'])
def test_automation_run():
    """Manuel test çalıştırması"""
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Yetkisiz'}), 401
    
    if is_automation_running:
        return jsonify({'success': False, 'error': 'Otomasyon zaten çalışıyor'})
    
    # Arka planda çalıştır
    def run_test():
        run_daily_automation('MANUEL')
    
    threading.Thread(target=run_test, daemon=True).start()
    
    return jsonify({'success': True, 'message': 'Manuel test başlatıldı'})


if __name__ == '__main__':
    app.run(debug=True)
