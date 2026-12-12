"""Integration tests for exported cPanel hosting rules (Apache 2.4)."""

import pathlib
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request


class ApacheRoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        httpd = shutil.which("httpd")
        if not httpd:
            raise RuntimeError("Run with nix shell nixpkgs#apacheHttpd -c python3 -m unittest discover -s tests")
        cls.temp = tempfile.TemporaryDirectory(prefix="gsml-apache-", dir="/tmp")
        cls.root = pathlib.Path(cls.temp.name)
        cls.root.chmod(0o755)
        cls.site = cls.root / "site"
        cls.site.mkdir(mode=0o755)
        source = pathlib.Path(__file__).resolve().parents[1] / "public" / ".htaccess"
        shutil.copyfile(source, cls.site / ".htaccess")
        (cls.site / "assets").mkdir(mode=0o755)
        (cls.site / "assets" / "app.js").write_text("console.log('static asset');")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        modules = pathlib.Path(httpd).resolve().parents[1] / "modules"
        loaded = ["mpm_event", "unixd", "authz_core", "dir", "rewrite"]
        config = cls.root / "httpd.conf"
        config.write_text(
            f'ServerRoot "{cls.root}"\n'
            + "".join(f'LoadModule {name}_module "{modules}/mod_{name}.so"\n' for name in loaded)
            + f"Listen 127.0.0.1:{cls.port}\nServerName localhost\n"
            + "User nobody\nGroup nogroup\n"
            + f'PidFile "{cls.root}/httpd.pid"\nErrorLog "{cls.root}/errors.log"\n'
            + f'DocumentRoot "{cls.site}"\n'
            + f'<Directory "{cls.site}">\nAllowOverride FileInfo Indexes\nRequire all granted\nOptions -Indexes\n</Directory>\n'
        )
        subprocess.run([httpd, "-t", "-f", str(config)], check=True, capture_output=True)
        cls.server = subprocess.Popen([httpd, "-X", "-f", str(config)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", cls.port), timeout=0.1):
                    break
            except OSError:
                if cls.server.poll() is not None:
                    raise RuntimeError((cls.root / "errors.log").read_text())
                time.sleep(0.05)
        else:
            raise RuntimeError("Apache did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.temp.cleanup()

    def setUp(self):
        (self.site / "index.html").write_text("GSM Logistics entry file")

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as response:
                return response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode()

    def test_homepage_serves_entry_file(self):
        self.assertEqual(self.get("/"), (200, "GSM Logistics entry file"))

    def test_direct_entry_file_does_not_loop(self):
        self.assertEqual(self.get("/index.html"), (200, "GSM Logistics entry file"))

    def test_all_site_routes_fall_back_once(self):
        for route in ["about", "services", "industries", "learn", "articles", "clients", "contact"]:
            with self.subTest(route=route):
                self.assertEqual(self.get(f"/{route}"), (200, "GSM Logistics entry file"))

    def test_static_asset_is_not_rewritten(self):
        self.assertEqual(self.get("/assets/app.js"), (200, "console.log('static asset');"))

    def test_missing_entry_file_returns_404_without_loop(self):
        (self.site / "index.html").unlink()
        for path in ["/index.html", "/services"]:
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 404)
        self.assertNotIn("AH00124", (self.root / "errors.log").read_text())


if __name__ == "__main__":
    unittest.main()