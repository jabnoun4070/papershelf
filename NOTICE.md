# The work of others

The code of Papershelf is under the [MIT licence](LICENSE), copyright 2026 Jihed Jabnoun. The parts below belong to their authors and keep their own licences.

## In this repository

| Part | Licence | Text |
|---|---|---|
| [Three.js](https://threejs.org) | MIT | `papershelf/web/vendor/LICENSE-three.txt` |
| [KaTeX](https://katex.org) | MIT | `papershelf/web/vendor/katex/LICENSE` |
| Fonts Alegreya, Amiri, Familjen Grotesk, Literata | SIL Open Font License 1.1 | `papershelf/web/fonts` |
| Fonts Newsreader, Tinos, Caladea, EB Garamond, Gelasio, Playfair Display, Source Sans 3, Arimo, Carlito, Montserrat, Caveat, Noto Naskh Arabic | SIL Open Font License 1.1 | `papershelf/web/types` |
| Arabic reader, PP-OCRv5 by [PaddlePaddle](https://github.com/PaddlePaddle/PaddleOCR), in the ONNX form of [oar-ocr](https://github.com/GreatV/oar-ocr) | Apache License 2.0 | `papershelf/readers/LICENSE.txt` |
| Font Latin Modern | GUST Font License (based on LPPL 1.3c) | `papershelf/web/types/LICENSE-latin-modern.txt` |
| Fonts DejaVu Sans and Mono | Bitstream Vera and Arev licence | `papershelf/fonts/LICENSE-DejaVu.txt` |
| Word lists from [Open Multilingual Wordnet](https://omwn.org) | CC BY-SA 3.0 (Arabic WordNet), CeCILL-C (WOLF), Princeton WordNet licence | `papershelf/words/LICENSE.txt` |
| Root certificates of Mozilla, from [certifi](https://github.com/certifi/python-certifi) | MPL 2.0 | `papershelf/certs/LICENSE.txt` |
| Country shapes from [Natural Earth](https://www.naturalearthdata.com/) through world-atlas | public domain | |
| City names from [GeoNames](https://www.geonames.org/) | CC BY 4.0 | |
| Map and place names of Tunisia, from [Map Tunisia](https://github.com/Alaa-Taieb/map-tunisia) by Alaa Taieb, map data © OpenStreetMap contributors, number of people from the census of 2024 (Institut national de la statistique) | ODbL 1.0 | `papershelf/tunisia.json`, made by `tools/tunisia.py` |
| [Harper](https://writewithharper.com), in `packs` (used in the page, fetched on request) | Apache 2.0 | inside the package |
| [Grammalecte](https://grammalecte.net), in `packs` (runs as a program of its own, fetched on request) | GPL 3 | inside the package, with its source |
| [Ayaspell](https://ayaspell.sourceforge.net) word list, in `packs` (fetched on request) | GPL 2, LGPL 2.1 or MPL 1.1 | inside the package |
| [Spylls](https://github.com/zverok/spylls), in `packs` (fetched on request) | MPL 2.0 | inside the package |
| Demo papers in `docs` | CC BY 4.0 | listed in the README |

The packages in `packs` are not part of the program and are not in the installer. Papershelf fetches them when you ask, and starts Grammalecte and Spylls as a separate program.

Every part in this repository is open source or in the public domain. (Versions before 1.7 also held GSAP, which has its own licence. It was replaced by our own code.)

## In the installer for Windows

| Part | Licence |
|---|---|
| [Python](https://www.python.org) | Python Software Foundation licence |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) with PDFium | BSD 3-Clause and Apache 2.0 |
| [pikepdf](https://github.com/pikepdf/pikepdf) | Mozilla Public License 2.0 |
| [qpdf](https://github.com/qpdf/qpdf), inside pikepdf | Apache 2.0 |
| [Pillow](https://python-pillow.org) | MIT-CMU |
| [NumPy](https://numpy.org), [SymPy](https://www.sympy.org), [mpmath](https://mpmath.org) | BSD |
| [ReportLab](https://www.reportlab.com) | BSD |
| [lxml](https://lxml.de) | BSD 3-Clause |
| [openpyxl](https://openpyxl.readthedocs.io), et_xmlfile, charset-normalizer | MIT |
| [wrapt](https://github.com/GrahamDumpleton/wrapt), packaging | BSD 2-Clause (packaging also Apache 2.0) |
| [Tesseract](https://github.com/tesseract-ocr/tesseract) and its languages | Apache 2.0 |

The licence texts are in the folder of the program, beside each package. `OTHER LICENSES.txt` there also names the libraries inside Tesseract.

The sixteen pictures of the test for the eyes were drawn for Papershelf. Two are photos in the public domain (CC0) from [scikit-image](https://scikit-image.org): a cat and a cup of coffee.

## Downloaded only when you ask

| Part | Licence |
|---|---|
| [PP-DocLayoutV3 and PP-OCRv6](https://github.com/PaddlePaddle/PaddleOCR) | Apache 2.0 |
| [Pix2Text MFR](https://github.com/breezedeus/Pix2Text) | MIT |
| [ONNX Runtime](https://onnxruntime.ai) | MIT |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT |
| [Qwen3.5](https://huggingface.co/Qwen), also its eyes for pictures | Apache 2.0 |
| [Hy-MT2-1.8B](https://huggingface.co/tencent) by Tencent, the translator, only if you choose it | Apache 2.0 |
| [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224) by Google, in the [ONNX form](https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX) | Apache 2.0 |
| [MiniCPM-V 4.6](https://huggingface.co/openbmb/MiniCPM-V-4.6-gguf) by OpenBMB, only if you choose it | Apache 2.0 |
| [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) by Microsoft, in the small form of Xenova, for the search by meaning, only if you choose it | MIT |
| [ONNX Runtime with DirectML](https://github.com/microsoft/onnxruntime) and DirectML by Microsoft, for reading photos on a graphics card, only if you try the card | MIT; DirectML: [its own terms](https://www.nuget.org/packages/Microsoft.AI.DirectML) |
| [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) by Supertone Inc., the natural voice, only if you choose it. Its use is limited: not for harm, and not to speak as a real person without their consent. `papershelf/voice.py` follows the order of its [package](https://pypi.org/project/supertonic/) (MIT) | [BigScience Open RAIL-M](https://huggingface.co/spaces/bigscience/license) |
| [Pyodide](https://pyodide.org), the closed room | MPL 2.0 |
| [Python](https://www.python.org), inside it | Python Software Foundation licence |
| [NumPy](https://numpy.org), [pandas](https://pandas.pydata.org) and other packages for it | BSD, MIT and others; each package holds its licence |
| [Matplotlib](https://matplotlib.org), for it | Matplotlib licence, based on that of Python |

If you find a part that is missing here, or a wrong licence, please open an issue. It will be corrected.
