import sys
import random
import numpy as np
from math import sqrt
import os
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QLineEdit, QPushButton, QDoubleSpinBox,
    QSpinBox, QFrame, QSizePolicy, QInputDialog, QFileDialog
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont

import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


def himmelblau(x, y):
    return (x**2 + y - 11)**2 + (x + y**2 - 7)**2

FUNCTIONS = {"Химмельблау": himmelblau}

HIMMELBLAU_MINS = [[3.0, 2.0], [-2.805118, 3.131312],
                   [-3.779310, -3.283186], [3.584428, -1.848126]]


# Particle
class Unit:
    def __init__(self, start, end, currentVelocityRatio,
                 localVelocityRatio, globalVelocityRatio, function, mode):
        self.start = start
        self.end = end
        self.currentVelocityRatio = currentVelocityRatio
        self.localVelocityRatio = localVelocityRatio
        self.globalVelocityRatio = globalVelocityRatio
        self.function = function
        self.mode = mode
        self.localBestPos = self._first_pos()
        self.localBestScore = self.function(*self.localBestPos)
        self.currentPos = self.localBestPos[:]
        self.score = self.localBestScore
        self.globalBestPos = []
        self.velocity = self._first_velocity()

    def _first_velocity(self):
        span = self.end - self.start
        return [random.uniform(-span, span), random.uniform(-span, span)]

    def _first_pos(self):
        return [random.uniform(self.start, self.end),
                random.uniform(self.start, self.end)]

    def nextIteration(self):
        r1, r2 = random.random(), random.random()
        randomLocal  = [r1, r1]
        randomGlobal = [r2, r2]

        velocityRatio = self.localVelocityRatio + self.globalVelocityRatio
        commonVelocityRatio = 1
        if self.mode:
            commonVelocityRatio = 2 / abs(
                2 - velocityRatio - sqrt(velocityRatio**2 - 4 * velocityRatio))

        multLocal  = [x * commonVelocityRatio * self.localVelocityRatio  for x in randomLocal]
        multGlobal = [x * commonVelocityRatio * self.globalVelocityRatio for x in randomGlobal]

        dLocal  = [self.localBestPos[i]  - self.currentPos[i] for i in range(2)]
        dGlobal = [self.globalBestPos[i] - self.currentPos[i] for i in range(2)]

        v1 = [c * commonVelocityRatio          for c in self.velocity]
        v2 = [multLocal[i]  * dLocal[i]        for i in range(2)]
        v3 = [multGlobal[i] * dGlobal[i]       for i in range(2)]
        self.velocity = [v1[i] + v2[i] + v3[i] for i in range(2)]

        if not self.mode:
            max_v = (self.end - self.start) * 0.5
            self.velocity = [max(-max_v, min(v, max_v)) for v in self.velocity]

        self.currentPos = [self.currentPos[i] + self.velocity[i] for i in range(2)]
        if not self.mode:
            self.currentPos = [max(self.start, min(self.end, c)) for c in self.currentPos]
        newScore = self.function(*self.currentPos)
        if newScore < self.localBestScore:
            self.localBestPos   = self.currentPos[:]
            self.localBestScore = newScore
        return newScore


# Workflow
class SwarmWorker(QThread):
    iteration_done = pyqtSignal(list, float, float)   # positions, bestScore, meanScore
    finished       = pyqtSignal()

    def __init__(self, state, n_iter):
        super().__init__()
        self.state  = state   # {'swarm': [...], 'globalBestPos': [], 'globalBestScore': float, 'iter': int}
        self.n_iter = n_iter
        self._stop  = False

    def run(self):
        state = self.state
        for _ in range(self.n_iter):
            if self._stop:
                break
            for unit in state['swarm']:
                unit.globalBestPos = state['globalBestPos']
                score = unit.nextIteration()
                if score < state['globalBestScore']:
                    state['globalBestScore'] = score
                    state['globalBestPos']   = unit.localBestPos[:]

            positions  = [u.currentPos[:] for u in state['swarm']]
            scores     = [u.function(*u.currentPos) for u in state['swarm']]
            mean_score = sum(scores) / len(scores)
            state['iter'] += 1

            self.iteration_done.emit(positions, state['globalBestScore'], mean_score)

        self.finished.emit()

    def stop(self):
        self._stop = True

