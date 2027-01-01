# The map of Papershelf

Read this before the code. It says where things are, what every part has to use instead of making its own, and how to find the origin of a fault in a few steps.

## How it is put together

```
window (web/*.js)  ->  server.py  ->  one module for each kind of work  ->  files in the library folder
                          |
                          +-- keeper.Work     one long task at a time, with progress and stop
                          +-- tray            quick tasks, one after the other, each in a process of its own
                          +-- watch, remind, post, backup, sight, disk     look around by themselves
```

- **What the reader made** (tags, notes, contacts, calendar, orders) is written with `vault.save`: first whole on the disk, then in place, with the state before beside it.
- **What was read from files** (`papers/`, `library.db`, `data/`) can always be made again.
- **Keys** only through `locker`. **Who may ask** only through `gate`.

## What every new part has to use

| Need | Use | Not |
|---|---|---|
| Work longer than two seconds | `keeper.Work`, shown by `works` | a thread of its own |
| Heavy reading of a picture or PDF | a process of its own, as `tray` does | the process of the server |
| Keep something of the reader | `vault.load`, `vault.save` | `write_text` |
| Ask a model | `Spirit.say`, `Spirit.whole` | an address of its own |
| Say something to the reader | a sentence in `lang-fr.js` and `lang-ar.js` too | text from an error |

## Where to look when something is wrong

1. `python tools/map.py word` names the modules, functions, pages and tests.
2. Which layer? The window (`console`), the server (the answer of `/api/...`), the module (call it alone), or the end and start of the program (`cli`, `swap`).
3. Make it happen in a script of ten lines before changing anything. The script becomes the test.
4. Ask whether the same cause sits in other parts. Repair the cause once, in the part that all of them use.
5. A reader or a search was changed: run `tools/exam` before and after, and write the numbers into `LIMITS.md`.

## The modules

148 modules, 63,482 lines. Written by `python tools/map.py`; do not change by hand. *Used* is how many others need it, *own* how many threads or pools it starts by itself.

### Start, update, safety

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `cli` | Command line: app, quit, start, build, serve, latex, readable, export. | 494 | 1 | 2 |
| `desk` | Papershelf as a program of its own on Windows: a window without tabs, an icon beside the clock, one key from anywhere, a shortcut on the desktop. | 315 | 9 |  |
| `door` | The door of the program: who stands in it, and how to take it back from a program of ours that hangs. | 222 | 2 |  |
| `swap` | Puts a new version in the place of the old one, and the old one back when the new one does not start. | 199 | 0 |  |
| `faults` | The memory of the program: when it started and ended, and what went wrong, with day and version. It outlives a start, an update and a crash. | 172 | 9 |  |
| `update` | New versions without a new installer. | 267 | 2 | 1 |
| `vault` | What the reader wrote himself: notes, tags, corrections, exercise sheets, shelves. It cannot be made again from the files, so it is never taken lightl | 293 | 40 | 1 |
| `store` | One SQLite file with everything the library knows: records, words and links. | 187 | 8 |  |
| `gate` | Who may ask the library something, and what may be asked. | 138 | 3 |  |
| `locker` | Keys that open the reader's accounts elsewhere. On Windows they are closed with the protection of the Windows account itself (DPAPI), so a copied file | 69 | 8 |  |
| `backup` | The whole library in another place: a folder that Google Drive or OneDrive carries away, a USB disk, a second drive. | 898 | 4 | 1 |
| `disk` | Every file name of the computer, found while you type. | 553 | 6 | 2 |
| `power` | How hard Papershelf may work on this computer. | 370 | 14 | 1 |
| `pulse` | A file that is read has to show signs of life. When none comes for a long time, the reading process ends itself, and the file is listed with the reaso | 46 | 3 |  |
| `stage` | Things to show to other people: a small museum, a project page and a README. Each is one file that works alone. | 145 | 1 |  |
| `__main__` |  | 4 | 0 |  |
| `report` | What to send when something goes wrong: how the app is, and never what the reader has. | 130 | 1 |  |
| `ready` | Whether everything is ready: the parts that are fetched once, the keys that may stop working, and what an update left behind. | 324 | 2 | 1 |
| `works` | Everything that is at work now, in one place: what it is, how far it is, and how to stop it. | 202 | 5 | 1 |
| `keeper` | The keeper of the library: a tidy copy, a verified backup, and a check for damaged files. | 277 | 6 | 1 |
| `apart` | Heavy work in a process of its own. | 134 | 5 |  |

