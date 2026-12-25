# 14 Telegram

With Telegram connected you can chat with BeMyPen and make pictures from the Telegram app
on your phone, wherever you are, while BeMyPen runs on your PC at home.

![Telegram page](img/web_telegram.png)

## What this changes about privacy

Everything else in BeMyPen stays on the PC. Telegram is the one exception, and it is off
until you add a bot key:

- The AI model and the picture model still run on your PC.
- The messages, descriptions and pictures you send in Telegram, and the answers, travel
  through Telegram's servers between your phone and your PC. Telegram can see them. Chats
  with bots are not end-to-end encrypted.
- The bot answers only while BeMyPen is running and the AI web page is switched on.

## Setting it up

Open `http://localhost:7777` and choose **Telegram**.

1. **Make your bot.** In Telegram, open a chat with **@BotFather** and send `/newbot`.
   Choose a name and a user name. BotFather answers with a key that looks like
   `123456789:AAH...`.
2. **Add the key.** Paste it into BeMyPen and press **Save and connect**. BeMyPen asks
   Telegram whether the key is right and shows your bot's name. The key is stored only in
   `data\telegram.json` on your PC.
3. **Let your account in.** Open the chat with your bot and press Start. The bot answers
   that an access code is needed. In BeMyPen press **New access code** and send the eight
   digits to the bot. The bot confirms, and your account appears under Connected accounts.

## Who can use the bot

Anyone can find a bot by its user name, so the bot is locked:

- It answers only Telegram accounts that have sent a valid access code.
- A code works once and for ten minutes. Make a new one for each account you let in.
- Everyone else gets one sentence saying that an access code is needed. Nothing they write
  reaches the AI.
- After five wrong codes a chat is ignored for ten minutes.
- The bot works in private chats only, not in groups.
- **Disconnect** on the Telegram page (or `/logout` in the chat) removes an account.
  **Remove the key** disconnects everyone and forgets the bot. If the key ever becomes
  known to someone else, make a new one with BotFather's `/revoke`.

## What you can send

| You send | BeMyPen does |
|---|---|
| Any text | Answers with the AI model on your PC. It remembers the conversation |
| `/img a red fox reading a book` | Makes a picture with the Visualizer and sends it |
| A photo with a caption | Changes the photo the way the caption says and sends it back, also as a file in exactly the size it received |
| `/new` | Starts a new conversation |
| `/stop` | Stops the answer or picture that is being made |
| `/help` | Shows this list |
| `/logout` | Disconnects your Telegram account |

Pictures take minutes on a 4 GB card; the bot says so and shows "sending a photo" while it
works. Telegram shrinks photos you send the normal way to at most 1280 pixels; send a
picture **as a file** to have it changed in its full size. Voice messages and other files
are not handled yet.

Conversations in Telegram are kept in memory only and are gone when BeMyPen closes.
Pictures made through Telegram are saved in the `visuals` folder like all others.

## Settings

In `data\config.json`, under `"telegram"`: `picture_size` (default `768 x 768`), `steps`
(default 8) and `change` (how far a photo may change, 0.05 to 1, default 0.6).