class ResearchWorker(QThread):
    progress = pyqtSignal(int, int)
    run_done = pyqtSignal(int, float, float, list)
    finished = pyqtSignal()

    def __init__(self, params, n_runs, threshold, max_iter):
        super().__init__()
        self.params    = params
        self.n_runs    = n_runs
        self.threshold = threshold
        self.max_iter  = max_iter
        self._stop     = False

    def run(self):
        for run_idx in range(1, self.n_runs + 1):
            if self._stop:
                break
            self.progress.emit(run_idx, self.n_runs)

            p = self.params
            random.seed()

            swarm = [Unit(p['start'], p['end'],
                          p['cur_r'], p['loc_r'], p['glob_r'],
                          p['func'],  p['mode'])
                     for _ in range(p['n_particles'])]

            globalBestScore = float('inf')
            globalBestPos   = []
            for unit in swarm:
                if unit.localBestScore < globalBestScore:
                    globalBestScore = unit.localBestScore
                    globalBestPos   = unit.localBestPos[:]

            converge_iter = -1
            best_val      = globalBestScore

            for _ in range(self.max_iter):
                if self._stop:
                    break
                for unit in swarm:
                    unit.globalBestPos = globalBestPos
                    score = unit.nextIteration()
                    if score < globalBestScore:
                        globalBestScore = score
                        globalBestPos   = unit.localBestPos[:]

                best_val = globalBestScore
                if converge_iter == -1 and best_val <= self.threshold:
                    converge_iter = _ + 1

            self.run_done.emit(run_idx, best_val, float(converge_iter), globalBestPos)

        self.finished.emit()

    def stop(self):
        self._stop = True


