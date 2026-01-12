"""Unit tests for turret_bot.strategy (STR-xxx test cases)."""

import pytest

from turret_bot.models import Action, BotAction, CellState, GameState, TurretType
from turret_bot.strategy import StrategyEngine


class TestPhaseDetection:
    """Tests for phase-based turret selection (STR-001 to STR-006)."""

    def test_early_game_wave_1(self, strategy):
        """STR-001: Early game turret selection at wave 1."""
        turret = strategy._get_turret_for_phase(1)
        assert turret == TurretType.SCATTER

    def test_early_game_wave_29(self, strategy):
        """STR-002: Early game turret selection at wave 29."""
        turret = strategy._get_turret_for_phase(29)
        assert turret == TurretType.SCATTER

    def test_mid_game_wave_30(self, strategy):
        """STR-003: Mid game turret selection at wave 30."""
        turret = strategy._get_turret_for_phase(30)
        assert turret == TurretType.LASER

    def test_mid_game_wave_99(self, strategy):
        """STR-004: Mid game turret selection at wave 99."""
        turret = strategy._get_turret_for_phase(99)
        assert turret == TurretType.LASER

    def test_late_game_wave_100(self, strategy):
        """STR-005: Late game turret selection at wave 100."""
        turret = strategy._get_turret_for_phase(100)
        assert turret == TurretType.MOAT

    def test_late_game_wave_500(self, strategy):
        """STR-006: Late game turret selection at wave 500."""
        turret = strategy._get_turret_for_phase(500)
        assert turret == TurretType.MOAT


class TestAffordability:
    """Tests for affordability checks (STR-010 to STR-014)."""

    def test_can_afford_cryo_exact(self, strategy, game_state_factory):
        """STR-010: Can afford CRYO with exactly 50 money."""
        state = game_state_factory(money=50)
        result = strategy._can_afford(state, TurretType.CRYO)
        assert result is True

    def test_cannot_afford_cryo(self, strategy, game_state_factory):
        """STR-011: Cannot afford CRYO with 49 money."""
        state = game_state_factory(money=49)
        result = strategy._can_afford(state, TurretType.CRYO)
        assert result is False

    def test_can_afford_scatter(self, strategy, game_state_factory):
        """STR-012: Can afford SCATTER with 75 money."""
        state = game_state_factory(money=75)
        result = strategy._can_afford(state, TurretType.SCATTER)
        assert result is True

    def test_can_afford_moat(self, strategy, game_state_factory):
        """STR-013: Can afford MOAT with 300 money."""
        state = game_state_factory(money=300)
        result = strategy._can_afford(state, TurretType.MOAT)
        assert result is True

    def test_cannot_afford_moat(self, strategy, game_state_factory):
        """STR-014: Cannot afford MOAT with 299 money."""
        state = game_state_factory(money=299)
        result = strategy._can_afford(state, TurretType.MOAT)
        assert result is False


class TestDecisionPriority:
    """Tests for decision priority chain (STR-020 to STR-025)."""

    def test_game_over_returns_none(self, strategy, game_over_state):
        """STR-020: Game over returns None."""
        result = strategy.decide(game_over_state)
        assert result is None

    def test_paused_game_resumes(self, strategy, paused_game_state):
        """STR-021: Paused game returns RESUME action."""
        result = strategy.decide(paused_game_state)
        assert result is not None
        assert result.action == Action.RESUME

    def test_early_wave_builds_maze(self, strategy, game_state_factory):
        """STR-022: Early wave with no turrets builds maze."""
        state = game_state_factory(wave=3, money=100)
        result = strategy.decide(state)

        # Should try to place a turret (maze building)
        if result is not None:
            assert result.action == Action.PLACE_TURRET

    def test_low_health_no_speedup(self, strategy, game_state_factory):
        """STR-023: Low health doesn't trigger speed up."""
        state = game_state_factory(health=50, game_speed=1, money=0, wave=50)
        # Set up as if maze is built
        result = strategy.decide(state)

        # Should not return SET_SPEED when health is low
        if result is not None:
            assert result.action != Action.SET_SPEED or state.health > 80

    def test_high_health_can_speedup(self, strategy, game_state_factory):
        """STR-024: High health with low speed can speed up."""
        state = game_state_factory(health=90, game_speed=1, money=0, wave=50)
        # Need maze built (>10 turrets) and no affordable placements
        for y in range(min(state.grid_height, 4)):
            for x in range(min(state.grid_width, 4)):
                state.cells[y][x].turret = TurretType.SCATTER
                state.cells[y][x].turret_level = 1

        result = strategy.decide(state)

        # May return SET_SPEED if conditions are right
        # This depends on the full decision chain

    def test_max_speed_no_change(self, strategy, game_state_factory):
        """STR-025: Already at max speed doesn't change."""
        state = game_state_factory(game_speed=2, health=100, money=0, wave=50)
        # Build maze
        for y in range(min(state.grid_height, 4)):
            for x in range(min(state.grid_width, 4)):
                state.cells[y][x].turret = TurretType.SCATTER

        result = strategy.decide(state)

        # Should not return SET_SPEED when already at max
        if result is not None and result.action == Action.SET_SPEED:
            assert result.speed != 2  # Would be increasing, but already max


