"""Priority-queued status-bar & overlay NotificationManager (`pylotos.ui.notifications`)."""

import time

_ticks_ms = getattr(time, "ticks_ms", lambda: int(time.monotonic() * 1000))
_ticks_diff = getattr(time, "ticks_diff", lambda a, b: a - b)
_ticks_add = getattr(time, "ticks_add", lambda a, b: a + b)

_LEVEL_PRIORITY = {
    "info": 1,
    "ok": 2,
    "warn": 3,
    "err": 4,
}

_LEVEL_ICON = {
    "info": "bell",
    "ok": "check",
    "warn": "warn",
    "err": "error",
}


class NotificationManager:
    """Bounded priority notification queue for both LCD overlays and Web Dashboards."""

    def __init__(self, max_queue=8, max_history=12):
        self._max_queue = max(2, int(max_queue))
        self._max_history = max(4, int(max_history))
        self._next_id = 1
        self._active = None
        self._queue = []
        self._history = []
        self._unread = 0

    @property
    def unread_count(self):
        return self._unread

    @property
    def pending_count(self):
        return len(self._queue) + (1 if self._active is not None else 0)

    def push(self, message, level="info", duration_ms=2500, icon=None, title="", now_ms=None):
        """Enqueue or immediately display a notification and return its numeric ID."""
        lvl = str(level or "info").lower()
        if lvl not in _LEVEL_PRIORITY:
            lvl = "info"
        now = _ticks_ms() if now_ms is None else int(now_ms)
        dur = max(400, int(duration_ms))
        nid = self._next_id
        self._next_id += 1
        item = {
            "id": nid,
            "message": str(message or ""),
            "title": str(title or ""),
            "level": lvl,
            "priority": _LEVEL_PRIORITY[lvl],
            "icon": str(icon or _LEVEL_ICON.get(lvl, "bell")),
            "duration_ms": dur,
            "created_ms": now,
            "expires_ms": 0,
        }
        self._unread += 1
        self._history.append(
            {
                "id": nid,
                "message": item["message"],
                "title": item["title"],
                "level": lvl,
                "icon": item["icon"],
            }
        )
        while len(self._history) > self._max_history:
            self._history.pop(0)

        if self._active is None:
            item["expires_ms"] = _ticks_add(now, dur)
            self._active = item
        elif item["priority"] > self._active["priority"]:
            self._queue.insert(0, self._active)
            item["expires_ms"] = _ticks_add(now, dur)
            self._active = item
        else:
            self._queue.append(item)
            self._queue.sort(key=lambda x: (-x["priority"], x["id"]))
            while len(self._queue) > self._max_queue:
                self._queue.pop()
        return nid

    def active(self, now_ms=None):
        """Return currently visible notification dict or None (advancing expired entries)."""
        self.tick(now_ms=now_ms)
        return self._active

    def tick(self, now_ms=None):
        """Advance expiry timers and promote queued notifications; returns True if changed."""
        now = _ticks_ms() if now_ms is None else int(now_ms)
        if self._active is None:
            if not self._queue:
                return False
            nxt = self._queue.pop(0)
            nxt["expires_ms"] = _ticks_add(now, nxt["duration_ms"])
            self._active = nxt
            return True
        if _ticks_diff(self._active["expires_ms"], now) <= 0:
            if self._queue:
                nxt = self._queue.pop(0)
                nxt["expires_ms"] = _ticks_add(now, nxt["duration_ms"])
                self._active = nxt
            else:
                self._active = None
            return True
        return False

    def dismiss(self, nid=None, now_ms=None):
        """Dismiss the active notification (or a specific ID) and promote the next one."""
        now = _ticks_ms() if now_ms is None else int(now_ms)
        if nid is None or (self._active is not None and self._active["id"] == nid):
            if self._active is None:
                return False
            if self._queue:
                nxt = self._queue.pop(0)
                nxt["expires_ms"] = _ticks_add(now, nxt["duration_ms"])
                self._active = nxt
            else:
                self._active = None
            return True
        for i, it in enumerate(self._queue):
            if it["id"] == nid:
                self._queue.pop(i)
                return True
        return False

    def mark_read(self):
        self._unread = 0

    def clear(self):
        self._active = None
        self._queue = []
        self._unread = 0

    def history(self, limit=8):
        if limit <= 0:
            return []
        return list(self._history[-int(limit) :])

    def to_web_dict(self, now_ms=None):
        """Return JSON-serializable state for Core 0 Web Dashboard & `pylotos-sim`."""
        cur = self.active(now_ms=now_ms)
        return {
            "active": (
                {
                    "id": cur["id"],
                    "title": cur["title"],
                    "message": cur["message"],
                    "level": cur["level"],
                    "icon": cur["icon"],
                }
                if cur is not None
                else None
            ),
            "unread": self._unread,
            "queued": len(self._queue),
            "history": self.history(6),
        }
