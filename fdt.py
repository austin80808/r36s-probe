"""Tiny flattened-device-tree (.dtb) reader/writer. Standard library only."""
import struct


class Node:
    def __init__(self, name):
        self.name, self.props, self.children = name, {}, []

    def child(self, name):
        for c in self.children:
            if c.name == name or c.name.split("@")[0] == name:
                return c
        return None

    def add(self, name, **props):
        n = Node(name)
        self.children.append(n)
        for k, v in props.items():
            n.set(k, v)
        return n

    def set(self, key, value):
        """str -> string, int/list -> 32-bit cells, bytes -> raw, True -> empty flag."""
        if value is True:
            value = b""
        elif isinstance(value, str):
            value = value.encode() + b"\0"
        elif isinstance(value, int):
            value = struct.pack(">I", value)
        elif isinstance(value, (list, tuple)):
            value = struct.pack(">%dI" % len(value), *value)
        self.props[key] = value

    def cells(self, key):
        v = self.props.get(key, b"")
        return list(struct.unpack(">%dI" % (len(v) // 4), v[: len(v) // 4 * 4]))

    def text(self, key):
        return self.props.get(key, b"").rstrip(b"\0").decode("latin1")

    def walk(self, parents=()):
        yield self, parents
        for c in self.children:
            yield from c.walk(parents + (self,))


class Tree:
    def __init__(self, data):
        h = struct.unpack(">10I", data[:40])
        if h[0] != 0xD00DFEED:
            raise ValueError("not a .dtb file")
        self.cpu, rsv, strs, p = h[7], h[4], h[3], h[2]
        end = rsv
        while data[end:end + 16] != b"\0" * 16:
            end += 16
        self.reserve = data[rsv:end + 16]
        stack, self.root = [], None
        while True:
            tag, = struct.unpack(">I", data[p:p + 4])
            p += 4
            if tag == 1:
                e = data.index(b"\0", p)
                n = Node(data[p:e].decode())
                p = (e + 4) & ~3
                if stack:
                    stack[-1].children.append(n)
                else:
                    self.root = n
                stack.append(n)
            elif tag == 2:
                stack.pop()
            elif tag == 3:
                size, off = struct.unpack(">2I", data[p:p + 8])
                p += 8
                e = data.index(b"\0", strs + off)
                stack[-1].props[data[strs + off:e].decode()] = data[p:p + size]
                p = (p + size + 3) & ~3
            elif tag == 9:
                break

    def bytes(self):
        strings, offs, out = bytearray(), {}, bytearray()

        def emit(n):
            out.extend(struct.pack(">I", 1) + n.name.encode() + b"\0")
            out.extend(b"\0" * (-len(out) % 4))
            for k, v in n.props.items():
                if k not in offs:
                    offs[k] = len(strings)
                    strings.extend(k.encode() + b"\0")
                out.extend(struct.pack(">3I", 3, len(v), offs[k]) + v)
                out.extend(b"\0" * (-len(out) % 4))
            for c in n.children:
                emit(c)
            out.extend(struct.pack(">I", 2))

        emit(self.root)
        out.extend(struct.pack(">I", 9))
        s_off = 40 + len(self.reserve)
        t_off = s_off + len(out)
        total = t_off + len(strings)
        head = struct.pack(">10I", 0xD00DFEED, total, s_off, t_off, 40, 17, 16,
                           self.cpu, len(strings), len(out))
        return head + self.reserve + bytes(out) + bytes(strings)
