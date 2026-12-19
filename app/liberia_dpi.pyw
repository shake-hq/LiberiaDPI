import os, sys, time, json, ssl, struct, socket, ctypes.wintypes, subprocess, asyncio, threading, ctypes, winreg, shutil
import urllib.request, urllib.parse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import statistics, psutil
from PIL import Image
import pystray

NOWIN = subprocess.CREATE_NO_WINDOW
if not ctypes.windll.shell32.IsUserAnAdmin():
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable,
        " ".join(f'"{a}"' for a in sys.argv), None, 1)
    sys.exit()
try:
    import pydivert
except ImportError:
    ctypes.windll.user32.MessageBoxW(0, "pydivert yok.", "LiberiaDPI", 0)
    sys.exit()

# ---------- renkler, klasörler, ayarlar ----------
MID, BLUE, CYAN, TEAL, WHITE, GRAY = "#0B132B", "#2563EB", "#22D3EE", "#14B8A6", "#F5F8FC", "#637083"
CARD, SIDE = "#111C3A", "#0E1833"
VERSION = "1.2.1"
GITHUB_REPO = ""  # yayından sonra buraya "kullanici/LiberiaDPI" yaz; boşsa güncelleme kontrolü kapalı
update_info = {}
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
buf = ctypes.create_unicode_buffer(260)
ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)
FOLDER = os.path.join(buf.value, "LiberiaDPI")
os.makedirs(FOLDER, exist_ok=True)
LOG, CFG = os.path.join(FOLDER, "hata_kaydi.txt"), os.path.join(FOLDER, "ayarlar.json")
PORT, KEY = 8881, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
DEFAULT = {"dns": 0, "custom": "", "tray": True, "autostart": False, "ads": False, "trackers": False, "engine": True, "exclude": "", "lang": "en", "bg": "basic", "palette": "aurora", "mine": {}, "net": {}}
cfg = dict(DEFAULT)
try:
    cfg.update(json.load(open(CFG, encoding="utf-8")))
except Exception:
    pass

def save_cfg():
    json.dump(cfg, open(CFG, "w", encoding="utf-8"), indent=1)

PROVIDERS = [("Cloudflare", "DoH", "https://1.1.1.1/dns-query"), ("Google", "DoH", "https://dns.google/resolve"),
             ("Cloudflare", "DoT", "1.1.1.1"), ("Quad9", "DoT", "9.9.9.9")]
ADS = ("doubleclick.net", "googlesyndication.com", "googleadservices.com", "adnxs.com", "taboola.com", "outbrain.com")
TRACKERS = ("google-analytics.com", "googletagmanager.com", "hotjar.com", "mixpanel.com", "scorecardresearch.com", "segment.io")
TARGET, FAKE = b"updates.discord.com", b"updates.example.com"
TRICKS = [3, 4, 5, 6, 8, "bozuk", "ters"]
stats = {"ok": 0, "bad": 0, "since": None, "blocked": 0}
events = deque(maxlen=300)
saved, cache = {}, {}
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
POOL = ThreadPoolExecutor(32)

def log(text):
    events.append(time.strftime("%H:%M:%S ") + text)
    stats["ok"] += text.startswith("oldu")
    if text.startswith(("hata", "surucu hatasi")):
        stats["bad"] += 1
        big = os.path.exists(LOG) and os.path.getsize(LOG) > 200_000
        with open(LOG, "w" if big else "a", encoding="utf-8") as f:
            f.write(time.strftime("%d.%m %H:%M ") + text + "\n")

# ---------- DNS: DoH, DoT, özel ----------
def doh(base, host):
    req = urllib.request.Request(f"{base}?name={host}&type=A", headers={"accept": "application/dns-json"})
    data = json.load(direct.open(req, timeout=5))
    return [a["data"] for a in data["Answer"] if a["type"] == 1][0]

def recv_all(sock, n):
    out = b""
    while len(out) < n:
        chunk = sock.recv(n - len(out))
        if not chunk:
            raise ConnectionError
        out += chunk
    return out

def dot(server, host):
    q = struct.pack(">HHHHHH", 0x4C42, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0" + struct.pack(">HH", 1, 1)
    with socket.create_connection((server, 853), 5) as raw, ssl.create_default_context().wrap_socket(raw, server_hostname=server) as t:
        t.sendall(struct.pack(">H", len(q)) + q)
        r = recv_all(t, struct.unpack(">H", recv_all(t, 2))[0])
    i = 12
    while r[i]:
        i += r[i] + 1
    i += 5
    for _ in range(struct.unpack(">H", r[6:8])[0]):
        while r[i] and r[i] < 192:
            i += r[i] + 1
        i += 1 if r[i] == 0 else 2
        typ, _, _, ln = struct.unpack(">HHIH", r[i:i+10])
        if typ == 1 and ln == 4:
            return socket.inet_ntoa(r[i+10:i+14])
        i += 10 + ln
    raise ValueError

def resolve(host):
    try:
        socket.inet_aton(host)
        return host
    except OSError:
        pass
    if host not in cache:
        try:
            custom = cfg["custom"].strip()
            if cfg["dns"] == -1 and custom:
                cache[host] = doh(custom, host) if custom.startswith("http") else dot(custom, host)
            else:
                _, kind, addr = PROVIDERS[max(cfg["dns"], 0)]
                cache[host] = doh(addr, host) if kind == "DoH" else dot(addr, host)
        except Exception:
            return host
    return cache[host]

def blocked(host):
    lists = (ADS if cfg["ads"] else ()) + (TRACKERS if cfg["trackers"] else ())
    return any(host == d or host.endswith("." + d) for d in lists)

# ---------- paket motoru ----------
handle_w, trick_no = None, 0

def divert():
    global handle_w, trick_no
    try:
        rule = "outbound and ip and tcp.DstPort == 443 and tcp.PayloadLength > 0 and tcp.Payload[0] == 0x16"
        with pydivert.WinDivert(rule) as w:
            handle_w = w
            for packet in w:
                data = bytes(packet.payload)
                pos = data.find(TARGET)
                if pos < 0:
                    w.send(packet)
                    continue
                trick = TRICKS[trick_no % len(TRICKS)]
                trick_no += 1
                log(f"surucu deniyor: {trick}")
                seq, ttl = packet.tcp.seq_num, packet.ipv4.ttl
                if trick != "ters":
                    packet.payload = data.replace(TARGET, FAKE)
                    if trick == "bozuk":
                        w.send(packet)
                        packet.tcp.cksum = (packet.tcp.cksum + 1) % 65536
                        w.send(packet, recalculate_checksum=False)
                    else:
                        packet.ipv4.ttl = trick
                        w.send(packet)
                    packet.ipv4.ttl = ttl
                mid = pos + len(TARGET) // 2
                packet.payload = data[mid:]
                packet.tcp.seq_num = (seq + mid) % 2**32
                w.send(packet)
                packet.payload = data[:mid]
                packet.tcp.seq_num = seq
                w.send(packet)
    except Exception as e:
        if handle_w is not None:
            log(f"surucu hatasi: {e!r}")

def start_driver():
    if handle_w is None:
        threading.Thread(target=divert, daemon=True).start()

def stop_driver():
    global handle_w
    w, handle_w = handle_w, None
    try:
        if w:
            w.close()
    except Exception:
        pass
    for name in ("WinDivert", "WinDivert14"):
        subprocess.run(["sc", "stop", name], creationflags=NOWIN, capture_output=True)

# ---------- yerel proxy (HTTP + SOCKS5) ----------
def split_hello(record, host):
    head, body = record[:3], record[5:]
    pos = body.find(host.encode())
    mid = pos + len(host) // 2 if pos > 0 else len(body) // 2
    return [head + len(p).to_bytes(2, "big") + p for p in (body[:1], body[1:mid], body[mid:]) if p]

def methods(hello, host):
    if host.encode() == TARGET and cfg["engine"]:
        data = hello[5:]
        cut = max(data.find(TARGET) - 10, 1)
        two = [hello[:3] + len(x).to_bytes(2, "big") + x for x in (data[:cut], data[cut:])]
        return [("surucu", two)] * len(TRICKS)
    body = hello[5:]
    pos = hello.find(host.encode())
    mid = pos + len(host) // 2 if pos > 0 else len(hello) // 2
    mini = b"".join(hello[:3] + len(body[i:i+4]).to_bytes(2, "big") + body[i:i+4] for i in range(0, len(body), 4))
    return [("mini-kayit", [mini]), ("kayit-bolme", split_hello(hello, host)),
            ("paket-bolme", [hello[:1], hello[1:mid], hello[mid:]]), ("duz", [hello])]

async def connect_tls(ip, port, hello, host):
    for name, parts in methods(hello, host):
        writer = None
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), 6)
            for part in parts:
                writer.write(part)
                await writer.drain()
                await asyncio.sleep(0.05)
            answer = await asyncio.wait_for(reader.read(65536), 5)
            if answer[:1] == b"\x16":
                log(f"oldu: {host} ({name})")
                return reader, writer, answer
            log(f"yontem olmadi: {host} ({name})")
        except Exception as e:
            log(f"yontem olmadi: {host} ({name}) {type(e).__name__}")
        if writer:
            writer.close()
    raise ConnectionError(host)

