from heapq import nsmallest
from math import fsum
from statistics import median

from .contracts import NeighborPage, Shape


def euclidean(left, right):
    if len(left) != len(right):
        raise ValueError('embedding dimensions differ')
    return fsum((a - b)**2 for a, b in zip(left, right))


def neighbors(source, anchors, width):
    candidates = [(euclidean(source.vector, item.vector), item.key) for item in anchors if item.key != source.key]
    winners = nsmallest(width, candidates)
    return NeighborPage(source.key, tuple(key for _, key in winners), tuple(distance for distance, _ in winners),
                        len(candidates))


def shape(anchors):
    distances = []
    for position, current in enumerate(anchors):
        for previous in anchors[:position]:
            distances.append(euclidean(current.vector, previous.vector))
    if not distances:
        return Shape(0, 0, 0, 0, 0)
    zeros = sum(value == 0 for value in distances)
    return Shape(len(distances), min(distances), median(distances), max(distances), zeros)


def nearest_gap(page):
    if len(page.distances) < 2:
        return None
    return min(right - left for left, right in zip(page.distances, page.distances[1:]))
