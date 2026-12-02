"""Vectors for src/pyint.c, the arithmetic on integers of any size, recorded from Python's int:

    python3 -I tests/pyint_vectors.py > tests/pyint_vectors.txt

A line is the hex of `OPERATION LEFT RIGHT`, `OK` and the hex of the answer as canonical JSON. `sim` names the last seed of
a claimed number of seeds beyond 64 bits with `subtract`; the Python gate runs out of memory there, so no case of
tests/cases can hold it.
"""

import random
import sys

EDGES = (10, 99, 100, 101, 999, 2 ** 31, 2 ** 63 - 1, 2 ** 63, 2 ** 64 - 1, 2 ** 64)


def numbers(generator):
    found = {0, 1, 2, 9, *EDGES}
    for exponent in (18, 19, 20, 40, 400, 4299):
        found |= {10 ** exponent, 10 ** exponent - 1, 10 ** exponent + 1, 7 * 10 ** exponent}
    found |= {generator.randrange(10 ** generator.randrange(1, 60)) for _ in range(120)}
    return sorted(found)


def vectors():
    generator = random.Random(20261202)
    values = numbers(generator)
    for left in values:
        smaller = [value for value in values if value <= left]
        yield "add %d %d" % (left, generator.choice(values))
        for right in sorted({min(1, left), left, generator.choice(smaller), generator.choice(smaller)}):
            yield "subtract %d %d" % (left, right)
        for multiple in (2, 10, generator.randrange(2, 2 ** 31), 2 ** 31):
            yield "round %d %d" % (left, multiple)
            yield "round %d %d" % (-left, multiple)
        divisor = generator.choice([value for value in values if value > 0])
        yield "divides %d %d" % (left, divisor)
        yield "divides %d %d" % (left * divisor, divisor)


def answer(case):
    operation, left, right = case.split(" ")
    left, right = int(left), int(right)
    if operation == "divides":
        return "true" if left % right == 0 else "false"
    if operation == "round":
        return '"%d"' % (-(-left // right) * right)
    return '"%d"' % (left + right if operation == "add" else left - right)


def main():
    sys.set_int_max_str_digits(0)
    for case in vectors():
        sys.stdout.write("%s OK %s\n" % (case.encode().hex(), (answer(case) + "\n").encode().hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
