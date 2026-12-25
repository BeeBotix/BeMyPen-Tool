# 06 AI web page

BeMyPen serves a small web page to your own browser. Type this into the address bar:

```
http://localhost:7777
```

It works while BeMyPen is running, also when it is hidden in the tray. Only this PC can
open it. The same address is shown inside the app on the **AI web page** screen, with
buttons to open it, copy it, and turn it off.

![Chat](img/web_chat.png)

## Chat

Programming help and everyday questions. Answers are written by the AI model on your PC.
The speaker icon at the end of an answer reads it aloud (also in Incognito, the Classroom
and the Chat room); click it again to stop.
Code comes in a box with a Copy button. Conversations are saved in the list on the left
(in `data/chats`) and can be deleted there.

### Study files in a chat

Above the conversation, **Add files** and **Add folder** attach your own material to the
chat: PDF, Word, PowerPoint, web pages, text and code files. A folder brings every readable
file inside it, also from its sub-folders; pictures and videos are skipped.

![Study files in a chat](img/web_chat_files.png)

- Ask about the files, or say "teach me this", "summarise it", "quiz me".
- The answer names the file it used, and "Looked at" under the answer lists the files.
- BeMyPen reads the files each time you ask and gives the matching parts to the AI. The AI
  model itself is not changed or trained by this, so it works at once and with any model.
- A scanned PDF holds only pictures of pages; BeMyPen cannot read those yet.
- Only the text of the files is kept, in `data/attachments`, until you remove the file from
  the chat or delete the chat. For many files on one subject, a class in the Classroom is
  the better place: it keeps the files together and adds Teacher's lessons and quizzes.

## Incognito

The same chat, but nothing is saved. The conversation exists only in the open page and is
gone when you press Clear, reload or close the page. Study files added here are kept in
memory only and are gone when you press Clear or close BeMyPen.

## Chat room

Two-way voice chat: you talk, BeMyPen listens and answers aloud.

![Chat room](img/web_room.png)

1. Open **Chat room** and click the **microphone** icon under the ball. The browser asks
   once for the microphone.
2. Speak. When you stop for about a second, your turn ends.
3. BeMyPen shows what it heard, writes the answer and speaks it, then listens again.

| Control | What it does |
|---|---|
| Microphone icon | Turns the microphone on (red) and off |
| The ball | Calm when idle, follows your voice while listening, shakes while BeMyPen speaks. Click it to interrupt |
| Stop icon | Interrupt: stops the answer and the voice, and listens again |
| Space bar (hold) | Records only while you hold it; for noisy rooms |
| Voice | **natural** is the reading voice; **quick** is the Windows voice, which starts at once on a slow PC |
| Add files / Add folder | Study material for this talk (PDF, Word, PowerPoint, text). BeMyPen answers your spoken questions from it. Kept in memory only |
| Talk about | "anything", or one of your classes: then Teacher answers from that class's material |
| Clear | Forgets the conversation |

Your speech is turned into text by the speech model that also writes your notes, the answer
comes from the local AI, and the voice is the natural reading voice (the browser's own
voice when the natural voice is not installed). Nothing leaves the PC and nothing from the
room is saved. Use headphones if BeMyPen starts answering its own voice.

## Classroom

Here the AI is called **Teacher**, and it works from material you give it.

![Classroom](img/web_classroom.png)

1. Press **New** and name the class.
2. Press **Add files** and choose your material: PDF, Word (.docx), PowerPoint (.pptx),
   text, Markdown, web pages, code. **Add from my notes** adds a BeMyPen note.
3. Ask a question, or press one of the buttons:

| Button | What Teacher does |
|---|---|
| Teach me | Gives a map of the topics, then teaches the first one step by step |
| Quiz me | Five questions from easy to hard, answers at the end |
| Summarise | Main ideas and the five things to remember |
| Flashcards | Ten question-and-answer cards |
| Explain simply | The most important idea in everyday words |

### How Teacher "learns" your material

Teacher does not change the AI model. BeMyPen cuts your files into short passages and
stores them in the class folder. For every question it finds the passages that match and
gives them to the model together with the question. That is why:

- answers name the file they came from, like `[chapter4.pdf]`;
- adding or removing a file takes effect at once;
- very general questions work best after "Teach me" or "Summarise";
- scanned PDFs (pictures of pages) cannot be read, because they contain no text.

When Teacher adds something that is not in your material, that part starts with
"Beyond your material:".

## Models

Shows the models on this PC, lets you choose one, download the ready-made choices, or add
any `.gguf` model from a link. See [07 Models and memory](07-models-and-memory.md).

## Turning it off

| You want | Do this |
|---|---|
| Free the AI's memory now | **Unload now** on the web page, or **Unload AI now** in the app |
| Stop the web page | *AI web page* screen in the app, **Turn off** (remembered for next time) |
| Nothing running at all | **Quit** BeMyPen |

The model is also unloaded by itself after 10 idle minutes. With the page turned off and
the model unloaded, the AI uses no memory.

## Start with Windows

*AI web page* screen, **Start with Windows**: BeMyPen then starts hidden in the tray when
you sign in, so the address works straight away.
