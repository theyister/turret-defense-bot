"""Unit tests for turret_bot.models (MOD-xxx test cases)."""

import pytest
from pydantic import ValidationError

from turret_bot.models import (
    Action,
    BotAction,
    CellState,
    GameState,
    TurretType,
)


class TestTurretType:
    """Tests for TurretType enum (MOD-001 to MOD-004)."""

    def test_all_turret_types_defined(self):
        """MOD-001: All turret types defined."""
        expected = {"EMPTY", "CRYO", "SCATTER", "LASER", "PLASMA", "TEMPORAL", "MOAT", "UNKNOWN"}
        actual = {t.name for t in TurretType}
        assert actual == expected
        assert len(TurretType) == 8

    def test_turret_type_string_values(self):
        """MOD-002: Turret type string values."""
        assert TurretType.CRYO.value == "cryo"
        assert TurretType.SCATTER.value == "scatter"
        assert TurretType.LASER.value == "laser"
        assert TurretType.PLASMA.value == "plasma"
        assert TurretType.TEMPORAL.value == "temporal"
        assert TurretType.MOAT.value == "moat"
        assert TurretType.EMPTY.value == "empty"
        assert TurretType.UNKNOWN.value == "unknown"

    def test_enum_membership(self):
        """MOD-003: Enum membership."""
        assert "cryo" in TurretType._value2member_map_
        assert "scatter" in TurretType._value2member_map_
        assert "invalid" not in TurretType._value2member_map_

    def test_invalid_turret_type(self):
        """MOD-004: Invalid turret type raises ValueError."""
        with pytest.raises(ValueError):
            TurretType("invalid")


class TestCellState:
    """Tests for CellState model (MOD-010 to MOD-018)."""

    def test_minimal_cell_creation(self):
        """MOD-010: Minimal cell creation with just coordinates."""
        cell = CellState(x=0, y=0)
        assert cell.x == 0
        assert cell.y == 0

    def test_full_cell_creation(self):
        """MOD-011: Full cell creation with all fields."""
        cell = CellState(
            x=5,
            y=10,
            turret=TurretType.CRYO,
            turret_level=3,
            has_enemy=True,
            is_core=False,
            is_path=True,
        )
        assert cell.x == 5
        assert cell.y == 10
        assert cell.turret == TurretType.CRYO
        assert cell.turret_level == 3
        assert cell.has_enemy is True
        assert cell.is_core is False
        assert cell.is_path is True

    def test_default_turret_is_none(self):
        """MOD-012: Default turret is None."""
        cell = CellState(x=0, y=0)
        assert cell.turret is None

    def test_default_turret_level_is_zero(self):
        """MOD-013: Default turret_level is 0."""
        cell = CellState(x=0, y=0)
        assert cell.turret_level == 0

    def test_default_has_enemy_is_false(self):
        """MOD-014: Default has_enemy is False."""
        cell = CellState(x=0, y=0)
        assert cell.has_enemy is False

    def test_default_is_core_is_false(self):
        """MOD-015: Default is_core is False."""
        cell = CellState(x=0, y=0)
        assert cell.is_core is False

    def test_default_is_path_is_true(self):
        """MOD-016: Default is_path is True."""
        cell = CellState(x=0, y=0)
        assert cell.is_path is True

    def test_negative_coordinates_allowed(self):
        """MOD-017: Negative coordinates are allowed (no validation)."""
        cell = CellState(x=-1, y=-1)
        assert cell.x == -1
        assert cell.y == -1

    def test_cell_with_turret(self):
        """MOD-018: Cell with turret assigned."""
        cell = CellState(x=0, y=0, turret=TurretType.CRYO)
        assert cell.turret == TurretType.CRYO


class TestGameState:
    """Tests for GameState model (MOD-020 to MOD-028)."""

    def test_default_money_is_zero(self):
        """MOD-020: Default money is 0."""
        state = GameState()
        assert state.money == 0

    def test_default_wave_is_one(self):
        """MOD-021: Default wave is 1."""
        state = GameState()
        assert state.wave == 1

    def test_default_health_is_100(self):
        """MOD-022: Default health is 100."""
        state = GameState()
        assert state.health == 100

    def test_default_is_paused_is_false(self):
        """MOD-023: Default is_paused is False."""
        state = GameState()
        assert state.is_paused is False

    def test_default_is_game_over_is_false(self):
        """MOD-024: Default is_game_over is False."""
        state = GameState()
        assert state.is_game_over is False

    def test_empty_cells_list(self):
        """MOD-025: Empty cells list by default."""
        state = GameState()
        assert state.cells == []

    def test_full_state_with_cells(self):
        """MOD-026: Full state with 2D cell grid."""
        cells = [
            [CellState(x=x, y=y) for x in range(3)]
            for y in range(2)
        ]
        state = GameState(
            money=500,
            wave=10,
            health=80,
            score=1000,
            prestige_points=5,
            grid_width=3,
            grid_height=2,
            cells=cells,
            is_paused=False,
            is_game_over=False,
            game_speed=2,
            core_x=1,
            core_y=1,
        )
        assert state.money == 500
        assert state.wave == 10
        assert state.health == 80
        assert state.score == 1000
        assert state.prestige_points == 5
        assert state.grid_width == 3
        assert state.grid_height == 2
        assert len(state.cells) == 2
        assert len(state.cells[0]) == 3
        assert state.game_speed == 2
        assert state.core_x == 1
        assert state.core_y == 1

    def test_game_speed_out_of_typical_bounds(self):
        """MOD-027: Game speed can be set to any value (no validation)."""
        state = GameState(game_speed=3)
        assert state.game_speed == 3

    def test_negative_health_allowed(self):
        """MOD-028: Negative health is allowed (no validation)."""
        state = GameState(health=-10)
        assert state.health == -10


