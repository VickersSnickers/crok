import sys
import random
import numpy as np
from deap.algorithms import varAnd
import os
from datetime import datetime

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QComboBox, QLineEdit, QPushButton, QDoubleSpinBox,
    QSpinBox, QFrame, QSizePolicy, QProgressDialog, QInputDialog, QFileDialog,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont

import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from deap import base, creator, tools

# Constant values
RANDOM_SEED      = 42
LOW_DEFAULT      = -5
UP_DEFAULT       = 5
ETA              = 20
LENGTH_CHROM     = 2
POPULATION_SIZE  = 200
P_CROSSOVER      = 0.9
HALL_OF_FAME_SIZE = 5

# DEAP creator
if not hasattr(creator, "FitnessMin"):
    creator.create("FitnessMin", base.Fitness, weights=(-1.0,))
if not hasattr(creator, "Individual"):
    creator.create("Individual", list, fitness=creator.FitnessMin)


def himmelblau(individual):
    x, y = individual
    return (x**2 + y - 11)**2 + (x + y**2 - 7)**2,


FUNCTIONS = {
    "Химмельблау": himmelblau,
}

HIMMELBLAU_MINS = [[3.0, 2.0], [-2.805118, 3.131312],
                   [-3.779310, -3.283186], [3.584428, -1.848126]]


# Workflow
class AlgorithmWorker(QThread):
    """Запускает одно или несколько поколений в фоне."""
    generation_done = pyqtSignal(list, dict)   # population, record
    finished        = pyqtSignal()

    def __init__(self, state, toolbox, stats, hof, p_mutation, ngen, use_elitism=False):
        super().__init__()
        self.state     = state      # {'population': ..., 'logbook': ..., 'gen': int}
        self.toolbox   = toolbox
        self.stats     = stats
        self.hof       = hof
        self.p_mutation = p_mutation
        self.ngen      = ngen
        self.use_elitism = use_elitism
        self._stop     = False

    def run(self):
        population = self.state['population']
        logbook    = self.state['logbook']
        gen        = self.state['gen']

        for _ in range(self.ngen):
            if self._stop:
                break
            gen += 1

            hof_size = len(self.hof.items) if self.use_elitism and self.hof.items else 0
            offspring = self.toolbox.select(population, len(population) - hof_size)
            offspring = varAnd(offspring, self.toolbox, P_CROSSOVER, self.p_mutation)

            invalid_ind = [ind for ind in offspring if not ind.fitness.valid]
            fitnesses   = list(map(self.toolbox.evaluate, invalid_ind))
            for ind, fit in zip(invalid_ind, fitnesses):
                ind.fitness.values = fit

            if self.use_elitism:
                offspring.extend(self.hof.items)

            self.hof.update(offspring)
            population[:] = offspring

            record = self.stats.compile(population)
            logbook.record(gen=gen, nevals=len(invalid_ind), **record)

            self.state['population'] = population
            self.state['gen']        = gen
            self.generation_done.emit(list(population), record)

        self.finished.emit()

    def stop(self):
        self._stop = True
    
