"""Look-alikes: the same picture saved twice, a scan and its improved version, two shots a moment apart. All are kept."""
from concurrent.futures import ThreadPoolExecutor

from kinfolio.core.jobs import quiet
from kinfolio.core.later import np

ALIKE = 12  # of 128 bits may differ
BLOCK = 128  # rows compared at a time: about 200 MB with 100,000 pictures


def compare(a, job=None) -> int:
    """Compare the pictures that weren't compared yet with all the others. Returns how many pairs were found."""
    job = job or quiet()
    rows = a.db.execute("SELECT i.item, i.look, c.item IS NULL FROM items i LEFT JOIN compared c ON c.item=i.item WHERE i.look IS NOT NULL ORDER BY i.item").fetchall()
    fresh = np.array([bool(r[2]) for r in rows], dtype=bool)
    if not fresh.any():
        return 0
    items = np.array([r[0] for r in rows], dtype=np.int64)
    looks = np.frombuffer(bytes.fromhex("".join(r[1] for r in rows)), dtype=np.uint64).reshape(-1, 2)
    new, found = np.flatnonzero(fresh), 0
    job.say("Comparing pictures", 0, len(new))

    def near(start: int):
        """Half of the bits first: few pictures pass that, and only those are compared completely."""
        block = new[start:start + BLOCK]
        rows, columns = np.divmod(np.flatnonzero(np.bitwise_count(looks[block, None, 0] ^ looks[None, :, 0]) <= ALIKE), len(looks))
        distance = np.bitwise_count(looks[block[rows]] ^ looks[columns]).sum(axis=1)
        good = (distance <= ALIKE) & (block[rows] != columns)
        return block, items[block[rows[good]]], items[columns[good]], distance[good]

    with ThreadPoolExecutor(4) as pool:
        for first in range(0, len(new), BLOCK * 16):
            job.check()
            for block, x, y, distance in pool.map(near, range(first, min(first + BLOCK * 16, len(new)), BLOCK)):
                pairs = {(min(p, q), max(p, q), d) for p, q, d in zip(x.tolist(), y.tolist(), distance.tolist())}
                with a.index.write() as db:
                    db.executemany("INSERT OR REPLACE INTO alike VALUES(?,?,?)", pairs)
                    db.executemany("INSERT OR IGNORE INTO compared VALUES(?)", [(i,) for i in items[block].tolist()])
                found += len(pairs)
                job.step(len(block))
    return found


def join_up(pairs) -> list[list]:
    """Pairs that share a member become one group. The largest group comes first."""
    parent: dict = {}

    def root(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for x, y in pairs:
        parent[root(x)] = root(y)
    found: dict = {}
    for x in parent:
        found.setdefault(root(x), []).append(x)
    return sorted((sorted(g) for g in found.values()), key=lambda g: (-len(g), g[0]))


def groups(a) -> list[list[str]]:
    """Every group of look-alikes, as lists of item IDs. Call compare() first after an import."""
    sha = dict(a.db.execute("SELECT item, sha FROM items WHERE item IN (SELECT a FROM alike UNION SELECT b FROM alike)"))
    pairs = [(sha[x], sha[y]) for x, y in a.db.execute("SELECT a, b FROM alike") if x in sha and y in sha]
    return join_up(pairs)


def of(a, sha: str) -> list[dict]:
    """The look-alikes of one item: [{sha, name, alike}], the closest first. alike is 1.0 for the same picture."""
    rows = a.db.execute("""SELECT o.sha, o.name, p.distance FROM items i JOIN alike p ON i.item IN (p.a, p.b)
                           JOIN items o ON o.item = CASE WHEN p.a=i.item THEN p.b ELSE p.a END WHERE i.sha=? ORDER BY p.distance""", (sha,))
    return [{"sha": s, "name": n, "alike": round(1 - d / 128, 3)} for s, n, d in rows]
