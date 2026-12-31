"""The layouts that are open at the same time, each with its own editor (editor.py).

Bridge.kt talks to Documents. What is not defined here goes to the editor being shown.
"""
import json
import os

from editor import Editor

# Each one keeps a view and the layout in memory
MAX_DOCUMENTS = 10
DEFAULT_NAME = "layout.gds"

# What the user has chosen for the tools goes along from one layout to the other
SHARED_CONFIG = ("background-color", "edit-grid", "edit-connect-angle-mode", "edit-move-angle-mode", "edit-path-width",
                 "edit-text-string", "edit-inst-angle", "edit-inst-mirror")


class Document:
    def __init__(self, number, name, editor):
        self.id = number
        self.name = name
        self.editor = editor
        self.empty = False  # made by new, not opened from a file

    @property
    def changed(self):
        return self.editor.changes != self.editor.saved

    @property
    def unused(self):
        return self.empty and self.editor.changes == 0 and not self.changed


class Documents:
    def __init__(self):
        self.all = []
        self.current = None
        self.next = 1
        self.folder = self.old_session = None
        self.kept = {}  # number: name and changes, as in the files of the session
        self.kept_current = None
        self.new()

    @property
    def editor(self):
        return self.current.editor

    def __getattr__(self, name):
        if name.startswith("_") or name == "current":
            raise AttributeError(name)
        return getattr(self.current.editor, name)

    # -- Which one is shown

    def _find(self, number):
        for document in self.all:
            if document.id == number:
                return document
        raise ValueError("This layout is not open any more")

    def _add(self, name, prepare=None, number=None):
        """If prepare fails, everything stays as it was."""
        if len(self.all) >= MAX_DOCUMENTS and not (prepare and self.current.unused):
            raise ValueError(f"No more than {MAX_DOCUMENTS} layouts can be open: close one first")
        editor = Editor()
        try:
            if self.current is not None:
                editor.resize(*self.editor.size)
            if prepare is not None:
                prepare(editor)
            else:
                editor.fit()
        except BaseException:
            editor.close()
            raise
        document = Document(number or self.next, name, editor)
        editor.others = lambda: [(d.id, d.name, d.editor) for d in self.all if d.editor is not editor]
        self.next = max(self.next, document.id + 1)
        before = self.current
        self.all.append(document)
        self._show(document)
        # The empty layout that the app starts with has no use any more
        if prepare is not None and before is not None and before.unused:
            self._remove(before)
        return document

    def _show(self, document):
        old, self.current = self.current, document
        if old is None or old is document:
            return
        before, editor = old.editor, document.editor
        if before.mode != "select" or before.points or before.drag or before.cutting is not None:
            before.set_mode("select")
        for key in SHARED_CONFIG:
            editor.view.set_config(key, before.view.get_config(key))
        editor.clipboard, editor.script, editor.stack = before.clipboard, before.script, before.stack
        if editor.drc.rules != before.drc.rules:
            editor.drc.set_rules(list(before.drc.rules))
        if editor.size != before.size:
            editor.resize(*before.size)
        editor.sent = {}

    def _remove(self, document):
        self.all.remove(document)
        document.editor.close()

    def shown(self):
        return self.current.id

    def show(self, number):
        self._show(self._find(number))

    def close(self, number):
        """Also if it has changes: the app asks before."""
        document = self._find(number)
        if len(self.all) == 1:
            if document.unused:
                return
            # Not by new, which refuses when there are too many
            self.all.remove(document)
            try:
                self.new()
            except BaseException:
                self.all.append(document)
                raise
            document.editor.close()
            return
        if document is self.current:
            position = self.all.index(document)
            self._show(self.all[position - 1 if position else 1])
        self._remove(document)

    # -- Files

    def new(self):
        names = {d.name for d in self.all}
        name, count = DEFAULT_NAME, 1
        while name in names:
            count += 1
            name = f"layout-{count}.gds"
        self._add(name).empty = True

    def open(self, path, options_json="{}", name=DEFAULT_NAME):
        self._add(name, lambda editor: editor.open(path, options_json))

    def save_document(self, path, number):
        """0: the one being shown, for when Android has closed the app while the user chose the file."""
        self._find(number or self.current.id).editor.save(path)

    def document_saved(self, number, name):
        document = self._find(number or self.current.id)
        document.editor.mark_saved()
        document.name, document.empty = name, False

    def state(self):
        state = json.loads(self.editor.state())
        state["documents"] = [{"id": d.id, "name": d.name, "changed": d.changed} for d in self.all]
        state["document"] = self.current.id
        state["unkept"] = self._to_keep() != (self.kept, self.kept_current)
        return json.dumps(state)

    # -- Session: the layouts with changes come back if Android closes the app

    def _to_keep(self):
        documents = {d.id: (d.name, d.editor.changes) for d in self.all if d.changed}
        return documents, self.current.id if self.current.id in documents else None

    def restore(self, folder, old_file, old_name):
        """old_file: up to version 0.11, the only layout of the session."""
        self.folder, self.old_session = folder, old_file
        os.makedirs(folder, exist_ok=True)
        try:
            with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
                index = json.load(f)
            items = [(int(i["id"]), str(i["name"])) for i in index["documents"]]
            shown = index["current"]
        except (OSError, ValueError, KeyError, TypeError):
            items, shown = [], None
        # So that a file that cannot be read is not replaced by another layout
        self.next = max([self.next] + [number + 1 for number, _ in items])
        for number, name in items:
            path = self._session_file(number)
            if number in {d.id for d in self.all}:
                self._find(number).id, self.next = self.next, self.next + 1
            if self._recover(path, name, number):
                self.kept[number] = (name, 0)
        if os.path.exists(old_file):
            self._recover(old_file, old_name)
        for document in self.all:
            if document.id == shown:
                self._show(document)
                self.kept_current = shown

    def _recover(self, path, name, number=None):
        def prepare(editor):
            editor.open(path)
            editor.mark_changed()
        try:
            self._add(name, prepare, number)
            return True
        except Exception:
            return False  # incomplete file

    def _session_file(self, number):
        return os.path.join(self.folder, f"{number}.oas")

    def keep(self):
        """Writes what has changed since the last time."""
        documents, shown = self._to_keep()
        for number, (_, changes) in documents.items():
            if number not in self.kept or self.kept[number][1] != changes:
                temporary = os.path.join(self.folder, "new.oas")
                self._find(number).editor.save(temporary)
                os.replace(temporary, self._session_file(number))
        temporary = os.path.join(self.folder, "index.new")
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump({"current": shown, "documents": [{"id": n, "name": name} for n, (name, _) in documents.items()]}, f)
        os.replace(temporary, os.path.join(self.folder, "index.json"))
        for number in self.kept:
            if number not in documents and os.path.exists(self._session_file(number)):
                os.remove(self._session_file(number))
        if self.old_session and os.path.exists(self.old_session):
            os.remove(self.old_session)
        self.kept, self.kept_current = documents, shown
