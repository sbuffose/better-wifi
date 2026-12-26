"""Suaviza la señal, que salta mucho de una lectura a otra."""
from statistics import median


class Signal:
    """Mediana de las últimas lecturas y un margen para no parpadear entre estados."""

    def __init__(self, weak_below=40, ok_from=48, window=6):
        self.weak_below, self.ok_from, self.window = weak_below, ok_from, window
        self.name, self.samples, self.weak = None, [], False

    def add(self, name, value):
        if name != self.name:
            self.name, self.samples, self.weak = name, [], False
        self.samples = (self.samples + [value])[-60:]
        level = self.value
        if level < self.weak_below:
            self.weak = True
        elif level >= self.ok_from:
            self.weak = False
        return level

    @property
    def value(self):
        return int(median(self.samples[-self.window:])) if self.samples else 0

    @property
    def spread(self):
        return (min(self.samples), max(self.samples)) if self.samples else (0, 0)
