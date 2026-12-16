"""Admin kullanıcısı oluşturur ya da şifresini değiştirir.

Kullanım (proje klasöründe):
    venv/Scripts/python scripts/create_admin.py bugra

Şifre ekrana yazılmadan sorulur, veritabanına sadece özeti yazılır.
Hangi veritabanına yazacağını .env içindeki DATABASE_URL belirler (canlıyla aynı Supabase).
"""

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

import auth
import db


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Kullanım: python scripts/create_admin.py <kullanıcı_adı>")
    username = sys.argv[1].strip()
    if not username or username.lower() == "demo":
        sys.exit('Geçersiz kullanıcı adı ("demo" demo oturumuna ayrılmış).')

    password = getpass.getpass("Şifre: ")
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        sys.exit(f"Şifre en az {auth.MIN_PASSWORD_LENGTH} karakter olmalı.")
    if getpass.getpass("Şifre (tekrar): ") != password:
        sys.exit("Şifreler aynı değil.")

    created = db.upsert_user(username, auth.hash_password(password), role="admin")
    print(f"Admin {'oluşturuldu' if created else 'güncellendi'}: {username}")


if __name__ == "__main__":
    main()
