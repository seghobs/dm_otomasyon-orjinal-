#!/bin/bash

# ╔══════════════════════════════════════════════════════════════════════════════╗
# ║           PythonAnywhere Kurulum Scripti - Instagram Analiz Botu            ║
# ╚══════════════════════════════════════════════════════════════════════════════╝

set -e

# Renkler (PythonAnywhere uyumlu)
GREEN='\e[0;32m'
YELLOW='\e[1;33m'
CYAN='\e[0;36m'
NC='\e[0m'

echo ""
echo "=============================================================="
echo "   Instagram Analiz Botu - PythonAnywhere Kurulum"
echo "=============================================================="
echo ""

# Mevcut veritabani yedekle (varsa)
if [ -f ~/mysite/instagram_bot.db ]; then
    echo "[0/3] Mevcut veritabani yedekleniyor..."
    BACKUP_NAME="instagram_bot_backup_$(date +%Y%m%d_%H%M%S).db"
    cp ~/mysite/instagram_bot.db ~/"$BACKUP_NAME"
    echo "[OK] Veritabani yedegi alindi: $BACKUP_NAME"
fi

# 1. Eski dosyalari sil
echo "[1/3] Eski dosyalar temizleniyor..."
rm -rf ~/mysite
rm -rf ~/mysite_temp
echo "[OK] Temizlendi"

# 2. GitHub'dan indir
echo "[2/3] GitHub'dan indiriliyor..."
git clone https://github.com/seghobs/dm_otomasyon-orjinal-.git ~/mysite
echo "[OK] Indirildi"

# 3. Izinleri ayarla ve veritabanini hazirla
echo "[3/3] Izinler ayarlaniyor..."
cd ~/mysite
chmod 755 *.py 2>/dev/null || true
chmod 666 *.db 2>/dev/null || true
chmod 644 templates/*.html 2>/dev/null || true

# Template veritabanini kopyala (eger instagram_bot.db yoksa)
if [ ! -f instagram_bot.db ] && [ -f instagram_bot_template.db ]; then
    cp instagram_bot_template.db instagram_bot.db
    chmod 666 instagram_bot.db
    echo "[OK] Template veritabani kopyalandi"
fi

# Yedek varsa geri yukle (veya template uzerine yaz)
BACKUP_FILE=""
for f in ~/instagram_bot_backup_*.db; do
    if [ -f "$f" ]; then
        BACKUP_FILE="$f"
        break
    fi
done

if [ -n "$BACKUP_FILE" ]; then
    echo ""
    echo "[!] Veritabani yedegi bulundu: $BACKUP_FILE"
    echo "    Yedeginizi geri yuklemek isterseniz:"
    echo "    cp $BACKUP_FILE ~/mysite/instagram_bot.db"
fi

echo "[OK] Izinler ayarlandi"

echo ""
echo "=============================================================="
echo "           KURULUM TAMAMLANDI!"
echo "=============================================================="
echo ""
echo "Simdi yapmaniz gerekenler:"
echo "  1. Web sekmesine gidin"
echo "  2. 'Reload' butonuna tiklayin"
echo "  3. Admin panelinden hesap ekleyin"
echo ""
echo "URL: https://kaydetkontrol.pythonanywhere.com"
echo "Admin: https://kaydetkontrol.pythonanywhere.com/admin"
echo "Sifre: seho"
echo ""
