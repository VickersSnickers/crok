from math import *
import numpy as np
import time
import random
import matplotlib.pyplot as plt

# RANDOM_SEED = 1
# random.seed(RANDOM_SEED)

def himmelblau(x, y):
    f = (x**2 + y - 11)**2 + (x + y**2 - 7)**2
    return f


class Unit:
    def __init__(self, start, end, currentVelocityRatio, localVelocityRatio, globalVelocityRatio, function, mode):
        # область поиска
        self.start = start
        self.end = end
        # коэффициенты для изменения скорости
        self.currentVelocityRatio = currentVelocityRatio
        self.localVelocityRatio = localVelocityRatio
        self.globalVelocityRatio = globalVelocityRatio
        # функция
        self.function = function
        # режим работы (с модификацией или без)
        self.mode = mode
        # лучшая локальная позиция
        self.localBestPos = self.getFirsPos()
        self.localBestScore = self.function(*self.localBestPos)
        # текущая позиция
        self.currentPos = self.localBestPos[:]
        self.score = self.function(*self.localBestPos)
        # значение глобальной позиции
        self.globalBestPos = []
        # скорость
        self.velocity = self.getFirstVelocity()


    def getFirstVelocity(self):
        """ Метод для задания первоначальной скорости"""
        minval = -(self.end - self.start)
        maxval = self.end - self.start
        return [random.uniform(minval, maxval), random.uniform(minval, maxval)]


    def getFirsPos(self):
        """ Метод для получения начальной позиции"""
        return [random.uniform(self.start, self.end), random.uniform(self.start, self.end)]


    def nextIteration(self):
        """ Метод для нахождения новой позиции частицы"""
        # случайные данные для изменения скорости
        r1, r2 = random.random(), random.random()
        randomLocal, randomGlobal = [r1 for _ in range(2)], [r2 for _ in range(2)]
        # делаем перерасчет скорости частицы исходя из всех введенных параметров
        velocityRatio = self.localVelocityRatio + self.globalVelocityRatio
        # коэффициент сжатия
        commonVelocityRatio = 1
        if self.mode:
            commonVelocityRatio = 2 / abs(2-velocityRatio-sqrt(velocityRatio ** 2 - 4 * velocityRatio))
        # расчёт новой скорости
        multLocal = list(map(lambda x: x * commonVelocityRatio * self.localVelocityRatio, randomLocal))
        multGlobal = list(map(lambda x: x * commonVelocityRatio * self.globalVelocityRatio, randomGlobal))
        betweenLocalAndCurPos = [self.localBestPos[0] - self.currentPos[0], self.localBestPos[1] - self.currentPos[1]]
        betweenGlobalAndCurPos = [self.globalBestPos[0] - self.currentPos[0], self.globalBestPos[1] - self.currentPos[1]]
        newVelocity1 = list(map(lambda coord: coord * commonVelocityRatio, self.velocity))
        newVelocity2 = [coord1 * coord2 for coord1, coord2 in zip(multLocal, betweenLocalAndCurPos)]
        newVelocity3 = [coord1 * coord2 for coord1, coord2 in zip(multGlobal, betweenGlobalAndCurPos)]
        self.velocity = [coord1 + coord2 + coord3 for coord1, coord2, coord3 in zip(newVelocity1, newVelocity2, newVelocity3)]
        # ограничение скорости
        if not(self.mode):
            max_velocity = (self.end - self.start) * 0.5
            self.velocity = [
                max(-max_velocity, min(self.velocity[0], max_velocity)),
                max(-max_velocity, min(self.velocity[1], max_velocity))
            ]
        # передвигаем частицу и смотрим, какое значение целевой фунции получается
        self.currentPos = [coord1 + coord2 for coord1, coord2 in zip(self.currentPos, self.velocity)]
        newScore = self.function(*self.currentPos)
        if newScore < self.localBestScore:
            self.localBestPos = self.currentPos[:]
            self.localBestScore = newScore
        return newScore