### The server and what watches

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `server` | Small local web server for the library. | 2385 | 1 | 3 |
| `watch` | Keep the library up to date while it is open. | 430 | 2 | 2 |
| `remind` | Reminders: the reader's own, and the dates that stand in the files. Windows shows them, at most one a day for the dates of the files, and none in the  | 423 | 18 | 1 |
| `calm` | PDFium, the engine that reads and draws PDFs, falls over when two threads use it at once, and takes the whole program with it. Here every call waits f | 38 | 1 |  |
| `guard` | Notice files that should not be shown or shared: identity papers, bank details, passwords and keys. | 33 | 2 |  |
| `naming` | The last look at a title: no blank of a template, no lone “Abstract”, no title that belongs to another file. | 222 | 3 |  |
| `fixes` | What the reader corrected by hand: borders, cells, equations, and pieces cut out by hand. | 268 | 8 |  |

### Reading files

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `library` | Build and store the library: one folder per paper plus a few index files. | 1192 | 39 |  |
| `reader` | Read one PDF completely and return everything the library needs. | 349 | 4 |  |
| `layout` | Read the text, fonts and drawings of one PDF page, with their positions. | 562 | 11 |  |
| `structure` | Turn positioned lines into paragraphs, headings, figures and tables. | 688 | 5 |  |
| `geometry` | A figure drawn from the words of an exercise: triangles, squares, points on a segment, midpoints, projections, circles. | 288 | 3 |  |
| `grids` | Tables that nobody announced with a caption: they are found by their lines, in files and in scans. | 307 | 2 |  |
| `ledger` | Read a table, say what is in it and choose the charts. Every sentence is computed from the rows. | 608 | 4 |  |
| `cells` | Read the inside of a table: columns, rows, titles over several columns, merged cells. | 612 | 3 |  |
| `metadata` | Find the title, authors, abstract, keywords and identifiers of a paper. | 375 | 32 |  |
| `facts` | Facts found in the files, each with the page it comes from: dates, amounts, contacts, duties, steps, places and missing files. | 316 | 9 |  |
| `gist` | What any file is and what it tells, also when nobody foresaw its form. | 712 | 6 |  |
| `kinds` | Decide what a document is (paper, book, invoice...) and what it is about. | 222 | 5 |  |
| `terms` | Things that hold for one term only: who teaches what, in which semester of which academic year; the class of a student; the chairs of one conference. | 271 | 5 |  |
| `topics` | Topic packs: labels read from the words of a document, and books that resemble each other. | 346 | 2 |  |
| `pdftext` | Make the text of a printed PDF easy to select and to copy. | 132 | 3 |  |
| `parts` | One clean structure for every kind of file: title, sections, paragraphs, tables, figures, equations, code and references. | 1654 | 10 |  |
| `formulas` | Read a displayed equation as LaTeX, only when the reader asks for it, with the eyes of the library (see eyes.py). | 98 | 3 |  |
| `maths` | Formulas carried from one format to another: LaTeX, Word (OMML) and web pages (MathML). | 562 | 4 |  |
| `refs` | Read the reference list of a document, and compare the lists of a library. | 366 | 6 |  |
| `exercises` | Cut a document into its exercises, and find the ones that repeat. | 432 | 3 |  |
| `office` | Turn Word, PowerPoint and old Excel files into pages with a program that is already installed. | 79 | 4 |  |
| `drafts` | The writing desk: texts that grow here, with their earlier states and the works they cite, until they become a file on the shelves. | 356 | 4 |  |
| `editions` | Give every file a readable edition: a PDF made for the library. The original is never changed. | 1193 | 8 |  |
| `bundles` | Folders that are one thing: an installed program, the source of an app, a dataset of thousands of small files. | 234 | 4 |  |
| `family` | Tie files together: copies, versions, sources, projects. | 462 | 2 |  |
| `scroll` | Read program files and notebooks without running them. | 384 | 2 |  |
| `sniff` | Say what a file is by looking inside it. The extension only helps when the content leaves a doubt. | 236 | 10 |  |
| `arabic` | Arabic text: is it read correctly, repair it when a PDF stored it wrongly, and prepare it for printing. | 128 | 16 |  |
| `ocr` | Make scanned or photographed pages searchable without changing their look. | 498 | 15 | 2 |
| `seen` | One reading of a photographed or scanned page, for everything that asks for its words: the text of the book, its title, its dates, the names on it, th | 259 | 8 |  |