# Main Window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Роевой алгоритм (PSO)")
        self.resize(1200, 700)

        self.state  = None
        self.worker = None

        self.research_worker     = None
        self.research_results    = []
        self._research_threshold = 0.001

        self.best_history  = []
        self.mean_history  = []

        self._build_ui()
        self._init_grid_data()

    # UI
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setSpacing(12)
        root.setContentsMargins(12, 12, 12, 12)

        # Left Panel
        left = QWidget()
        left.setFixedWidth(280)
        lv = QVBoxLayout(left)
        lv.setSpacing(6)
        lv.setContentsMargins(0, 0, 0, 0)

        def bold(text):
            lbl = QLabel(text)
            lbl.setFont(QFont("Arial", 10, QFont.Bold))
            return lbl

        def row(label_text, widget):
            w = QWidget()
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            lbl = QLabel(label_text)
            lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            h.addWidget(lbl, 1)
            h.addWidget(widget, 1)
            return w

        # Parameters
        lv.addWidget(bold("Параметры"))

        self.cb_algorithm = QComboBox()
        self.cb_algorithm.addItems(["Базовый", "Коэффициент сжатия"])
        lv.addWidget(row("Алгоритм:", self.cb_algorithm))

        self.cb_function = QComboBox()
        self.cb_function.addItems(list(FUNCTIONS.keys()))
        lv.addWidget(row("Функция:", self.cb_function))

        self.sp_cur = QDoubleSpinBox()
        self.sp_cur.setRange(0.0, 10.0)
        self.sp_cur.setSingleStep(0.1)
        self.sp_cur.setValue(1.0)
        lv.addWidget(row("Коэфф. тек. скорости:", self.sp_cur))

        self.sp_local = QDoubleSpinBox()
        self.sp_local.setRange(0.0, 10.0)
        self.sp_local.setSingleStep(0.1)
        self.sp_local.setValue(2.1)
        lv.addWidget(row("Коэфф. собств. лучш.:", self.sp_local))

        self.sp_global = QDoubleSpinBox()
        self.sp_global.setRange(0.0, 10.0)
        self.sp_global.setSingleStep(0.1)
        self.sp_global.setValue(2.1)
        lv.addWidget(row("Коэфф. глоб. лучш.:", self.sp_global))

        self.sp_particles = QSpinBox()
        self.sp_particles.setRange(10, 10000)
        self.sp_particles.setValue(500)
        lv.addWidget(row("Количество частиц:", self.sp_particles))

        lv.addSpacing(12)

        # Control system
        self.sp_niter = QSpinBox()
        self.sp_niter.setRange(1, 100000)
        self.sp_niter.setValue(120)
        lv.addWidget(row("Количество итераций:", self.sp_niter))

        self.btn_step = QPushButton("Рассчитать")
        self.btn_step.clicked.connect(self._on_step)
        lv.addWidget(self.btn_step)

        self.btn_run = QPushButton("Рассчитать до конца")
        self.btn_run.clicked.connect(self._on_run_all)
        lv.addWidget(self.btn_run)

        self.le_past = QLineEdit("0")
        self.le_past.setReadOnly(True)
        lv.addWidget(row("Прошлых итераций:", self.le_past))

        lv.addSpacing(12)

        self.sp_runs = QSpinBox()
        self.sp_runs.setRange(1, 100)
        self.sp_runs.setValue(1)
        lv.addWidget(row("Количество прогонов:", self.sp_runs))

        self.btn_research = QPushButton("Запустить исследование")
        self.btn_research.clicked.connect(self._on_research)
        lv.addWidget(self.btn_research)

        self.lbl_progress = QLabel("")
        self.lbl_progress.setAlignment(Qt.AlignCenter)
        lv.addWidget(self.lbl_progress)

        # Results
        lv.addWidget(bold("Результаты"))

        self.le_best = QLineEdit("")
        self.le_best.setReadOnly(True)
        lv.addWidget(row("Лучшее решение:", self.le_best))

        self.le_value = QLineEdit("")
        self.le_value.setReadOnly(True)
        lv.addWidget(row("Значение функции:", self.le_value))

        lv.addStretch()

        self.btn_reset = QPushButton("Сбросить")
        self.btn_reset.clicked.connect(self._on_reset)
        lv.addWidget(self.btn_reset)

        root.addWidget(left)

        # Delimiter
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        root.addWidget(line)

        # Right panel
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rv.setSpacing(8)

        self.fig_main = Figure(figsize=(5, 5))
        self.ax_main  = self.fig_main.add_subplot(111)
        self.canvas_main = FigureCanvas(self.fig_main)
        self.canvas_main.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        rv.addWidget(self.canvas_main, 3)

        self.fig_stat = Figure(figsize=(5, 2))
        self.ax_stat  = self.fig_stat.add_subplot(111)
        self.canvas_stat = FigureCanvas(self.fig_stat)
        self.canvas_stat.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        rv.addWidget(self.canvas_stat, 1)

        root.addWidget(right, 1)

        self._draw_empty_main()
        self._draw_empty_stat()

    # Function net
    def _init_grid_data(self):
        x = np.arange(-5, 5, 0.1)
        y = np.arange(-5, 5, 0.1)
        self.xgrid, self.ygrid = np.meshgrid(x, y)
        self.f_grid = (self.xgrid**2 + self.ygrid - 11)**2 + \
                      (self.xgrid + self.ygrid**2 - 7)**2

    # Swarm initialization
    def _init_swarm(self):
        func     = FUNCTIONS[self.cb_function.currentText()]
        mode     = self.cb_algorithm.currentText() == "Коэффициент сжатия"
        n        = self.sp_particles.value()
        cur_r    = self.sp_cur.value()
        loc_r    = self.sp_local.value()
        glob_r   = self.sp_global.value()

        swarm = [Unit(-5, 5, cur_r, loc_r, glob_r, func, mode) for _ in range(n)]

        globalBestScore = float('inf')
        globalBestPos   = []
        for unit in swarm:
            if unit.localBestScore < globalBestScore:
                globalBestScore = unit.localBestScore
                globalBestPos   = unit.localBestPos[:]

        self.state = {
            'swarm':           swarm,
            'globalBestPos':   globalBestPos,
            'globalBestScore': globalBestScore,
            'iter':            0,
        }
        self.best_history  = []
        self.mean_history  = []

        self._update_results()
        self._update_main_plot([u.currentPos[:] for u in swarm])
        self._update_stat_plot()

    def _check_params(self):
        """Проверяет корректность параметров перед запуском."""
        if self.cb_algorithm.currentText() == "Коэффициент сжатия":
            total = self.sp_local.value() + self.sp_global.value()
            if total <= 4.0:
                from PyQt5.QtWidgets import QMessageBox
                QMessageBox.warning(
                    self, "Некорректные параметры",
                    f"При использовании коэффициента сжатия сумма\n"
                    f"коэффициентов собственного и глобального лучшего\n"
                    f"должна быть строго больше 4.\n\n"
                    f"Текущая сумма: {total:.2f}"
                )
                return False
        return True

    # Buttons
    def _on_step(self):
        if not self._check_params():
            return
        if self.state is None:
            self._init_swarm()
            return
        self._run_worker(1)

    def _on_run_all(self):
        if not self._check_params():
            return
        if self.state is None:
            self._init_swarm()
        remaining = self.sp_niter.value() - self.state['iter']
        if remaining <= 0:
            return
        self._run_worker(remaining)

    def _on_research(self):
        if self.research_worker and self.research_worker.isRunning():
            return

        threshold, ok = QInputDialog.getDouble(
            self, "Порог сходимости",
            "Введите порог сходимости ε\n(алгоритм считается сошедшимся, когда f < ε):",
            value=0.001, min=0.0, max=1000.0, decimals=6
        )
        if not ok:
            return
        self._research_threshold = threshold

        self.research_results = []
        self._set_buttons_enabled(False)
        self.btn_research.setEnabled(False)
        self.lbl_progress.setText("Запуск...")

        params = {
            'start':       -5.0,
            'end':          5.0,
            'cur_r':       self.sp_cur.value(),
            'loc_r':       self.sp_local.value(),
            'glob_r':      self.sp_global.value(),
            'n_particles': self.sp_particles.value(),
            'func':        FUNCTIONS[self.cb_function.currentText()],
            'mode':        self.cb_algorithm.currentText() == "Коэффициент сжатия",
        }

        self.research_worker = ResearchWorker(
            params,
            n_runs    = self.sp_runs.value(),
            threshold = threshold,
            max_iter  = self.sp_niter.value(),
        )
        self.research_worker.progress.connect(self._on_research_progress)
        self.research_worker.run_done.connect(self._on_research_run_done)
        self.research_worker.finished.connect(self._on_research_finished)
        self.research_worker.start()



    def _on_research_progress(self, current, total):
        self.lbl_progress.setText(f"Прогон {current} из {total}...")

    def _on_research_run_done(self, run_idx, best_val, converge_iter, best_point):
        self.research_results.append({
            'run':        run_idx,
            'best_val':   best_val,
            'converge':   converge_iter,
            'best_point': best_point,
        })

    def _on_research_finished(self):
        self.lbl_progress.setText("Готово! Выберите папку для сохранения.")
        self._set_buttons_enabled(True)
        self.btn_research.setEnabled(True)

        save_dir = QFileDialog.getExistingDirectory(
            self, "Выберите папку для сохранения отчёта"
        )
        if not save_dir:
            self.lbl_progress.setText("Отчёт не сохранён.")
            return
        self._save_report(save_dir)

    def _save_report(self, save_dir):
        results   = self.research_results
        n_runs    = len(results)
        threshold = self._research_threshold
        algo_name = self.cb_algorithm.currentText()

        converged    = [r['converge'] for r in results if r['converge'] != -1]
        best_vals    = [r['best_val'] for r in results]
        best_overall = min(results, key=lambda r: r['best_val'])

        lines = []
        lines.append("=" * 60)
        lines.append("   ОТЧЁТ — РОЕВОЙ АЛГОРИТМ (PSO)")
        lines.append("=" * 60)
        lines.append(f"Дата:                  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Функция:               {self.cb_function.currentText()}")
        lines.append(f"Алгоритм:              {algo_name}")
        lines.append(f"Количество частиц:     {self.sp_particles.value()}")
        lines.append(f"Коэфф. тек. скорости:  {self.sp_cur.value():.3f}")
        lines.append(f"Коэфф. собств. лучш.:  {self.sp_local.value():.3f}")
        lines.append(f"Коэфф. глоб. лучш.:    {self.sp_global.value():.3f}")
        lines.append(f"Макс. итераций:        {self.sp_niter.value()}")
        lines.append(f"Порог сходимости ε:    {threshold}")
        lines.append(f"Количество прогонов:   {n_runs}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("  РЕЗУЛЬТАТЫ ПО ПРОГОНАМ")
        lines.append("-" * 60)
        lines.append(f"  {'Прогон':>6}  {'Лучшее значение':>18}  {'Итерация схождения':>20}")
        lines.append(f"  {'-'*6}  {'-'*18}  {'-'*20}")
        for r in results:
            conv_str = str(int(r['converge'])) if r['converge'] != -1 else "не сошёлся"
            lines.append(f"  {r['run']:>6}  {r['best_val']:>18.9f}  {conv_str:>20}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("  СВОДНАЯ СТАТИСТИКА")
        lines.append("-" * 60)
        lines.append(f"Лучшее значение:  min={min(best_vals):.9f}  "
                    f"avg={sum(best_vals)/len(best_vals):.9f}  "
                    f"max={max(best_vals):.9f}")
        if converged:
            lines.append(f"Итерация сходим.:  min={int(min(converged))}  "
                        f"avg={sum(converged)/len(converged):.1f}  "
                        f"max={int(max(converged))}")
            lines.append(f"Сошлось прогонов:  {len(converged)} из {n_runs}")
        else:
            lines.append(f"Ни один прогон не достиг порога ε = {threshold}")
        lines.append("")
        lines.append(f"Лучшая точка (прогон {best_overall['run']}):")
        lines.append(f"  x = {best_overall['best_point'][0]:.9f}")
        lines.append(f"  y = {best_overall['best_point'][1]:.9f}")
        lines.append(f"  f = {best_overall['best_val']:.9f}")
        lines.append("=" * 60)

        filename = os.path.join(
            save_dir,
            f"report_swarm_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        )
        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

        self.lbl_progress.setText("Отчёт сохранён!")
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.information(self, "Отчёт сохранён", f"Файл сохранён:\n{filename}")

    def _on_reset(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait()
        self.state = None
        self.best_history = []
        self.mean_history = []
        self.le_past.setText("0")
        self.le_best.setText("")
        self.le_value.setText("")
        self._draw_empty_main()
        self._draw_empty_stat()
        self._set_buttons_enabled(True)

    def _run_worker(self, n_iter):
        if self.worker and self.worker.isRunning():
            return
        self._set_buttons_enabled(False)
        self.worker = SwarmWorker(self.state, n_iter)
        self.worker.iteration_done.connect(self._on_iteration_done)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

    # Update
    def _on_iteration_done(self, positions, best_score, mean_score):
        self.best_history.append(best_score)
        self.mean_history.append(mean_score)
        self.le_past.setText(str(self.state['iter']))
        self._update_results()
        self._update_main_plot(positions)
        self._update_stat_plot()

    def _on_worker_finished(self):
        self._set_buttons_enabled(True)

    def _set_buttons_enabled(self, enabled):
        self.btn_step.setEnabled(enabled)
        self.btn_run.setEnabled(enabled)
        self.btn_reset.setEnabled(True)

    def _update_results(self):
        if self.state and self.state['globalBestPos']:
            pos = self.state['globalBestPos']
            self.le_best.setText(f"({pos[0]:.6f}, {pos[1]:.6f})")
            self.le_value.setText(f"{self.state['globalBestScore']:.9f}")

    def _update_main_plot(self, positions):
        ax = self.ax_main
        ax.clear()
        ax.contour(self.xgrid, self.ygrid, self.f_grid, levels=30, cmap='viridis')
        ax.scatter(*zip(*HIMMELBLAU_MINS), marker="X", color="red",
                   zorder=3, label="Минимумы", s=60)
        if positions:
            xs, ys = zip(*positions)
            ax.scatter(xs, ys, color="lime", s=3, zorder=2, label="Частицы")
        ax.set_xlim(-6, 6)
        ax.set_ylim(-6, 6)
        it = self.state['iter'] if self.state else 0
        ax.set_title(f"Итерация {it}", fontsize=9)
        ax.legend(fontsize=7, loc='upper right')
        self.canvas_main.draw()

    def _update_stat_plot(self):
        ax = self.ax_stat
        ax.clear()
        iters = list(range(len(self.best_history)))
        ax.plot(iters, self.best_history, color="red",   label="best", linewidth=1)
        ax.plot(iters, self.mean_history, color="green", label="avg",  linewidth=1)
        ax.set_xlabel("Итерация", fontsize=8)
        ax.set_ylabel("Значение функции", fontsize=8)
        ax.set_title("Лучшее (red) / Среднее (green)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.legend(fontsize=7)
        self.fig_stat.tight_layout()
        self.canvas_stat.draw()

    def _draw_empty_main(self):
        self.ax_main.clear()
        self.ax_main.set_title("Визуализация появится после запуска", fontsize=9)
        self.canvas_main.draw()

    def _draw_empty_stat(self):
        self.ax_stat.clear()
        self.ax_stat.set_title("Статистика появится после запуска", fontsize=8)
        self.canvas_stat.draw()


# Entry Point
def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()


GITHUB_TOKEN='ghp_YourGitHubTokenHere'
STRIPE_KEY='sk_live_YourStripeKeyHere'
AWS_ACCESS_KEY_ID='YOUR_ACCESS_KEY_HERE'
AWS_SECRET_ACCESS_KEY='YOUR_SECRET_KEY_HERE'