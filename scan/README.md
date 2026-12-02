# Fact scanners

What the gate's fact scanners share, in C: the one lexer (translation phases 1 and 2, directives, the text rules), the
`buck-out` layout, the product root, label binding, include guards and the names a header declares.

- `tests/scan/probe.py`: single functions (lexing, refusals, header names, macro shapes, labels, paths) against answers
  recorded from the Python gate; `fuzz --gate CHECKOUT` compares any number of fresh ones.
