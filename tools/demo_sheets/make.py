"""Writes the sample exercise sheets of the public demo. They were invented for it: no course or exam uses them.

python tools/demo_sheets/make.py FOLDER      (needs LaTeX)
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HEAD = r"""\documentclass[11pt]{article}\usepackage[T1]{fontenc}\usepackage[utf8]{inputenc}\usepackage{lmodern,amsmath,booktabs,listings,enumitem}
\usepackage[a4paper,margin=2.2cm]{geometry}\setlength{\parindent}{0pt}\setlength{\parskip}{4pt}\pdfinfoomitdate=1\pdftrailerid{}
\lstset{basicstyle=\ttfamily\small,columns=fullflexible,keepspaces=true,frame=single,showstringspaces=false}
\newcommand{\ex}[3]{\medskip\textbf{\large Exercise #1: #2}\hfill\textbf{(#3 points)}\par}
\begin{document}
Papershelf demo \hfill Sample sheet\par\hrule\medskip\begin{center}{\Large\textbf{TITLE}}\par\smallskip SUB\end{center}
"""

SHEETS = {
"Databases exam A": ("Databases Exam: The Town Library", "1 h 30, documents not allowed", r"""
\ex{1}{Reading a relational schema}{5}
A town library stores its data in three tables. The primary keys are underlined.

\texttt{member(\underline{member\_id}, name, town)}\\ \texttt{book(\underline{book\_id}, title, author, year)}\\ \texttt{loan(\underline{member\_id, book\_id, loan\_date}, return\_date)}
\begin{enumerate}[nosep]\item Which columns are foreign keys, and which tables do they point to?\item Can one member borrow the same book twice? Explain with the primary key of \texttt{loan}.\item Draw the entity-relationship diagram.\end{enumerate}
\ex{2}{Queries on the loans}{8}
Write each query in SQL, using the tables \texttt{member}, \texttt{book} and \texttt{loan}.
\begin{enumerate}[nosep]\item The titles published after 2015, in alphabetical order.\item The names of the members who have a book that was not returned.\item The number of loans of each book, including the books that were never borrowed.\item The members who borrowed more than ten books in 2025.\end{enumerate}
\ex{3}{An index on the return date}{7}
The query below is run every morning and takes four seconds on 900,000 loans.
\begin{lstlisting}[language=SQL]
SELECT member_id, book_id FROM loan
WHERE return_date IS NULL AND loan_date < '2025-11-01';
\end{lstlisting}
\begin{enumerate}[nosep]\item Which index would you create? Write the command.\item Explain what the index changes in the way the rows are found.\item Give one operation that becomes slower because of this index.\end{enumerate}
"""),
"Databases exam B": ("Databases Exam: The Bicycle Shop", "1 h 30, documents not allowed", r"""
\ex{1}{Reading a relational schema}{5}
A bicycle shop stores its data in three tables. The primary keys are underlined.

\texttt{client(\underline{client\_id}, name, town)}\\ \texttt{bike(\underline{bike\_id}, model, brand, year)}\\ \texttt{rental(\underline{client\_id, bike\_id, start\_date}, end\_date)}
\begin{enumerate}[nosep]\item Which columns are foreign keys, and which tables do they point to?\item Can one client rent the same bike twice? Explain with the primary key of \texttt{rental}.\item Draw the entity-relationship diagram.\end{enumerate}
\ex{2}{Queries on the rentals}{8}
Write each query in SQL, using the tables \texttt{client}, \texttt{bike} and \texttt{rental}.
\begin{enumerate}[nosep]\item The models made after 2020, in alphabetical order.\item The names of the clients who have a bike that was not returned.\item The number of rentals of each bike, including the bikes that were never rented.\item The clients who rented more than five bikes in 2025.\end{enumerate}
\ex{3}{Two clients, one bicycle}{7}
Two employees rent the last bicycle at the same second, each from a different computer.
\begin{enumerate}[nosep]\item Describe step by step how both rentals can be accepted.\item Write a transaction that prevents it.\item What does the second employee see, and what should the program do then?\end{enumerate}
"""),
"Algorithms worksheet": ("Algorithms Worksheet: Searching and Sorting", "Python, two hours", r"""
\ex{1}{Binary search}{6}
The function below should return the position of \texttt{x} in the sorted list \texttt{a}, or $-1$.
\begin{lstlisting}[language=Python]
def find(a, x):
    low, high = 0, len(a)
    while low < high:
        mid = (low + high) // 2
        if a[mid] < x:
            low = mid
        else:
            high = mid
    return low if low < len(a) and a[low] == x else -1
\end{lstlisting}
\begin{enumerate}[nosep]\item Give a list and a value for which the program never stops.\item Correct the function by changing one line.\item How many turns does the loop need for a list of $n$ values?\end{enumerate}
\ex{2}{Counting inversions}{8}
An inversion is a pair of positions $i<j$ with $a_i>a_j$.
\begin{enumerate}[nosep]\item List the inversions of $(3, 1, 4, 2)$.\item Write a simple function that counts them, and give its cost.\item Change merge sort so that it also counts them in $O(n\log n)$ steps.\end{enumerate}
\ex{3}{Choosing a sort}{6}
For each case, choose a sorting method and give your reason in one sentence.
\begin{center}\begin{tabular}{lll}\toprule Case & Size & Property\\\midrule A & 20 values & already almost sorted\\B & 1,000,000 values & integers from 0 to 100\\C & 50,000 records & equal keys must keep their order\\\bottomrule\end{tabular}\end{center}
"""),
}


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, (title, sub, body) in SHEETS.items():
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "s.tex").write_text(HEAD.replace("TITLE", title).replace("SUB", sub) + body + "\\end{document}", encoding="utf-8")
            subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "s.tex"], cwd=d, check=True, stdout=subprocess.DEVNULL)
            (folder / f"{name}.pdf").write_bytes((Path(d) / "s.pdf").read_bytes())


if __name__ == "__main__":
    main(sys.argv[1])
