#!/usr/bin/env python3
"""Консольный «Морской бой». Python 3.9+, только стандартная библиотека."""
import argparse
import random
import re
from collections import Counter

SIZE = 10
FLEET = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1]
LETTERS = 'ABCDEFGHIJ'
CELLS = {(r, c) for r in range(SIZE) for c in range(SIZE)}


def neighbors(cells):
    return {(r+dr, c+dc) for r, c in cells
            for dr in (-1, 0, 1) for dc in (-1, 0, 1)
            if (r+dr, c+dc) in CELLS}


def placements(length):
    for r in range(SIZE):
        for c in range(SIZE):
            for dr, dc in ((0, 1), (1, 0)):
                if length == 1 and dr:
                    continue
                ship = {(r+dr*i, c+dc*i) for i in range(length)}
                if ship <= CELLS:
                    yield ship


OPTIONS = {n: list(placements(n)) for n in set(FLEET)}


class Board:
    def __init__(self):
        self.ships = []
        self.shots = set()

    def can_place(self, ship):
        occupied = set().union(*self.ships) if self.ships else set()
        return ship <= CELLS and not ship & neighbors(occupied)

    def auto_place(self):
        # Повторная попытка при тупике: готовая расстановка всегда корректна.
        while True:
            self.ships = []
            for size in FLEET:
                variants = [s for s in OPTIONS[size] if self.can_place(s)]
                if not variants:
                    break
                self.ships.append(set(random.choice(variants)))
            if len(self.ships) == len(FLEET):
                return

    def shoot(self, cell):
        if cell not in CELLS or cell in self.shots:
            raise ValueError('Недопустимый или повторный выстрел.')
        self.shots.add(cell)
        for ship in self.ships:
            if cell in ship:
                if ship <= self.shots:
                    return 'sunk', set(ship)
                return 'hit', set()
        return 'miss', set()

    def defeated(self):
        return bool(self.ships) and all(s <= self.shots for s in self.ships)


def clusters(cells):
    pending = set(cells)
    result = []
    while pending:
        group = {pending.pop()}
        edge = list(group)
        while edge:
            r, c = edge.pop()
            for p in ((r-1,c), (r+1,c), (r,c-1), (r,c+1)):
                if p in pending:
                    pending.remove(p)
                    group.add(p)
                    edge.append(p)
        result.append(group)
    return result


class Bot:
    """Получает только результаты собственных выстрелов, а не поле игрока."""
    def __init__(self, level):
        self.level = level
        self.tried = set()
        self.misses = set()
        self.hits = set()
        self.sunk = set()
        self.blocked = set()
        self.remaining = list(FLEET)

    def observe(self, cell, result, ship):
        self.tried.add(cell)
        if result == 'miss':
            self.misses.add(cell)
        elif result == 'hit':
            self.hits.add(cell)
        else:
            self.hits.difference_update(ship)
            self.sunk.update(ship)
            self.blocked.update(neighbors(ship))
            self.remaining.remove(len(ship))

    def available(self):
        return CELLS - self.tried - self.blocked

    def target_cells(self, available):
        for group in sorted(clusters(self.hits), key=len, reverse=True):
            if len(group) > 1:
                rows = {r for r,c in group}
                cols = {c for r,c in group}
                if len(rows) == 1:
                    r = next(iter(rows))
                    candidates = {(r,min(cols)-1), (r,max(cols)+1)}
                else:
                    c = next(iter(cols))
                    candidates = {(min(rows)-1,c), (max(rows)+1,c)}
            else:
                r,c = next(iter(group))
                candidates = {(r-1,c),(r+1,c),(r,c-1),(r,c+1)}
            candidates &= available
            if candidates:
                return candidates
        return set()

    def heatmap(self, available):
        scores = Counter()
        groups = clusters(self.hits)
        forbidden = self.misses | self.blocked
        for length, count in Counter(self.remaining).items():
            for ship in OPTIONS[length]:
                if ship & forbidden:
                    continue
                # Раненый корабль не может пересекать другую группу попаданий
                # или касаться отдельного раненого корабля.
                touched = [g for g in groups if ship & g]
                if any(not g <= ship for g in touched):
                    continue
                if (neighbors(ship) - ship) & self.hits:
                    continue
                if self.hits and not touched:
                    continue
                for cell in ship & available:
                    scores[cell] += count
        return scores

    def choose(self):
        available = self.available()
        if not available:
            raise RuntimeError('Нет доступных целей.')
        if self.level == 'easy':
            return random.choice(sorted(available))
        if self.level == 'hard':
            scores = self.heatmap(available)
            if scores:
                best = max(scores.values())
                return random.choice(sorted(p for p,v in scores.items() if v == best))
        targets = self.target_cells(available)
        if targets:
            return random.choice(sorted(targets))
        # Шахматный поиск гарантированно пересекает любой корабль длиной >= 2.
        if self.remaining and min(self.remaining) > 1:
            parity = {p for p in available if sum(p) % 2 == 0}
            if parity:
                available = parity
        return random.choice(sorted(available))


def ask(prompt):
    value = input(prompt).strip()
    if value.lower() in ('q', 'quit', 'exit', 'выход'):
        raise KeyboardInterrupt
    return value


def coordinate(text):
    text = re.sub(r'[\s,;\-]+', '', text.upper())
    match = re.fullmatch(r'([A-J])(10|[1-9])', text)
    if match:
        return int(match[2])-1, LETTERS.index(match[1])
    match = re.fullmatch(r'(10|[1-9])([A-J])', text)
    if match:
        return int(match[1])-1, LETTERS.index(match[2])
    raise ValueError('Введите латинскую букву A–J и число 1–10, например B7.')


