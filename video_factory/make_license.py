"""Make a licence key that lets the app run until a date you choose.

  python make_license.py 2026-12-31 ABC123DEF456     # tied to one computer (recommended)
  python make_license.py 2026-12-31                   # universal: runs on ANY computer

The machine code is shown to the user inside the app (and on the expiry banner). Ask
them to send it to you, then pass it as the second argument so the key only works on
their computer. A key with no machine code runs anywhere — handy for your own machine,
but it means one copied key works everywhere, so prefer a machine-locked key.

Writes data/license.key. Send that one file to the user; they drop it in their data
folder. Change _SECRET in app/license.py to your own random string first, and keep it
private — anyone who has it can make their own keys. Remove a limit by deleting the file.
"""
import sys

from app import license

if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        sys.exit(1)
    date = sys.argv[1]
    machine = sys.argv[2] if len(sys.argv) == 3 else ""
    if license.using_default_secret():
        print("  [!] CANH BAO: dang dung secret mac dinh.")
        print("      Key nay se KHONG khop voi ban .exe build bang secret that.")
        print("      Dat secret truoc khi tao key, vi du tren Linux:")
        print("        VF_LICENSE_SECRET='chuoi-bi-mat-cua-ban' python make_license.py %s %s" % (date, machine or "<ma-may>"))
        print()
    try:
        key = license.write_key(date, machine)
    except ValueError:
        print("Ngay khong hop le. Dung dang YYYY-MM-DD, vi du: 2026-12-31")
        sys.exit(1)
    print(f"Han dung: {date} | May: {machine or 'bat ky may nao'}")
    print()
    print("  GUI DONG MA DUOI DAY cho nguoi dung, ho DAN vao app (banner -> o 'Dan ma ban quyen'):")
    print(f"  {key}")
    print()
    print("  (Khong can gui file. Da luu san data/license.key neu ban muon dung tren may nay.)")
