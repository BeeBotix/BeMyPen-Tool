"""Telegram: key, access codes, who may talk to the bot, chat, pictures. Telegram itself is a local stand-in."""
import http.server
import json
import re
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helpers  # noqa: E402  (sets BEMYPEN_HOME to a temp folder)
from bemypen import core, llm, telegram, visual  # noqa: E402

TOKEN = "123456789:" + "A" * 35
updates, sent, files, lock = [], [], {}, threading.Lock()


class FakeTelegram(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, obj, code=200):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):     # file download
        m = re.fullmatch(rf"/file/bot{TOKEN}/photos/(\w+)\.png", self.path)
        if not m:
            self.send_response(404); self.end_headers(); return
        b = files[m.group(1)]; self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        m = re.fullmatch(r"/bot([^/]+)/(\w+)", self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not m or m.group(1) != TOKEN:
            return self.reply({"ok": False, "error_code": 401, "description": "Unauthorized"}, 401)
        method, kind = m.group(2), self.headers.get("Content-Type", "")
        if kind.startswith("multipart/form-data"):
            mark = ("--" + kind.split("boundary=")[1]).encode(); data, upload = {}, None
            for part in body.split(mark)[1:-1]:
                head, _, value = part.strip(b"\r\n").partition(b"\r\n\r\n")
                name = re.search(rb'name="([^"]+)"', head).group(1).decode()
                if b"filename=" in head:
                    upload = value
                else:
                    data[name] = value.decode()
        else:
            data, upload = json.loads(body or b"{}"), None
        if method == "getMe":
            return self.reply({"ok": True, "result": {"id": 1, "is_bot": True, "first_name": "Pen Bot", "username": "mypen_bot"}})
        if method == "getUpdates":
            for _ in range(6):
                with lock:
                    ready = [u for u in updates if u["update_id"] >= int(data.get("offset") or 0)]
                if ready:
                    break
                time.sleep(0.05)
            return self.reply({"ok": True, "result": ready})
        if method == "getFile":
            return self.reply({"ok": True, "result": {"file_path": f"photos/{data['file_id']}.png"}})
        with lock:
            if method == "sendMessage":
                sent.append(("message", int(data["chat_id"]), data["text"]))
            elif method in ("sendPhoto", "sendDocument"):
                sent.append((method[4:].lower(), int(data["chat_id"]), data.get("caption", ""), upload))
            elif method == "sendChatAction":
                sent.append(("action", int(data["chat_id"]), data["action"]))
        self.reply({"ok": True, "result": {}})


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeTelegram); threading.Thread(target=srv.serve_forever, daemon=True).start()
telegram.API = f"http://127.0.0.1:{srv.server_port}"
counter = [100]


def tell(user, text=None, photo=None, caption=None, document=None, kind="private", name="Sukarna"):
    """A message arrives from a Telegram user."""
    counter[0] += 1
    msg = {"message_id": counter[0], "from": {"id": user, "is_bot": False, "first_name": name, "username": f"user{user}"},
           "chat": {"id": user if kind == "private" else -500, "type": kind}}
    if text is not None: msg["text"] = text
    if caption is not None: msg["caption"] = caption
    if photo: msg["photo"] = [{"file_id": "tiny", "width": 90, "height": 60}, {"file_id": photo, "width": 900, "height": 600}]
    if document: msg["document"] = {"file_id": document, "mime_type": "image/png"}
    with lock:
        updates.append({"update_id": counter[0], "message": msg})


def got(chat, kind="message", after=0, wait=30.0):
    """What the bot sent to this chat (waits until something new is there)."""
    end = time.time() + wait
    while True:
        with lock:
            mine = [s for s in sent if s[1] == chat and s[0] == kind]
        if len(mine) > after or time.time() >= end:
            return mine
        time.sleep(0.05)


def texts(chat):
    with lock:
        return [s[2] for s in sent if s[1] == chat and s[0] == "message"]


