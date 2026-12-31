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
