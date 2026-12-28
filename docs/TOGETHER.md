# FlowCraft and Papershelf together

Agreement number **1**. The same file stands in both repositories: [flowcraft](https://github.com/jabnoun4070/flowcraft) and [papershelf](https://github.com/jabnoun4070/papershelf). Change it first, in both, then the programs.

Each program works alone. Neither needs the other, neither is installed by the other, and nothing here goes over the internet.

## 1. How they find each other

Each program writes a small card when it starts, and reads the card of the other one. A card is a JSON file, written beside its place and then put there in one step.

| Program | Windows | Elsewhere |
|---|---|---|
| FlowCraft | `%LOCALAPPDATA%\FlowCraftApp\together.json` | `~/.local/share/FlowCraftApp/together.json` |
| Papershelf | `%LOCALAPPDATA%\Papershelf\together.json` | `~/.papershelf/together.json` |

FlowCraft's card:

```json
{"program": "flowcraft", "version": "2.1.0", "together": 1, "start": ["pythonw.exe", "FlowCraft.pyw"], "projects": "C:\\Users\\…\\Documents\\FlowCraft", "plugin": "…\\papershelf_plugin.py"}
```

Papershelf's card:

```json
{"program": "papershelf", "version": "2.4.0", "together": 1, "start": ["pythonw.exe", "-I", "-m", "papershelf", "app"], "library": "C:\\Users\\…\\Papershelf"}
```

`start` opens the program; a file name may be added behind it. A card whose files are gone counts as no card.

## 2. The project file

One FlowCraft project is one file, `Name.flowcraft`, in the folder `projects`. JSON, UTF-8, the head in the first line:

```
{"flowcraft":1,"meta":{"id","tool","title","created_at","updated_at","tags"},
"preview":"a PNG as base64, or empty",
"data":{…}}
```

`tool` is one of `pro`, `poster`, `proto`, `schema`, `data`, `photo`. Only FlowCraft writes these files. Papershelf reads them where they are: it never moves, changes or copies one by itself.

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

It opens a project with `start` and the path of the file, or through the file type in Windows. That is all.

## 6. Older, newer, absent

- No card: the other program is not there. Say so in one line, with a link, and go on.
- A card or a question with a higher `together` than one's own: use what is known, leave out the rest.
- Papershelf before 2.4 reads no questions. FlowCraft then copies the plugin itself and says which folder to add by hand.
- FlowCraft before 2.1 writes no card. Papershelf can still open its files through the file type.

## Versions that belong together

| FlowCraft | Papershelf | Agreement |
|---|---|---|
| 2.1.0, 2.2.0 | 2.4.0 | 1 |