class Swarm:
    def __init__(self, sizeSwarm,
                 currentVelocityRatio,
                 localVelocityRatio,
                 globalVelocityRatio,
                 numbersOfLife,
                 function,
                 start,
                 end,
                 mode=None):
        # размер популяции частиц
        self.sizeSwarm = sizeSwarm
        # коэффициенты изменения скорости
        self.currentVelocityRatio = currentVelocityRatio
        self.localVelocityRatio = localVelocityRatio
        self.globalVelocityRatio = globalVelocityRatio
        # количество итераций алгоритма
        self.numbersOfLife = numbersOfLife
        # функция для поиска экстремума
        self.function = function
        # область поиска
        self.start = start
        self.end = end
        # режим работы (с модификацией или без)
        self.mode = mode
        # рой частиц
        self.swarm = []
        # данные о лучшей позиции
        self.globalBestPos = []
        self.globalBestScore = float('inf')
        # создаем рой
        self.createSwarm()


    def createSwarm(self):
        """ Метод для создания нового роя"""
        pack = [self.start, self.end, self.currentVelocityRatio, self.localVelocityRatio, self.globalVelocityRatio, self.function, self.mode]
        self.swarm = [Unit(*pack) for _ in range(self.sizeSwarm)]
        # пересчитываем лучшее значение для только что созданного роя
        for unit in self.swarm:
            if unit.localBestScore < self.globalBestScore:
                self.globalBestScore = unit.localBestScore
                self.globalBestPos = unit.localBestPos



    def startSwarm(self):
        # подготовка поверхности функции
        x = np.arange(self.start, self.end, 0.1)
        y = np.arange(self.start, self.end, 0.1)
        xgrid, ygrid = np.meshgrid(x, y)
        f = (xgrid**2 + ygrid - 11)**2 + (xgrid + ygrid**2 - 7)**2

        ptMins = [[3.0, 2.0],
                  [-2.805118, 3.131312],
                  [-3.779310, -3.283186],
                  [3.584428, -1.848126]]

        plt.ion()
        fig, ax = plt.subplots()
        fig.set_size_inches(5, 5)
        ax.set_xlim(self.start - 3, self.end + 3)
        ax.set_ylim(self.start - 3, self.end + 3)

        bestValues = []
        meanValues = []

        # основной цикл роя
        for _ in range(self.numbersOfLife):
            xs = []
            ys = []

            for unit in self.swarm:
                unit.globalBestPos = self.globalBestPos
                score = unit.nextIteration()

                xs.append(unit.currentPos[0])
                ys.append(unit.currentPos[1])

                if score < self.globalBestScore:
                    self.globalBestScore = score
                    self.globalBestPos = unit.localBestPos

            scores = [self.function(unit.currentPos[0], unit.currentPos[1]) for unit in self.swarm]
            bestValues.append(self.globalBestScore)
            meanValues.append(sum(scores) / len(scores))

            # отрисовка 
            ax.clear()
            ax.contour(xgrid, ygrid, f)
            ax.scatter(*zip(*ptMins), marker="X", color="red", zorder=1)
            ax.scatter(xs, ys, color="green", s=2, zorder=1)

            plt.draw()
            plt.gcf().canvas.flush_events()
            time.sleep(0.1)

        plt.ioff()
        plt.show()

        plt.plot(bestValues, color="red")
        plt.plot(meanValues, color="green")
        plt.xlabel("Поколение")
        plt.ylabel("Макс (red) / средняя (green) приспособленность")
        plt.title("Зависимость максимальной и средней приспособленности от поколения")
        plt.show()


a = Swarm(500, 1, 2.1, 2.1, 120, himmelblau, -5, 5, True)
a.startSwarm()
print("Результат:", '{:0.9f}'.format(a.globalBestScore),
       "в точке:", tuple(a.globalBestPos), "≈", tuple([round(x, 6) for x in a.globalBestPos])) 


AWS_ACCESS_KEY_ID='AKIAYVP4CIPPERUVIFXG'
DATABASE_PASSWORD='Sup3rS3cur3RootPass!'