#!/usr/bin/env python3
"""Tiny anchored popup menu (tkinter, stdlib only) for status bar modules.

Usage:  popup.py <left_x> <bottom_y>   < entries.json
  The menu's bottom-left corner is placed at (left_x, bottom_y) (it opens
  upward from a bottom bar) and is clamped to the screen.

Entries (JSON list):
  {"value": "row-id",
   "parts": [["text", "#color"|null], ["FE", "#50fa7b", "seg-id"], ...],
   "header": false}
  * A part with a third element is its own click target (e.g. a task name);
    clicking it returns that value instead of the row's.
  * "header": true rows are dim, non-selectable labels (titles, questions).
  * "buttons": true rows are a line of buttons: only parts with a third
    element are clickable and highlighted individually; Left/Right (h/l)
    move between them, past the edges they keep their usual meaning.
  * "fill": true makes the row's last part stretch to the end of the line.

Result (stdout, JSON) when something is chosen, exit 0:
  {"value": "...", "button": 1|3, "x": <screen x>, "y": <screen y>}
Exit 1 when dismissed.

Keys: Up/Down or k/j move, Enter = left click, Right/l/Menu = right click,
Esc / Left / h close (Left/Right first move within a "buttons" row). Clicking outside the menu closes it.
"""
import json
import sys

try:
    import tkinter as tk
except ImportError as e:
    # Exit 2 (not 1): callers treat 1 as "user dismissed", so a missing
    # tkinter must be distinguishable — and logged — as a startup failure.
    print(f"popup: tkinter unavailable ({e}); install python3-tk", file=sys.stderr)
    sys.exit(2)
import tkinter.font as tkfont

BG, FG, SEL_BG, BORDER, DIM = "#222222", "#dddddd", "#285577", "#4c7899", "#888888"
FONT = ("monospace", 10)
ICON_FONT = "JetBrainsMono Nerd Font Mono"  # for Nerd Font glyphs (U+E000-U+F8FF)
PAD_X, PAD_Y = 10, 3


