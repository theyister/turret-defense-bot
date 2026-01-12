"""Strategy engine - decides what actions to take."""

from typing import Optional
from collections import deque

from loguru import logger

from .models import GameState, BotAction, Action, TurretType, CellState


class StrategyEngine:
    """Decides what actions to take based on game state."""

    # Turret priorities for different game phases
    EARLY_GAME_PRIORITY = [TurretType.SCATTER, TurretType.CRYO]
    MID_GAME_PRIORITY = [TurretType.LASER, TurretType.TEMPORAL, TurretType.PLASMA]
    LATE_GAME_PRIORITY = [TurretType.MOAT, TurretType.TEMPORAL, TurretType.PLASMA]

    # Wave thresholds for game phases
    EARLY_GAME_END = 30
    MID_GAME_END = 100

    # Turret costs (approximate, need calibration)
    TURRET_COSTS = {
        TurretType.CRYO: 50,
        TurretType.SCATTER: 75,
        TurretType.LASER: 100,
        TurretType.PLASMA: 150,
        TurretType.TEMPORAL: 200,
        TurretType.MOAT: 300,
    }

    def __init__(self):
        self._maze_plan: Optional[list[tuple[int, int]]] = None
        self._core_pos: Optional[tuple[int, int]] = None

    def decide(self, state: GameState) -> Optional[BotAction]:
        """Decide what action to take given the current game state."""
        if state.is_game_over:
            logger.info("Game over detected")
            return None

        if state.is_paused:
            return BotAction(action=Action.RESUME)

        # Priority 1: Build initial maze if early game
        if state.wave <= 5 and not self._has_maze(state):
            return self._build_maze_action(state)

        # Priority 2: Place turrets in maze
        placement = self._find_placement_opportunity(state)
        if placement:
            return placement

        # Priority 3: Upgrade existing turrets
        upgrade = self._find_upgrade_opportunity(state)
        if upgrade:
            return upgrade

        # Priority 4: Speed up if safe
        if state.health > 80 and state.game_speed < 2:
            return BotAction(action=Action.SET_SPEED, speed=2)

        return None

    def _has_maze(self, state: GameState) -> bool:
        """Check if a maze structure exists."""
        turret_count = 0
        for row in state.cells:
            for cell in row:
                if cell.turret and cell.turret != TurretType.EMPTY:
                    turret_count += 1
        return turret_count > 10

    def _build_maze_action(self, state: GameState) -> Optional[BotAction]:
        """Generate action to build maze structure."""
        if not self._maze_plan:
            self._generate_maze_plan(state)

        if not self._maze_plan:
            return None

        # Find next empty cell in maze plan
        for x, y in self._maze_plan:
            if 0 <= y < len(state.cells) and 0 <= x < len(state.cells[y]):
                cell = state.cells[y][x]
                if not cell.turret or cell.turret == TurretType.EMPTY:
                    turret = self._get_turret_for_phase(state.wave)
                    if self._can_afford(state, turret):
                        return BotAction(
                            action=Action.PLACE_TURRET,
                            x=x,
                            y=y,
                            turret_type=turret,
                        )

        return None

    def _generate_maze_plan(self, state: GameState) -> None:
        """Generate a maze plan based on grid size and core position."""
        if state.grid_width == 0 or state.grid_height == 0:
            return

        # Simple spiral maze pattern around core
        # TODO: Implement proper pathfinding-based maze generation
        center_x = state.core_x if state.core_x else state.grid_width // 2
        center_y = state.core_y if state.core_y else state.grid_height // 2

        self._maze_plan = []

        # Create a ring around the core with one opening
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                x, y = center_x + dx, center_y + dy
                # Skip the opening (top)
                if dx == 0 and dy == -2:
                    continue
                # Skip the core itself
                if dx == 0 and dy == 0:
                    continue
                if 0 <= x < state.grid_width and 0 <= y < state.grid_height:
                    self._maze_plan.append((x, y))

        logger.info(f"Generated maze plan with {len(self._maze_plan)} positions")

    def _get_turret_for_phase(self, wave: int) -> TurretType:
        """Get the best turret type for the current game phase."""
        if wave <= self.EARLY_GAME_END:
            return self.EARLY_GAME_PRIORITY[0]
        elif wave <= self.MID_GAME_END:
            return self.MID_GAME_PRIORITY[0]
        else:
            return self.LATE_GAME_PRIORITY[0]

    def _can_afford(self, state: GameState, turret: TurretType) -> bool:
        """Check if we can afford a turret."""
        cost = self.TURRET_COSTS.get(turret, 100)
        return state.money >= cost

    def _find_placement_opportunity(self, state: GameState) -> Optional[BotAction]:
        """Find a good spot to place a new turret."""
        turret = self._get_turret_for_phase(state.wave)
        if not self._can_afford(state, turret):
            return None

        # Look for empty cells along enemy path
        best_cell = self._find_best_empty_cell(state)
        if best_cell:
            return BotAction(
                action=Action.PLACE_TURRET,
                x=best_cell.x,
                y=best_cell.y,
                turret_type=turret,
            )

        return None

    def _find_best_empty_cell(self, state: GameState) -> Optional[CellState]:
        """Find the best empty cell for turret placement."""
        # Prioritize cells near the path/enemies
        for row in state.cells:
            for cell in row:
                if (not cell.turret or cell.turret == TurretType.EMPTY) and cell.is_path:
                    # Check if adjacent to existing turrets (extend maze)
                    if self._has_adjacent_turret(state, cell.x, cell.y):
                        return cell
        return None

    def _has_adjacent_turret(self, state: GameState, x: int, y: int) -> bool:
        """Check if a cell has an adjacent turret."""
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nx, ny = x + dx, y + dy
            if 0 <= ny < len(state.cells) and 0 <= nx < len(state.cells[ny]):
                cell = state.cells[ny][nx]
                if cell.turret and cell.turret != TurretType.EMPTY:
                    return True
        return False

    def _find_upgrade_opportunity(self, state: GameState) -> Optional[BotAction]:
        """Find a turret worth upgrading."""
        # Upgrade cost is typically turret_cost * level
        # Prioritize upgrading MOAT and Temporal in late game
        best_turret = None
        best_priority = -1

        priority_list = self._get_upgrade_priority(state.wave)

        for row in state.cells:
            for cell in row:
                if cell.turret and cell.turret in priority_list:
                    priority = len(priority_list) - priority_list.index(cell.turret)
                    if priority > best_priority:
                        best_priority = priority
                        best_turret = cell

        if best_turret:
            return BotAction(
                action=Action.UPGRADE_TURRET,
                x=best_turret.x,
                y=best_turret.y,
            )

        return None

    def _get_upgrade_priority(self, wave: int) -> list[TurretType]:
        """Get turret upgrade priority for current wave."""
        if wave <= self.EARLY_GAME_END:
            return self.EARLY_GAME_PRIORITY
        elif wave <= self.MID_GAME_END:
            return self.MID_GAME_PRIORITY
        else:
            return self.LATE_GAME_PRIORITY

    def pathfind(
        self, state: GameState, start: tuple[int, int], end: tuple[int, int]
    ) -> Optional[list[tuple[int, int]]]:
        """BFS pathfinding to check if enemies can reach core."""
        if not state.cells:
            return None

        queue = deque([start])
        visited = {start}
        parent = {start: None}

        while queue:
            current = queue.popleft()

            if current == end:
                # Reconstruct path
                path = []
                while current:
                    path.append(current)
                    current = parent[current]
                return path[::-1]

            x, y = current
            for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nx, ny = x + dx, y + dy
                if (
                    0 <= ny < len(state.cells)
                    and 0 <= nx < len(state.cells[ny])
                    and (nx, ny) not in visited
                ):
                    cell = state.cells[ny][nx]
                    # Can move through if no turret
                    if not cell.turret or cell.turret == TurretType.EMPTY:
                        visited.add((nx, ny))
                        parent[(nx, ny)] = current
                        queue.append((nx, ny))

        return None  # No path found