### Pictures and rebuilding

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `eyes` | Eyes for photographs: small models that find the parts of a page, the lines of text, their words and the formulas. | 379 | 30 | 1 |
| `card` | The graphics card: two kinds of work can move from the processor to it, when that is really quicker on this computer. | 297 | 5 |  |
| `glance` | A look at a file without opening it: a small picture of its first page, or its first words. Nothing in the file is run or changed. | 142 | 1 |  |
| `sight` | What the pictures show: figures inside documents, and pictures that stand alone. | 845 | 5 | 1 |
| `sense` | What the words of a rebuilt page mean: letters that are mathematics, a figure that the text describes, and which view suits the page. | 279 | 1 |  |
| `looks` | How a picture looks, in a few letters, so that the same picture is found again at another size or in another file. | 56 | 3 |  |
| `remake` | A photographed page drawn again: real letters, clean lines, frames, ornaments and pictures, each in its place and each one editable. | 1718 | 6 |  |
| `kept` | What cannot be set in letters again stays as it looks. The reader of photographs knows no Arabic: it left words out, made Latin ones of signatures and | 754 | 3 |  |
| `flat` | A photographed page made flat: turned the right way up, its lines straight and level, its light even. | 495 | 4 |  |
| `ruled` | The ruled lines of a printed form, also when a signature or a stamp lies over them. | 284 | 1 |  |
| `suits` | Is this photo worth a rebuild? A look of a second, before a minute of work: how large the letters are, how sharp, how much of the ink is print, and wh | 115 | 1 |  |
| `fromphoto` | An Arabic page that was rebuilt from a photo, as a Word file: its words as words, its tables as tables, and in their cells the signatures and stamps a | 238 | 1 |  |
| `studio` | The desk for photographs: pages rebuilt from a photo, exercise sheets made of photos, and their PDF. | 486 | 11 |  |
| `cutout` | The background of a picture taken away: the grey of the paper around a logo, a stamp or a drawing, and pencil on a printed figure. | 117 | 5 |  |
| `pieces` | What stands on a page beside its words: pictures and dotted lines. | 143 | 1 |  |
| `logos` | Logos: found in pictures, PDFs, scans, Word and PowerPoint files, cleaned, named, and kept as real files in the folder "Logos and brands". | 1197 | 4 |  |

### Making files

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `write` | Write a Doc as PDF, Word, PowerPoint, LaTeX, Markdown, a web page, an e-book, Excel, CSV, JSON or plain text. | 1136 | 7 |  |
| `press` | Print the library's own editions: text, code, tables and charts on A4 pages. | 675 | 8 |  |
| `twin` | A PDF as a Word file that looks like it: the same pages, letters, tables, colours and pictures, and all of it can be edited. | 1796 | 2 |  |
| `latex` | Export one document as an organised LaTeX folder, on request. | 946 | 5 |  |
| `typeset` | From a photo to a document: tables with straight lines and real cells, formulas that are set again, figures in one piece, and the places to check. | 399 | 1 |  |
| `binder` | Bind exercises from several documents into a new PDF. | 589 | 1 |  |
| `sheet` | Exercises read from photographs and screenshots, as text with formulas that can be edited, and the sheet made of them. | 901 | 6 |  |
| `sheets` | Tables as Excel files, with the picture of the original beside the numbers. | 102 | 2 |  |
| `forms` | Forms that fill themselves: find the empty places of a form, know what each one asks, and write the reader's own details there. | 371 | 6 |  |
| `letters` | Letters, attestations, certificates and invoices made from a template. | 324 | 2 |  |
| `receipt` | The receipt of a conversion: the new file is read again and counted against the first one. | 113 | 2 |  |
| `tasks` | What the quick panel can do with a file: extract, analyse, annotate, summarise, compare, and simple work on PDFs. | 715 | 2 |  |
| `tray` | The tray of the quick panel: files that were dropped, what to do with them, and what came out. | 777 | 2 | 3 |
| `tongues` | A document in another language, with the look it has. | 606 | 2 |  |
| `variants` | Versions of an exercise: other numbers, with every statement still true, and the answers for the teacher. | 1505 | 1 | 1 |
| `order` | Suggest a place for every loose file of a folder, learned from the folders the reader already has. | 103 | 1 |  |

### Finding and asking

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `search` | Full-text search kept in one SQLite file, so large folders stay fast. | 244 | 9 |  |
| `meaning` | Words with the same meaning in English, French and Arabic, so that a question finds files written in another language. | 113 | 5 |  |
| `nearby` | Search by meaning: every part of a text becomes a point, and parts that say the same lie near each other, whatever words or language they use. | 290 | 4 |  |
| `spells` | Spells: actions that make something new out of the books. The reader's own files are never changed. | 1510 | 21 |  |
| `spirit` | The spirit of the library: a small language model on this computer that sleeps until it is called. | 1153 | 9 | 2 |
| `wishes` | What Warqa can do beyond finding and answering: write an email, check a text, change it, translate, make a quiz, and open the right place of the app. | 482 | 3 |  |
| `ways` | The way to a thing that Warqa does not do herself: said in many words, in three languages, it leads to the right page with one sentence. No model is n | 41 | 1 |  |
| `aide` | What the spirit of the library notices by herself: what is due, what lies around, and one thing the program can do that would help with these very fil | 366 | 3 |  |
| `talk` | What was said with Warqa. It is kept here, on this computer, so that she can go on after a restart, and so that any mind can take over from another in | 122 | 4 |  |
| `company` | Warqa as company: what she says as herself, what she knows without the books, and what stands in the last mails. | 141 | 1 |  |
| `folkask` | Questions about people, answered from the book alone. No mind is needed, and nothing is guessed: what the book does not hold is not said. | 500 | 2 |  |
| `mailask` | Questions about what stands in the mails: “When does the training end, says the last mail of …?”, “What did … write about the exam?” | 199 | 1 |  |
| `suggest` | What the reader may mean while they type: people, places, books, subjects and senders, before the word is finished. | 149 | 1 |  |
| `manual` | The guide as Warqa knows it: which card answers "how do I …", in French, English or Arabic. No model is needed. The cards are made by tools/guide.py. | 66 | 1 |  |
| `minds` | Minds that live elsewhere: language models behind a key of the reader. They speak one common form, so Warqa and the writing desk can use any of them. | 372 | 3 |  |
| `voice` | Warqa's natural voice: Supertonic 3 (Supertone Inc., 31 languages), run on this computer with onnxruntime. | 196 | 2 | 1 |
| `pen` | Mistakes in a text: what is wrong, what would be right, and why. English, French and Arabic. | 723 | 5 | 1 |
| `pen_helper` | A small program of its own that holds one checker: Grammalecte for French, or the Arabic word list. | 94 | 0 |  |
| `mcp` | Let an assistant such as Claude read the library: a small MCP server over standard input and output. It only reads. | 75 | 1 |  |

