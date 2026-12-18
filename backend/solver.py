import random


def generate_draw(participants, exclusions):
    n = len(participants)
    if n < 2:
        raise ValueError("Need at least 2 participants")

    forbidden = set(exclusions)
    order = participants[:]
    random.shuffle(order)

    start = order[0]
    used = {start}
    path = [start]

    def backtrack(curr):
        if len(path) == n:
            return (curr, start) not in forbidden

        candidates = [p for p in order if p not in used and (curr, p) not in forbidden]
        random.shuffle(candidates)

        for nxt in candidates:
            used.add(nxt)
            path.append(nxt)
            if backtrack(nxt):
                return True
            path.pop()
            used.remove(nxt)
        return False

    if not backtrack(start):
        raise ValueError("No valid Secret Santa draw exists for these rules")

    return {path[i]: path[(i + 1) % n] for i in range(n)}


def repair_dropout(matches, dropped, exclusions):
    if dropped not in matches:
        raise ValueError(f"{dropped} is not in the current draw")

    forbidden = set(exclusions)
    new_matches = dict(matches)

    giver = next(g for g, r in new_matches.items() if r == dropped)
    receiver = new_matches.pop(dropped)

    if giver == receiver:
        raise ValueError("Not enough participants left for a draw")

    if (giver, receiver) not in forbidden:
        new_matches[giver] = receiver
        return new_matches, "stitch", [giver]

    for c, d in list(new_matches.items()):
        if c == giver or d == receiver:
            continue
        if (giver, d) not in forbidden and (c, receiver) not in forbidden:
            new_matches[giver] = d
            new_matches[c] = receiver
            return new_matches, "2-swap", [giver, c]

    raise ValueError("Cannot repair dropout with a 1-link stitch or 2-swap")


if __name__ == "__main__":
    people = ["Alice", "Bob", "Priya", "Karan", "Neha"]
    rules = [("Alice", "Bob"), ("Bob", "Alice")]

    draw = generate_draw(people, rules)
    print("Initial draw:", draw)

    updated, mode, changed = repair_dropout(draw, "Priya", rules)
    print(f"After Priya drops out ({mode}, changed={changed}):", updated)