class ResearchWorker(QThread):
    progress  = pyqtSignal(int, int)
    run_done  = pyqtSignal(int, float, float, list)
    finished  = pyqtSignal()

    def __init__(self, params, n_runs, threshold, max_gen):
        super().__init__()
        self.params    = params
        self.n_runs    = n_runs
        self.threshold = threshold
        self.max_gen   = max_gen
        self._stop     = False

    def run(self):
        for run_idx in range(1, self.n_runs + 1):
            if self._stop:
                break
            self.progress.emit(run_idx, self.n_runs)

            p = self.params
            random.seed()

            toolbox = base.Toolbox()
            low, up = p['low'], p['up']
            toolbox.register("randomPoint", lambda: [random.uniform(low, up),
                                                      random.uniform(low, up)])
            toolbox.register("individualCreator", tools.initIterate,
                             creator.Individual, toolbox.randomPoint)
            toolbox.register("populationCreator", tools.initRepeat,
                             list, toolbox.individualCreator)
            toolbox.register("evaluate", p['evaluate'])
            toolbox.register("select", tools.selTournament, tournsize=3)
            toolbox.register("mate", tools.cxSimulatedBinaryBounded,
                             low=low, up=up, eta=ETA)
            toolbox.register("mutate", tools.mutPolynomialBounded,
                             low=low, up=up, eta=ETA, indpb=1.0/LENGTH_CHROM)

            hof = tools.HallOfFame(HALL_OF_FAME_SIZE)
            population = toolbox.populationCreator(n=p['pop_size'])

            invalid_ind = [ind for ind in population if not ind.fitness.valid]
            for ind, fit in zip(invalid_ind, map(toolbox.evaluate, invalid_ind)):
                ind.fitness.values = fit
            hof.update(population)

            converge_gen = -1
            best_val     = float('inf')

            for gen in range(1, self.max_gen + 1):
                if self._stop:
                    break
                offspring = toolbox.select(population, len(population))
                offspring = varAnd(offspring, toolbox, P_CROSSOVER, p['p_mutation'])
                invalid_ind = [ind for ind in offspring if not ind.fitness.valid]
                for ind, fit in zip(invalid_ind, map(toolbox.evaluate, invalid_ind)):
                    ind.fitness.values = fit

                if p['use_elitism']:
                    offspring.extend(hof.items)
                hof.update(offspring)
                population[:] = offspring

                cur_best = float(np.min([ind.fitness.values for ind in population]))
                if cur_best < best_val:
                    best_val = cur_best
                if converge_gen == -1 and best_val <= self.threshold:
                    converge_gen = gen

            best_point = list(hof.items[0])
            self.run_done.emit(run_idx, best_val, float(converge_gen), best_point)

        self.finished.emit()

    def stop(self):
        self._stop = True