### People, mail, calendar

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `people` | Who did what: the names on the cover of a thesis, a report, an evaluation or a CV, each with its role, in French, English and Arabic. | 786 | 13 |  |
| `folk` | The book of people: everybody that contacts.py found, one entry for each, with a date on every fact. | 1607 | 12 |  |
| `bonds` | What ties people together beyond their mails: theses and their juries, papers written together, papers that cite one another, lists of publications, f | 574 | 2 |  |
| `contacts` | Reading people out of mails and pages: who holds which post, where, and how to reach them. folk.py keeps what is found here. | 1183 | 16 |  |
| `appoint` | Appointments that stand in the words of a mail: “Dates : 7 janvier, 22 janvier et 5 février 2027. Lieu : …. Horaire : de 9h00 à 14h00”. | 185 | 4 |  |
| `classes` | Lists of a class and tables of who teaches what: a register of students with their marks, and the load of a semester, also as a picture of a sheet. | 244 | 3 |  |
| `handed` | Work that students hand in by mail: many short mails within an hour, with a file and hardly a word. They are gathered by exam, with who sent what and  | 278 | 4 |  |
| `posted` | Pictures from a phone: a post in which somebody says that they were promoted, and the cover of a thesis that was photographed. | 169 | 6 |  |
| `post` | The mail of the reader, read from one or several accounts and kept on this computer. | 1225 | 13 | 1 |
| `mine` | What a wish says about the reader's own days, reminders and mail, however it is worded or misspelt. | 114 | 3 |  |
| `signoff` | Who signed a letter, and as what: the name and the post that stand under a signature or inside a stamp. | 312 | 3 |  |
| `agenda` | The reader's own calendar, and the dates that a file such as a school calendar or an exam plan holds. | 641 | 14 |  |

