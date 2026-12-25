"""
Telegram: talk to BeMyPen from the Telegram app on your phone.

You make your own bot with @BotFather and paste its key (token) into BeMyPen. The key is kept
in data/telegram.json on this PC. BeMyPen then asks Telegram for new messages (long polling;
nothing has to be opened in your router) and answers them with the AI on this PC.

Who may use the bot: nobody, until they send an access code that you make in BeMyPen. A code
works once and for ten minutes. After five wrong codes a chat is ignored for ten minutes.
Everyone else is told that an access code is needed.

What goes where: the messages, descriptions and pictures you send in Telegram travel through
Telegram's servers to this PC and the answers travel back the same way. The AI model and the
picture model still run here. The bot answers only while BeMyPen is running.
"""
from __future__ import annotations

import datetime as dt
import hmac
import json
import queue
import re
import secrets
import threading
import time
import urllib.error
import urllib.request

from . import APP_NAME, core, llm, visual
from .core import log

API = "https://api.telegram.org"
STATE_FILE = core.DATA_DIR / "telegram.json"
CODE_MINUTES = 10
WRONG_LIMIT = 5
LOCK_MINUTES = 10
PICTURE_WORDS = ("/img", "/image", "/draw", "/pic", "/picture")

ASSISTANT = (
    "You are BeMyPen, a helpful assistant running on the user's own PC, answering in a phone chat. Be direct and "
    "practical and keep answers short enough to read on a phone. Write plain text without Markdown symbols; for "
    "program code, put it on its own lines. Answer in the language the user writes in. If you are not sure, say so."
)
NEED_CODE = ("This bot is private. You need an access code to use it.\n\nOn the PC, open BeMyPen's AI web page, "
             "choose Telegram, press New access code, and send me the code that is shown.")
HELP = ("You are connected to {app} on your PC.\n\n"
        "Write anything to chat.\n"
        "/img a red fox reading a book - makes a picture\n"
        "Send a photo with a caption - changes that photo the way the caption says\n"
        "/new - start a new conversation\n"
        "/stop - stop the answer or picture that is being made\n"
        "/logout - disconnect this Telegram account\n\n"
        "Pictures take a few minutes. I can only answer while BeMyPen is running on the PC.")


class TelegramError(Exception):
    pass


def split_text(text: str, limit: int = 3900) -> list:
    """A long answer as several messages, cut at paragraph or line ends where possible."""
    parts, text = [], text.strip()
    while len(text) > limit:
        cut = max(text.rfind("\n\n", 0, limit), text.rfind("\n", 0, limit))
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return [p for p in parts + [text] if p]


