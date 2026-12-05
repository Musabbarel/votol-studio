"""Built-in self-test: `python main.py --self-test` (or `VotolStudio --self-test`).

Opens the app without a window, connects to the built-in virtual controller, reads all
parameters, writes a change, reads it back and exercises the main tools. It never touches a
real serial port and stores its settings and backups in a temporary folder, so it is safe to run
on any computer. Exit code 0 = all checks passed.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time


def run() -> int:
    tmp = tempfile.mkdtemp(prefix="votol_selftest_")
    # A windowed Windows build has no console; keep a log file as well.
    log = open(os.path.join(tmp, "selftest.log"), "w", encoding="utf-8")

    def say(text):
        log.write(text + "\n")
        log.flush()
        if sys.stdout is not None:
            try:
                print(text, flush=True)
            except Exception:
                pass
    os.environ["VOTOL_DATA_DIR"] = tmp
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PyQt6.QtCore import QSettings
    from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp)
    app = QApplication.instance() or QApplication(sys.argv)

    import main as M
    from backend import protocol as P
    from backend import userdata as U
    from backend.serial_comm import SIMULATOR
    from ui import theme as T
    from ui.logviewer import LogViewerDialog

    app.setStyleSheet(T.QSS)
    M.ChangesDialog.exec = lambda self: QDialog.DialogCode.Accepted
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
    QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)

    results = []

    def check(name, cond):
        results.append(bool(cond))
        say(("PASS  " if cond else "FAIL  ") + name)

    def until(cond, sec=10.0):
        end = time.time() + sec
        while time.time() < end and not cond():
            app.processEvents()
            time.sleep(0.01)
        return cond()

    w = M.MainWindow()
    w.resize(1280, 820)
    w.show()
    check("bundled icons found", os.path.exists(T.CHEVRON)
          and os.path.exists(os.path.join(os.path.dirname(T.CHEVRON), "icon.png")))
    vals = [row.get() for pg in w.param_pages for row in getattr(pg, "rows", {}).values()]
    check("all values start at 0 / unselected", all(v in (0, 0.0, None, False) for v in vals))

    w.cmb_port.setCurrentIndex(w.cmb_port.findData(SIMULATOR))
    w._toggle_connect()
    check("connect to virtual controller and read", until(lambda: w.baseline.loaded_from_device and not w.busy))
    check("phase current read as stored (150 A)", w.p_bat.rows["phase_current"].get() == 150)

    # The virtual controller spins its motor once live data starts; write before that.
    w.p_bat.rows["phase_current"].editor.setValue(320)
    w.p_cur.rows["max_bus_current"].editor.setValue(95)
    check("changes counted", w.dirty == 2)
    w._write()
    check("write finished and verified", until(lambda: not w.busy, 30) and w.dirty == 0)
    q = P.VotolParameters()
    for i in range(7):
        P.unpack_page(q, i + 1, bytes(w.m.simulator_ctrl.eeprom[i]))
    check("controller holds 320 A / 95 A", (q.phase_current, q.max_bus_current) == (320, 95))
    check("backup taken before write", U.latest_backup() is not None)

    check("live data arrives", until(lambda: w.m.link_alive, 6))
    check("dashboard statistics update", until(lambda: w.p_dash.stats.samples > 0, 3))
    w.search.setText("faz")
    check("settings search", len(w._hits) > 0)

    import csv
    path = os.path.join(tmp, "log.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        cw = csv.writer(fh)
        cw.writerow(P.TELEMETRY_CSV_HEADER)
        for i in range(20):
            t = w.m.simulator_ctrl.telemetry()
            cw.writerow([f"12:00:{i // 4:02d}.{(i % 4) * 250:03d}"] + t.as_row())
    check("log viewer opens a recording", len(LogViewerDialog(w, path).log) == 20)
    w.p_dash.open_drive_mode()
    until(lambda: False, 0.6)
    check("drive mode", w.p_dash.drive is not None)
    w.p_dash.drive.close()

    w.m.disconnect()
    w.dirty = 0
    w.close()
    n, total = sum(results), len(results)
    say(f"\n{n}/{total} checks passed (log: {log.name})")
    return 0 if n == total else 1


if __name__ == "__main__":
    sys.exit(run())