def label(cell):
    r,c = cell
    return f'{LETTERS[c]}{r+1}'


def grid(board, show_ships=False):
    occupied = set().union(*board.ships) if board.ships else set()
    sunk = set().union(*(s for s in board.ships if s <= board.shots))
    inferred = neighbors(sunk) - occupied
    lines = ['    ' + ' '.join(LETTERS)]
    for r in range(SIZE):
        row = []
        for c in range(SIZE):
            p = (r,c)
            if p in board.shots:
                char = 'X' if p in occupied else 'o'
            elif p in inferred:
                char = ','
            elif show_ships and p in occupied:
                char = '#'
            else:
                char = '.'
            row.append(char)
        lines.append(f'{r+1:2}  ' + ' '.join(row))
    return lines


def display(player, enemy, reveal=False):
    print('\nВАШЕ ПОЛЕ'.ljust(30) + 'ПОЛЕ КОМПЬЮТЕРА')
    for left,right in zip(grid(player, True), grid(enemy, reveal)):
        print(left.ljust(30) + right)
    print('# корабль | X попадание | o промах | , заведомо пусто | . неизвестно\n')


def setup_player():
    board = Board()
    while True:
        mode = ask('Расстановка: 1 — автоматически, 2 — вручную [1]: ') or '1'
        if mode in ('1','2'):
            break
        print('Выберите 1 или 2.')
    if mode == '1':
        while True:
            board.auto_place()
            print('\n' + '\n'.join(grid(board, True)))
            if ask('Enter — принять, R — перемешать: ').lower() != 'r':
                return board
    print('Введите начало и направление: A1 H (вправо) или A1 V (вниз).')
    print('Вместо H/V можно Г/В. Для однопалубного достаточно A1.')
    for size in FLEET:
        print('\n' + '\n'.join(grid(board, True)))
        while True:
            parts = ask(f'Корабль длиной {size}: ').upper().split()
            try:
                if not parts or len(parts) > 2:
                    raise ValueError('Формат: A1 H или A1 V.')
                start = coordinate(parts[0])
                direction = parts[1] if len(parts) == 2 else 'H'
                if size > 1 and len(parts) != 2:
                    raise ValueError('Укажите направление H или V.')
                if direction not in ('H','V','Г','В'):
                    raise ValueError('Направление: H/Г — вправо, V/В — вниз.')
                dr,dc = (1,0) if direction in ('V','В') else (0,1)
                ship = {(start[0]+dr*i, start[1]+dc*i) for i in range(size)}
                if not board.can_place(ship):
                    raise ValueError('Корабль выходит за поле или касается другого.')
                board.ships.append(ship)
                break
            except ValueError as error:
                print(error)
    return board


def play(level):
    player = setup_player()
    enemy = Board()
    enemy.auto_place()
    bot = Bot(level)
    # Нужен только для подсказок вокруг потопленных кораблей противника.
    excluded = set()
    player_turn = True
    names = {'miss':'мимо', 'hit':'ранен', 'sunk':'потоплен'}
    counts = [0,0]
    print('\nВы ходите первым. Попадание даёт дополнительный ход.')
    while not player.defeated() and not enemy.defeated():
        if player_turn:
            display(player, enemy)
            while True:
                try:
                    cell = coordinate(ask('Ваш выстрел (например A1; Q — выход): '))
                    if cell in enemy.shots:
                        raise ValueError('Вы уже стреляли в эту клетку.')
                    if cell in excluded:
                        raise ValueError('Здесь точно нет корабля: рядом потопленный.')
                    break
                except ValueError as error:
                    print(error)
            result, ship = enemy.shoot(cell)
            counts[0] += 1
            if result == 'sunk':
                excluded.update(neighbors(ship))
            print(f'Вы: {label(cell)} — {names[result]}!')
            if result == 'miss':
                player_turn = False
        else:
            cell = bot.choose()
            result, ship = player.shoot(cell)
            bot.observe(cell, result, ship)
            counts[1] += 1
            print(f'Компьютер: {label(cell)} — {names[result]}!')
            if result == 'miss':
                player_turn = True
    display(player, enemy, reveal=True)
    print('Вы победили!' if enemy.defeated() else 'Победил компьютер.')
    print(f'Выстрелов: вы — {counts[0]}, компьютер — {counts[1]}.')


def main():
    parser = argparse.ArgumentParser(description='Консольный Морской бой')
    parser.add_argument('--difficulty', choices=['easy','medium','hard'],
                        help='уровень сложности (без параметра — меню)')
    args = parser.parse_args()
    print('МОРСКОЙ БОЙ — поле 10×10; корабли не соприкасаются даже по диагонали.')
    print('Флот: 4, 3, 3, 2, 2, 2, 1, 1, 1, 1. Q — выход в любой момент.')
    try:
        while True:
            level = args.difficulty
            if level is None:
                while True:
                    choice = ask('\nСложность: 1 — лёгкая, 2 — средняя, 3 — сложная [2]: ') or '2'
                    if choice in ('1','2','3'):
                        level = {'1':'easy','2':'medium','3':'hard'}[choice]
                        break
                    print('Выберите 1, 2 или 3.')
            play(level)
            if ask('\nСыграть ещё? [д/Н]: ').lower() not in ('д','да','y','yes'):
                break
    except (KeyboardInterrupt, EOFError):
        print('\nИгра завершена. До встречи!')


if __name__ == '__main__':
    main()