def main():
    left, bottom = int(float(sys.argv[1])), int(float(sys.argv[2]))
    entries = json.load(sys.stdin)
    selectable = [i for i, e in enumerate(entries) if not e.get("header")]
    if not selectable:
        sys.exit(1)

    try:
        root = tk.Tk()
    except tk.TclError as e:
        print(f"popup: cannot open display ({e})", file=sys.stderr)
        sys.exit(2)
    root.withdraw()
    root.overrideredirect(True)  # unmanaged by i3: no tiling, no decorations
    root.configure(bg=BORDER)
    font = tkfont.Font(family=FONT[0], size=FONT[1])
    bold = tkfont.Font(family=FONT[0], size=FONT[1], weight="bold")
    icon = tkfont.Font(family=ICON_FONT, size=FONT[1] + 1)

    def is_icon(text):
        return bool(text) and all("\ue000" <= ch <= "\uf8ff" or ch == " " for ch in text)
    frame = tk.Frame(root, bg=BG)
    frame.pack(padx=1, pady=1)

    rows = {}     # i -> (row, labels)
    buttons = {}  # i -> [(label, value)] for "buttons": true rows
    state = {"sel": selectable[0], "sub": 0, "result": None}

    def paint():
        for i, (row, labels) in rows.items():
            sel = i == state["sel"]
            if i in buttons:
                # Only the selected button is highlighted, not the whole row.
                row.configure(bg=BG)
                for lab in labels:
                    lab.configure(bg=BG)
                if sel:
                    buttons[i][state["sub"]][0].configure(bg=SEL_BG)
                continue
            bg = SEL_BG if sel else BG
            row.configure(bg=bg)
            for lab in labels:
                lab.configure(bg=bg)

    def finish(value, button, x, y):
        state["result"] = {"value": value, "button": button, "x": x, "y": y}
        root.destroy()

    def default_sub(i):
        vals = [v for _l, v in buttons.get(i, [])]
        return vals.index(entries[i]["value"]) if entries[i]["value"] in vals else 0

    def hover(i, sub=None):
        if i != state["sel"]:
            state["sub"] = default_sub(i)
        state["sel"] = i
        if sub is not None:
            state["sub"] = sub
        paint()

    for i, e in enumerate(entries):
        header = e.get("header", False)
        is_buttons = e.get("buttons", False) and not header
        row = tk.Frame(frame, bg=BG, padx=PAD_X, pady=PAD_Y)
        row.pack(fill="x")
        labels, btns = [], []
        for n, part in enumerate(e["parts"]):
            text, color = part[0], part[1]
            seg = part[2] if len(part) > 2 else None
            lab = tk.Label(
                row, text=text, font=icon if is_icon(text) else bold if header else font,
                fg=color or (DIM if header else FG), bg=BG, bd=0, padx=0, pady=0,
                cursor="hand2" if seg else "", anchor="w",
            )
            # "fill": true -> the last part stretches to the end of the row.
            if e.get("fill") and n == len(e["parts"]) - 1:
                lab.pack(side="left", fill="x", expand=True)
            else:
                lab.pack(side="left")
            labels.append(lab)
            if header or (is_buttons and not seg):
                continue  # button-row separators/labels are not click targets
            value = seg or e["value"]
            for b in (1, 3):
                lab.bind(f"<ButtonRelease-{b}>",
                         lambda ev, v=value, b=b: finish(v, b, ev.x_root, ev.y_root))
            if is_buttons:
                k = len(btns)
                btns.append((lab, seg))
                lab.bind("<Enter>", lambda _e, i=i, k=k: hover(i, k), add="+")
        if header:
            continue
        if is_buttons:
            buttons[i] = btns
            for w in [row, *labels]:
                if all(w is not b[0] for b in btns):
                    w.bind("<Enter>", lambda _e, i=i: hover(i), add="+")
        else:
            row.bind("<ButtonRelease-1>", lambda ev, v=e["value"]: finish(v, 1, ev.x_root, ev.y_root))
            row.bind("<ButtonRelease-3>", lambda ev, v=e["value"]: finish(v, 3, ev.x_root, ev.y_root))
            for w in [row, *labels]:
                w.bind("<Enter>", lambda _e, i=i: hover(i), add="+")
        rows[i] = (row, labels)
    state["sub"] = default_sub(state["sel"])
    paint()

    def move(d):
        k = selectable.index(state["sel"])
        state["sel"] = selectable[(k + d) % len(selectable)]
        state["sub"] = default_sub(state["sel"])
        paint()

    def key_pick(button):
        i = state["sel"]
        if i in buttons:
            w, value = buttons[i][state["sub"]]
        else:
            w, value = rows[i][0], entries[i]["value"]
        finish(value, button, w.winfo_rootx() + w.winfo_width(), w.winfo_rooty() + w.winfo_height())

    def nav_left():
        if state["sel"] in buttons and state["sub"] > 0:
            state["sub"] -= 1
            paint()
        else:
            root.destroy()

    def nav_right():
        i = state["sel"]
        if i in buttons and state["sub"] < len(buttons[i]) - 1:
            state["sub"] += 1
            paint()
        else:
            key_pick(3)

    for k in ("<Up>", "<k>"):
        root.bind(k, lambda _e: move(-1))
    for k in ("<Down>", "<j>"):
        root.bind(k, lambda _e: move(1))
    for k in ("<Return>", "<KP_Enter>"):
        root.bind(k, lambda _e: key_pick(1))
    for k in ("<Right>", "<l>"):
        root.bind(k, lambda _e: nav_right())
    root.bind("<Menu>", lambda _e: key_pick(3))
    for k in ("<Left>", "<h>"):
        root.bind(k, lambda _e: nav_left())
    root.bind("<Escape>", lambda _e: root.destroy())

    def outside_click(ev):
        x, y = ev.x_root, ev.y_root
        rx, ry = root.winfo_rootx(), root.winfo_rooty()
        if not (rx <= x < rx + root.winfo_width() and ry <= y < ry + root.winfo_height()):
            root.destroy()

    root.bind_all("<ButtonPress>", outside_click, add="+")

    root.update_idletasks()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    x = max(0, min(left, sw - w))
    y = max(0, min(bottom - h, sh - h))
    root.geometry(f"+{x}+{y}")
    root.deiconify()
    root.lift()
    root.attributes("-topmost", True)

    def grab():
        # Override-redirect windows get no focus from i3; grab input globally
        # so keys work and outside clicks reach us. Retry briefly if busy.
        try:
            root.grab_set_global()
            root.focus_force()
        except tk.TclError:
            root.after(50, grab)

    root.after(10, grab)
    root.after(60000, root.destroy)  # never linger forever
    root.mainloop()

    if state["result"] is None:
        sys.exit(1)
    print(json.dumps(state["result"]))


if __name__ == "__main__":
    main()