cfg = helpers.fresh_config(core)
helpers.install_fake_ai(llm); helpers.install_fake_visual(visual)
bot = telegram.Bot(cfg)
assert bot.status() == dict(has_key=False, key_hint="", enabled=True, bot={}, running=False, error="", code=None, users=[])

# the key: checked for its shape, then with Telegram, then kept on this PC only
for bad, words in (("hello", "does not look like a bot key"), ("987654321:" + "B" * 35, "did not accept this key")):
    try:
        bot.set_key(bad); raise AssertionError(bad)
    except ValueError as exc:
        assert words in str(exc), exc
try:
    bot.new_code(); raise AssertionError("code without a key")
except ValueError:
    pass
st = bot.set_key("  " + TOKEN + " ")
assert st["has_key"] and st["bot"] == {"username": "mypen_bot", "name": "Pen Bot"} and st["running"] and TOKEN not in json.dumps(st), st
assert json.loads(telegram.STATE_FILE.read_text())["token"] == TOKEN and telegram.STATE_FILE.parent == core.DATA_DIR
print("key ok")

# strangers are told that a code is needed; nothing they write reaches the AI
ME, OTHER = 111, 222
tell(ME, "/start"); tell(ME, "what is 2+2?"); tell(OTHER, "/img a cat")
first = got(ME, after=1) + got(OTHER)
assert len(first) == 3 and all("You need an access code" in m[2] for m in first), first
tell(ME, "12345678"); assert "not right" in got(ME, after=2)[-1][2], "no code was made yet"
assert not llm.ENGINE.running and visual.pictures() == [] and bot.status()["users"] == []

code = bot.new_code()["code"]
assert re.fullmatch(r"\d{8}", code["value"]) and 590 <= code["seconds"] <= 600
for i in range(telegram.WRONG_LIMIT):                       # five wrong tries: that chat is ignored for a while
    tell(OTHER, "0000000" + str(i))
    got(OTHER, after=1 + i)
assert "Too many wrong codes" in texts(OTHER)[-1] and sum("not right" in t for t in texts(OTHER)) == telegram.WRONG_LIMIT - 1
count = len(texts(OTHER)); tell(OTHER, code["value"]); tell(ME, "ping-for-order"); got(ME, after=3)
assert len(texts(OTHER)) == count and bot.status()["users"] == [], "while ignored, even the right code does nothing"

tell(ME, code["value"][:4] + " " + code["value"][4:])       # the owner sends the code (spaces do not matter)
assert "Access code accepted" in got(ME, after=4)[-1][2] and "/img" in texts(ME)[-1]
st = bot.status()
assert [u["id"] for u in st["users"]] == [ME] and st["users"][0]["name"] == "Sukarna" and st["code"] is None, st
tell(333, code["value"]); assert "not right" in got(333)[0][2], "a code works once"
late = bot.new_code()["code"]["value"]; bot.code["until"] = time.time() - 1
tell(333, late); assert "not right" in got(333, after=1)[-1][2] and len(bot.status()["users"]) == 1, "a code runs out"
print("access ok")

# chat: answered by the AI on this PC, with memory of the conversation
tell(ME, "What is a tangent?")
assert got(ME, after=5)[-1][2].startswith("Answer 2 at temperature 0.6 about: What is a tangent?") and ("action", ME, "typing") in sent
tell(ME, "And its slope?"); assert got(ME, after=6)[-1][2].startswith("Answer 4")
tell(ME, "/new"); assert "New conversation" in got(ME, after=7)[-1][2]
tell(ME, "Start again"); assert got(ME, after=8)[-1][2].startswith("Answer 2")
tell(ME, "/help"); assert "/logout" in got(ME, after=9)[-1][2]
tell(ME, "/dance"); assert "do not know that command" in got(ME, after=10)[-1][2]
tell(ME); assert "text and photos" in got(ME, after=11)[-1][2]
tell(ME, "hello group", kind="group"); assert "private chat" in got(-500)[0][2]
long = "\n\n".join(f"Paragraph {i}. " + "word " * 150 for i in range(12))
parts = telegram.split_text(long); assert len(parts) > 1 and all(len(p) <= 3900 for p in parts) and "".join(parts).count("Paragraph") == 12
assert telegram.split_text("x" * 9000) == ["x" * 3900, "x" * 3900, "x" * 1200] and telegram.split_text("  hi ") == ["hi"]
print("chat ok")