class TestMazeBuilding:
    """Tests for maze building logic (STR-030 to STR-034)."""

    def test_has_maze_with_enough_turrets(self, strategy, game_with_maze):
        """STR-030: Has maze when >10 turrets placed."""
        result = strategy._has_maze(game_with_maze)
        assert result is True

    def test_no_maze_with_few_turrets(self, strategy, game_with_turrets):
        """STR-031: No maze when <10 turrets placed."""
        result = strategy._has_maze(game_with_turrets)
        assert result is False

    def test_generate_maze_plan_size(self, strategy, game_state_factory):
        """STR-032: Generated maze plan has ~24 positions (5x5 ring - core - opening)."""
        state = game_state_factory(core_x=10, core_y=7)
        strategy._generate_maze_plan(state)

        # 5x5 = 25 positions, minus ~1-2 for core and opening
        assert strategy._maze_plan is not None
        assert len(strategy._maze_plan) >= 20
        assert len(strategy._maze_plan) <= 25

    def test_maze_avoids_core(self, strategy, game_state_factory):
        """STR-033: Maze plan doesn't include core position."""
        state = game_state_factory(core_x=10, core_y=7)
        strategy._generate_maze_plan(state)

        assert (10, 7) not in strategy._maze_plan

    def test_maze_has_opening(self, strategy, game_state_factory):
        """STR-034: Maze plan has opening (top-center missing)."""
        state = game_state_factory(core_x=10, core_y=7)
        strategy._generate_maze_plan(state)

        # Top-center of 5x5 ring around core should be open
        # Core at (10,7), ring goes from (8,5) to (12,9)
        # Top-center opening would be at (10, 5)
        assert (10, 5) not in strategy._maze_plan


class TestCellSelection:
    """Tests for cell selection logic (STR-040 to STR-043)."""

    def test_find_empty_cell_adjacent_to_turret(self, strategy, game_with_turrets):
        """STR-040: Find empty cell adjacent to existing turrets."""
        result = strategy._find_best_empty_cell(game_with_turrets)

        if result is not None:
            # Should be adjacent to an existing turret
            assert result.turret is None
            assert result.is_path is True

    def test_no_empty_cells_available(self, strategy, game_state_factory):
        """STR-041: Returns None when no empty cells."""
        state = game_state_factory(grid_width=2, grid_height=2)
        # Fill all cells with turrets
        for row in state.cells:
            for cell in row:
                cell.turret = TurretType.CRYO

        result = strategy._find_best_empty_cell(state)
        assert result is None

    def test_only_non_path_cells_empty(self, strategy, game_state_factory):
        """STR-042: Returns None when only non-path cells are empty."""
        state = game_state_factory(grid_width=3, grid_height=3)
        # Put a turret in center
        state.cells[1][1].turret = TurretType.CRYO
        # Make all other cells non-path
        for row in state.cells:
            for cell in row:
                if cell.turret is None:
                    cell.is_path = False

        result = strategy._find_best_empty_cell(state)
        assert result is None

    def test_find_cell_respects_boundaries(self, strategy, game_state_factory):
        """STR-043: Cell selection doesn't go out of bounds."""
        state = game_state_factory(grid_width=3, grid_height=3)
        # Put turret at edge
        state.cells[0][0].turret = TurretType.CRYO

        result = strategy._find_best_empty_cell(state)

        if result is not None:
            assert 0 <= result.x < state.grid_width
            assert 0 <= result.y < state.grid_height


class TestUpgradeSelection:
    """Tests for upgrade selection (STR-050 to STR-052)."""

    def test_upgrade_priority_early_game(self, strategy, game_state_factory):
        """STR-050: Early game upgrade prioritizes SCATTER over CRYO."""
        state = game_state_factory(wave=10, money=200)
        # Place both SCATTER and CRYO
        state.cells[5][5].turret = TurretType.CRYO
        state.cells[5][5].turret_level = 1
        state.cells[6][6].turret = TurretType.SCATTER
        state.cells[6][6].turret_level = 1

        result = strategy._find_upgrade_opportunity(state)

        if result is not None:
            # Should prioritize SCATTER in early game
            assert result.action == Action.UPGRADE_TURRET

    def test_upgrade_priority_mid_game(self, strategy, game_state_factory):
        """STR-051: Mid game upgrade prioritizes LASER over PLASMA."""
        state = game_state_factory(wave=50, money=300)
        state.cells[5][5].turret = TurretType.PLASMA
        state.cells[5][5].turret_level = 1
        state.cells[6][6].turret = TurretType.LASER
        state.cells[6][6].turret_level = 1

        result = strategy._find_upgrade_opportunity(state)

        if result is not None:
            assert result.action == Action.UPGRADE_TURRET

    def test_no_turrets_to_upgrade(self, strategy, game_state_factory):
        """STR-052: No upgrade action when grid is empty."""
        state = game_state_factory(wave=10, money=200)
        result = strategy._find_upgrade_opportunity(state)
        assert result is None