# Main Window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Генетический алгоритм")
        self.resize(1200, 700)

        self.state  = None
        self.toolbox = None
        self.hof    = None
        self.stats  = None
        self.worker = None

        self.research_worker  = None
        self.research_results = []
        self._research_threshold = 0.001
        self._research_save_dir  = None

        self.min_history  = []
        self.mean_history = []

        self._build_ui()
        self._init_grid_data()

    # Interface building
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setSpacing(12)
        root.setContentsMargins(12, 12, 12, 12)

        # Left Panel
        left = QWidget()
        left.setFixedWidth(260)
        left_layout = QVBoxLayout(left)
        left_layout.setSpacing(6)
        left_layout.setContentsMargins(0, 0, 0, 0)

        def section_label(text):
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

        # Block 1: Parameters
        left_layout.addWidget(section_label("Параметры"))

        self.cb_function = QComboBox()
        self.cb_function.addItems(list(FUNCTIONS.keys()))
        self.cb_algorithm = QComboBox()
        self.cb_algorithm.addItems(["Базовый", "С элитизмом"])
        left_layout.addWidget(row("Алгоритм:", self.cb_algorithm))
        left_layout.addWidget(row("Функция:", self.cb_function))

        self.sp_mutation = QDoubleSpinBox()
        self.sp_mutation.setRange(0.0, 1.0)
        self.sp_mutation.setSingleStep(0.05)
        self.sp_mutation.setValue(0.2)
        left_layout.addWidget(row("Вер. мутации:", self.sp_mutation))

        self.sp_pop = QSpinBox()
        self.sp_pop.setRange(10, 10000)
        self.sp_pop.setValue(POPULATION_SIZE)
        left_layout.addWidget(row("Кол-во особей:", self.sp_pop))

        self.sp_low = QDoubleSpinBox()
        self.sp_low.setRange(-1000, 1000)
        self.sp_low.setValue(LOW_DEFAULT)
        left_layout.addWidget(row("Мин. значение гена:", self.sp_low))

        self.sp_up = QDoubleSpinBox()
        self.sp_up.setRange(-1000, 1000)
        self.sp_up.setValue(UP_DEFAULT)
        left_layout.addWidget(row("Макс. значение гена:", self.sp_up))

        left_layout.addSpacing(12)

        # Block 2: Control systems
        self.sp_ngen = QSpinBox()
        self.sp_ngen.setRange(1, 10000)
        self.sp_ngen.setValue(50)
        left_layout.addWidget(row("Кол-во поколений:", self.sp_ngen))

        self.btn_step = QPushButton("Рассчитать")
        self.btn_step.clicked.connect(self._on_step)
        left_layout.addWidget(self.btn_step)

        self.btn_run = QPushButton("Рассчитать до конца")
        self.btn_run.clicked.connect(self._on_run_all)
        left_layout.addWidget(self.btn_run)

        self.le_past_gen = QLineEdit("0")
        self.le_past_gen.setReadOnly(True)
        left_layout.addWidget(row("Прошлых поколений:", self.le_past_gen))

        left_layout.addSpacing(12)

        self.sp_runs = QSpinBox()
        self.sp_runs.setRange(1, 100)
        self.sp_runs.setValue(1)
        left_layout.addWidget(row("Количество прогонов:", self.sp_runs))

        self.btn_research = QPushButton("Запустить исследование")
        self.btn_research.clicked.connect(self._on_research)
        left_layout.addWidget(self.btn_research)

        self.lbl_progress = QLabel("")
        self.lbl_progress.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.lbl_progress)

        # Block 3: Results
        left_layout.addWidget(section_label("Результаты"))

        self.le_best = QLineEdit("")
        self.le_best.setReadOnly(True)
        left_layout.addWidget(row("Лучшее решение:", self.le_best))

        self.le_value = QLineEdit("")
        self.le_value.setReadOnly(True)
        left_layout.addWidget(row("Значение функции:", self.le_value))

        left_layout.addStretch()

        # Reset button
        self.btn_reset = QPushButton("Сбросить")
        self.btn_reset.clicked.connect(self._on_reset)
        left_layout.addWidget(self.btn_reset)

        root.addWidget(left)

        # Delimeter
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        root.addWidget(line)

        # Right Panel: Visualization
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        # Outline plot
        self.fig_main = Figure(figsize=(5, 5))
        self.ax_main  = self.fig_main.add_subplot(111)
        self.canvas_main = FigureCanvas(self.fig_main)
        self.canvas_main.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout.addWidget(self.canvas_main, 3)

        # Statistical plot
        self.fig_stat = Figure(figsize=(5, 2))
        self.ax_stat  = self.fig_stat.add_subplot(111)
        self.canvas_stat = FigureCanvas(self.fig_stat)
        self.canvas_stat.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        right_layout.addWidget(self.canvas_stat, 1)

        root.addWidget(right, 1)

        self._draw_empty_main()
        self._draw_empty_stat()

    # Function net initialization
    def _init_grid_data(self):
        x = np.arange(-5, 5, 0.1)
        y = np.arange(-5, 5, 0.1)
        self.xgrid, self.ygrid = np.meshgrid(x, y)
        self.f_grid = (self.xgrid**2 + self.ygrid - 11)**2 + \
                      (self.xgrid + self.ygrid**2 - 7)**2

    # Algorithm initialization
    def _init_algorithm(self):
        # random.seed(RANDOM_SEED)
        # np.random.seed(RANDOM_SEED)

        low = self.sp_low.value()
        up  = self.sp_up.value()
        p_mut = self.sp_mutation.value()
        n_pop = self.sp_pop.value()
        func_name = self.cb_function.currentText()
        evaluate  = FUNCTIONS[func_name]

        toolbox = base.Toolbox()
        toolbox.register("randomPoint", lambda: [random.uniform(low, up),
                                                  random.uniform(low, up)])
        toolbox.register("individualCreator", tools.initIterate,
                         creator.Individual, toolbox.randomPoint)
        toolbox.register("populationCreator", tools.initRepeat,
                         list, toolbox.individualCreator)
        toolbox.register("evaluate", evaluate)
        toolbox.register("select", tools.selTournament, tournsize=3)
        toolbox.register("mate", tools.cxSimulatedBinaryBounded,
                         low=low, up=up, eta=ETA)
        toolbox.register("mutate", tools.mutPolynomialBounded,
                         low=low, up=up, eta=ETA, indpb=1.0/LENGTH_CHROM)

        hof = tools.HallOfFame(HALL_OF_FAME_SIZE)

        stats = tools.Statistics(lambda ind: ind.fitness.values)
        stats.register("min", np.min)
        stats.register("avg", np.mean)

        population = toolbox.populationCreator(n=n_pop)

        # Estimate initial generation
        invalid_ind = [ind for ind in population if not ind.fitness.valid]
        fitnesses   = list(map(toolbox.evaluate, invalid_ind))
        for ind, fit in zip(invalid_ind, fitnesses):
            ind.fitness.values = fit
        hof.update(population)

        logbook = tools.Logbook()
        logbook.header = ['gen', 'nevals', 'min', 'avg']
        record = stats.compile(population)
        logbook.record(gen=0, nevals=len(invalid_ind), **record)
        self.selected_algorithm = self.cb_algorithm.currentText()

        self.toolbox = toolbox
        self.hof     = hof
        self.stats   = stats
        self.state   = {'population': population, 'logbook': logbook, 'gen': 0}
        self.min_history  = [record['min']]
        self.mean_history = [record['avg']]

        self._update_results()
        self._update_main_plot(population)
        self._update_stat_plot()

    # Button slots
    def _on_step(self):
        """Один шаг — одно поколение."""
        if self.state is None:
            self._init_algorithm()
            return
        self._run_worker(1)

    def _on_run_all(self):
        """Рассчитать до конца (все оставшиеся поколения)."""
        if self.state is None:
            self._init_algorithm()

        remaining = self.sp_ngen.value() - self.state['gen']
        if remaining <= 0:
            return
        self._run_worker(remaining)

    def _on_research(self):
        if self.research_worker and self.research_worker.isRunning():
            return

        # Dialog window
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

        use_elitism = self.cb_algorithm.currentText() == "С элитизмом"

        params = {
            'low':         self.sp_low.value(),
            'up':          self.sp_up.value(),
            'pop_size':    self.sp_pop.value(),
            'p_mutation':  self.sp_mutation.value(),
            'evaluate':    FUNCTIONS[self.cb_function.currentText()],
            'use_elitism': use_elitism,
        }

        self.research_worker = ResearchWorker(
            params,
            n_runs    = self.sp_runs.value(),
            threshold = threshold,
            max_gen   = self.sp_ngen.value(),
        )
        self.research_worker.progress.connect(self._on_research_progress)
        self.research_worker.run_done.connect(self._on_research_run_done)
        self.research_worker.finished.connect(self._on_research_finished)
        self.research_worker.start()

    def _on_research_progress(self, current, total):
        self.lbl_progress.setText(f"Прогон {current} из {total}...")

    def _on_research_run_done(self, run_idx, best_val, converge_gen, best_point):
        self.research_results.append({
            'run':        run_idx,
            'best_val':   best_val,
            'converge':   converge_gen,
            'best_point': best_point,
        })

    def _on_research_finished(self):
        self.lbl_progress.setText("Готово! Выберите папку для сохранения.")
        self._set_buttons_enabled(True)
        self.btn_research.setEnabled(True)

        # Folder choice dialog window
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
        lines.append("   ОТЧЁТ — ГЕНЕТИЧЕСКИЙ АЛГОРИТМ")
        lines.append("=" * 60)
        lines.append(f"Дата:                  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"Функция:               {self.cb_function.currentText()}")
        lines.append(f"Алгоритм:              {algo_name}")
        lines.append(f"Размер популяции:      {self.sp_pop.value()}")
        lines.append(f"Вероятность мутации:   {self.sp_mutation.value():.3f}")
        lines.append(f"Область поиска:        [{self.sp_low.value()}, {self.sp_up.value()}]")
        lines.append(f"Макс. поколений:       {self.sp_ngen.value()}")
        lines.append(f"Порог сходимости ε:    {threshold}")
        lines.append(f"Количество прогонов:   {n_runs}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("  РЕЗУЛЬТАТЫ ПО ПРОГОНАМ")
        lines.append("-" * 60)
        lines.append(f"  {'Прогон':>6}  {'Лучшее значение':>18}  {'Поколение схождения':>20}")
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
            lines.append(f"Поколение сходим.: min={int(min(converged))}  "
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
            f"report_genetic_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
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
        self.min_history  = []
        self.mean_history = []
        self.le_past_gen.setText("0")
        self.le_best.setText("")
        self.le_value.setText("")
        self._draw_empty_main()
        self._draw_empty_stat()
        self._set_buttons_enabled(True)

    def _run_worker(self, ngen):
        if self.worker and self.worker.isRunning():
            return
        self._set_buttons_enabled(False)
        use_elitism = getattr(self, 'selected_algorithm', 'Базовый') == "С элитизмом"
        self.worker = AlgorithmWorker(
            self.state, self.toolbox, self.stats, self.hof,
            self.sp_mutation.value(), ngen, use_elitism
        )
        self.worker.generation_done.connect(self._on_generation_done)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

    # Update with every generation
    def _on_generation_done(self, population, record):
        self.min_history.append(record['min'])
        self.mean_history.append(record['avg'])
        self.le_past_gen.setText(str(self.state['gen']))
        self._update_results()
        self._update_main_plot(population)
        self._update_stat_plot()

    def _on_worker_finished(self):
        self._set_buttons_enabled(True)

    # Additional methods
    def _set_buttons_enabled(self, enabled):
        self.btn_step.setEnabled(enabled)
        self.btn_run.setEnabled(enabled)
        self.btn_reset.setEnabled(True)

    def _update_results(self):
        if self.hof and self.hof.items:
            best = self.hof.items[0]
            self.le_best.setText(f"({best[0]:.6f}, {best[1]:.6f})")
            val = best.fitness.values[0]
            self.le_value.setText(f"{val:.9f}")

    def _update_main_plot(self, population):
        ax = self.ax_main
        ax.clear()
        ax.contour(self.xgrid, self.ygrid, self.f_grid, levels=30, cmap='viridis')
        ax.scatter(*zip(*HIMMELBLAU_MINS), marker="X", color="red", zorder=3,
                   label="Минимумы", s=60)
        pts = list(zip(*population))
        if pts:
            ax.scatter(pts[0], pts[1], color="lime", s=3, zorder=2,
                       label="Популяция")
        ax.set_xlim(self.sp_low.value() - 1, self.sp_up.value() + 1)
        ax.set_ylim(self.sp_low.value() - 1, self.sp_up.value() + 1)
        ax.set_title(f"Поколение {self.state['gen']}", fontsize=9)
        ax.legend(fontsize=7, loc='upper right')
        self.canvas_main.draw()

    def _update_stat_plot(self):
        ax = self.ax_stat
        ax.clear()
        gens = list(range(len(self.min_history)))
        ax.plot(gens, self.min_history,  color="red",   label="min",  linewidth=1)
        ax.plot(gens, self.mean_history, color="green", label="avg",  linewidth=1)
        ax.set_xlabel("Поколение", fontsize=8)
        ax.set_ylabel("Приспособленность", fontsize=8)
        ax.set_title("Мин (red) / Среднее (green)", fontsize=8)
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


aws_access_key_id='AKIAYVP4CIPPERUVIFXG'
aws_secret_access_key='wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY'