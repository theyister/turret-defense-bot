"""Maze builder for tower defense path optimization.

This module provides algorithms for generating optimal tower placements
that maximize enemy path length while ensuring all spawn points remain
connected to the core.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .models import TurretType


@dataclass(frozen=True, slots=True)
class TowerPlacement:
    """Represents a planned tower placement.

    Attributes:
        x: Grid x-coordinate for placement.
        y: Grid y-coordinate for placement.
        tower_type: Type of tower to place.
        priority: Placement order priority (lower = place first).
    """

    x: int
    y: int
    tower_type: TurretType
    priority: int

    def __lt__(self, other: TowerPlacement) -> bool:
        """Compare by priority for sorting."""
        return self.priority < other.priority


class MazeBuilder:
    """Generates optimal tower placements for maze-based tower defense.

    The builder uses pathfinding to ensure all spawn points remain connected
    to the core while maximizing the total path length enemies must travel.

    Tower type assignment is based on position analysis:
    - CRYO/TEMPORAL at chokepoints for maximum slow exposure
    - PLASMA at curves for high damage opportunities
    - SCATTER for early path coverage
    - MOAT at single-width corridors

    Attributes:
        grid_width: Width of the game grid.
        grid_height: Height of the game grid.
        core_x: X-coordinate of the core.
        core_y: Y-coordinate of the core.
        spawn_points: List of enemy spawn point coordinates.
    """

    # Tower assignment constants
    TOWER_RANGE = 2  # Range for path exposure calculation
    CHOKEPOINT_THRESHOLD = 4  # Minimum exposure for chokepoint classification
    NEAR_CORE_DISTANCE = 5  # Distance threshold for "near core"

    def __init__(
        self,
        grid_width: int,
        grid_height: int,
        core_x: int,
        core_y: int,
        spawn_points: list[tuple[int, int]] | None = None,
    ) -> None:
        """Initialize the maze builder.

        Args:
            grid_width: Width of the game grid.
            grid_height: Height of the game grid.
            core_x: X-coordinate of the core.
            core_y: Y-coordinate of the core.
            spawn_points: Optional list of spawn point coordinates.
                         Defaults to edge cells if not provided.
        """
        self.grid_width = grid_width
        self.grid_height = grid_height
        self.core_x = core_x
        self.core_y = core_y
        self.spawn_points = spawn_points if spawn_points else self._find_spawn_points()

    def build_optimal_maze(self) -> list[TowerPlacement]:
        """Generate optimal tower placements for maximum path length.

        Uses a greedy algorithm that:
        1. Generates candidate positions from spiral and zigzag patterns
        2. Iteratively adds placements that maximize path length
        3. Ensures all spawn points remain connected to core
        4. Assigns optimal tower types based on position analysis

        Returns:
            Ordered list of TowerPlacement objects, sorted by priority.
        """
        blocked: set[tuple[int, int]] = set()
        tower_positions: list[tuple[int, int]] = []

        # Generate candidate positions from both patterns
        candidates = self._generate_combined_candidates()

        # Core cannot be blocked
        core_pos = (self.core_x, self.core_y)

        # Greedily add towers that maximize path length
        current_path_length = self._calculate_path_length(blocked)

        for pos in candidates:
            if pos == core_pos:
                continue
            if pos in blocked:
                continue

            # Test if this placement is valid and improves path length
            test_blocked = blocked | {pos}

            if not self._is_valid_placement(pos, blocked):
                continue

            new_path_length = self._calculate_path_length(test_blocked)

            # Accept if path length increases or stays same (maze structure)
            if new_path_length >= current_path_length:
                blocked.add(pos)
                tower_positions.append(pos)
                current_path_length = new_path_length

        # Calculate path cells for tower type assignment
        path_cells = self._calculate_all_path_cells(blocked)

        # Assign tower types based on position analysis
        return self._assign_tower_types(tower_positions, path_cells)

    def _find_spawn_points(self) -> list[tuple[int, int]]:
        """Determine default spawn points at grid edges.

        Returns:
            List of (x, y) coordinates for edge cells that can spawn enemies.
        """
        spawn_points: list[tuple[int, int]] = []

        # Top and bottom edges
        for x in range(self.grid_width):
            spawn_points.append((x, 0))
            spawn_points.append((x, self.grid_height - 1))

        # Left and right edges (excluding corners already added)
        for y in range(1, self.grid_height - 1):
            spawn_points.append((0, y))
            spawn_points.append((self.grid_width - 1, y))

        return spawn_points

    def _bfs_path(
        self,
        start: tuple[int, int],
        blocked: set[tuple[int, int]],
    ) -> list[tuple[int, int]] | None:
        """Find shortest path from start to core avoiding blocked cells.

        Uses breadth-first search to find the shortest valid path.

        Args:
            start: Starting (x, y) coordinate.
            blocked: Set of coordinates that cannot be traversed.

        Returns:
            List of coordinates forming the path from start to core,
            or None if no valid path exists.
        """
        target = (self.core_x, self.core_y)

        if start == target:
            return [start]

        if start in blocked:
            return None

        queue: deque[tuple[int, int]] = deque([start])
        visited: set[tuple[int, int]] = {start}
        parent: dict[tuple[int, int], tuple[int, int] | None] = {start: None}

        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        while queue:
            current = queue.popleft()

            if current == target:
                # Reconstruct path
                path: list[tuple[int, int]] = []
                node: tuple[int, int] | None = current
                while node is not None:
                    path.append(node)
                    node = parent[node]
                path.reverse()
                return path

            x, y = current
            for dx, dy in directions:
                nx, ny = x + dx, y + dy
                neighbor = (nx, ny)

                if (
                    0 <= nx < self.grid_width
                    and 0 <= ny < self.grid_height
                    and neighbor not in visited
                    and neighbor not in blocked
                ):
                    visited.add(neighbor)
                    parent[neighbor] = current
                    queue.append(neighbor)

        return None  # No path found

    def _calculate_path_length(self, blocked: set[tuple[int, int]]) -> int:
        """Calculate total path length from all spawn points to core.

        Args:
            blocked: Set of coordinates that cannot be traversed.

        Returns:
            Sum of path lengths from all reachable spawn points.
            Returns 0 if any spawn point has no valid path.
        """
        total_length = 0

        for spawn in self.spawn_points:
            path = self._bfs_path(spawn, blocked)
            if path is None:
                # Invalid configuration - at least one spawn cannot reach core
                return 0
            total_length += len(path)

        return total_length

    def _is_valid_placement(
        self,
        pos: tuple[int, int],
        blocked: set[tuple[int, int]],
    ) -> bool:
        """Check if placing a tower keeps all paths valid.

        Args:
            pos: Position to test for tower placement.
            blocked: Current set of blocked coordinates.

        Returns:
            True if all spawn points can still reach core after placement.
        """
        x, y = pos

        # Cannot place outside grid
        if not (0 <= x < self.grid_width and 0 <= y < self.grid_height):
            return False

        # Cannot place on core
        if pos == (self.core_x, self.core_y):
            return False

        # Cannot place on spawn point
        if pos in self.spawn_points:
            return False

        # Test with this position blocked
        test_blocked = blocked | {pos}

        # All spawn points must still have valid paths
        for spawn in self.spawn_points:
            if self._bfs_path(spawn, test_blocked) is None:
                return False

        return True

    def _generate_spiral_pattern(self) -> list[tuple[int, int]]:
        """Generate a spiral maze pattern emanating from the core.

        Creates positions in a clockwise spiral pattern, useful for
        forcing enemies to navigate around a central defense.

        Returns:
            List of (x, y) coordinates in spiral order from core outward.
        """
        positions: list[tuple[int, int]] = []
        visited: set[tuple[int, int]] = set()

        # Start from core and spiral outward
        cx, cy = self.core_x, self.core_y

        # Direction vectors for clockwise spiral: right, down, left, up
        directions = [(1, 0), (0, 1), (-1, 0), (0, -1)]
        dir_idx = 0
        steps_in_direction = 1
        steps_taken = 0
        direction_changes = 0

        x, y = cx, cy
        max_positions = self.grid_width * self.grid_height

        while len(positions) < max_positions:
            # Move in current direction
            dx, dy = directions[dir_idx]
            x, y = x + dx, y + dy
            steps_taken += 1

            if 0 <= x < self.grid_width and 0 <= y < self.grid_height:
                if (x, y) not in visited:
                    visited.add((x, y))
                    positions.append((x, y))

            # Check if we need to turn
            if steps_taken >= steps_in_direction:
                steps_taken = 0
                direction_changes += 1
                dir_idx = (dir_idx + 1) % 4

                # Increase steps every two turns
                if direction_changes % 2 == 0:
                    steps_in_direction += 1

            # Safety check
            if steps_in_direction > max(self.grid_width, self.grid_height) * 2:
                break

        return positions

    def _generate_zigzag_pattern(self) -> list[tuple[int, int]]:
        """Generate a zigzag maze pattern for long corridor creation.

        Creates horizontal corridors with alternating openings, forcing
        enemies to traverse the full width multiple times.

        Returns:
            List of (x, y) coordinates forming zigzag walls.
        """
        positions: list[tuple[int, int]] = []

        # Create horizontal barriers with alternating gaps
        gap_left = True

        for y in range(2, self.grid_height - 2, 3):
            if gap_left:
                # Wall from right to left, gap on left
                for x in range(self.grid_width - 2, 1, -1):
                    positions.append((x, y))
            else:
                # Wall from left to right, gap on right
                for x in range(2, self.grid_width - 2):
                    positions.append((x, y))

            gap_left = not gap_left

        return positions

    def _generate_combined_candidates(self) -> list[tuple[int, int]]:
        """Combine spiral and zigzag patterns for candidate positions.

        Merges both patterns, prioritizing positions that appear in both
        or are closer to the core.

        Returns:
            Deduplicated list of candidate positions.
        """
        spiral = self._generate_spiral_pattern()
        zigzag = self._generate_zigzag_pattern()

        # Use dict to preserve order while deduplicating
        seen: dict[tuple[int, int], int] = {}

        # Add spiral positions first (near core gets priority)
        for i, pos in enumerate(spiral):
            if pos not in seen:
                seen[pos] = i

        # Add zigzag positions
        for pos in zigzag:
            if pos not in seen:
                seen[pos] = len(seen)

        return list(seen.keys())

    def _calculate_all_path_cells(
        self,
        blocked: set[tuple[int, int]],
    ) -> set[tuple[int, int]]:
        """Calculate all cells that are part of any enemy path.

        Args:
            blocked: Set of blocked coordinates.

        Returns:
            Set of all coordinates that appear in at least one path.
        """
        path_cells: set[tuple[int, int]] = set()

        for spawn in self.spawn_points:
            path = self._bfs_path(spawn, blocked)
            if path:
                path_cells.update(path)

        return path_cells

    def _calculate_path_exposure(
        self,
        pos: tuple[int, int],
        path_cells: set[tuple[int, int]],
    ) -> int:
        """Calculate how many path cells a tower at pos can affect.

        Args:
            pos: Tower position.
            path_cells: Set of cells that are part of enemy paths.

        Returns:
            Count of path cells within tower range.
        """
        x, y = pos
        exposure = 0

        for dx in range(-self.TOWER_RANGE, self.TOWER_RANGE + 1):
            for dy in range(-self.TOWER_RANGE, self.TOWER_RANGE + 1):
                if dx == 0 and dy == 0:
                    continue
                # Use Manhattan distance for range check
                if abs(dx) + abs(dy) <= self.TOWER_RANGE:
                    neighbor = (x + dx, y + dy)
                    if neighbor in path_cells:
                        exposure += 1

        return exposure

    def _distance_to_core(self, pos: tuple[int, int]) -> float:
        """Calculate Euclidean distance from position to core.

        Args:
            pos: Position to measure from.

        Returns:
            Euclidean distance to core.
        """
        dx = pos[0] - self.core_x
        dy = pos[1] - self.core_y
        return (dx * dx + dy * dy) ** 0.5

    def _is_chokepoint(
        self,
        pos: tuple[int, int],
        blocked: set[tuple[int, int]],
    ) -> bool:
        """Determine if a position is at a chokepoint.

        A chokepoint is where the path must pass through a narrow corridor.

        Args:
            pos: Position to check.
            blocked: Set of blocked coordinates.

        Returns:
            True if the position is at a chokepoint.
        """
        x, y = pos
        open_neighbors = 0
        directions = [(-1, 0), (1, 0), (0, -1), (0, 1)]

        for dx, dy in directions:
            nx, ny = x + dx, y + dy
            neighbor = (nx, ny)

            if (
                0 <= nx < self.grid_width
                and 0 <= ny < self.grid_height
                and neighbor not in blocked
            ):
                open_neighbors += 1

        # Chokepoint if only 2 open neighbors (corridor)
        return open_neighbors <= 2

    def _assign_tower_types(
        self,
        positions: list[tuple[int, int]],
        path_cells: set[tuple[int, int]],
    ) -> list[TowerPlacement]:
        """Assign optimal tower types based on position analysis.

        Tower assignment logic:
        - High exposure + near core = CRYO or TEMPORAL (slow effects)
        - High exposure + far from core = SCATTER or PLASMA (damage)
        - Chokepoints (corridors) = MOAT
        - Low exposure positions = LASER (range)

        Args:
            positions: List of tower positions.
            path_cells: Set of cells that are part of enemy paths.

        Returns:
            List of TowerPlacement objects with assigned types and priorities.
        """
        placements: list[TowerPlacement] = []
        blocked = set(positions)

        # Track how many of each type we've assigned for variety
        type_counts: dict[TurretType, int] = {
            TurretType.CRYO: 0,
            TurretType.TEMPORAL: 0,
            TurretType.PLASMA: 0,
            TurretType.SCATTER: 0,
            TurretType.MOAT: 0,
            TurretType.LASER: 0,
        }

        for priority, pos in enumerate(positions):
            exposure = self._calculate_path_exposure(pos, path_cells)
            distance = self._distance_to_core(pos)
            is_choke = self._is_chokepoint(pos, blocked - {pos})

            tower_type = self._select_tower_type(
                exposure=exposure,
                distance=distance,
                is_chokepoint=is_choke,
                type_counts=type_counts,
            )

            type_counts[tower_type] += 1

            placements.append(
                TowerPlacement(
                    x=pos[0],
                    y=pos[1],
                    tower_type=tower_type,
                    priority=priority,
                )
            )

        return placements

    def _select_tower_type(
        self,
        exposure: int,
        distance: float,
        is_chokepoint: bool,
        type_counts: dict[TurretType, int],
    ) -> TurretType:
        """Select the optimal tower type for a position.

        Args:
            exposure: Number of path cells within range.
            distance: Distance to core.
            is_chokepoint: Whether position is at a chokepoint.
            type_counts: Current counts of each tower type.

        Returns:
            Optimal TurretType for this position.
        """
        near_core = distance <= self.NEAR_CORE_DISTANCE
        high_exposure = exposure >= self.CHOKEPOINT_THRESHOLD

        # Chokepoints get MOAT for area denial
        if is_chokepoint:
            return TurretType.MOAT

        # High exposure + near core = slow effects for max damage time
        if high_exposure and near_core:
            # Alternate between CRYO and TEMPORAL for variety
            if type_counts[TurretType.CRYO] <= type_counts[TurretType.TEMPORAL]:
                return TurretType.CRYO
            return TurretType.TEMPORAL

        # High exposure + far from core = damage dealers
        if high_exposure:
            # Alternate between PLASMA and SCATTER
            if type_counts[TurretType.PLASMA] <= type_counts[TurretType.SCATTER]:
                return TurretType.PLASMA
            return TurretType.SCATTER

        # Near core with low exposure = TEMPORAL for safety slow
        if near_core:
            return TurretType.TEMPORAL

        # Low exposure far from core = SCATTER for early coverage
        # or LASER for range
        if type_counts[TurretType.SCATTER] < type_counts[TurretType.LASER]:
            return TurretType.SCATTER
        return TurretType.LASER