async def pipe(reader, writer):
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()

async def handle(cr, cw):
    sw, request = None, b""
    try:
        first = await cr.readexactly(1)
        socks = first == b"\x05"
        if socks:
            await cr.readexactly((await cr.readexactly(1))[0])
            cw.write(b"\x05\x00")
            h = await cr.readexactly(4)
            if h[1] != 1:
                raise ValueError("socks")
            if h[3] == 1:
                host = socket.inet_ntoa(await cr.readexactly(4))
            else:
                host = (await cr.readexactly((await cr.readexactly(1))[0])).decode()
            port, method = int.from_bytes(await cr.readexactly(2), "big"), "CONNECT"
        else:
            request = first + await cr.readuntil(b"\r\n\r\n")
            method, target, _ = request.split(b"\r\n")[0].decode().split(" ")
            if method == "CONNECT":
                host, port = target.rsplit(":", 1)
                port = int(port)
            else:
                url = urllib.parse.urlsplit(target)
                host, port = url.hostname, url.port or 80
        if blocked(host):
            stats["blocked"] += 1
            cw.write(b"\x05\x02\x00\x01\0\0\0\0\0\0" if socks else b"HTTP/1.1 403 Forbidden\r\n\r\n")
            cw.close()
            return
        ip = await asyncio.get_running_loop().run_in_executor(POOL, resolve, host)
        if method == "CONNECT":
            cw.write(b"\x05\x00\x00\x01\0\0\0\0\0\0" if socks else b"HTTP/1.1 200 Connection Established\r\n\r\n")
            head = await cr.readexactly(5)
            if head[0] == 22:
                head += await cr.readexactly(int.from_bytes(head[3:5], "big"))
                sr, sw, answer = await connect_tls(ip, port, head, host)
                cw.write(answer)
            else:
                sr, sw = await asyncio.open_connection(ip, port)
                sw.write(head)
        else:
            sr, sw = await asyncio.open_connection(ip, port)
            path = (url.path or "/") + ("?" + url.query if url.query else "")
            sw.write(request.replace(target.encode(), path.encode(), 1))
        await asyncio.gather(pipe(cr, sw), pipe(sr, cw))
    except Exception as e:
        log(f"hata: {host if 'host' in locals() else '?'} {type(e).__name__} {str(e)[:70]}")
        cw.close()
        if sw:
            sw.close()

def run_proxy():
    async def serve():
        server = await asyncio.start_server(handle, "127.0.0.1", PORT)
        async with server:
            await server.serve_forever()
    asyncio.run(serve())

# ---------- Windows ayarları ----------
def refresh():
    for option in (39, 37):
        ctypes.windll.wininet.InternetSetOptionW(0, option, 0, 0)

def proxy_on():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_ALL_ACCESS) as k:
        for n in ("ProxyEnable", "ProxyServer", "ProxyOverride"):
            try:
                saved[n] = winreg.QueryValueEx(k, n)
            except FileNotFoundError:
                saved[n] = None
        winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "ProxyServer", 0, winreg.REG_SZ, f"127.0.0.1:{PORT}")
        winreg.SetValueEx(k, "ProxyOverride", 0, winreg.REG_SZ, "<local>;" + cfg["exclude"].replace(",", ";"))
    refresh()

def proxy_off():
    if not saved:
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_ALL_ACCESS) as k:
        for n, old in saved.items():
            if old:
                winreg.SetValueEx(k, n, 0, old[1], old[0])
            else:
                try:
                    winreg.DeleteValue(k, n)
                except FileNotFoundError:
                    pass
    saved.clear()
    refresh()

def set_autostart(on):
    if not getattr(sys, "frozen", False):
        return
    cmd = ["schtasks", "/Create", "/F", "/TN", "LiberiaDPI", "/SC", "ONLOGON", "/RL", "HIGHEST",
           "/TR", f'"{sys.executable}" --gizli'] if on else ["schtasks", "/Delete", "/F", "/TN", "LiberiaDPI"]
    subprocess.run(cmd, creationflags=NOWIN, capture_output=True)

def update_tray():
    pass