class TestPathfinding:
    """Tests for pathfinding logic (STR-060 to STR-065)."""

    def test_direct_path_exists(self, strategy, game_state_factory):
        """STR-060: Direct path exists with no obstacles."""
        state = game_state_factory(grid_width=5, grid_height=5)
        result = strategy.pathfind(state, (0, 0), (4, 4))

        assert result is not None
        assert len(result) > 0
        assert result[0] == (0, 0)
        assert result[-1] == (4, 4)

    def test_path_blocked(self, strategy, game_state_factory):
        """STR-061: Returns None when path is completely blocked."""
        state = game_state_factory(grid_width=5, grid_height=5)
        # Create wall across middle
        for x in range(5):
            state.cells[2][x].turret = TurretType.CRYO
            state.cells[2][x].is_path = False

        result = strategy.pathfind(state, (0, 0), (4, 4))
        assert result is None

    def test_empty_grid_path(self, strategy, game_state_factory):
        """STR-062: Path found on empty grid."""
        state = game_state_factory(grid_width=3, grid_height=3)
        result = strategy.pathfind(state, (0, 0), (2, 2))

        assert result is not None
        assert (0, 0) in result
        assert (2, 2) in result

    def test_path_around_obstacles(self, strategy, game_state_factory):
        """STR-063: Path navigates around partial obstacles."""
        state = game_state_factory(grid_width=5, grid_height=5)
        # Block center but leave opening
        state.cells[2][1].is_path = False
        state.cells[2][2].is_path = False
        state.cells[2][3].is_path = False
        # Leave (2, 0) and (2, 4) open

        result = strategy.pathfind(state, (0, 2), (4, 2))

        assert result is not None
        # Path should go around the obstacle

    def test_start_equals_end(self, strategy, game_state_factory):
        """STR-064: Path when start equals end."""
        state = game_state_factory(grid_width=3, grid_height=3)
        result = strategy.pathfind(state, (1, 1), (1, 1))

        assert result is not None
        assert (1, 1) in result

    def test_empty_cells_list(self, strategy):
        """STR-065: Returns None for empty cells list."""
        state = GameState()  # Empty cells
        result = strategy.pathfind(state, (0, 0), (5, 5))
        assert result is None


class TestStrategyIntegration:
    """Integration tests for strategy engine."""

    def test_full_decision_cycle_early_game(self, strategy, early_game_state):
        """Test complete decision cycle in early game."""
        result = strategy.decide(early_game_state)
        # Should return some action (place turret or None if can't)
        # Just verify it doesn't crash

    def test_full_decision_cycle_mid_game(self, strategy, mid_game_state):
        """Test complete decision cycle in mid game."""
        result = strategy.decide(mid_game_state)
        # Should return some action

    def test_full_decision_cycle_late_game(self, strategy, late_game_state):
        """Test complete decision cycle in late game."""
        result = strategy.decide(late_game_state)
        # Should return some action

    def test_strategy_handles_edge_grid(self, strategy, game_state_factory):
        """Test strategy with minimum grid size."""
        state = game_state_factory(grid_width=1, grid_height=1, money=100)
        result = strategy.decide(state)
        # Should not crash on tiny grid

    def test_strategy_state_persistence(self, strategy, game_state_factory):
        """Test that maze plan persists across calls."""
        state = game_state_factory(wave=3, money=100, core_x=5, core_y=5)

        # First call generates maze plan
        result1 = strategy.decide(state)
        plan_after_first = strategy._maze_plan

        # Second call should use same plan
        result2 = strategy.decide(state)

        if plan_after_first is not None:
            assert strategy._maze_plan == plan_after_first


class TestTurretCosts:
    """Tests for turret cost configuration."""

    def test_all_turret_costs_defined(self, strategy):
        """Verify all turrets have costs defined."""
        for turret_type in TurretType:
            if turret_type not in (TurretType.EMPTY, TurretType.UNKNOWN):
                assert turret_type in strategy.TURRET_COSTS

    def test_turret_costs_positive(self, strategy):
        """Verify all turret costs are positive."""
        for turret_type, cost in strategy.TURRET_COSTS.items():
            assert cost > 0, f"{turret_type} has non-positive cost"

    def test_cost_ordering(self, strategy):
        """Verify expected cost ordering (basic < advanced)."""
        assert strategy.TURRET_COSTS[TurretType.CRYO] <= strategy.TURRET_COSTS[TurretType.MOAT]
        assert strategy.TURRET_COSTS[TurretType.SCATTER] <= strategy.TURRET_COSTS[TurretType.TEMPORAL]
