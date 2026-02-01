"""
SQLite Veritabanı Modülü
========================
Tüm JSON dosyalarını SQLite veritabanına taşıyoruz.
"""

import sqlite3
import json
import os
from datetime import datetime
from contextlib import contextmanager

# Veritabanı dosyası
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, 'instagram_bot.db')


@contextmanager
def get_db():
    """Veritabanı bağlantısı context manager"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row  # Dict-like erişim
    try:
        yield conn
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


def init_database():
    """Veritabanı tablolarını oluştur"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # Accounts tablosu (tokens.json yerine)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT,
                password TEXT,
                token TEXT,
                android_id TEXT,
                user_agent TEXT,
                is_active INTEGER DEFAULT 0,
                is_valid INTEGER DEFAULT 1,
                added_at TEXT,
                last_validated TEXT
            )
        ''')
        
        # Config tablosu (automation_config.json yerine)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at TEXT
            )
        ''')
        
        # Muaf kullanıcılar tablosu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exempt_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                added_at TEXT
            )
        ''')
        
        # User agents tablosu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_agent TEXT UNIQUE NOT NULL
            )
        ''')
        
        # Rapor adminleri tablosu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS report_admins (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                added_at TEXT
            )
        ''')
        
        # DM geçmişi tablosu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS dm_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL,
                group_name TEXT,
                sent_at TEXT,
                time_slot TEXT,
                message TEXT
            )
        ''')
        
        # Grup mesaj geçmişi (last_message_map yerine)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS group_messages (
                thread_id TEXT PRIMARY KEY,
                last_item_id TEXT,
                updated_at TEXT
            )
        ''')
        
        # Otomasyon logları tablosu
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS automation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_type TEXT,
                message TEXT,
                created_at TEXT
            )
        ''')
        
        conn.commit()
        print("✅ Veritabanı tabloları oluşturuldu!")


# ═══════════════════════════════════════════════════════════════════════════════
# ACCOUNTS (Token) İŞLEMLERİ
# ═══════════════════════════════════════════════════════════════════════════════

def get_all_accounts():
    """Tüm hesapları getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts ORDER BY id')
        return [dict(row) for row in cursor.fetchall()]


def get_active_account():
    """Aktif ve geçerli ilk hesabı getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts WHERE is_active = 1 AND is_valid = 1 LIMIT 1')
        row = cursor.fetchone()
        return dict(row) if row else None


def get_account_by_id(account_id):
    """ID'ye göre hesap getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts WHERE id = ?', (account_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_account_by_username(username):
    """Username'e göre hesap getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM accounts WHERE username = ?', (username.lower(),))
        row = cursor.fetchone()
        return dict(row) if row else None


def add_account(username, password, token, android_id, user_agent, full_name=''):
    """Yeni hesap ekle"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        try:
            cursor.execute('''
                INSERT INTO accounts (username, full_name, password, token, android_id, user_agent, is_active, added_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            ''', (username.lower(), full_name, password, token, android_id, user_agent, now))
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            # Kullanıcı zaten var, güncelle
            cursor.execute('''
                UPDATE accounts SET password=?, token=?, android_id=?, user_agent=?, full_name=?, is_active=1, is_valid=1
                WHERE username=?
            ''', (password, token, android_id, user_agent, full_name, username.lower()))
            return get_account_by_username(username)['id']


def update_account(account_id, **kwargs):
    """Hesabı güncelle"""
    if not kwargs:
        return False
    
    with get_db() as conn:
        cursor = conn.cursor()
        set_clause = ', '.join([f"{k} = ?" for k in kwargs.keys()])
        values = list(kwargs.values()) + [account_id]
        cursor.execute(f'UPDATE accounts SET {set_clause} WHERE id = ?', values)
        return cursor.rowcount > 0


def delete_account(account_id):
    """Hesabı sil"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM accounts WHERE id = ?', (account_id,))
        return cursor.rowcount > 0


def set_account_active(account_id, is_active):
    """Hesabın aktifliğini değiştir"""
    return update_account(account_id, is_active=1 if is_active else 0)


def set_account_valid(account_id, is_valid):
    """Hesabın geçerliliğini değiştir"""
    now = datetime.now().isoformat()
    return update_account(account_id, is_valid=1 if is_valid else 0, last_validated=now)


def get_next_valid_account(current_id):
    """Bir sonraki geçerli hesabı getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM accounts 
            WHERE id > ? AND is_active = 1 AND is_valid = 1 
            ORDER BY id LIMIT 1
        ''', (current_id,))
        row = cursor.fetchone()
        if row:
            return dict(row)
        
        # Başa dön
        cursor.execute('''
            SELECT * FROM accounts 
            WHERE is_active = 1 AND is_valid = 1 
            ORDER BY id LIMIT 1
        ''')
        row = cursor.fetchone()
        return dict(row) if row else None


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIG İŞLEMLERİ
# ═══════════════════════════════════════════════════════════════════════════════

def get_config(key, default=None):
    """Config değeri getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM config WHERE key = ?', (key,))
        row = cursor.fetchone()
        if row:
            try:
                return json.loads(row['value'])
            except:
                return row['value']
        return default