class Bot:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.state = dict(token="", enabled=True, users=[], bot={})
        try:
            self.state.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        self.error = ""
        self.code: dict | None = None            # {"value", "until"}: the one access code that is valid right now
        self.wrong: dict = {}                    # chat id -> [wrong tries, ignored until]
        self.history: dict = {}                  # user id -> conversation, in memory only
        self.jobs: queue.Queue = queue.Queue()
        self.stop_flag = threading.Event()       # the whole bot
        self.cancel_flag = threading.Event()     # the answer or picture being made
        self.threads: list = []
        self.poller: threading.Thread | None = None
        self.round = 0                           # goes up with every start, so an old listener knows it is over
        self.offset = 0

    # ---- settings -----------------------------------------------------------
    def save(self) -> None:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp = STATE_FILE.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
        temp.replace(STATE_FILE)

    @property
    def running(self) -> bool:
        return self.poller is not None and self.poller.is_alive() and not self.stop_flag.is_set()

    def status(self) -> dict:
        token = self.state["token"]
        code = None
        if self.code and self.code["until"] > time.time():
            code = dict(value=self.code["value"], seconds=int(self.code["until"] - time.time()))
        return dict(has_key=bool(token), key_hint=(token[:6] + "..." + token[-4:]) if token else "", enabled=bool(self.state["enabled"]),
                    bot=self.state.get("bot") or {}, running=self.running, error=self.error, code=code,
                    users=[dict(id=u["id"], name=u.get("name", ""), username=u.get("username", ""), since=u.get("since", ""))
                           for u in self.state["users"]])

    def set_key(self, token: str) -> dict:
        """Store the bot key after Telegram has confirmed it. Starts the bot."""
        token = str(token or "").strip()
        if not re.fullmatch(r"\d{5,15}:[\w-]{30,60}", token):
            raise ValueError("That does not look like a bot key. It looks like 123456789:AA... and comes from @BotFather.")
        try:
            me = self.call("getMe", token=token, timeout=20)
        except TelegramError as exc:
            raise ValueError(f"Telegram did not accept this key: {exc}") from exc
        self.stop()
        with self.lock:
            if token != self.state["token"]:
                self.state["users"] = []      # another bot: nobody is registered with it yet
            self.state.update(token=token, enabled=True, bot=dict(username=me.get("username", ""), name=me.get("first_name", "")))
            self.save()
        self.start()
        return self.status()

    def forget_key(self) -> None:
        self.stop()
        with self.lock:
            self.state.update(token="", users=[], bot={})
            self.save()
        self.code, self.error = None, ""

    def set_enabled(self, on: bool) -> None:
        with self.lock:
            self.state["enabled"] = bool(on)
            self.save()
        self.start() if on else self.stop()

    def new_code(self) -> dict:
        """A fresh access code: eight digits, valid once and for ten minutes."""
        if not self.state["token"]:
            raise ValueError("Add the bot key first.")
        self.code = dict(value=f"{secrets.randbelow(10**8):08d}", until=time.time() + CODE_MINUTES * 60)
        return self.status()

    def remove_user(self, user_id) -> None:
        with self.lock:
            self.state["users"] = [u for u in self.state["users"] if str(u["id"]) != str(user_id)]
            self.save()
        try:
            self.history.pop(int(user_id), None)
        except (TypeError, ValueError):
            pass

    def allowed(self, user_id: int) -> bool:
        return any(u["id"] == user_id for u in self.state["users"])

    # ---- talking to Telegram --------------------------------------------------
    def call(self, method: str, params: dict | None = None, files: dict | None = None, token: str | None = None,
             timeout: float = 60):
        """One Bot API call. `files` maps a field name to (file name, bytes). Returns the "result" part."""
        url = f"{API}/bot{token or self.state['token']}/{method}"
        if files:
            mark = "----BeMyPen" + secrets.token_hex(12)
            body = b""
            for key, value in (params or {}).items():
                body += f'--{mark}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode("utf-8")
            for key, (name, data) in files.items():
                safe = re.sub(r'[^\w. -]', "_", name) or "file"
                body += (f'--{mark}\r\nContent-Disposition: form-data; name="{key}"; filename="{safe}"\r\n'
                         f"Content-Type: application/octet-stream\r\n\r\n").encode("utf-8") + data + b"\r\n"
            body += f"--{mark}--\r\n".encode("utf-8")
            req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={mark}"})
        else:
            req = urllib.request.Request(url, data=json.dumps(params or {}).encode("utf-8"), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                answer = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode("utf-8")).get("description", "")
            except Exception:
                detail = ""
            raise TelegramError({401: "the key is wrong or was revoked", 404: "the key is wrong",
                                 409: "another program is already using this bot key"}.get(exc.code, detail or f"error {exc.code}")) from exc
        except (OSError, ValueError) as exc:
            raise TelegramError(f"Telegram could not be reached ({getattr(exc, 'reason', exc)})") from exc
        if not answer.get("ok"):
            raise TelegramError(answer.get("description") or "Telegram refused the request")
        return answer.get("result")

    def send(self, chat: int, text: str) -> None:
        for part in split_text(text):
            try:
                self.call("sendMessage", dict(chat_id=chat, text=part, disable_web_page_preview=True))
            except TelegramError as exc:
                log.warning("telegram: message not sent: %s", exc)

    def fetch_file(self, file_id: str, limit: int = 20 * 1024 * 1024) -> bytes:
        info = self.call("getFile", dict(file_id=file_id))
        url = f"{API}/file/bot{self.state['token']}/{info['file_path']}"
        try:
            with urllib.request.urlopen(url, timeout=120) as resp:
                data = resp.read(limit + 1)
        except OSError as exc:
            raise TelegramError(f"the picture could not be fetched ({exc})") from exc
        if len(data) > limit:
            raise TelegramError("that file is larger than 20 MB")
        return data

    # ---- running ----------------------------------------------------------------
    def start(self) -> bool:
        if self.running or not self.state["token"] or not self.state["enabled"]:
            return self.running
        self.stop_flag.clear()
        self.error = ""
        self.round += 1
        self.poller = threading.Thread(target=self._poll, args=(self.round,), daemon=True, name="telegram-poll")
        self.threads = [self.poller, threading.Thread(target=self._work, args=(self.round,), daemon=True, name="telegram-work")]
        for t in self.threads:
            t.start()
        return True

    def stop(self) -> None:
        self.stop_flag.set()
        self.cancel_flag.set()
        self.jobs.put(None)
        for t in self.threads:
            t.join(timeout=3)
        self.threads = []

    def _poll(self, mine: int) -> None:
        wait = 1.0
        while not self.stop_flag.is_set() and mine == self.round:
            try:
                updates = self.call("getUpdates", dict(offset=self.offset, timeout=25, allowed_updates=["message"]), timeout=40)
            except TelegramError as exc:
                if mine != self.round or self.stop_flag.is_set():
                    return
                self.error = str(exc)
                if "key is wrong" in self.error:
                    log.warning("telegram stopped: %s", exc)
                    return
                self.stop_flag.wait(wait)      # no internet, or another program holds the key: try again, more slowly
                wait = min(60.0, wait * 2)
                continue
            if mine != self.round or self.stop_flag.is_set():
                return                          # switched off meanwhile: these messages are fetched again next time
            self.error, wait = "", 1.0
            for update in updates or []:
                self.offset = max(self.offset, int(update.get("update_id", 0)) + 1)
                try:
                    self.handle(update.get("message") or {})
                except Exception:
                    log.exception("telegram: a message could not be handled")

    def _work(self, mine: int) -> None:
        while not self.stop_flag.is_set() and mine == self.round:
            job = self.jobs.get()
            if job is None or mine != self.round:
                continue
            self.cancel_flag.clear()
            try:
                job()
            except Exception:
                log.exception("telegram: a job failed")

    def busy_signal(self, chat: int, action: str):
        """Shows 'typing...' or 'sending a photo...' in the chat until the returned function is called."""
        done = threading.Event()

        def loop() -> None:
            while not done.is_set() and not self.stop_flag.is_set():
                try:
                    self.call("sendChatAction", dict(chat_id=chat, action=action), timeout=15)
                except TelegramError:
                    pass
                done.wait(4.5)

        threading.Thread(target=loop, daemon=True).start()
        return done.set

    # ---- messages -------------------------------------------------------------------
    def handle(self, message: dict) -> None:
        chat, sender = message.get("chat") or {}, message.get("from") or {}
        if not chat or not sender or sender.get("is_bot"):
            return
        chat_id, user_id = chat["id"], sender["id"]
        text = (message.get("text") or message.get("caption") or "").strip()
        if chat.get("type") != "private":
            self.send(chat_id, "I only work in a private chat.")
            return
        if not self.allowed(user_id):
            self.knock(chat_id, sender, text)
            return
        word = text.split()[0].lower().split("@")[0] if text.startswith("/") else ""
        photo = self.photo_of(message)
        if word in ("/start", "/help"):
            self.send(chat_id, HELP.format(app=APP_NAME))
        elif word == "/new":
            self.history.pop(user_id, None)
            self.send(chat_id, "New conversation. What would you like to talk about?")
        elif word == "/stop":
            self.cancel_flag.set()
            visual.cancel()
            self.send(chat_id, "Stopped.")
        elif word == "/logout":
            self.remove_user(user_id)
            self.send(chat_id, "This Telegram account is disconnected from BeMyPen. A new access code connects it again.")
        elif self.jobs.qsize() >= 4:
            self.send(chat_id, "I am still busy with earlier requests. Wait for them, or send /stop.")
        elif photo:
            if not text or word:
                self.send(chat_id, "Send the photo again with a caption that says how it should look afterwards, "
                                   "for example: the same street at night, in the rain.")
            else:
                self.jobs.put(lambda: self.picture(chat_id, text, photo))
        elif word in PICTURE_WORDS:
            prompt = text[len(text.split()[0]):].strip()
            if not prompt:
                self.send(chat_id, "Say what the picture should show, for example:\n/img a red fox reading a book, watercolour")
            else:
                self.jobs.put(lambda: self.picture(chat_id, prompt, None))
        elif word:
            self.send(chat_id, "I do not know that command.\n\n" + HELP.format(app=APP_NAME))
        elif text:
            self.jobs.put(lambda: self.chat(chat_id, user_id, text))
        else:
            self.send(chat_id, "I can read text and photos. Voice messages, stickers and files are not supported yet.")

    def knock(self, chat_id: int, sender: dict, text: str) -> None:
        """Someone who is not registered: an access code lets them in, anything else gets the notice."""
        tries, until = self.wrong.get(chat_id, [0, 0.0])
        if until > time.time():
            return                                              # ignored for a while after too many wrong codes
        digits = re.sub(r"[\s-]", "", text)
        if not re.fullmatch(r"\d{6,10}", digits):
            self.send(chat_id, NEED_CODE)
            return
        code = self.code
        if code and code["until"] > time.time() and hmac.compare_digest(digits, code["value"]):
            self.code = None                                    # a code works once
            self.wrong.pop(chat_id, None)
            name = " ".join(x for x in (sender.get("first_name"), sender.get("last_name")) if x)
            with self.lock:
                self.state["users"].append(dict(id=sender["id"], name=name, username=sender.get("username", ""),
                                                since=dt.datetime.now().isoformat(timespec="minutes")))
                self.save()
            log.info("telegram: %s registered", sender.get("id"))
            self.send(chat_id, "Access code accepted.\n\n" + HELP.format(app=APP_NAME))
            return
        tries += 1
        if tries >= WRONG_LIMIT:
            self.wrong[chat_id] = [0, time.time() + LOCK_MINUTES * 60]
            self.send(chat_id, f"Too many wrong codes. I will not answer here for {LOCK_MINUTES} minutes.")
        else:
            self.wrong[chat_id] = [tries, 0.0]
            self.send(chat_id, "That code is not right, or it is no longer valid. Make a new one in BeMyPen and send it.")

    @staticmethod
    def photo_of(message: dict) -> str | None:
        """The file id of a picture in the message: a photo (largest version) or a picture sent as a file."""
        if message.get("photo"):
            return max(message["photo"], key=lambda p: p.get("width", 0) * p.get("height", 0))["file_id"]
        doc = message.get("document") or {}
        if str(doc.get("mime_type", "")).startswith("image/"):
            return doc["file_id"]
        return None

    def chat(self, chat_id: int, user_id: int, text: str) -> None:
        if not llm.ready(self.cfg):
            self.send(chat_id, "The AI is not installed on the PC yet. Open BeMyPen there and install it on the System page.")
            return
        history = self.history.setdefault(user_id, [])
        history.append({"role": "user", "content": text})
        del history[:-12]
        done = self.busy_signal(chat_id, "typing")
        try:
            answer = llm.chat(self.cfg, [{"role": "system", "content": ASSISTANT}] + history,
                              cancelled=self.cancel_flag.is_set, temperature=0.6)
        except Exception as exc:
            log.exception("telegram: chat failed")
            history.pop()
            self.send(chat_id, f"That did not work: {exc}")
            return
        finally:
            done()
        if answer.strip():
            history.append({"role": "assistant", "content": answer})
            self.send(chat_id, answer)
        else:
            history.pop()
            if not self.cancel_flag.is_set():
                self.send(chat_id, "I have no answer to that. Try asking in another way.")

    def picture(self, chat_id: int, prompt: str, photo: str | None) -> None:
        if not visual.status(self.cfg)["ready"]:
            self.send(chat_id, "The Visualizer is not installed on the PC yet. Open BeMyPen's AI web page there, "
                               "choose Visualizer and press Install.")
            return
        done = None
        try:
            source = None
            if photo:
                source = visual.add_source(self.fetch_file(photo), "telegram.jpg")
            self.send(chat_id, ("Changing your photo" if photo else "Making the picture") + ". On this PC that takes a few minutes. /stop cancels it.")
            done = self.busy_signal(chat_id, "upload_photo")
            options = self.cfg.get("telegram") or {}
            width, height = (int(x) for x in str(options.get("picture_size") or "768 x 768").split(" x "))
            info = visual.generate(self.cfg, prompt, width, height, int(options.get("steps") or 8),
                                   cancelled=self.cancel_flag.is_set, source=source["id"] if source else None,
                                   strength=float(options.get("change") or 0.6))
            data = (visual.OUT_DIR / info["file"]).read_bytes()
            caption = f"{prompt[:700]}\n\n{info['width']} x {info['height']}, seed {info['seed']}, {info['seconds']} s"
            done()
            if len(data) <= 9 * 1024 * 1024 and info["width"] + info["height"] <= 9000:
                self.call("sendPhoto", dict(chat_id=chat_id, caption=caption), files={"photo": (info["file"], data)}, timeout=180)
            if photo or len(data) > 9 * 1024 * 1024:     # Telegram shrinks photos: the file keeps the exact size
                self.call("sendDocument", dict(chat_id=chat_id, caption="The picture in its full size."),
                          files={"document": (info["file"], data)}, timeout=180)
        except visual.Cancelled:
            pass                                             # /stop already answered
        except (ValueError, RuntimeError, TelegramError) as exc:
            self.send(chat_id, f"That did not work: {exc}")
        except Exception as exc:
            log.exception("telegram: picture failed")
            self.send(chat_id, f"That did not work: {exc}")
        finally:
            if done:
                done()

