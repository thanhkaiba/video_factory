"""Make a licence key that lets the app run until a date you choose.

  python make_license.py 2026-12-31

Writes data/license.key. Send that one file to the person using the app (put it in
their data/ folder). When the date passes, the app stops making new videos until you
send a new key. Change _SECRET in app/license.py to your own random string first, and
keep it private — anyone who has it can make their own keys.

Remove the limit again by deleting data/license.key.
"""
import sys

from app import license

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    try:
        key = license.write_key(sys.argv[1])
    except ValueError:
        print("Ngày không hợp lệ. Dùng dạng YYYY-MM-DD, ví dụ: 2026-12-31")
        sys.exit(1)
    print(f"Da tao data/license.key (han dung: {sys.argv[1]})")
    print(f"Noi dung: {key}")