def set_config(key, value):
    """Config değeri kaydet"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        json_value = json.dumps(value) if not isinstance(value, str) else value
        cursor.execute('''
            INSERT OR REPLACE INTO config (key, value, updated_at)
            VALUES (?, ?, ?)
        ''', (key, json_value, now))
        return True


def get_all_config():
    """Tüm config değerlerini dict olarak getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT key, value FROM config')
        result = {}
        for row in cursor.fetchall():
            try:
                result[row['key']] = json.loads(row['value'])
            except:
                result[row['key']] = row['value']
        return result


# ═══════════════════════════════════════════════════════════════════════════════
# MUAF KULLANICILAR
# ═══════════════════════════════════════════════════════════════════════════════

def get_exempt_users():
    """Muaf kullanıcıları getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT username FROM exempt_users')
        return [row['username'] for row in cursor.fetchall()]


def add_exempt_user(username):
    """Muaf kullanıcı ekle"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        try:
            cursor.execute('INSERT INTO exempt_users (username, added_at) VALUES (?, ?)', 
                          (username.lower(), now))
            return True
        except sqlite3.IntegrityError:
            return False


def remove_exempt_user(username):
    """Muaf kullanıcı sil"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM exempt_users WHERE username = ?', (username.lower(),))
        return cursor.rowcount > 0


# ═══════════════════════════════════════════════════════════════════════════════
# RAPOR ADMİNLERİ
# ═══════════════════════════════════════════════════════════════════════════════

def get_report_admins():
    """Rapor adminlerini getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT username FROM report_admins')
        return [row['username'] for row in cursor.fetchall()]


def set_report_admins(usernames):
    """Rapor adminlerini güncelle (hepsini sil ve yeniden ekle)"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM report_admins')
        now = datetime.now().isoformat()
        for username in usernames:
            username = username.strip().replace('@', '').lower()
            if username:
                try:
                    cursor.execute('INSERT INTO report_admins (username, added_at) VALUES (?, ?)', 
                                  (username, now))
                except sqlite3.IntegrityError:
                    pass
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# USER AGENTS
# ═══════════════════════════════════════════════════════════════════════════════

def get_user_agents():
    """User agent listesini getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT user_agent FROM user_agents')
        return [row['user_agent'] for row in cursor.fetchall()]


def add_user_agent(user_agent):
    """User agent ekle"""
    with get_db() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute('INSERT INTO user_agents (user_agent) VALUES (?)', (user_agent,))
            return True
        except sqlite3.IntegrityError:
            return False


# ═══════════════════════════════════════════════════════════════════════════════
# GRUP MESAJ GEÇMİŞİ
# ═══════════════════════════════════════════════════════════════════════════════

def get_last_message_map():
    """Grup mesaj map'ini getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT thread_id, last_item_id FROM group_messages')
        return {row['thread_id']: row['last_item_id'] for row in cursor.fetchall()}


def set_last_message(thread_id, item_id):
    """Grup son mesajını kaydet"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute('''
            INSERT OR REPLACE INTO group_messages (thread_id, last_item_id, updated_at)
            VALUES (?, ?, ?)
        ''', (thread_id, item_id, now))
        return True


def delete_last_message(thread_id):
    """Grup son mesajını sil"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM group_messages WHERE thread_id = ?', (thread_id,))
        return cursor.rowcount > 0


# ═══════════════════════════════════════════════════════════════════════════════
# DM GEÇMİŞİ
# ═══════════════════════════════════════════════════════════════════════════════

def add_dm_history(username, group_name, time_slot, message=''):
    """DM geçmişine ekle"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute('''
            INSERT INTO dm_history (username, group_name, sent_at, time_slot, message)
            VALUES (?, ?, ?, ?, ?)
        ''', (username.lower(), group_name, now, time_slot, message))
        return True


def get_dm_history_today():
    """Bugünkü DM geçmişini getir"""
    today = datetime.now().strftime('%Y-%m-%d')
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM dm_history 
            WHERE sent_at LIKE ?
            ORDER BY sent_at DESC
        ''', (f'{today}%',))
        return [dict(row) for row in cursor.fetchall()]


# ═══════════════════════════════════════════════════════════════════════════════
# OTOMASYON LOGLARI
# ═══════════════════════════════════════════════════════════════════════════════

