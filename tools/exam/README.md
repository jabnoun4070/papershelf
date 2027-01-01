# The exam of the program

The tests in `tests/` say whether something broke. The exam says how good it is, on papers that nobody had in mind when the rules were written. Run it before and after a change to a reader, a search or a rule, and write the numbers into `LIMITS.md`.

```
export EXAM=/tmp/exam && mkdir -p $EXAM/src $EXAM/out $EXAM/shots
git clone --depth 1 https://github.com/docling-project/docling $EXAM/src/dl      # papers with their right answers
git clone --depth 1 https://github.com/py-pdf/sample-files $EXAM/src/pypdf
```
Sort the files into `$EXAM/corpus/{pdf,office,mail,image,web,other}`, then `python -m papershelf build $EXAM/corpus -o $EXAM/lib`, then any script here. Nothing of these papers is kept in this repository, and no paper of a reader is ever used.