### Research, code, business

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `scholar` | The world outside the library: look for papers, check references, follow a subject. | 885 | 6 | 3 |
| `careful` | Citations that need a second look: withdrawn works, works that nobody knows, numbers that belong to something else, and journals with few marks of tru | 196 | 4 |  |
| `cite` | References in the forms that writing programs understand: BibTeX, RIS and CSL-JSON. | 187 | 7 |  |
| `lookup` | Optional: complete the details of a paper from arXiv and Crossref. | 91 | 2 |  |
| `follow` | A file that was edited is still the same book. Its number is made from its content, so the number changes with every save; | 149 | 2 |  |
| `hubs` | GitHub and Hugging Face: look for programs, models and datasets, see what they are, and bring them to the shelves. | 479 | 4 |  |
| `lab` | Code that runs: cells in a closed room of the page (Python in WebAssembly), or with a Python of this computer. | 522 | 3 | 1 |
| `lab_helper` | A Python of the reader that keeps its variables between the cells. Started by lab.py in a folder of its own. | 124 | 0 | 1 |
| `lab_show` | What a cell gives: its last value, its figures and its new files. The same words are used in the closed room of the page and in a Python of the reader | 122 | 1 |  |
| `trades` | Papers of everyday life: a bill, a quote, a card of a shop, a lease. They name a shop and the people around it (who runs it, who works there, who the  | 133 | 3 |  |
| `business` | The shop of the reader: its orders, its clients, its goods and its numbers, read from the order books that are already kept in Excel. | 1200 | 3 |  |
| `market` | What the orders of a shop say when they are looked at together: where they go, who comes back, what is sent back, and what is worth a decision. | 436 | 1 |  |
| `towns` | Which town does an address mean? People write “jerba houmt souk”, “جربة حومة السوق” and “7oumet essouk djerba”: all of them are one place. | 306 | 2 |  |

### Files and other devices

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `sorter` | What kind of mail a message is, why, and what it asks for. Rules only: no model reads the mail, and every verdict has its reason. | 268 | 3 |  |
| `moves` | Move, rename and delete the reader's own files, only when the reader orders it, and always with a way back. | 389 | 3 |  |
| `choose` | Which files of a folder deserve the shelves: the reader chooses by kind and by size, before anything is read. | 130 | 3 |  |
| `cloud` | Files that are only in the cloud. OneDrive, Dropbox and others show a file in its folder while its content is still far away; | 70 | 8 |  |
| `missing` | Books whose file is gone. It was deleted, or moved to a folder that is not read: what was read from it is kept, with the reader's notes, until he says | 140 | 3 |  |
| `chest` | Take the useful files out of an archive, into the library's own folder. | 82 | 1 |  |
| `share` | Give a file to someone: on the clipboard for any program, by mail, by WhatsApp, or to the reader's own phone. Papershelf sends nothing by itself; the  | 93 | 1 |  |
| `phone` | Photos and files from a phone on the same Wi-Fi. | 548 | 1 | 4 |
| `net` | Safe connections on every computer. Windows fetches some root certificates only when its own browser needs them, so a program can be refused by a site | 23 | 2 |  |
| `together` | FlowCraft, the drawing program beside this one. The agreement between the two is docs/TOGETHER.md. | 481 | 6 |  |
| `tokens` | Words cut into the pieces that a language model knows, read from its SentencePiece file (.model) in plain Python: nothing has to be installed. | 162 | 2 |  |
| `plugins` | New kinds of books, written by anyone. A plugin is one Python file in the "plugins" folder of the library: | 76 | 2 |  |
| `living` | Shelves that fill themselves: a sentence such as "invoices of 2026 over 500 DT" becomes a rule, and the rule finds its files again each time. | 265 | 5 |  |

### Not placed yet

| Module | For | Lines | Used | Own |
|---|---|---|---|---|
| `__init__` | papershelf: a searchable library built from a folder of PDFs. | 9 | 0 |  |

## Files that more than one module knows

A change of such a file has to be thought of in each of them.

| File | Modules |
|---|---|
| `aide.json` | aide, follow, ready, vault |
| `business.json` | business, vault |
| `calendar.json` | agenda, folk, follow, vault |
| `careful.json` | careful, vault |
| `code.json` | lab, vault |
| `contacts.json` | folk, suggest, vault |
| `cover.json` | bonds, people |
| `exercises.json` | library, server |
| `facts.json` | library, order, spells, watch |
| `fixes.json` | fixes, follow, vault |
| `folders.json` | bundles, choose, library, server, together, vault, watch |
| `gist.json` | gist, library, vault |
| `health.json` | keeper, server |
| `hubs.json` | follow, hubs, vault |
| `keys.json` | backup, locker |
| `logos.json` | folk, logos |
| `look.json` | ready, remind, server, sight, vault |
| `mail.json` | folk, post, ready, vault |
| `me.json` | folk, forms, vault |
| `meta.json` | agenda, cli, fixes, library, missing, parts, phone, server, sheets, watch |
| `missing.json` | missing, vault |
| `moved.json` | follow, vault |
| `packs.json` | library, server |
| `pen.json` | pen, ready, vault |
| `people.json` | folk, people, vault |
| `ready.json` | ready, vault |
| `recipes.json` | tray, vault |
| `refs.json` | bonds, careful, cli, library, parts, server, tray |
| `reminders.json` | follow, ready, remind, vault |
| `running.json` | backup, faults |
| `said.json` | fixes, studio, vault |
| `scholar.json` | follow, ready, scholar, vault |
| `seen.json` | library, seen |
| `shelves.json` | follow, living, vault |
| `sight.json` | sight, vault |
| `source.json` | backup, cli, library, ready, together, watch |
| `spells.json` | keeper, library, spells, vault |
| `tables.json` | server, tasks |
| `talk.json` | follow, talk |
| `templates.json` | follow, letters, vault |
| `text.json` | agenda, bonds, classes, contacts, gist, library, logos, missing, nearby, people, posted, spells, watch |
| `updates.json` | update, vault |
| `user.json` | aide, careful, follow, keeper, library, living, missing, people, ready, remind, server, spells, studio, tray, vault |