def current_ssid():
    try:
        out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True,
                             creationflags=NOWIN, timeout=5).stdout
        for line in out.splitlines():
            if line.strip().startswith("SSID") and not line.strip().startswith("SSID B"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return ""

def auto_profile():
    name = cfg["net"].get(current_ssid())
    p = BUILTIN.get(name) or cfg["mine"].get(name) if name else None
    if p:
        apply_profile(p)

def connect():
    if not saved:
        auto_profile()
        proxy_on()
        if cfg["engine"]:
            start_driver()
        stats["since"] = time.time()
    update_tray()

def disconnect():
    proxy_off()
    stop_driver()
    stats["since"] = None
    update_tray()

def toggle():
    disconnect() if saved else connect()

def open_discord():
    exe = os.path.join(os.environ["LOCALAPPDATA"], "Discord", "Update.exe")
    if not os.path.exists(exe):
        return "Discord bulunamadı."
    connect()
    subprocess.run(["taskkill", "/F", "/IM", "Discord.exe"], creationflags=NOWIN, capture_output=True)
    proxy = f"http://127.0.0.1:{PORT}"
    subprocess.Popen([exe, "--processStart", "Discord.exe", "--process-start-args", f"--proxy-server={proxy}"],
                     env=dict(os.environ, HTTP_PROXY=proxy, HTTPS_PROXY=proxy))
    return ""

def test_all():
    if not saved:
        return "Önce bağlan."
    opener = urllib.request.build_opener(urllib.request.ProxyHandler(
        {"http": f"http://127.0.0.1:{PORT}", "https": f"http://127.0.0.1:{PORT}"}))
    lines = []
    for host in ("discord.com", "updates.discord.com", "cdn.discordapp.com", "www.youtube.com"):
        try:
            opener.open(f"https://{host}", timeout=12)
            ok = True
        except urllib.error.HTTPError:
            ok = True
        except Exception:
            ok = False
        lines.append(f"{'✔' if ok else '✘'}  {host}")
    return "\n".join(lines)

# ---------- ağ izleme, sağlık testi, akıllı tarama, teşhis ----------
net, rec = {"down": 0.0, "up": 0.0, "ping": None}, {"name": None}

def tcp_ping(host="1.1.1.1", port=443):
    t = time.perf_counter()
    try:
        socket.create_connection((host, port), 2).close()
        return (time.perf_counter() - t) * 1000
    except OSError:
        return None

def monitor():
    last, t0 = psutil.net_io_counters(), time.time()
    while True:
        time.sleep(1)
        cur, t1 = psutil.net_io_counters(), time.time()
        net["down"] = (cur.bytes_recv - last.bytes_recv) * 8 / (t1 - t0) / 1e6
        net["up"] = (cur.bytes_sent - last.bytes_sent) * 8 / (t1 - t0) / 1e6
        last, t0 = cur, t1

def ping_loop():
    while True:
        net["ping"] = tcp_ping()
        time.sleep(3)

def health_test():
    pings = []
    for _ in range(15):
        pings.append(tcp_ping())
        time.sleep(0.15)
    good = [p for p in pings if p is not None]
    loss = 100 * (len(pings) - len(good)) / len(pings)
    avg = statistics.mean(good) if good else 0
    jitter = statistics.pstdev(good) if len(good) > 1 else 0
    dns = []
    for h in ("discord.com", "youtube.com", "wikipedia.org"):
        cache.pop(h, None)
        t = time.perf_counter()
        resolve(h)
        dns.append((time.perf_counter() - t) * 1000)
    verdict = "Kararlı" if loss == 0 and jitter < 15 and avg < 120 else "Dalgalı" if loss < 10 else "Kötü"
    return (f"Gecikme: {avg:.0f} ms\nTitreşim: {jitter:.0f} ms\nPaket kaybı: %{loss:.0f}\n"
            f"DNS çözümleme: {statistics.mean(dns):.0f} ms\nKararlılık: {verdict}")

def tls_ok(host, ip):
    try:
        with socket.create_connection((ip, 443), 6) as s, ssl.create_default_context().wrap_socket(s, server_hostname=host):
            return True
    except Exception:
        return False

def smart_scan():
    try:
        sys_ip = socket.gethostbyname("discord.com")
    except OSError:
        sys_ip = None
    cache.pop("discord.com", None)
    cache.pop("updates.discord.com", None)
    doh_ip, up_ip = resolve("discord.com"), resolve("updates.discord.com")
    a = bool(sys_ip) and tls_ok("discord.com", sys_ip)
    b, c = tls_ok("discord.com", doh_ip), tls_ok("updates.discord.com", up_ip)
    if not b:
        rec["name"], text = "Dengeli (önerilen)", "Sağlayıcın site adına bakıp bağlantıyı kesiyor (SNI engeli)."
    elif not a:
        rec["name"], text = "Dengeli (önerilen)", "Sağlayıcının DNS'i yanlış adres veriyor (DNS engeli)."
    elif not c:
        rec["name"], text = "Dengeli (önerilen)", "Discord güncelleme adresi engelli."
    else:
        rec["name"], text = "Sadece DNS", "Belirgin bir engel görünmüyor."
    return f"{text}\nÖnerilen profil: {rec['name']}"

def diagnose():
    text, msgs = "\n".join(events), []
    if "surucu hatasi" in text:
        msgs.append("Paket sürücüsü başlamadı. Uygulamanın yönetici olarak açıldığından ve antivirüsün engellemediğinden emin ol.")
    if text.count("ConnectionResetError"):
        msgs.append(T("Sağlayıcın bazı bağlantıları ortada kesiyor ({n} kez). Bu bir engel belirtisi; uygulama otomatik başka yöntem deniyor. Sürerse 'Dengeli' profili seç.").replace("{n}", str(text.count("ConnectionResetError"))))
    if "gaierror" in text:
        msgs.append("Bir adres bulunamadı: yazım yanlışı olabilir ya da DNS sağlayıcısı cevap vermiyor. DNS sayfasından başkasını dene.")
    if "TimeoutError" in text:
        msgs.append("Bazı bağlantılar zaman aşımına uğradı: internet yavaş olabilir ya da o adres engelli.")
    if not msgs:
        msgs.append("Şu an bir sorun görünmüyor." if saved else "Bağlantı kapalı. Logoya basarak başlat.")
    return "Teşhis:\n" + "\n".join("• " + m for m in msgs)

# ---------- profiller ----------
BUILTIN = {"Dengeli (önerilen)": {"dns": 0, "engine": True, "ads": False, "trackers": False},
           "Gizlilik odaklı": {"dns": 0, "engine": True, "ads": True, "trackers": True},
           "Sadece DNS": {"dns": 0, "engine": False, "ads": False, "trackers": False},
           "Google DNS": {"dns": 1, "engine": True, "ads": False, "trackers": False}}

def clean_profile(raw):
    ok, p = lambda s: isinstance(s, str) and len(s) < 200 and all(c.isalnum() or c in ":/.-_?=&%;," for c in s), {}
    if isinstance(raw.get("dns"), int) and -1 <= raw["dns"] < len(PROVIDERS):
        p["dns"] = raw["dns"]
    for k in ("engine", "ads", "trackers"):
        if isinstance(raw.get(k), bool):
            p[k] = raw[k]
    for k in ("custom", "exclude"):
        if ok(raw.get(k)):
            p[k] = raw[k]
    return p

def apply_profile(p):
    cfg.update(p)
    cache.clear()
    save_cfg()

APPS = (("Discord", None), ("Brave", r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        ("Chrome", r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        ("Edge", r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"))

def launch_app(name, path):
    if name == "Discord":
        return open_discord()
    exe = os.path.expandvars(path)
    if not os.path.exists(exe):
        return f"{name} bulunamadı."
    connect()
    subprocess.Popen([exe, f"--proxy-server=http://127.0.0.1:{PORT}"])
    return ""

# ---------- diller ----------
LANGS = [("tr", "Türkçe"), ("en", "English"), ("zh", "中文"), ("hi", "हिन्दी"), ("es", "Español"), ("fr", "Français"),
         ("ar", "العربية"), ("bn", "বাংলা"), ("pt", "Português"), ("ru", "Русский"), ("ur", "اردو")]
CODES = ["en", "zh", "hi", "es", "fr", "ar", "bn", "pt", "ru", "ur"]
RAW = """
Ana sayfa | Home | 主页 | होम | Inicio | Accueil | الرئيسية | হোম | Início | Главная | ہوم
Bağlantı merkezi | Connection hub | 连接中心 | कनेक्शन केंद्र | Centro de conexión | Centre de connexion | مركز الاتصال | সংযোগ কেন্দ্র | Central de conexão | Центр подключения | کنکشن سینٹر
Uygulamalar | Apps | 应用 | ऐप्स | Aplicaciones | Applications | التطبيقات | অ্যাপস | Aplicativos | Приложения | ایپس
Gizlilik | Privacy | 隐私 | गोपनीयता | Privacidad | Confidentialité | الخصوصية | গোপনীয়তা | Privacidade | Конфиденциальность | رازداری
Profiller | Profiles | 配置文件 | प्रोफ़ाइल | Perfiles | Profils | الملفات الشخصية | প্রোফাইল | Perfis | Профили | پروفائلز
Gelişmiş | Advanced | 高级 | उन्नत | Avanzado | Avancé | متقدم | উন্নত | Avançado | Дополнительно | اعلیٰ
Canlı log | Live log | 实时日志 | लाइव लॉग | Registro en vivo | Journal en direct | السجل المباشر | লাইভ লগ | Log ao vivo | Журнал | لائیو لاگ
Ayarlar | Settings | 设置 | सेटिंग्स | Ajustes | Paramètres | الإعدادات | সেটিংস | Configurações | Настройки | ترتیبات
Tam ekran (F11) | Fullscreen (F11) | 全屏 (F11) | फ़ुलस्क्रीन (F11) | Pantalla completa (F11) | Plein écran (F11) | ملء الشاشة (F11) | ফুলস্ক্রিন (F11) | Tela cheia (F11) | Полный экран (F11) | فل اسکرین (F11)
Bağlantı açık | Connected | 已连接 | कनेक्टेड | Conectado | Connecté | متصل | সংযুক্ত | Conectado | Подключено | منسلک
Bağlantı kapalı | Disconnected | 未连接 | डिस्कनेक्टेड | Desconectado | Déconnecté | غير متصل | সংযোগ বিচ্ছিন্ন | Desconectado | Отключено | منقطع
Kapatmak için logoya bas | Tap the logo to turn off | 点击徽标关闭 | बंद करने के लिए लोगो दबाएँ | Toca el logo para apagar | Touchez le logo pour arrêter | اضغط على الشعار للإيقاف | বন্ধ করতে লোগোতে চাপুন | Toque no logo para desligar | Нажмите на логотип, чтобы выключить | بند کرنے کے لیے لوگو دبائیں
Başlatmak için logoya bas | Tap the logo to start | 点击徽标开始 | शुरू करने के लिए लोगो दबाएँ | Toca el logo para iniciar | Touchez le logo pour démarrer | اضغط على الشعار للبدء | শুরু করতে লোগোতে চাপুন | Toque no logo para iniciar | Нажмите на логотип, чтобы начать | شروع کرنے کے لیے لوگو دبائیں
Discord'u aç | Open Discord | 打开 Discord | Discord खोलें | Abrir Discord | Ouvrir Discord | افتح Discord | Discord খুলুন | Abrir o Discord | Открыть Discord | Discord کھولیں
Açık kalma süresi | Uptime | 运行时间 | चालू रहने का समय | Tiempo activo | Durée active | مدة التشغيل | চালু থাকার সময় | Tempo ativo | Время работы | چلنے کا دورانیہ
Açılan bağlantı | Connections | 连接数 | कनेक्शन | Conexiones | Connexions | الاتصالات | সংযোগ | Conexões | Соединения | کنکشنز
Sorun | Problems | 问题 | समस्याएँ | Problemas | Problèmes | المشكلات | সমস্যা | Problemas | Проблемы | مسائل
Gecikme | Latency | 延迟 | विलंबता | Latencia | Latence | زمن الاستجابة | লেটেন্সি | Latência | Задержка | لیٹنسی
Bağlantıyı test et | Test connection | 测试连接 | कनेक्शन जाँचें | Probar conexión | Tester la connexion | اختبار الاتصال | সংযোগ পরীক্ষা | Testar conexão | Проверить соединение | کنکشن ٹیسٹ کریں
Hata raporu oluştur | Create error report | 生成错误报告 | त्रुटि रिपोर्ट बनाएँ | Crear informe de errores | Créer un rapport d'erreur | إنشاء تقرير أخطاء | ত্রুটি রিপোর্ট তৈরি | Criar relatório de erros | Создать отчёт об ошибках | خرابی رپورٹ بنائیں
Ayarları dışa aktar | Export settings | 导出设置 | सेटिंग्स निर्यात करें | Exportar ajustes | Exporter les paramètres | تصدير الإعدادات | সেটিংস এক্সপোর্ট | Exportar configurações | Экспорт настроек | ترتیبات برآمد کریں
Ayarları içe aktar | Import settings | 导入设置 | सेटिंग्स आयात करें | Importar ajustes | Importer les paramètres | استيراد الإعدادات | সেটিংস ইম্পোর্ট | Importar configurações | Импорт настроек | ترتیبات درآمد کریں
Akıllı tara | Smart scan | 智能扫描 | स्मार्ट स्कैन | Escaneo inteligente | Analyse intelligente | فحص ذكي | স্মার্ট স্ক্যান | Varredura inteligente | Умное сканирование | سمارٹ اسکین
Sağlık testi | Health test | 健康测试 | हेल्थ टेस्ट | Prueba de salud | Test de santé | اختبار الصحة | হেলথ টেস্ট | Teste de saúde | Тест состояния | ہیلتھ ٹیسٹ
Önerileni uygula | Apply suggestion | 应用建议 | सुझाव लागू करें | Aplicar sugerencia | Appliquer la suggestion | تطبيق الاقتراح | পরামর্শ প্রয়োগ | Aplicar sugestão | Применить совет | تجویز لاگو کریں
Liberia ile aç | Open with Liberia | 用 Liberia 打开 | Liberia से खोलें | Abrir con Liberia | Ouvrir avec Liberia | افتح عبر Liberia | Liberia দিয়ে খুলুন | Abrir com Liberia | Открыть через Liberia | Liberia سے کھولیں
Sistem tepsisinde çalış | Run in system tray | 在系统托盘运行 | सिस्टम ट्रे में चलाएँ | Ejecutar en la bandeja | Exécuter dans la zone de notification | التشغيل في شريط النظام | সিস্টেম ট্রেতে চালান | Executar na bandeja | Работать в трее | سسٹم ٹرے میں چلائیں
Otomatik başlat | Start automatically | 开机自动启动 | अपने आप शुरू करें | Iniciar automáticamente | Démarrer automatiquement | بدء تلقائي | স্বয়ংক্রিয় শুরু | Iniciar automaticamente | Автозапуск | خودکار شروع
Reklam engelleme | Ad blocking | 广告拦截 | विज्ञापन ब्लॉक | Bloqueo de anuncios | Blocage des publicités | حظر الإعلانات | বিজ্ঞাপন ব্লক | Bloqueio de anúncios | Блокировка рекламы | اشتہار بلاک
İzleyici engelleme | Tracker blocking | 追踪器拦截 | ट्रैकर ब्लॉक | Bloqueo de rastreadores | Blocage des traqueurs | حظر المتتبعات | ট্র্যাকার ব্লক | Bloqueio de rastreadores | Блокировка трекеров | ٹریکر بلاک
AÇIK | ON | 开 | चालू | SÍ | OUI | تشغيل | চালু | LIG. | ВКЛ | آن
KAPALI | OFF | 关 | बंद | NO | NON | إيقاف | বন্ধ | DESL. | ВЫКЛ | آف
Özel DNS | Custom DNS | 自定义 DNS | कस्टम DNS | DNS personalizado | DNS personnalisé | DNS مخصص | কাস্টম DNS | DNS personalizado | Свой DNS | کسٹم DNS
Uygula | Apply | 应用 | लागू करें | Aplicar | Appliquer | تطبيق | প্রয়োগ | Aplicar | Применить | لاگو کریں
RESMİ | OFFICIAL | 官方 | आधिकारिक | OFICIAL | OFFICIEL | رسمي | অফিসিয়াল | OFICIAL | ОФИЦИАЛЬНЫЙ | سرکاری
Profil içe aktar | Import profile | 导入配置文件 | प्रोफ़ाइल आयात | Importar perfil | Importer un profil | استيراد ملف | প্রোফাইল ইম্পোর্ট | Importar perfil | Импорт профиля | پروفائل درآمد
Profilimi dışa aktar | Export my profile | 导出我的配置文件 | मेरा प्रोफ़ाइल निर्यात | Exportar mi perfil | Exporter mon profil | تصدير ملفي | আমার প্রোফাইল এক্সপোর্ট | Exportar meu perfil | Экспорт моего профиля | میرا پروفائل برآمد
DNS sağlayıcısı | DNS provider | DNS 提供商 | DNS प्रदाता | Proveedor DNS | Fournisseur DNS | مزود DNS | DNS প্রদানকারী | Provedor DNS | DNS-провайдер | DNS فراہم کنندہ
Bağlantı durumu | Connection status | 连接状态 | कनेक्शन स्थिति | Estado de conexión | État de la connexion | حالة الاتصال | সংযোগের অবস্থা | Status da conexão | Состояние подключения | کنکشن کی حالت
Paket sürücüsü | Packet driver | 数据包驱动 | पैकेट ड्राइवर | Controlador de paquetes | Pilote de paquets | مشغل الحزم | প্যাকেট ড্রাইভার | Driver de pacotes | Драйвер пакетов | پیکٹ ڈرائیور
Veri toplama | Data collection | 数据收集 | डेटा संग्रह | Recopilación de datos | Collecte de données | جمع البيانات | তথ্য সংগ্রহ | Coleta de dados | Сбор данных | ڈیٹا اکٹھا کرنا
Diske yazılan | Saved to disk | 保存到磁盘的内容 | डिस्क पर सहेजा गया | Guardado en disco | Écrit sur le disque | المحفوظ على القرص | ডিস্কে সংরক্ষিত | Salvo no disco | Записывается на диск | ڈسک پر محفوظ
Engellenen reklam/izleyici | Blocked ads/trackers | 已拦截广告/追踪器 | ब्लॉक किए गए विज्ञापन/ट्रैकर | Anuncios/rastreadores bloqueados | Pubs/traqueurs bloqués | الإعلانات/المتتبعات المحظورة | ব্লক করা বিজ্ঞাপন/ট্র্যাকার | Anúncios/rastreadores bloqueados | Заблокировано реклам/трекеров | بلاک شدہ اشتہار/ٹریکر
Titreşim | Jitter | 抖动 | जिटर | Fluctuación | Gigue | التذبذب | জিটার | Jitter | Джиттер | جٹر
Paket kaybı | Packet loss | 丢包率 | पैकेट हानि | Pérdida de paquetes | Perte de paquets | فقدان الحزم | প্যাকেট লস | Perda de pacotes | Потеря пакетов | پیکٹ لاس
DNS çözümleme | DNS lookup | DNS 解析 | DNS लुकअप | Resolución DNS | Résolution DNS | تحليل DNS | DNS লুকআপ | Resolução DNS | Разрешение DNS | DNS لک اپ
Kararlılık | Stability | 稳定性 | स्थिरता | Estabilidad | Stabilité | الاستقرار | স্থিতিশীলতা | Estabilidade | Стабильность | استحکام
Kararlı | Stable | 稳定 | स्थिर | Estable | Stable | مستقر | স্থিতিশীল | Estável | Стабильно | مستحکم
Dalgalı | Unstable | 波动 | अस्थिर | Inestable | Instable | متذبذب | অস্থির | Instável | Нестабильно | غیر مستحکم
Kötü | Poor | 差 | खराब | Mala | Mauvaise | سيئ | খারাপ | Ruim | Плохо | خراب
Önerilen profil | Suggested profile | 推荐配置 | सुझाया गया प्रोफ़ाइल | Perfil sugerido | Profil suggéré | الملف المقترح | প্রস্তাবিত প্রোফাইল | Perfil sugerido | Рекомендуемый профиль | تجویز کردہ پروفائل
Teşhis | Diagnosis | 诊断 | निदान | Diagnóstico | Diagnostic | التشخيص | নির্ণয় | Diagnóstico | Диагностика | تشخیص
Aç | Open
Bağlan | Connect
Bağlantıyı kes | Disconnect
Çıkış | Quit
Arka plan | Background
Veri klasörü | Data folder
Arayüz önbelleği | Interface cache
Hata kaydını temizle | Clear error log
Önbelleği temizle | Clear cache
Veri klasörünü aç | Open data folder
Hata kaydı temizlendi. | Error log cleared.
Önbellek temizleniyor, uygulamayı kapatıp tekrar aç. | Cache is being cleared; close and reopen the app.
Renk paleti | Color palette
Arayüzün renk teması. | The interface's color theme.
Aurora | Aurora
Mor Gece | Purple Night
Yeşil Orman | Green Forest
Gün Batımı | Sunset
Mono | Mono
Arayüzün arka planı. Basic hafiftir ve varsayılandır. | The interface background. Basic is light and the default.
Basic | Basic
Akıcı | Fluid
Düz | Flat
Dengeli (önerilen) | Balanced (recommended)
Gizlilik odaklı | Privacy focused
Sadece DNS | DNS only
Siteleri bulmak için kullanılan şifreli DNS sağlayıcısı. | The encrypted DNS provider used to look up sites.
Bağlantı davranışı ve filtreler. | Connection behavior and filters.
Pencere kapanınca arka planda çalışmaya devam eder | Keeps running in the background when the window is closed
Bilgisayar açılınca kendiliğinden bağlanır | Connects by itself when the computer starts
Bilinen reklam adreslerini filtreler | Filters known ad addresses
Takip amaçlı adreslere bağlantıyı keser | Cuts connections to tracking addresses
Bağlantı olayları. En yeni en altta. | Connection events. Newest at the bottom.
Test, rapor ve ayarları taşıma. | Test, report and move your settings.
Analiz, sağlık testi ve sorun teşhisi. | Analysis, health test and problem diagnosis.
Hangi uygulamanın Liberia üzerinden açılacağını sen seç. | Choose which apps open through Liberia.
Bu adreslerde Liberia kullanılmasın (virgülle ayır): | Don't use Liberia for these addresses (comma separated):
Uygulamanın ne yaptığı, açıkça. | What the app does, plainly.
Açık, sadece bu bilgisayarda (127.0.0.1) | On, only on this computer (127.0.0.1)
Kapalı | Off
Çalışıyor | Running
Çalışmıyor | Not running
Yok. Hiçbir şey gönderilmez | None. Nothing is sent
Ayarlar ve sadece hata kaydı | Settings and the error log only
Sadece bellekte, kapanınca silinir | Memory only, deleted on exit
Hazır ayar paketleri. Profil sadece ayar içerir, kod çalıştırmaz. | Ready-made settings packs. A profile contains settings only and never runs code.
Çevrimiçi profil mağazası henüz yok; şimdilik dosyayla paylaşılıyor. | No online profile store yet; profiles are shared as files for now.
Oyunlar Windows'un proxy ayarını kullanmaz; Liberia onlara dokunmaz. | Games don't use the Windows proxy setting; Liberia leaves them alone.
Değişiklik bir sonraki bağlanışta geçerli olur. | Changes apply the next time you connect.
Özel DNS: https:// ile başlayan DoH adresi (JSON) ya da DoT sunucusu (örn. 9.9.9.9) | Custom DNS: a DoH address starting with https:// (JSON) or a DoT server (e.g. 9.9.9.9)
Paket sürücüsü başlamadı. Uygulamanın yönetici olarak açıldığından ve antivirüsün engellemediğinden emin ol. | The packet driver did not start. Make sure the app runs as administrator and your antivirus is not blocking it.
Bir adres bulunamadı: yazım yanlışı olabilir ya da DNS sağlayıcısı cevap vermiyor. DNS sayfasından başkasını dene. | An address was not found: it may be a typo or the DNS provider is not answering. Try another one on the DNS page.
Bazı bağlantılar zaman aşımına uğradı: internet yavaş olabilir ya da o adres engelli. | Some connections timed out: your internet may be slow or that address is blocked.
Şu an bir sorun görünmüyor. | No problems right now.
Bağlantı kapalı. Logoya basarak başlat. | Disconnected. Tap the logo to start.
Sağlayıcın site adına bakıp bağlantıyı kesiyor (SNI engeli). | Your provider reads the site name and cuts the connection (SNI blocking).
Sağlayıcının DNS'i yanlış adres veriyor (DNS engeli). | Your provider's DNS returns wrong addresses (DNS blocking).
Discord güncelleme adresi engelli. | The Discord update address is blocked.
Belirgin bir engel görünmüyor. | No clear blocking found.
Taranıyor, yarım dakika sürebilir... | Scanning, may take half a minute...
Test ediliyor... | Testing...
Test ediliyor, bekle... | Testing, please wait...
Önce bağlan. | Connect first.
Güvenilmeyen profil | Untrusted profile
Bunu kendin hazırlamadıysan sadece tanıdığın birinden gelmişse uygula. Özel DNS seni sahte sitelere yönlendirebilir. | Apply this only if you made it yourself or got it from someone you know. A custom DNS can send you to fake sites.
Vazgeç | Cancel | 取消 | रद्द करें | Cancelar | Annuler | إلغاء | বাতিল | Cancelar | Отмена | منسوخ کریں
Profil uygulandı. | Profile applied.
Ayarlar alındı. | Settings imported.
Dosya okunamadı. | The file could not be read.
Rapor klasörü açıldı. | Report folder opened.
Önce Akıllı tara'ya bas. | Press Smart scan first.
Discord bulunamadı. | Discord was not found.
Benim profillerim | My profiles
Kaydet | Save | 保存 | सहेजें | Guardar | Enregistrer | حفظ | সংরক্ষণ | Salvar | Сохранить | محفوظ کریں
Sil | Delete | 删除 | हटाएँ | Eliminar | Supprimer | حذف | মুছুন | Excluir | Удалить | حذف کریں
Yok | None | 无 | कोई नहीं | Ninguno | Aucun | لا شيء | কিছু নয় | Nenhum | Нет | کوئی نہیں
Profil adı | Profile name
Bu ağ için otomatik profil | Automatic profile for this network
Ağ bulunamadı | No Wi-Fi network found
Profil kaydedildi. | Profile saved.
Bağış | Donate | 捐赠 | दान | Donar | Faire un don | تبرع | অনুদান | Doar | Пожертвовать | عطیہ
Projeyi destekle | Support the project
LiberiaDPI ücretsiz ve açık kaynaklı. Beğendiysen geliştirmeye destek olabilirsin. | LiberiaDPI is free and open source. If you like it, you can support its development.
Kopyala | Copy
LiberiaDPI zaten açık. Sağ alttaki tepsiden aç. | LiberiaDPI is already running. Open it from the tray icon at the bottom right.
Sağlayıcın bazı bağlantıları ortada kesiyor ({n} kez). Bu bir engel belirtisi; uygulama otomatik başka yöntem deniyor. Sürerse 'Dengeli' profili seç. | Your provider is cutting some connections midway ({n} times). This is a sign of blocking; the app automatically tries other methods. If it continues, pick the 'Balanced' profile.
{name} bulunamadı. | {name} was not found.
Yeni sürüm var | A new version is available
İndir | Download | 下载 | डाउनलोड | Descargar | Télécharger | تنزيل | ডাউনলোড | Baixar | Скачать | ڈاؤن لوڈ
Kopyalandı. | Copied.
Bağış bilgileri henüz eklenmedi. | Donation details have not been added yet.
Liberia internet erişimini bozdu, bağlantı otomatik kapatıldı. | Liberia was breaking your internet, so it turned itself off.
"""
TABLE = {}
for _line in RAW.strip().splitlines():
    _p = [x.strip() for x in _line.split(" | ")]
    TABLE[_p[0]] = dict(zip(CODES, _p[1:]))

def T(s):
    lang = cfg["lang"]
    row = TABLE.get(s)
    if lang == "tr" or not row:
        return s
    return row.get(lang) or row.get("en") or s

def TT(text):
    """Çok satırlı ve 'etiket: değer' biçimli metinleri çevirir."""
    if cfg["lang"] == "tr":
        return text
    out = []
    for line in text.split("\n"):
        bullet = line.startswith("• ")
        core = line[2:] if bullet else line
        if core in TABLE:
            core = T(core)
        elif core.endswith(":") and core[:-1] in TABLE:
            core = T(core[:-1]) + ":"
        elif ": " in core:
            k, v = core.split(": ", 1)
            core = T(k) + ": " + T(v)
        out.append(("• " if bullet else "") + core)
    return "\n".join(out)

# ---------- arayüz: yerel web sunucusu + tarayıcı uygulama penceresi ----------
import http.server, secrets, base64
UI_PORT, TOKEN = 8890, secrets.token_hex(16)
LOGO_URI = "data:image/png;base64," + base64.b64encode(open(os.path.join(BASE, "symbol.png"), "rb").read()).decode()
ui_proc, quitting, done, native, tray_win = [None], threading.Event(), threading.Event(), [None], [None]

def state_dict():
    return {"on": bool(saved), "secs": int(time.time() - stats["since"]) if stats["since"] else 0,
            "ok": stats["ok"], "bad": stats["bad"], "down": round(net["down"], 2), "up": round(net["up"], 2),
            "ping": net["ping"], "blocked": stats["blocked"], "driver": handle_w is not None, "auto_off": stats.pop("auto_off", False)}

def health_data():
    pings = []
    for _ in range(15):
        pings.append(tcp_ping())
        time.sleep(0.15)
    good = [p for p in pings if p is not None]
    loss = 100 * (len(pings) - len(good)) / len(pings)
    avg = statistics.mean(good) if good else 0
    jitter = statistics.pstdev(good) if len(good) > 1 else 0
    dns = []
    for h in ("discord.com", "youtube.com", "wikipedia.org"):
        cache.pop(h, None)
        t0 = time.perf_counter()
        resolve(h)
        dns.append((time.perf_counter() - t0) * 1000)
    verdict = "Kararlı" if loss == 0 and jitter < 15 and avg < 120 else "Dalgalı" if loss < 10 else "Kötü"
    return {"avg": round(avg), "jitter": round(jitter), "loss": round(loss), "dns": round(statistics.mean(dns)), "verdict": verdict}

def check_update():
    """GitHub'daki son sürüme bakar; sadece haber verir, kendiliğinden indirmez."""
    import re
    if not GITHUB_REPO or update_info.get("checked"):
        return {k: v for k, v in update_info.items() if k != "checked"}
    update_info["checked"] = True
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
                                     headers={"User-Agent": "LiberiaDPI", "Accept": "application/vnd.github+json"})
        d = json.load(direct.open(req, timeout=8))
        ver = lambda t: tuple(int(x) for x in re.findall(r"\d+", str(t).split("-")[0])[:3])
        if ver(d.get("tag_name", "")) > ver(VERSION):
            update_info.update(new=True, tag=str(d["tag_name"]).lstrip("v"), url=d.get("html_url", ""))
    except Exception:
        pass
    return {k: v for k, v in update_info.items() if k != "checked"}

class Api:
    def update(self): return check_update()
    def open_release(self):
        u = update_info.get("url", "")
        if GITHUB_REPO and u.startswith(f"https://github.com/{GITHUB_REPO}/releases"):
            os.startfile(u)
        return True
    def boot(self):
        return {"table": TABLE, "langs": LANGS, "cfg": cfg, "profiles": list(BUILTIN), "apps": [a[0] for a in APPS],
                "dns": [f"{n} · {k}" for n, k, _ in PROVIDERS], "version": VERSION}
    def state(self): return state_dict()
    def win(self, a):
        w = native[0]
        if a == "full" and w:
            w.toggle_fullscreen()
        elif a == "min" and w:
            w.minimize()
        elif a == "close":
            if cfg["tray"] and w:
                w.hide()
            else:
                quit_all()
        return True
    def toggle(self):
        toggle()
        return state_dict()
    def discord(self): return open_discord()
    def switch(self, key, val):
        if key in ("tray", "autostart", "ads", "trackers"):
            cfg[key] = bool(val)
            save_cfg()
            if key == "autostart":
                set_autostart(bool(val))
        return True
    def dns(self, i):
        if isinstance(i, int) and -1 <= i < len(PROVIDERS):
            cfg["dns"] = i
            cache.clear()
            save_cfg()
        return True
    def custom(self, v):
        apply_profile(clean_profile({"custom": v}) or {"custom": ""})
        return True
    def exclude(self, v):
        cfg["exclude"] = "".join(c for c in str(v) if c.isalnum() or c in ".-*,;:")[:200]
        save_cfg()
        return True
    def lang(self, code):
        if code in [c for c, _ in LANGS]:
            cfg["lang"] = code
            save_cfg()
        return True
    def scan(self): return TT(smart_scan())
    def rec(self):
        if rec["name"]:
            apply_profile(BUILTIN[rec["name"]])
        return bool(rec["name"])
    def health(self): return health_data()
    def diag(self): return TT(diagnose())
    def test(self): return TT(test_all())
    def report(self):
        open(os.path.join(FOLDER, "rapor.txt"), "w", encoding="utf-8").write("\n".join(events))
        os.startfile(FOLDER)
        return True
    def launch(self, name):
        path = dict(APPS).get(name)
        r = launch_app(name, path)
        return T("{name} bulunamadı.").replace("{name}", name) if r == f"{name} bulunamadı." else TT(r)
    def profile(self, name):
        apply_profile(BUILTIN[name])
        return True
    def check(self, raw): return clean_profile(raw) if isinstance(raw, dict) else {}
    def apply(self, raw):
        apply_profile(clean_profile(raw) if isinstance(raw, dict) else {})
        return True
    def export(self): return clean_profile(cfg)
    def saved(self): return {"mine": cfg["mine"], "net": cfg["net"], "ssid": current_ssid()}
    def save_profile(self, name):
        name = "".join(c for c in str(name) if c.isalnum() or c in " -_").strip()[:30]
        if name:
            cfg["mine"][name] = clean_profile(cfg)
            save_cfg()
        return bool(name)
    def del_profile(self, name):
        cfg["mine"].pop(name, None)
        save_cfg()
        return True
    def apply_mine(self, name):
        if name in cfg["mine"]:
            apply_profile(cfg["mine"][name])
        return True
    def net_profile(self, name):
        ssid = current_ssid()
        if ssid:
            if name:
                cfg["net"][ssid] = name
            else:
                cfg["net"].pop(ssid, None)
            save_cfg()
        return bool(ssid)
    def bg(self, mode):
        if mode in ("basic", "fluid", "flat"):
            cfg["bg"] = mode
            save_cfg()
        return cfg["bg"]
    def palette(self, name):
        if name in ("aurora", "mor", "orman", "gunbatimi", "mono"):
            cfg["palette"] = name
            save_cfg()
        return cfg["palette"]
    def open_folder(self, which):
        path = FOLDER if which == "data" else os.path.join(FOLDER, "arayuz")
        os.makedirs(path, exist_ok=True)
        os.startfile(path)
        return True
    def clear_log(self):
        events.clear()
        try:
            open(LOG, "w", encoding="utf-8").close()
        except Exception:
            pass
        return True
    def clear_cache(self):
        """Arayüz (WebView2) önbellek klasörünü siler; uygulama yeniden açılınca kendisi yeniden oluşturur."""
        path = os.path.join(FOLDER, "arayuz")
        freed = 0
        for root, _, files in os.walk(path):
            for f in files:
                try:
                    freed += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        def do_clear():
            time.sleep(1.2)
            shutil.rmtree(path, ignore_errors=True)
        threading.Thread(target=do_clear, daemon=True).start()
        return {"mb": round(freed / 1048576, 1)}
    def tray_hide(self):
        # pencere odağı kaybedince JS'ten gelir; menü yeni açıldıysa yok sayılır
        if time.time() - menu_state["shown"] > 0.7:
            hide_menu()
        return True
    def tray_open(self):
        hide_menu()
        open_ui()
        return True
    def donate(self): return load_donate()
    def open_url(self, url):
        if url in [u for _, u in load_donate()["links"]]:
            os.startfile(url)
        return True
    def quit(self):
        threading.Thread(target=quit_all, daemon=True).start()
        return True
    def log(self): return list(events)
    def privacy(self):
        name, kind, _ = PROVIDERS[cfg["dns"]] if cfg["dns"] >= 0 else ("Özel", "özel", "")
        rows = [("DNS sağlayıcısı", f"{name} ({kind})"),
                ("Bağlantı durumu", "Açık, sadece bu bilgisayarda (127.0.0.1)" if saved else "Kapalı"),
                ("Paket sürücüsü", "Çalışıyor" if handle_w else "Çalışmıyor"),
                ("Veri toplama", "Yok. Hiçbir şey gönderilmez"), ("Diske yazılan", "Ayarlar ve sadece hata kaydı"),
                ("Canlı log", "Sadece bellekte, kapanınca silinir"), ("Engellenen reklam/izleyici", str(stats["blocked"]))]
        return [[T(a), T(b)] for a, b in rows]

api = Api()

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def host_ok(self): return self.headers.get("Host", "") in (f"127.0.0.1:{UI_PORT}", f"localhost:{UI_PORT}")
    def reply(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.path.split("?")[0] != "/" or not self.host_ok():
            return self.reply(404, b"", "text/plain")
        html = open(os.path.join(BASE, "ui.html"), encoding="utf-8").read().replace("%%TOKEN%%", TOKEN).replace("%%LOGO%%", LOGO_URI)
        self.reply(200, html.encode("utf-8"), "text/html; charset=utf-8")
    def do_POST(self):
        name = self.path[5:]
        if not self.host_ok() or self.headers.get("X-Token") != TOKEN or not self.path.startswith("/api/") \
                or name.startswith("_") or not callable(getattr(api, name, None)):
            return self.reply(403, b"{}", "application/json")
        try:
            args = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
            result = getattr(api, name)(*args)
        except Exception as e:
            result = {"error": type(e).__name__}
        self.reply(200, json.dumps(result).encode("utf-8"), "application/json")

def load_donate():
    try:
        d = json.load(open(os.path.join(BASE, "donate.json"), encoding="utf-8"))
    except Exception:
        d = {}
    names = (("GitHub Sponsors", "github_sponsors"), ("Buy Me a Coffee", "buymeacoffee"), ("Patreon", "patreon"), ("Ko-fi", "kofi"))
    links = [[n, d.get(k)] for n, k in names if isinstance(d.get(k), str) and d[k].startswith("https://")]
    crypto = [[c.get("coin", ""), c.get("address")] for c in d.get("crypto", []) if isinstance(c, dict) and c.get("address")]
    return {"links": links, "crypto": crypto}

# ---------- tepsi menüsü: ekran dışında bekleyen pencere, sağ tıkta imlecin yanına gelir ----------
W = ctypes.wintypes
U = ctypes.WinDLL("user32", use_last_error=True)
U.FindWindowW.argtypes, U.FindWindowW.restype = [W.LPCWSTR, W.LPCWSTR], W.HWND
U.ShowWindow.argtypes = [W.HWND, ctypes.c_int]
U.SetWindowPos.argtypes = [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]
U.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]
U.GetWindowLongW.argtypes, U.GetWindowLongW.restype = [W.HWND, ctypes.c_int], ctypes.c_long
U.SetWindowLongW.argtypes = [W.HWND, ctypes.c_int, ctypes.c_long]
U.GetForegroundWindow.restype = W.HWND
U.SetForegroundWindow.argtypes = [W.HWND]
U.BringWindowToTop.argtypes = [W.HWND]
U.IsWindowVisible.argtypes = U.IsIconic.argtypes = [W.HWND]
U.GetWindowThreadProcessId.argtypes, U.GetWindowThreadProcessId.restype = [W.HWND, ctypes.POINTER(W.DWORD)], W.DWORD
U.AttachThreadInput.argtypes = [W.DWORD, W.DWORD, W.BOOL]
U.GetCursorPos.argtypes = [ctypes.POINTER(W.POINT)]
U.SystemParametersInfoW.argtypes = [W.UINT, W.UINT, ctypes.c_void_p, W.UINT]
U.keybd_event.argtypes = [W.BYTE, W.BYTE, W.DWORD, ctypes.c_size_t]
OFF = -32000
menu_state = {"shown": 0.0, "focused": False}

def find_win(title):
    return U.FindWindowW(None, title)

def force_foreground(hwnd):
    """Windows'un 'arka plandaki uygulama öne geçemez' kısıtını aşıp pencereye odak verir."""
    try:
        fg = U.GetForegroundWindow()
        me = ctypes.windll.kernel32.GetCurrentThreadId()
        other = U.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(other and other != me and U.AttachThreadInput(me, other, True))
        U.keybd_event(0x12, 0, 0, 0)
        U.keybd_event(0x12, 0, 2, 0)
        U.BringWindowToTop(hwnd)
        U.SetForegroundWindow(hwnd)
        if attached:
            U.AttachThreadInput(me, other, False)
    except Exception as e:
        log(f"hata: odak verilemedi {type(e).__name__}")

def menu_visible():
    hwnd = find_win("LiberiaMenu")
    if not hwnd:
        return False
    rc = W.RECT()
    U.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left > OFF + 5000

def hide_menu():
    hwnd = find_win("LiberiaMenu")
    if hwnd:
        U.SetWindowPos(hwnd, None, OFF, OFF, 0, 0, 0x0001 | 0x0004 | 0x0010)  # boyut/sıra/odak değişmez
    menu_state["focused"] = False

def show_tray_menu():
    hwnd = find_win("LiberiaMenu")
    if not hwnd:
        log("hata: tepsi menusu penceresi bulunamadi")
        return
    try:
        U.SetWindowLongW(hwnd, -20, (U.GetWindowLongW(hwnd, -20) | 0x80) & ~0x40000)  # görev çubuğunda görünmesin
        rc, wa, pt = W.RECT(), W.RECT(), W.POINT()
        U.GetWindowRect(hwnd, ctypes.byref(rc))
        w, h = rc.right - rc.left, rc.bottom - rc.top
        U.GetCursorPos(ctypes.byref(pt))
        U.SystemParametersInfoW(48, 0, ctypes.byref(wa), 0)  # çalışma alanı (görev çubuğu hariç)
        x = max(wa.left + 8, min(pt.x - w // 2, wa.right - w - 8))
        y = max(wa.top + 8, min(pt.y - h - 12, wa.bottom - h - 8))
        menu_state.update(shown=time.time(), focused=False)
        if not U.SetWindowPos(hwnd, -1, x, y, 0, 0, 0x0001 | 0x0040):  # TOPMOST, boyut sabit, göster
            log(f"hata: tepsi menusu tasinamadi kod {ctypes.get_last_error()}")
        force_foreground(hwnd)
    except Exception as e:
        log(f"hata: tepsi menusu acilamadi {type(e).__name__}")

def warm_menu():
    """Açılışta menü penceresini ekran dışına park eder (pencere hep canlı kalır, sağ tık anında açılır)."""
    time.sleep(2.5)
    hide_menu()

def menu_watcher():
    """Menü açıkken başka yere tıklanırsa kapatır (JS blur olayına ek güvence)."""
    while not quitting.is_set():
        time.sleep(0.25)
        try:
            if not menu_visible():
                continue
            if U.GetForegroundWindow() == find_win("LiberiaMenu"):
                menu_state["focused"] = True
            else:
                age = time.time() - menu_state["shown"]
                if age > 0.8 and (menu_state["focused"] or age > 8):
                    hide_menu()
        except Exception:
            pass

def hook_tray():
    """Sağ tıkta Windows'un kendi menüsü yerine bizim tasarımımız açılır."""
    try:
        from pystray._util import win32 as w32
        orig = tray._message_handlers[w32.WM_NOTIFY]
        def on_notify(wparam, lparam):
            if lparam == w32.WM_RBUTTONUP and tray_win[0]:
                threading.Thread(target=show_tray_menu, daemon=True).start()
            else:
                orig(wparam, lparam)
        tray._message_handlers[w32.WM_NOTIFY] = on_notify
    except Exception as e:
        log(f"hata: ozel tepsi menusu kurulamadi {type(e).__name__}")

def theme_window():
    """Windows başlık çubuğunu uygulamanın renklerine boyar."""
    time.sleep(1.5)
    hwnd = ctypes.windll.user32.FindWindowW(None, "LiberiaDPI")
    if hwnd:
        for attr, val in ((20, 1), (35, 0x2B130B), (34, 0x2B130B), (36, 0xFCF8F5)):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(ctypes.c_int(val)), 4)

def cleanup_stale():
    """Uygulama çökmüşse açık kalan proxy ayarını kapatır."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_ALL_ACCESS) as k:
            if winreg.QueryValueEx(k, "ProxyServer")[0] == f"127.0.0.1:{PORT}":
                winreg.SetValueEx(k, "ProxyEnable", 0, winreg.REG_DWORD, 0)
        refresh()
    except OSError:
        pass

def watchdog():
    """Bağlıyken internet kesilirse kendiliğinden kapatır."""
    fails = 0
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{PORT}"}))
    while True:
        time.sleep(8)
        if not saved:
            fails = 0
            continue
        try:
            opener.open("http://www.msftconnecttest.com/connecttest.txt", timeout=6).read()
            fails = 0
        except Exception:
            fails = fails + 1 if tcp_ping() is not None else 0
            if fails >= 3:
                log("hata: otomatik kapatildi (internet kesilmisti)")
                stats["auto_off"] = True
                disconnect()
                fails = 0

def find_browser():
    for p in (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
              r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe"):
        p = os.path.expandvars(p)
        if os.path.exists(p):
            return p

def watch_ui(proc):
    proc.wait()
    if not cfg["tray"] and not quitting.is_set():
        quit_all()

def open_ui():
    if native[0]:
        native[0].show()
        native[0].restore()
        threading.Thread(target=theme_window, daemon=True).start()
        return
    if ui_proc[0] and ui_proc[0].poll() is None:
        return
    exe = find_browser()
    url = f"http://127.0.0.1:{UI_PORT}/"
    if not exe:
        return os.startfile(url)
    ui_proc[0] = subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={os.path.join(FOLDER, 'arayuz')}",
                                   "--window-size=1120,760", "--no-first-run", "--disable-features=Translate"])
    threading.Thread(target=watch_ui, args=(ui_proc[0],), daemon=True).start()

_last_toggle = [0.0]

def toggle_ui():
    """Tepsi simgesine sol tık: ön plandaki pencere gizlenir, aksi halde öne getirilir."""
    now = time.time()
    if now - _last_toggle[0] < 0.4:
        return
    _last_toggle[0] = now
    if not native[0]:
        return open_ui()
    hwnd = find_win("LiberiaDPI")
    if hwnd and U.IsWindowVisible(hwnd) and not U.IsIconic(hwnd) and U.GetForegroundWindow() == hwnd:
        native[0].hide()
        return
    open_ui()
    time.sleep(0.15)
    hwnd = find_win("LiberiaDPI")
    if hwnd:
        U.ShowWindow(hwnd, 9)  # SW_RESTORE
        force_foreground(hwnd)

def quit_all():
    quitting.set()
    disconnect()
    try:
        tray.stop()
    except Exception:
        pass
    p = ui_proc[0]
    if p and p.poll() is None:
        p.terminate()
    for w in (tray_win[0], native[0]):
        try:
            if w:
                w.destroy()
        except Exception:
            pass
    done.set()

tray = pystray.Icon("LiberiaDPI", Image.open(os.path.join(BASE, "icon.ico")), "LiberiaDPI", pystray.Menu(
    pystray.MenuItem(lambda item: T("Aç"), lambda: threading.Thread(target=toggle_ui, daemon=True).start(), default=True),
    pystray.MenuItem(lambda item: T("Bağlantıyı kes" if saved else "Bağlan"), lambda: toggle()),
    pystray.MenuItem(lambda item: T("Çıkış"), lambda: quit_all())))
hook_tray()

try:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", UI_PORT), Handler)
except OSError:
    ctypes.windll.user32.MessageBoxW(0, T("LiberiaDPI zaten açık. Sağ alttaki tepsiden aç."), "LiberiaDPI", 0)
    sys.exit()
threading.Thread(target=server.serve_forever, daemon=True).start()
threading.Thread(target=run_proxy, daemon=True).start()
threading.Thread(target=monitor, daemon=True).start()
threading.Thread(target=ping_loop, daemon=True).start()
tray.run_detached()
cleanup_stale()
threading.Thread(target=watchdog, daemon=True).start()
if "--gizli" in sys.argv:
    connect()
try:
    try:
        import webview
        native[0] = webview.create_window("LiberiaDPI", f"http://127.0.0.1:{UI_PORT}/?native=1", width=1120, height=760,
                                          min_size=(900, 600), background_color="#0B132B",
                                          hidden="--gizli" in sys.argv, text_select=False)
        tray_win[0] = webview.create_window("LiberiaMenu", f"http://127.0.0.1:{UI_PORT}/?tray=1", width=300, height=360,
                                            frameless=True, on_top=True, x=OFF, y=OFF, resizable=False, easy_drag=False,
                                            background_color="#0B132B", text_select=False)
        def on_closing():
            if cfg["tray"] and not quitting.is_set():
                native[0].hide()
                return False
        native[0].events.closing += on_closing
        threading.Thread(target=menu_watcher, daemon=True).start()
        threading.Thread(target=warm_menu, daemon=True).start()
        webview.start(theme_window, storage_path=os.path.join(FOLDER, "arayuz"))
        quit_all()
    except Exception as e:
        log(f"hata: yerel pencere acilamadi {type(e).__name__} {str(e)[:60]}")
        native[0] = None
        if "--gizli" not in sys.argv:
            open_ui()
        done.wait()
finally:
    proxy_off()
    stop_driver()
