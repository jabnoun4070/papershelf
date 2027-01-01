# What each tool can and cannot do

Measured on 31 December 2026; the rows about photos, large libraries, the cloud and missing files with version 2.27.0, the speed of the pages with 2.27.1, the search with 2.28.0, those about rebuilding, conversions and memory with 2.26.0, the others with 2.25.0, on papers that nobody had in mind when the rules were written: 421 files from public test collections, 20 short texts, one page made worse step by step in English and Arabic, and 100 sentences for Warqa. Two processor cores. How: `tools/exam`.

| Tool | Good | Partly | Not |
|---|---|---|---|
| **Reading files in** | 421 files in 7 minutes; 3000 short texts in 5 minutes | JSON and large XML: opened, hardly searchable | Apple Pages, Numbers and Keynote: only the print inside, when there is one |
| **Photos and short scans** | print in Latin letters, also lying on its side; Arabic print of a letter, a contract or a diploma with its numbers. 5 to 20 seconds of one core for each | tables: the words are there, not always the rows; Arabic in drawn letters | handwriting; a page smaller than about 700 dots |
| **Large libraries** | 15,000 files read, one new file on the shelf after 4 seconds; 2 GB of memory while it is worked out | 60,000 files of added folders at most, the rest is listed; when the library has grown by a tenth, all books are compared again, which takes under a minute for 15,000 | |
| **Speed of the pages** | with 5,000 books and 210 logos, also while the background reads: every page of the list in less than a second, a change to a logo in half a second | the backup sizes come some seconds later; Galaxy and City take 1 to 2 seconds | measured with a processor slowed four times and invented files, not on every computer |
| **Files in the cloud** | OneDrive and others that mark their files for Windows: known by name, never fetched by a look | tested with invented marks, not yet with a real OneDrive folder | a cloud program without such marks |
| **Books whose file is gone** | documents, tables, pictures, mail: words, notes, cover | the pages of a PDF cannot be shown any more, only its words | code, data and archives |
| **A letter for each person in one file** | its table of days, and yours by your name in both scripts | only a first name: when one person has it | a letter that begins without a name |
| **Search, same words** | Word 14 of 16, PDF 13 of 14, slides and Excel all, notes and subtitles all | web pages 6 of 8 | calendars 1 of 4, XML 0 of 7, tick boxes in Word, filled PDF forms, pages after the first of a TIFF |
| **Search, other words** | 10 of 12 questions, with the part for search by meaning | without it 4 of 12 | a question about something the library has not can still bring something near |
| **Search, another language** | 3 of 4, with the same part | | without it 1 of 4 |
| **Graphics card** | NVIDIA, AMD and Intel Arc on Windows, for Warqa’s mind and for photos, after a try-out on that computer | the speed was not measured here, each computer measures its own | Linux and Mac; PDFs and the search |
| **Subject of a file** | law and administration | | 16 of 20 texts stay "Unsorted", also physics, mathematics and networks; in a mixed library most become "Computing" |
| **PDF to Word** | 131 of 136 files; papers, letters, brochures, Arabic, two columns | newspapers and some papers: lines laid over each other in places | more than about 100 pages (over 4 minutes); scans with a hidden text layer become a double text |
| **Other conversions** | 222 of 236 files | | 14 files of Apple's programs without a print inside: refused, with what to do |
| **Rebuilding, print** | English 96 to 100% of the letters: small print, turned by any angle, bent, in shadow, grainy, slanting, strongly compressed, light on dark. Of 29 pictures nobody had in mind, 21 come out well (13 before) | screenshots of a phone, a screen photographed at an angle: half of it | very strong blur 16%; drawings and charts: they are refused, or stay pictures |
| **Rebuilding, Arabic** | 96 to 100% turned by any angle, bent, in shadow, slanting, down to a quarter of the size | grain 94%, blurred 86% | very strong blur 13%; a table may stay a picture |
| **"Is this photo worth it?"** | it reads some lines and says what came of it; right for 28 of the 29 pictures | a logo with two words is called possible | takes 5 to 13 seconds |
| **Signatures** | kept as a picture, also on black and white scans | a very readable one on a page made by a program may be typed as letters | |
| **Business cards and signatures of mails** | English, French, German, Arabic | | Spanish, Italian; nothing but a first name |
| **Orders of a shop** | any table with heads in English, French or Arabic | | places only in Tunisia |
| **Warqa, understanding** | 60 of 100 by rule, 23 are left to a mind | | 17 go to the wrong tool |
| **Warqa, answering** | | sees at most 4 pieces of 520 letters, whatever mind answers; asks once and never looks again | whole books, several steps |
| **Translation** | keeps the look of the file | | its quality was never measured here |

Memory: the server 80 to 115 MB. Rebuilding one page takes 1.4 to 2.5 GB in a helper beside it, which gives it back at the end; the readers keep 0.6 GB between two pages (2.8 before).
