# What each tool can and cannot do

Measured on 31 December 2026 with version 2.25.0, on papers that nobody had in mind when the rules were written: 421 files from public test collections, 20 short texts, one page made worse step by step in English and Arabic, and 100 sentences for Warqa. Two processor cores. How: `tools/exam`.

| Tool | Good | Partly | Not |
|---|---|---|---|
| **Reading files in** | 421 files in 7 minutes; 3000 short texts in 5 minutes | JSON and large XML: opened, hardly searchable | Apple Pages, Numbers and Keynote are taken apart into 100 useless pieces |
| **Search, same words** | Word 14 of 16, PDF 13 of 14, slides and Excel all, notes and subtitles all | web pages 6 of 8 | calendars 1 of 4, XML 0 of 7, tick boxes in Word, filled PDF forms, pages after the first of a TIFF |
| **Search, other words** | | 4 of 12 | another language 1 of 4 |
| **Subject of a file** | law and administration | | 16 of 20 texts stay "Unsorted", also physics, mathematics and networks; in a mixed library most become "Computing" |
| **PDF to Word** | 131 of 136 files; papers, letters, brochures, Arabic, two columns | newspapers and some papers: lines laid over each other in places | more than about 100 pages (over 4 minutes); scans with a hidden text layer become a double text |
| **Other conversions** | 209 of 236 files | | 9 JSON files and 1 Word file (strict format) end in an error |
| **Rebuilding, print** | English 95 to 100% of the letters down to 8 dots high, with shadow, noise, slant and strong compression | turned by 7 degrees or more: the table is lost; blurred | upside down or on its side; dark ground; photos with few words |
| **Rebuilding, Arabic** | 100% when the light is even, also small and slanting | blurred: 86 to 94% | soft shadow 2%, grain 0%, turned by 7 degrees 39% |
| **"Is this photo worth it?"** | blur | | says "good" for turned pages and Arabic in shadow; says "poor" for small print that is read without a fault |
| **Signatures** | kept as a picture on Arabic pages | | on Latin pages a readable signature is typed as letters |
| **Business cards and signatures of mails** | English, French, German, Arabic | | Spanish, Italian; nothing but a first name |
| **Orders of a shop** | any table with heads in English, French or Arabic | | places only in Tunisia |
| **Warqa, understanding** | 53 of 100 by rule, 23 are left to a mind | about 8 where another act also makes sense | about 16 go to the wrong tool |
| **Warqa, answering** | | sees at most 4 pieces of 520 letters, whatever mind answers; asks once and never looks again | whole books, several steps |
| **Translation** | keeps the look of the file | | its quality was never measured here |

Memory: the server 80 to 115 MB. Rebuilding one page takes 2.3 to 3.7 GB, and the memory stays taken.
