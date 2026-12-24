"""Where the space goes. Pure functions over index records; nothing here reads or changes a file."""
import heapq
import os

KIND = {"Photos": "Pictures", "Screenshots": "Pictures"}   # index categories shown as Luma's sections


def parent(path):
    """os.path.dirname for the absolute paths the scan records, several times faster on a large library."""
    i = max(path.rfind("\\"), path.rfind("/"))
    if i < 0:
        return path
    head = path[:i]
    if not head or head.endswith(":") or head in ("\\", "/"):
        return path[:i + 1]                            # a drive root keeps its separator: D:\\
    return head


class Report:
    """Totals per source folder, kind and type, folder sizes for drill-down, and the largest files.

    records is app.files: {fid: [path, category, ext, size, modified, first indexed]}.
    roots are the registered source folders; online maps each to whether it is reachable now."""

    def __init__(self, records, roots, online):
        self.roots = list(roots)
        keys = {os.path.normcase(r): r for r in self.roots}
        direct = {}                                    # folder -> [bytes, files] of files directly inside
        listing = {}                                   # folder -> [(size, fid, path)] of files directly inside
        groups = {}                                    # (category, ext) -> [bytes, files]
        total = count = 0
        sep = os.sep
        for fid, record in records.items():
            path, size = record[0], record[3]
            total += size
            count += 1
            folder = path[:path.rfind(sep)]            # scanned paths always use the native separator
            if folder[-1:] == ":":
                folder += sep                          # a file directly in a drive root
            entry = direct.get(folder)
            if entry is None:
                direct[folder] = [size, 1]
                listing[folder] = [(size, fid, path)]
            else:
                entry[0] += size
                entry[1] += 1
                listing[folder].append((size, fid, path))
            key = (record[1], record[2])
            entry = groups.get(key)
            if entry is None:
                groups[key] = [size, 1]
            else:
                entry[0] += size
                entry[1] += 1
        kinds, types = {}, {}
        for (cat, ext), (size, n) in groups.items():
            for table, key in ((kinds, KIND.get(cat, cat)), (types, ext or "(none)")):
                entry = table.setdefault(key, [0, 0])
                entry[0] += size
                entry[1] += n
        self.total, self.count = total, count
        # Link every folder to its parent up to its source folder, then add totals deepest first, so a folder
        # is complete before it is added to its parent. A folder outside every source stays on its own.
        root_keys = {os.path.normcase(r) for r in self.roots}
        prefixes = [os.path.join(k, "") for k in root_keys]
        parent_of, children = {}, {}
        folders = {f: list(v) for f, v in direct.items()}
        for folder in direct:
            key = os.path.normcase(folder)
            if key in root_keys or not any(key.startswith(p) for p in prefixes):
                continue
            f = folder
            while f not in parent_of and os.path.normcase(f) not in root_keys:
                up = parent(f)
                if up == f:
                    break
                parent_of[f] = up
                children.setdefault(up, []).append(f)
                if up not in folders:
                    folders[up] = [0, 0]
                f = up
        for folder in sorted(parent_of, key=lambda f: f.count(os.sep), reverse=True):
            values, target = folders[folder], folders[parent_of[folder]]
            target[0] += values[0]
            target[1] += values[1]
        self.folders, self.children, self.direct = folders, children, listing
        self.online = dict(online)
        self.kinds = sorted(({"name": k, "bytes": v[0], "files": v[1]} for k, v in kinds.items()),
                            key=lambda e: -e["bytes"])
        self.types = sorted(({"name": k, "bytes": v[0], "files": v[1]} for k, v in types.items()),
                            key=lambda e: -e["bytes"])
        self.largest = heapq.nlargest(50, ((r[3], fid, r[0]) for fid, r in records.items()))

    def root_rows(self):
        rows = []
        for r in self.roots:
            values = self.folders.get(r)
            if values is None:                         # registered with other letter case than scanned
                key = os.path.normcase(r)
                values = next((v for f, v in self.folders.items() if os.path.normcase(f) == key), [0, 0])
            rows.append({"path": r, "bytes": values[0], "files": values[1], "online": self.online.get(r, False)})
        return rows

    def folder(self, path, limit=200):
        """A folder's subfolders and files, largest first, or None when the report does not know it."""
        values = self.folders.get(path)
        if values is None:
            return None
        entries = [{"kind": "folder", "name": os.path.basename(c) or c, "path": c, "fid": "",
                    "bytes": self.folders[c][0], "files": self.folders[c][1]} for c in self.children.get(path, ())]
        entries += [{"kind": "file", "name": os.path.basename(p), "path": p, "fid": fid, "bytes": size, "files": 1}
                    for size, fid, p in self.direct.get(path, ())]
        entries.sort(key=lambda e: -e["bytes"])
        is_root = os.path.normcase(path) in {os.path.normcase(r) for r in self.roots}
        return {"path": path, "bytes": values[0], "files": values[1], "more": max(0, len(entries) - limit),
                "parent": "" if is_root else parent(path), "entries": entries[:limit]}

    def summary(self, history=()):
        return {"bytes": self.total, "files": self.count, "roots": self.root_rows(),
                "kinds": self.kinds, "types": self.types[:12],
                "largest": [{"fid": fid, "name": os.path.basename(p), "path": p, "bytes": size}
                            for size, fid, p in self.largest],
                "history": [{"scanned": s, "files": c, "bytes": b} for s, c, b in history]}
