# FlowCraft and Papershelf together

Agreement number **2**. The same file stands in both repositories: [flowcraft](https://github.com/jabnoun4070/flowcraft) and [papershelf](https://github.com/jabnoun4070/papershelf). Change it first, in both, then the programs.

Each program works alone. Neither needs the other, neither is installed by the other, and nothing here goes over the internet.

## 1. How they find each other

Each program writes a small card when it starts, and reads the card of the other one. A card is a JSON file, written beside its place and then put there in one step.

| Program | Windows | Elsewhere |
|---|---|---|
| FlowCraft | `%LOCALAPPDATA%\FlowCraftApp\together.json` | `~/.local/share/FlowCraftApp/together.json` |
| Papershelf | `%LOCALAPPDATA%\Papershelf\together.json` | `~/.papershelf/together.json` |

FlowCraft's card:

```json
{"program": "flowcraft", "version": "2.5.0", "together": 2, "does": ["figure", "code", "page", "exam"], "maker": "…\\web\\flowcraft-exam.js", "start": ["pythonw.exe", "FlowCraft.pyw"], "projects": "C:\\Users\\…\\Documents\\FlowCraft", "plugin": "…\\papershelf_plugin.py"}
```

Papershelf's card:

```json
{"program": "papershelf", "version": "2.5.0", "together": 2, "start": ["pythonw.exe", "-I", "-m", "papershelf", "app"], "library": "C:\\Users\\…\\Papershelf", "logos": "C:\\Users\\…\\Documents\\Logos and brands"}
```

`start` opens the program; a file name may be added behind it. A card whose files are gone counts as no card. `does` says what the program can take beside its own files (part 5); a card without it can do none of it.

## 2. The project file

One FlowCraft project is one file, `Name.flowcraft`, in the folder `projects`. JSON, UTF-8, the head in the first line:

```
{"flowcraft":1,"meta":{"id","tool","title","created_at","updated_at","tags","source"},
"preview":"a PNG as base64, or empty",
"data":{…}}
```

`tool` is one of `pro`, `poster`, `proto`, `schema`, `data`, `photo`. `source` is there when the project began as a figure of a book: `{"file", "title", "page"}`, as Papershelf gave it. `preview` carries its true size (pHYs of PNG). Only FlowCraft writes these files. Papershelf reads them where they are: it never moves, changes or copies one by itself.

## 3. The plugin

`papershelf_plugin.py` belongs to FlowCraft and is run by Papershelf. It has `NAME`, `ENDS = (".flowcraft",)`, `VERSION` and `read(path, sheet)`. Papershelf copies it from FlowCraft's card to `<library>/plugins/flowcraft.py` after the reader said yes once, and copies it again when FlowCraft brings another one. When `VERSION` changes, the drawings are read again.

## 4. What FlowCraft may ask of Papershelf

It puts a file into `<library>/together/`, and Papershelf answers with a file beside it. No key and no address are needed, so it also works while Papershelf is closed: the question waits.

`ask-<name>.json`

```json
{"together": 1, "from": "flowcraft", "do": "shelf"}
```

- `shelf`: read the folder `projects` of FlowCraft's card, and take its plugin. The folder comes only from the card, never from the question.

`answer-<name>.json`

```json
{"ok": true, "say": "", "version": "2.4.0"}
```

FlowCraft deletes the answer after reading it. Exports (PDF, PowerPoint, PNG) that go on the shelves are written by FlowCraft into `projects/On my shelves/`. The same project writes over its own earlier export, so notes stay on it. `projects/.flowcraft-more/shelf.json` says which export belongs to which project: `{"<project id>": {"pdf": "Name.pdf"}}`.

## 5. What Papershelf may ask of FlowCraft

It opens a project with `start` and the path of the file, or through the file type in Windows.

When `does` holds `figure`, it may give a page and a border. FlowCraft reads the file where it is, once, and makes a new project of the shapes and words inside:

```
start <file.pdf or picture> --page 3 --box 72.0,90.5,410.0,320.0 --title "Name" --source "{\"file\": \"id\", \"title\": \"Book\", \"page\": 3}"
```

`--box` is x0,y0,x1,y1 from the top left of the page as it is shown, in points (in a picture: pixels). When `does` holds `code`, a program file opens under "Make a diagram"; it is read, never run.

When `does` holds `page`, the file may be a page that Papershelf built again from a photo, `<library>/together/page-<book id>-<page>.json`. It has to begin with `{"papershelf": "page"`:

```json
{"papershelf": "page", "together": 2, "page": {"w": 595, "h": 842, "paper": "#ffffff", "items": []}, "show": {"mark": true, "line": true, "hand": false}}
```

Everything is in points from the top left. `items` are, in the words of Papershelf's `remake.py`:

- `text`: `font`, `size`, `align`, `colour`, `lines` with `x`, `y` (the base line), `w`, `runs`, `at` (for each word: left, space between letters, right). A run is words, `{"t", "b", "i", "u"}`, or a formula, `{"f": LaTeX, "w", "h": [up, down], "d": the printed outline}`.
- `table`: `xs`, `ys` (its lines, from its corner), `cells` as `[row, column, row after, column after]`. The words are texts of their own with the same `g` and their `cell`. `tints` (since 2.7.0) gives a cell its colour, or null.
- `path` (`d`, `fill`, `kind: "figure"`), `line`, `rect`, `mark`, `image`. Things with the same `g` belong together. Since 2.7.0 a `line` with `dots` is one to write on, and a `path` with `back` lies under everything else.
- `layer: "notes"` with `by` = `mark`, `line` or `hand` was added to the paper by a reader. What `show` says no to is there but hidden.

FlowCraft makes equations, tables, words and shapes of it. A kind it does not know is left out; a formula it cannot set keeps its printed outline.

When `does` holds `exam`, the file may be a figure for an exam as text, `<library>/together/exam-<name>.json`:

```json
{"papershelf": "exam", "together": 2, "text": "kind: automaton\naccept: ends with ab", "answers": false, "more": false, "lang": "fr"}
```

The language of the text is described at the top of `flowcraft-exam.js`. FlowCraft puts the figure on a new page, each part as a group.

**The maker.** `maker` in FlowCraft's card is one JavaScript module without any dependency: it reads such a text, draws it as SVG for the students or with the answers, and works the answers out. Papershelf copies it to `<library>/together/maker.js` after the reader said yes once (a yes to the plugin counts for both), copies it again when FlowCraft brings another one, and runs it in its own page. So the drawing exists once. It has `read`, `draw`, `solve`, `wish`, `kindOf`, `langOf`, `vary`, `tidy`, `RULES` and `VERSION`; what it gives is shown as a picture, never as part of the page.

## 6. A drawing inside a text of Papershelf

A text names the figure and does not hold it: `![Caption](flowcraft:<project id>)`. A figure of a book is `![Caption](book:<book id>/<page>/<x0,y0,x1,y1>)`, a figure of a page that was built again is `![Caption](page:<book id>/<page>/<item id>)`, a figure for an exam is `![Caption](exam:<name>)`, kept by Papershelf in `<library>/exam/<name>.json` with its text and its picture. Exercise sheets keep the picture and the name.

- Papershelf reads the picture from the project file (`preview`) each time it is needed, so a change in FlowCraft shows by itself.
- The ids that are used stand in `<library>/together/uses.json`: `{"together": 2, "projects": ["<id>"]}`. For these FlowCraft also keeps `projects/.flowcraft-more/figures/<id>.png` after each change: up to 3600 pixels, true size in pHYs, and `updated_at` of the state it shows in the tEXt field `flowcraft`. It counts only when that is the `updated_at` of the project.
- Papershelf keeps the last picture it used in `<library>/together/figures/`. A project that was deleted keeps showing in the text.

## 6a. The folder of logos

Since Papershelf 2.12 and FlowCraft 2.7. `Logos and brands` in Documents holds pictures, one for each logo, and the name of the file is the name of the logo. Papershelf finds them in documents, cleans them and writes them there; its card names the folder in `logos`. The folder belongs to the reader, who may rename files and add others. FlowCraft only reads it, also when Papershelf is absent. In a text of Papershelf a logo is `![](logo:<id>)`.

## 7. Older, newer, absent

- No card: the other program is not there. Say so in one line, with a link, and go on.
- A card or a question with a higher `together` than one's own: use what is known, leave out the rest.
- Papershelf before 2.4 reads no questions. FlowCraft then copies the plugin itself and says which folder to add by hand.
- FlowCraft before 2.3 takes no figures: Papershelf says which version is needed. Its drawings can be put into texts all the same, with the picture of the project file.
- FlowCraft before 2.1 writes no card. Papershelf can still open its files through the file type.

## Versions that belong together

| FlowCraft | Papershelf | Agreement |
|---|---|---|
| 2.1.0, 2.2.0 | 2.4.0 | 1 |
| 2.3.0 | 2.5.0 | 2 |
| 2.4.0 | 2.6.0 | 2 |
| 2.4.1 | 2.7.0, 2.8.0 | 2 |
| 2.5.0, 2.6.0 | 2.9.0 | 2 |
| 2.6.1 | 2.10.0, 2.10.1, 2.11.0, 2.11.1 | 2 |
| 2.7.0 to 2.7.3 | 2.12.0 to 2.12.3 | 2 |
