from collections.abc import Sequence


class CountingSequence(Sequence):
    def __init__(self, values):
        self._values = list(values)
        self.reads = 0
        self.iterations = 0

    def __len__(self):
        return len(self._values)

    def __getitem__(self, index):
        self.reads += 1
        return self._values[index]

    def __iter__(self):
        self.iterations += 1
        if self.iterations > 1:
            raise AssertionError("names iterated more than once")
        for value in self._values:
            self.reads += 1
            yield value
