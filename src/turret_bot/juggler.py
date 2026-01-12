"""Tower rotation and swap optimization for tower defense positioning."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from turret_bot.models import CellState, GameState, TurretType

if TYPE_CHECKING:
    pass


# Tower classification constants
SLOW_TOWERS: frozenset[TurretType] = frozenset({
    TurretType.CRYO,
    TurretType.TEMPORAL,
    TurretType.MOAT,
})

DAMAGE_TOWERS: frozenset[TurretType] = frozenset({
    TurretType.PLASMA,
    TurretType.SCATTER,
    TurretType.LASER,
})

# Scoring weights
SYNERGY_BONUS: float = 0.20
DEFAULT_TOWER_RANGE: int = 2
SYNERGY_RADIUS: int = 3


@dataclass(frozen=True, slots=True)
class TowerSwap:
    """Represents a potential tower swap operation.

    Attributes:
        from_pos: Grid position of the first tower (x, y).
        to_pos: Grid position of the second tower (x, y).
        benefit_score: Expected score improvement from this swap.
    """
    from_pos: tuple[int, int]
    to_pos: tuple[int, int]
    benefit_score: float

    def __repr__(self) -> str:
        return (
            f"TowerSwap({self.from_pos} <-> {self.to_pos}, "
            f"benefit={self.benefit_score:.3f})"
        )


class TowerJuggler:
    """Optimizes tower positions through intelligent swapping.

    Analyzes current tower placements and identifies beneficial swaps
    that maximize damage output through strategic positioning:
    - Slow towers near chokepoints and the core
    - Damage towers with maximum path coverage
    - Synergistic tower combinations

    Example:
        >>> juggler = TowerJuggler(game_state)
        >>> scores = juggler.analyze_placements()
        >>> swaps = juggler.find_optimal_swaps(max_swaps=3)
        >>> for swap in swaps:
        ...     print(f"Swap {swap.from_pos} with {swap.to_pos}")
    """

    def __init__(
        self,
        game_state: GameState,
        path_cells: set[tuple[int, int]] | None = None,
    ) -> None:
        """Initialize the TowerJuggler with game state.

        Args:
            game_state: Current game state containing grid and tower info.
            path_cells: Optional pre-computed set of path cell coordinates.
                If not provided, path cells are extracted from game_state.
        """
        self._game_state = game_state
        self._core_pos = (game_state.core_x, game_state.core_y)

        # Build path cells set if not provided
        if path_cells is not None:
            self._path_cells = path_cells
        else:
            self._path_cells = self._extract_path_cells()

        # Cache tower positions for efficient lookup
        self._tower_positions: dict[tuple[int, int], TurretType] = {}
        self._tower_levels: dict[tuple[int, int], int] = {}
        self._build_tower_cache()

    def _extract_path_cells(self) -> set[tuple[int, int]]:
        """Extract path cell coordinates from game state."""
        path_cells: set[tuple[int, int]] = set()
        for row in self._game_state.cells:
            for cell in row:
                if cell.is_path:
                    path_cells.add((cell.x, cell.y))
        return path_cells

    def _build_tower_cache(self) -> None:
        """Build cache of tower positions and types."""
        for row in self._game_state.cells:
            for cell in row:
                if cell.turret is not None and cell.turret not in (
                    TurretType.EMPTY,
                    TurretType.UNKNOWN,
                ):
                    pos = (cell.x, cell.y)
                    self._tower_positions[pos] = cell.turret
                    self._tower_levels[pos] = cell.turret_level

    def analyze_placements(self) -> dict[tuple[int, int], float]:
        """Score each tower position based on placement quality.

        Evaluates how well each tower is positioned considering:
        - Path coverage (enemies in range)
        - Distance to core (for slow towers)
        - Synergy with nearby towers

        Returns:
            Dictionary mapping tower positions to scores (0.0 to 1.0).
            Higher scores indicate better placement.
        """
        scores: dict[tuple[int, int], float] = {}

        for pos, turret_type in self._tower_positions.items():
            raw_score = self._calculate_position_score(pos, turret_type)
            # Normalize to 0-1 range (scores can exceed 1.0 with synergy)
            normalized = min(1.0, max(0.0, raw_score))
            scores[pos] = normalized

        return scores

    def find_optimal_swaps(self, max_swaps: int = 5) -> list[TowerSwap]:
        """Find tower swaps that would improve overall effectiveness.

        Evaluates all possible tower pairs and identifies swaps that
        would increase the total score. Swaps are ranked by benefit.

        Args:
            max_swaps: Maximum number of swap recommendations to return.

        Returns:
            List of TowerSwap objects sorted by benefit (highest first).
            Only includes swaps with positive benefit.
        """
        if len(self._tower_positions) < 2:
            return []

        candidates: list[TowerSwap] = []
        positions = list(self._tower_positions.keys())

        # Evaluate all pairs
        for i, pos_a in enumerate(positions):
            for pos_b in positions[i + 1:]:
                swap = self._evaluate_swap(pos_a, pos_b)
                if swap is not None and swap.benefit_score > 0:
                    candidates.append(swap)

        # Sort by benefit descending and return top N
        candidates.sort(key=lambda s: s.benefit_score, reverse=True)
        return candidates[:max_swaps]

    def _evaluate_swap(
        self,
        pos_a: tuple[int, int],
        pos_b: tuple[int, int],
    ) -> TowerSwap | None:
        """Evaluate the benefit of swapping two towers.

        Args:
            pos_a: Position of first tower.
            pos_b: Position of second tower.

        Returns:
            TowerSwap if beneficial, None if towers are same type.
        """
        type_a = self._tower_positions[pos_a]
        type_b = self._tower_positions[pos_b]

        # No benefit in swapping identical tower types
        if type_a == type_b:
            return None

        # Current scores
        current_score_a = self._calculate_position_score(pos_a, type_a)
        current_score_b = self._calculate_position_score(pos_b, type_b)
        current_total = current_score_a + current_score_b

        # Scores after swap (type_a at pos_b, type_b at pos_a)
        swapped_score_a = self._calculate_position_score(pos_b, type_a)
        swapped_score_b = self._calculate_position_score(pos_a, type_b)
        swapped_total = swapped_score_a + swapped_score_b

        benefit = swapped_total - current_total

        return TowerSwap(
            from_pos=pos_a,
            to_pos=pos_b,
            benefit_score=benefit,
        )

    def _calculate_position_score(
        self,
        pos: tuple[int, int],
        turret_type: TurretType,
    ) -> float:
        """Calculate the effectiveness score for a turret at a position.

        Scoring factors:
        - Slow towers: Prefer positions near core with high path coverage
        - Damage towers: Prefer high path coverage with synergy to slow towers

        Args:
            pos: Grid position (x, y).
            turret_type: Type of turret to evaluate.

        Returns:
            Score value (typically 0.0 to 1.0+, can exceed 1.0 with synergy).
        """
        if turret_type in (TurretType.EMPTY, TurretType.UNKNOWN):
            return 0.0

        path_coverage = self._calculate_path_coverage(pos)
        synergy_bonus = self._calculate_synergy_bonus(pos, turret_type)

        # Normalize path coverage (assume max useful coverage is ~12 cells)
        max_coverage = 12.0
        coverage_score = min(1.0, path_coverage / max_coverage)

        if turret_type in SLOW_TOWERS:
            # Slow towers benefit from being near core and having coverage
            core_distance = self._distance_to_core(pos)
            # Normalize distance (assume max useful distance is ~15)
            max_distance = 15.0
            proximity_score = max(0.0, 1.0 - (core_distance / max_distance))

            # Weight: 40% coverage, 40% proximity to core, 20% synergy
            base_score = 0.4 * coverage_score + 0.4 * proximity_score
            return base_score * (1.0 + synergy_bonus)

        elif turret_type in DAMAGE_TOWERS:
            # Damage towers prioritize path coverage and synergy with slow towers
            # Weight: 70% coverage, 10% proximity, 20% synergy
            core_distance = self._distance_to_core(pos)
            max_distance = 15.0
            proximity_score = max(0.0, 1.0 - (core_distance / max_distance))

            base_score = 0.7 * coverage_score + 0.1 * proximity_score
            return base_score * (1.0 + synergy_bonus)

        else:
            # Unknown tower type - just use coverage
            return coverage_score

    def _calculate_path_coverage(self, pos: tuple[int, int]) -> int:
        """Count path cells within tower range.

        Args:
            pos: Tower position (x, y).

        Returns:
            Number of path cells within DEFAULT_TOWER_RANGE.
        """
        x, y = pos
        count = 0

        for dx in range(-DEFAULT_TOWER_RANGE, DEFAULT_TOWER_RANGE + 1):
            for dy in range(-DEFAULT_TOWER_RANGE, DEFAULT_TOWER_RANGE + 1):
                if dx == 0 and dy == 0:
                    continue

                # Use Euclidean distance for circular range
                if math.sqrt(dx * dx + dy * dy) <= DEFAULT_TOWER_RANGE:
                    check_pos = (x + dx, y + dy)
                    if check_pos in self._path_cells:
                        count += 1

        return count

    def _calculate_synergy_bonus(
        self,
        pos: tuple[int, int],
        turret_type: TurretType,
    ) -> float:
        """Calculate synergy bonus from nearby complementary towers.

        Slow towers gain bonus from nearby damage towers and vice versa.

        Args:
            pos: Tower position (x, y).
            turret_type: Type of tower being evaluated.

        Returns:
            Synergy multiplier (0.0 if no synergy, SYNERGY_BONUS per adjacent
            complementary tower).
        """
        if turret_type in (TurretType.EMPTY, TurretType.UNKNOWN):
            return 0.0

        nearby = self._get_nearby_towers(pos, radius=SYNERGY_RADIUS)

        # Determine what types provide synergy
        if turret_type in SLOW_TOWERS:
            synergy_types = DAMAGE_TOWERS
        elif turret_type in DAMAGE_TOWERS:
            synergy_types = SLOW_TOWERS
        else:
            return 0.0

        # Count synergistic neighbors
        synergy_count = sum(1 for _, t in nearby if t in synergy_types)

        # Apply diminishing returns (cap at 3 synergies)
        effective_synergies = min(synergy_count, 3)
        return SYNERGY_BONUS * effective_synergies

    def _distance_to_core(self, pos: tuple[int, int]) -> float:
        """Calculate Euclidean distance from position to core.

        Args:
            pos: Grid position (x, y).

        Returns:
            Euclidean distance to the core.
        """
        dx = pos[0] - self._core_pos[0]
        dy = pos[1] - self._core_pos[1]
        return math.sqrt(dx * dx + dy * dy)

    def _get_nearby_towers(
        self,
        pos: tuple[int, int],
        radius: int = 3,
    ) -> list[tuple[tuple[int, int], TurretType]]:
        """Get all towers within a given radius.

        Args:
            pos: Center position (x, y).
            radius: Maximum Euclidean distance to search.

        Returns:
            List of (position, turret_type) tuples for nearby towers.
            Does not include the tower at pos itself.
        """
        x, y = pos
        nearby: list[tuple[tuple[int, int], TurretType]] = []

        for tower_pos, turret_type in self._tower_positions.items():
            if tower_pos == pos:
                continue

            dx = tower_pos[0] - x
            dy = tower_pos[1] - y
            distance = math.sqrt(dx * dx + dy * dy)

            if distance <= radius:
                nearby.append((tower_pos, turret_type))

        return nearby

    def get_tower_at(self, pos: tuple[int, int]) -> TurretType | None:
        """Get the turret type at a position.

        Args:
            pos: Grid position (x, y).

        Returns:
            TurretType if tower exists at position, None otherwise.
        """
        return self._tower_positions.get(pos)

    def get_all_towers(self) -> dict[tuple[int, int], TurretType]:
        """Get all tower positions and types.

        Returns:
            Dictionary mapping positions to turret types.
        """
        return dict(self._tower_positions)

    def __repr__(self) -> str:
        return (
            f"TowerJuggler(towers={len(self._tower_positions)}, "
            f"path_cells={len(self._path_cells)})"
        )