class TestAction:
    """Tests for Action enum (MOD-030 to MOD-031)."""

    def test_all_actions_defined(self):
        """MOD-030: All actions defined."""
        expected = {
            "PLACE_TURRET",
            "UPGRADE_TURRET",
            "SELL_TURRET",
            "SET_SPEED",
            "PAUSE",
            "RESUME",
            "START_WAVE",
        }
        actual = {a.name for a in Action}
        assert actual == expected
        assert len(Action) == 7

    def test_action_string_values(self):
        """MOD-031: Action string values."""
        assert Action.PLACE_TURRET.value == "place_turret"
        assert Action.UPGRADE_TURRET.value == "upgrade_turret"
        assert Action.SELL_TURRET.value == "sell_turret"
        assert Action.SET_SPEED.value == "set_speed"
        assert Action.PAUSE.value == "pause"
        assert Action.RESUME.value == "resume"
        assert Action.START_WAVE.value == "start_wave"


class TestBotAction:
    """Tests for BotAction model (MOD-040 to MOD-043)."""

    def test_minimal_action(self):
        """MOD-040: Minimal action with just action type."""
        action = BotAction(action=Action.PAUSE)
        assert action.action == Action.PAUSE
        assert action.x is None
        assert action.y is None
        assert action.turret_type is None
        assert action.speed is None

    def test_place_turret_action(self):
        """MOD-041: Place turret action with coordinates and turret type."""
        action = BotAction(
            action=Action.PLACE_TURRET,
            x=5,
            y=10,
            turret_type=TurretType.LASER,
        )
        assert action.action == Action.PLACE_TURRET
        assert action.x == 5
        assert action.y == 10
        assert action.turret_type == TurretType.LASER

    def test_speed_action(self):
        """MOD-042: Speed action with speed value."""
        action = BotAction(action=Action.SET_SPEED, speed=2)
        assert action.action == Action.SET_SPEED
        assert action.speed == 2

    def test_missing_required_action_field(self):
        """MOD-043: Missing required action field raises ValidationError."""
        with pytest.raises(ValidationError):
            BotAction()  # type: ignore


class TestModelInteractions:
    """Additional tests for model interactions."""

    def test_cell_in_game_state(self):
        """Verify CellState objects work correctly in GameState."""
        cell = CellState(x=0, y=0, turret=TurretType.PLASMA, turret_level=2)
        state = GameState(cells=[[cell]])
        assert state.cells[0][0].turret == TurretType.PLASMA
        assert state.cells[0][0].turret_level == 2

    def test_action_references_turret_type(self):
        """Verify BotAction can reference TurretType."""
        for turret_type in TurretType:
            if turret_type not in (TurretType.EMPTY, TurretType.UNKNOWN):
                action = BotAction(
                    action=Action.PLACE_TURRET,
                    x=0,
                    y=0,
                    turret_type=turret_type,
                )
                assert action.turret_type == turret_type

    def test_game_state_serialization(self):
        """Verify GameState can be serialized to dict."""
        state = GameState(money=100, wave=5)
        data = state.model_dump()
        assert data["money"] == 100
        assert data["wave"] == 5

    def test_cell_state_serialization(self):
        """Verify CellState can be serialized to dict."""
        cell = CellState(x=1, y=2, turret=TurretType.CRYO)
        data = cell.model_dump()
        assert data["x"] == 1
        assert data["y"] == 2
        assert data["turret"] == "cryo"

    def test_bot_action_serialization(self):
        """Verify BotAction can be serialized to dict."""
        action = BotAction(action=Action.PLACE_TURRET, x=5, y=5, turret_type=TurretType.MOAT)
        data = action.model_dump()
        assert data["action"] == "place_turret"
        assert data["x"] == 5
        assert data["turret_type"] == "moat"
