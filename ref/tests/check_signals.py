"""PySide2 (Maya 2024): a Signal named like one of the widget's own Qt methods hides that method,
and calling it raises TypeError. PySide6 lets it through, so home testing never showed it."""
import ast, glob, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def shadowed(folder):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from ref_tool.qt import QtCore, QtGui, QtWidgets
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "*.py"))):
        for c in ast.walk(ast.parse(open(p, encoding="utf-8").read())):
            if not isinstance(c, ast.ClassDef):
                continue
            base = None
            for b in c.bases:
                if isinstance(b, ast.Attribute):
                    base = getattr(QtWidgets, b.attr, None) or getattr(QtCore, b.attr, None)
            if base is None:
                continue
            for n in c.body:
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and "Signal" in ast.dump(n.value.func):
                    for t in n.targets:
                        if hasattr(base, t.id):
                            out.append("%s: %s.%s" % (os.path.basename(p), c.name, t.id))
    return out


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(HERE))
    print("\n".join(shadowed(os.path.join(os.path.dirname(HERE), "ref_tool"))) or "none")
