"""sensor_gonder.py: sahte bir servise karşı uçtan uca (bagla → tek → csv) ve satır çözümleme."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import sensor_gonder as sg  # noqa: E402

GELEN: list[tuple[str, dict, dict]] = []


class Sahte(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        govde = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        GELEN.append((self.path, govde, dict(self.headers)))
        if self.path == "/api/giris":
            kod, y = 200, {"rol": "yonetici"}
        elif self.path == "/api/cihazlar":
            kod, y = (201, govde) if "Cookie" in self.headers else (401, {"detail": "giriş gerekli"})
        elif self.headers.get("X-Cihaz-Anahtari") != "gizli":
            kod, y = 401, {"detail": "Geçersiz cihaz anahtarı"}
        else:
            kod, y = 201, {"sera_id": 1, "okuma_id": len(GELEN), "dis_sicaklik_c": 6.1, "uyarilar": []}
        veri = json.dumps(y).encode()
        self.send_response(kod)
        if self.path == "/api/giris":
            self.send_header("Set-Cookie", "firatech_oturum=x; Path=/")
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        self.wfile.write(veri)

    def log_message(self, *a):
        pass


def sunucu():
    s = HTTPServer(("127.0.0.1", 0), Sahte)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}"


def test_satir_coz():
    assert sg.satir_coz("4.2,81,37") == {"ic_sicaklik_c": 4.2, "ic_nem_yuzde": 81.0, "toprak_nemi_yuzde": 37.0}
    assert sg.satir_coz("4.2;81;") == {"ic_sicaklik_c": 4.2, "ic_nem_yuzde": 81.0}
    assert sg.satir_coz('{"sicaklik": 3.5, "toprak": 22}') == {"ic_sicaklik_c": 3.5, "toprak_nemi_yuzde": 22.0}
    assert sg.satir_coz("sicaklik,nem,toprak") is None
    assert sg.satir_coz("") is None


def test_uctan_uca(tmp_path):
    GELEN.clear()
    s, adres = sunucu()
    try:
        assert sg.main(["--adres", adres, "bagla", "--cihaz", "sera-01", "--sera", "1",
                        "--kullanici", "admin", "--sifre", "x"]) == 0
        assert sg.main(["--adres", adres, "--anahtar", "gizli", "tek", "--cihaz", "sera-01",
                        "--sicaklik", "4.2", "--toprak", "37"]) == 0
        assert GELEN[-1][1] == {"cihaz_id": "sera-01", "ic_sicaklik_c": 4.2, "toprak_nemi_yuzde": 37.0}
        assert sg.main(["--adres", adres, "--anahtar", "yanlis", "tek", "--cihaz", "sera-01", "--sicaklik", "4"]) == 1
        dosya = tmp_path / "o.csv"
        dosya.write_text("zaman,ic_sicaklik_c,ic_nem_yuzde,toprak_nemi_yuzde\n"
                         "2026-11-10T02:00:00+03:00,3.1,88,40\n2026-11-10T03:00:00+03:00,2.4,90,\n", encoding="utf-8")
        assert sg.main(["--adres", adres, "--anahtar", "gizli", "csv", "--cihaz", "sera-01", "--dosya", str(dosya)]) == 0
        assert GELEN[-1][1] == {"cihaz_id": "sera-01", "zaman": "2026-11-10T03:00:00+03:00",
                                "ic_sicaklik_c": 2.4, "ic_nem_yuzde": 90.0}
    finally:
        s.shutdown()
