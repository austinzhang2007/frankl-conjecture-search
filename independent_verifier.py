#!/usr/bin/env python3
"""Second, intentionally separate integer/bitset certificate checker."""

import argparse


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("certificate")
    parser.add_argument("--universe-size", type=int, default=13)
    parser.add_argument("--expected-size", type=int, default=51)
    parser.add_argument("--max-frequency", type=int, default=25)
    args = parser.parse_args()

    listed = []
    try:
        with open(args.certificate, "r", encoding="utf-8") as handle:
            for number, raw in enumerate(handle, 1):
                word = raw.partition("#")[0].strip()
                if not word:
                    continue
                if len(word) != args.universe_size:
                    raise ValueError(f"line {number}: wrong bit width")
                value = 0
                for character in word:
                    if character != "0" and character != "1":
                        raise ValueError(f"line {number}: non-binary character")
                    value = value * 2 + (character == "1")
                listed.append(int(value))
    except (OSError, ValueError) as error:
        print(f"INVALID: {error}")
        return 1

    good = True
    if len(listed) != args.expected_size:
        print("INVALID: wrong family size")
        good = False

    membership = {}
    for value in listed:
        if value in membership:
            print(f"INVALID: duplicate bitset {value}")
            good = False
        membership[value] = True

    counts = [0] * args.universe_size
    for value in membership:
        for bit in range(args.universe_size):
            if value & (1 << bit):
                counts[bit] += 1
    if counts and max(counts) > args.max_frequency:
        print("INVALID: frequency limit exceeded")
        good = False

    values = list(membership)
    closure_error = None
    for left in values:
        for right in values:
            joined = left | right
            if joined not in membership:
                closure_error = (left, right, joined)
                break
        if closure_error is not None:
            break
    if closure_error is not None:
        print(
            "INVALID: missing union "
            + " ".join(str(value) for value in closure_error)
        )
        good = False

    if good:
        print("VALID")
        print("frequencies=" + ",".join(str(count) for count in counts))
        print(f"delta={2 * max(counts, default=0) - len(membership)}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