def add_log(log_type, message):
    """Otomasyon logu ekle"""
    with get_db() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        cursor.execute('''
            INSERT INTO automation_logs (log_type, message, created_at)
            VALUES (?, ?, ?)
        ''', (log_type, message, now))
        
        # Eski logları temizle (son 1000 logu tut)
        cursor.execute('''
            DELETE FROM automation_logs 
            WHERE id NOT IN (SELECT id FROM automation_logs ORDER BY id DESC LIMIT 1000)
        ''')
        return True


def get_recent_logs(limit=500):
    """Son logları getir"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM automation_logs 
            ORDER BY id DESC LIMIT ?
        ''', (limit,))
        logs = [dict(row) for row in cursor.fetchall()]
        logs.reverse()  # Eski -> Yeni sırala
        return logs


def clear_logs():
    """Tüm logları temizle"""
    with get_db() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM automation_logs')
        return True


# ═══════════════════════════════════════════════════════════════════════════════
# JSON'DAN VERİTABANINA AKTARIM
# ═══════════════════════════════════════════════════════════════════════════════

def migrate_from_json():
    """Mevcut JSON dosyalarını veritabanına aktar (Yedeklerden de bakar)"""
    print("🔄 JSON'dan veritabanına aktarım başlıyor...")
    
    # Backup klasörü kontrolü
    backup_dir = os.path.join(BASE_DIR, 'json_backup')
    use_backup = os.path.exists(backup_dir)
    
    # 1. tokens.json
    tokens_file = os.path.join(BASE_DIR, 'tokens.json')
    if not os.path.exists(tokens_file) and use_backup:
        tokens_file = os.path.join(backup_dir, 'tokens.json')
        
    if os.path.exists(tokens_file):
        try:
            with open(tokens_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Hem {"accounts": [...]} hem de [...] formatını destekle
            accounts = []
            if isinstance(data, dict):
                accounts = data.get('accounts', [])
            elif isinstance(data, list):
                accounts = data
                
            for acc in accounts:
                add_account(
                    username=acc.get('username', ''),
                    password=acc.get('password', ''),
                    token=acc.get('token', ''),
                    android_id=acc.get('android_id') or acc.get('android_id_yeni', ''),
                    user_agent=acc.get('user_agent', ''),
                    full_name=acc.get('full_name', '')
                )
                if acc.get('is_active'):
                    account = get_account_by_username(acc.get('username'))
                    if account:
                        set_account_active(account['id'], True)
            print(f"  ✅ {len(accounts)} hesap aktarıldı ({os.path.basename(tokens_file)})")
        except Exception as e:
            print(f"  ❌ tokens.json hatası: {e}")
    
    # 2. automation_config.json
    config_file = os.path.join(BASE_DIR, 'automation_config.json')
    if not os.path.exists(config_file) and use_backup:
        config_file = os.path.join(backup_dir, 'automation_config.json')
        
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            for key, value in config_data.items():
                if key == 'report_admins':
                    set_report_admins(value if isinstance(value, list) else [])
                elif key == 'last_message_map':
                    for thread_id, item_id in value.items():
                        set_last_message(thread_id, item_id)
                else:
                    set_config(key, value)
            print(f"  ✅ {len(config_data)} config değeri aktarıldı ({os.path.basename(config_file)})")
        except Exception as e:
            print(f"  ❌ automation_config.json hatası: {e}")
    
    # 3. exempt_users.json
    exempt_file = os.path.join(BASE_DIR, 'exempt_users.json')
    if not os.path.exists(exempt_file) and use_backup:
        exempt_file = os.path.join(backup_dir, 'exempt_users.json')
        
    if os.path.exists(exempt_file):
        try:
            with open(exempt_file, 'r', encoding='utf-8') as f:
                users = json.load(f)
            for username in users:
                add_exempt_user(username)
            print(f"  ✅ {len(users)} muaf kullanıcı aktarıldı ({os.path.basename(exempt_file)})")
        except Exception as e:
            print(f"  ❌ exempt_users.json hatası: {e}")
    
    # 4. user_agent.json
    ua_file = os.path.join(BASE_DIR, 'user_agent.json')
    if not os.path.exists(ua_file) and use_backup:
        ua_file = os.path.join(backup_dir, 'user_agent.json')
        
    if os.path.exists(ua_file):
        try:
            with open(ua_file, 'r', encoding='utf-8') as f:
                user_agents = json.load(f)
            for ua in user_agents:
                add_user_agent(ua)
            print(f"  ✅ {len(user_agents)} user agent aktarıldı ({os.path.basename(ua_file)})")
        except Exception as e:
            print(f"  ❌ user_agent.json hatası: {e}")
    
    print("✅ Aktarım tamamlandı!")


# Veritabanını başlat
if __name__ == '__main__':
    init_database()
    migrate_from_json()