# pictures: /img makes one; a photo with a caption is changed and comes back in the same size
tell(ME, "/img"); assert "Say what the picture should show" in got(ME, after=12)[-1][2]
tell(ME, "/img a red fox reading a book")
photo = got(ME, "photo", wait=60)[0]
assert photo[3][:4] == b"\x89PNG" and "a red fox reading a book" in photo[2] and "768 x 768, seed" in photo[2] and ("action", ME, "upload_photo") in sent
assert "Making the picture" in texts(ME)[-1] and not got(ME, "document", wait=0.3) and len(visual.pictures()) == 1
files["holiday"] = helpers.png_bytes(900, 600)
tell(ME, photo="holiday", caption="the same beach at sunset")
doc = got(ME, "document", wait=60)[0]
import struct
assert struct.unpack(">II", doc[3][16:24]) == (900, 600) and len(got(ME, "photo", after=1)) == 2 and "900 x 600" in got(ME, "photo")[1][2]
assert "Changing your photo" in texts(ME)[-1] and visual.pictures()[0]["changed"]
tell(ME, photo="holiday"); assert "with a caption" in got(ME, after=15)[-1][2]
files["asfile"] = helpers.png_bytes(640, 360)
tell(ME, document="asfile", caption="make it a watercolour")
assert struct.unpack(">II", got(ME, "document", after=1, wait=60)[1][3][16:24]) == (640, 360)
files["junk"] = b"this is not a picture"
tell(ME, photo="junk", caption="anything"); assert "could not be read" in got(ME, after=17)[-1][2]
tell(ME, "/img a slow picture of a mountain"); got(ME, after=18)
for _ in range(100):
    if visual.status(cfg)["busy"]:
        break
    time.sleep(0.05)
before = len(got(ME, "photo", wait=0)); tell(ME, "/stop")
assert "Stopped." in got(ME, after=19)[-1][2]
for _ in range(100):
    if not visual.status(cfg)["busy"]:
        break
    time.sleep(0.05)
time.sleep(0.5); assert len(got(ME, "photo", wait=0)) == before and not visual.status(cfg)["busy"], "/stop cancels the picture"
tell(ME, "still there?"); assert got(ME, after=20)[-1][2].startswith("Answer")
print("pictures ok")

# switching off, coming back, disconnecting
bot.set_enabled(False); assert not bot.status()["running"] and not bot.status()["enabled"]
n = len(texts(ME)); tell(ME, "anyone home?"); time.sleep(1.0); assert len(texts(ME)) == n, "switched off: no answers"
bot.set_enabled(True); assert got(ME, after=n, wait=40)[-1][2].startswith("Answer"), "messages sent meanwhile are answered after switching on"
again = telegram.Bot(cfg); assert [u["id"] for u in again.status()["users"]] == [ME] and again.status()["has_key"], "kept across restarts"
tell(ME, "/logout"); assert "disconnected" in got(ME, after=n + 1)[-1][2] and bot.status()["users"] == []
tell(ME, "hello?"); assert "You need an access code" in got(ME, after=n + 2)[-1][2]
bot.forget_key(); assert not bot.status()["has_key"] and not bot.running and json.loads(telegram.STATE_FILE.read_text())["token"] == ""
llm.ENGINE.stop()
print("TELEGRAM TESTS PASSED")
