"""Reactive observable state container (`pylotos.ui.state`)."""


class Binding:
    """Two-way reactive reference to a key inside a `State` store."""

    def __init__(self, state, key, fmt=None):
        self.state = state
        self.key = str(key)
        self.fmt = fmt

    def get(self):
        val = self.state.get(self.key)
        return self.fmt(val) if callable(self.fmt) else val

    def raw(self):
        return self.state.get(self.key)

    def set(self, value):
        self.state.set(self.key, value)


class State:
    """Lightweight dictionary + attribute reactive store with revision tracking."""

    def __init__(self, **initial):
        d = self.__dict__
        d["_data"] = dict(initial)
        d["_rev"] = 1
        d["_listeners"] = []

    @property
    def rev(self):
        return self._rev

    def subscribe(self, fn):
        if callable(fn) and fn not in self._listeners:
            self._listeners.append(fn)

    def unsubscribe(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _notify(self, key, value):
        self.__dict__["_rev"] = self._rev + 1
        for fn in list(self._listeners):
            try:
                fn(key, value)
            except Exception:
                pass

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        key = str(key)
        prev = self._data.get(key, None)
        changed = (key not in self._data) or (prev != value) or isinstance(value, (list, dict))
        self._data[key] = value
        if changed:
            self._notify(key, value)
        return value

    def update(self, mapping=None, **kwargs):
        if isinstance(mapping, dict):
            for k, v in mapping.items():
                self._data[str(k)] = v
        for k, v in kwargs.items():
            self._data[str(k)] = v
        self._notify("*", None)

    def bind(self, key, fmt=None):
        """Return a two-way `Binding` for `key` to attach to any `pylotos.ui` widget."""
        return Binding(self, key, fmt=fmt)

    def as_dict(self):
        return dict(self._data)

    def __getitem__(self, key):
        return self._data[key]

    def __setitem__(self, key, value):
        self.set(key, value)

    def __contains__(self, key):
        return key in self._data

    def __getattr__(self, key):
        if key.startswith("_"):
            raise AttributeError(key)
        data = self._data
        if key in data:
            return data[key]
        raise AttributeError(key)

    def __setattr__(self, key, value):
        if key.startswith("_"):
            self.__dict__[key] = value
        else:
            self.set(key, value)
