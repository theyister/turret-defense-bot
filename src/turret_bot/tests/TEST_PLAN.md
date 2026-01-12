# TurretBot E2E Test Plan

**Ticket:** ELK-12
**Dependencies:** ELK-9, ELK-10, ELK-11
**Created:** 2026-01-11

---

## Overview

This document defines comprehensive test scenarios for the TurretBot automated game player. Tests are organized from unit level to full E2E integration.

---

## Test Infrastructure Requirements

### Dependencies
```
pytest>=7.0.0
pytest-asyncio>=0.21.0
pytest-mock>=3.10.0
pytest-cov>=4.0.0
Pillow>=9.0.0
numpy>=1.24.0
pydantic>=2.0.0
playwright>=1.40.0
```

### Test Fixtures Required
- Sample game screenshots (various game states)
- Mock browser context
- Mock Reddit authentication cookies
- Pre-generated GameState objects

### Environment Setup
```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-mock pytest-cov

# Install playwright browsers
playwright install firefox
```

---

## 1. Unit Tests: models.py

### 1.1 TurretType Enum Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| MOD-001 | All turret types defined | Enum values | 8 types: EMPTY, CRYO, SCATTER, LASER, PLASMA, TEMPORAL, MOAT, UNKNOWN |
| MOD-002 | Turret type string values | `TurretType.CRYO.value` | `"cryo"` |
| MOD-003 | Enum membership | `"cryo" in TurretType._value2member_map_` | `True` |
| MOD-004 | Invalid turret type | `TurretType("invalid")` | `ValueError` |

### 1.2 CellState Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| MOD-010 | Minimal cell creation | `CellState(x=0, y=0)` | Valid object with defaults |
| MOD-011 | Full cell creation | All fields specified | All fields set correctly |
| MOD-012 | Default turret is None | `CellState(x=0, y=0).turret` | `None` |
| MOD-013 | Default turret_level is 0 | `CellState(x=0, y=0).turret_level` | `0` |
| MOD-014 | Default has_enemy is False | `CellState(x=0, y=0).has_enemy` | `False` |
| MOD-015 | Default is_core is False | `CellState(x=0, y=0).is_core` | `False` |
| MOD-016 | Default is_path is True | `CellState(x=0, y=0).is_path` | `True` |
| MOD-017 | Negative coordinates allowed | `CellState(x=-1, y=-1)` | Valid (no validation) |
| MOD-018 | Cell with turret | `CellState(x=0, y=0, turret=TurretType.CRYO)` | turret == CRYO |

### 1.3 GameState Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| MOD-020 | Default money is 0 | `GameState().money` | `0` |
| MOD-021 | Default wave is 1 | `GameState().wave` | `1` |
| MOD-022 | Default health is 100 | `GameState().health` | `100` |
| MOD-023 | Default is_paused is False | `GameState().is_paused` | `False` |
| MOD-024 | Default is_game_over is False | `GameState().is_game_over` | `False` |
| MOD-025 | Empty cells list | `GameState().cells` | `[]` |
| MOD-026 | Full state with cells | All fields + 2D cell grid | Valid object |
| MOD-027 | Game speed bounds | `game_speed=3` | Allowed (no validation) |
| MOD-028 | Negative health | `health=-10` | Allowed (no validation) |

### 1.4 Action Enum Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| MOD-030 | All actions defined | Enum values | 7 actions |
| MOD-031 | Action string value | `Action.PLACE_TURRET.value` | `"place_turret"` |

### 1.5 BotAction Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| MOD-040 | Minimal action | `BotAction(action=Action.PAUSE)` | Valid |
| MOD-041 | Place turret action | action + x, y, turret_type | All fields set |
| MOD-042 | Speed action | action + speed | speed field set |
| MOD-043 | Missing required action | `BotAction()` | `ValidationError` |

---

## 2. Unit Tests: parser.py

### 2.1 GameStateParser Initialization

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-001 | Default grid bounds | New parser | `None` |
| PAR-002 | Default cell size | New parser | `None` |

### 2.2 Color Detection Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-010 | Detect CRYO turret | Blue image (120, 175, 225) | `TurretType.CRYO` |
| PAR-011 | Detect SCATTER turret | Yellow image (225, 200, 50) | `TurretType.SCATTER` |
| PAR-012 | Detect LASER turret | Red image (225, 75, 75) | `TurretType.LASER` |
| PAR-013 | Detect PLASMA turret | Purple image (175, 75, 225) | `TurretType.PLASMA` |
| PAR-014 | Detect TEMPORAL turret | Cyan image (75, 175, 225) | `TurretType.TEMPORAL` |
| PAR-015 | Detect MOAT turret | Orange image (225, 125, 25) | `TurretType.MOAT` |
| PAR-016 | No turret (green) | Green image (0, 255, 0) | `None` |
| PAR-017 | No turret (black) | Black image (0, 0, 0) | `None` |
| PAR-018 | Empty image | 0-size numpy array | `None` |

### 2.3 Enemy Detection Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-020 | Enemy present (>10% gray) | 20% gray pixels | `True` |
| PAR-021 | No enemy (<10% gray) | 5% gray pixels | `False` |
| PAR-022 | Exactly 10% gray | 10% gray pixels | `False` (boundary) |
| PAR-023 | Empty image | 0-size numpy array | `False` |
| PAR-024 | All gray image | 100% gray | `True` |

### 2.4 Grid Parsing Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-030 | Parse empty grid | All green cells | All cells turret=None |
| PAR-031 | Parse single turret | One blue cell | One CRYO turret |
| PAR-032 | Parse mixed grid | Various colors | Correct turret types |
| PAR-033 | Parse with enemies | Gray pixels present | has_enemy=True |
| PAR-034 | Grid dimensions | 20x15 grid | Correct width/height |

### 2.5 Full Parse Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-040 | Parse full screenshot | Valid game screenshot | Complete GameState |
| PAR-041 | Parse invalid image | Corrupted bytes | Graceful failure |
| PAR-042 | Parse empty bytes | `b""` | Exception or default state |

### 2.6 Calibration Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| PAR-050 | Calibrate returns dict | Valid screenshot | Dict with size, bounds |
| PAR-051 | Calibrate image size | 1920x1080 image | `{"width": 1920, "height": 1080}` |

---

## 3. Unit Tests: strategy.py

### 3.1 Phase Detection Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-001 | Early game turret (wave 1) | wave=1 | SCATTER |
| STR-002 | Early game turret (wave 29) | wave=29 | SCATTER |
| STR-003 | Mid game turret (wave 30) | wave=30 | LASER |
| STR-004 | Mid game turret (wave 99) | wave=99 | LASER |
| STR-005 | Late game turret (wave 100) | wave=100 | MOAT |
| STR-006 | Late game turret (wave 500) | wave=500 | MOAT |

### 3.2 Affordability Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-010 | Can afford CRYO | money=50 | `True` |
| STR-011 | Cannot afford CRYO | money=49 | `False` |
| STR-012 | Can afford SCATTER | money=75 | `True` |
| STR-013 | Can afford MOAT | money=300 | `True` |
| STR-014 | Cannot afford MOAT | money=299 | `False` |

### 3.3 Decision Priority Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-020 | Game over returns None | is_game_over=True | `None` |
| STR-021 | Paused game resumes | is_paused=True | `Action.RESUME` |
| STR-022 | Early wave builds maze | wave=3, no turrets | `Action.PLACE_TURRET` |
| STR-023 | Low health no speedup | health=50, speed=1 | Not `Action.SET_SPEED` |
| STR-024 | High health can speedup | health=90, speed=1 | `Action.SET_SPEED` |
| STR-025 | Max speed no change | speed=2, health=100 | Not SET_SPEED |

### 3.4 Maze Building Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-030 | Has maze (>10 turrets) | 15 turrets placed | `True` |
| STR-031 | No maze (<10 turrets) | 5 turrets placed | `False` |
| STR-032 | Generate maze plan | 10x10 grid, core at 5,5 | ~24 positions (5x5 ring - 1) |
| STR-033 | Maze avoids core | core at 5,5 | (5,5) not in plan |
| STR-034 | Maze has opening | Generated plan | Top-center missing |

### 3.5 Cell Selection Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-040 | Find empty cell adjacent | Existing turrets | Cell next to turret |
| STR-041 | No empty cells | All cells have turrets | `None` |
| STR-042 | Only non-path cells empty | Empty cells are is_path=False | `None` |
| STR-043 | Find best cell boundary | Edge cells | No out-of-bounds |

### 3.6 Upgrade Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-050 | Upgrade priority early | SCATTER and CRYO exist | SCATTER upgraded first |
| STR-051 | Upgrade priority mid | LASER and PLASMA exist | LASER upgraded first |
| STR-052 | No turrets to upgrade | Empty grid | `None` |

### 3.7 Pathfinding Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| STR-060 | Direct path exists | No obstacles | Valid path list |
| STR-061 | Path blocked | Wall of turrets | `None` |
| STR-062 | Empty grid path | No turrets | Direct path |
| STR-063 | Path around obstacles | Partial blocking | Longer path |
| STR-064 | Start equals end | Same position | `[(x, y)]` |
| STR-065 | Empty cells list | No cells | `None` |

---

## 4. Unit Tests: browser.py

### 4.1 Initialization Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-001 | Default state | New controller | All attributes None |
| BRW-002 | Game URL constant | `GAME_URL` | Reddit URL |
| BRW-003 | User data dir | `USER_DATA_DIR` | `~/.turret_bot/browser_data` |

### 4.2 Cookie Loading Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-010 | Load all cookies | All env vars set | 3 cookies added |
| BRW-011 | Missing session cookie | No REDDIT_SESSION | Warning logged |
| BRW-012 | Missing all cookies | No env vars | Warning logged |
| BRW-013 | Partial cookies | Only REDDIT_SESSION | 1 cookie added |

### 4.3 Browser Lifecycle Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-020 | Start creates directory | Non-existent dir | Directory created |
| BRW-021 | Start launches browser | `start()` | Browser launched |
| BRW-022 | Close cleans up | `close()` | Context closed |
| BRW-023 | Headless mode | `start(headless=True)` | No window |

### 4.4 Navigation Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-030 | Navigate to game | `navigate_to_game()` | Page at GAME_URL |
| BRW-031 | Wait for DOM | Navigation | domcontentloaded event |
| BRW-032 | Iframe detection | Game page with iframe | Iframe found |
| BRW-033 | No iframe fallback | No devvit iframe | Main page returned |

### 4.5 Login Detection Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-040 | Logged in detected | User button visible | `True` |
| BRW-041 | Not logged in | No user button | `False` |
| BRW-042 | Exception handling | Query throws | `False` |

### 4.6 Action Execution Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-050 | Place turret action | PLACE_TURRET action | Correct methods called |
| BRW-051 | Upgrade action | UPGRADE_TURRET action | Correct methods called |
| BRW-052 | Sell action | SELL_TURRET action | Correct methods called |
| BRW-053 | Speed action | SET_SPEED action | Speed method called |
| BRW-054 | Pause action | PAUSE action | Toggle called |
| BRW-055 | Resume action | RESUME action | Toggle called |

### 4.7 Screenshot Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BRW-060 | Screenshot returns bytes | `screenshot()` | Non-empty bytes |
| BRW-061 | Screenshot saves file | Path provided | File created |
| BRW-062 | Screenshot no file | No path | Only returns bytes |

---

## 5. Integration Tests: bot.py

### 5.1 Initialization Tests

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-001 | Default tick rate | `TurretBot()` | tick_rate=1.0 |
| BOT-002 | Custom tick rate | `TurretBot(tick_rate=0.5)` | tick_rate=0.5 |
| BOT-003 | Headless default | `TurretBot()` | headless=False |
| BOT-004 | Components created | `TurretBot()` | All 3 components exist |

### 5.2 Start Sequence Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-010 | Creates screenshot dir | `start()` | Directory exists |
| BOT-011 | Starts browser | `start()` | browser.start() called |
| BOT-012 | Checks login | `start()` | is_logged_in() called |
| BOT-013 | Waits for login | Not logged in | wait_for_login() called |
| BOT-014 | Navigates to game | `start()` | navigate_to_game() called |

### 5.3 Main Loop Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-020 | Takes screenshots | `run()` | screenshot() called each tick |
| BOT-021 | Parses state | `run()` | parser.parse() called |
| BOT-022 | Gets decision | `run()` | strategy.decide() called |
| BOT-023 | Executes action | Decision returned | execute_action() called |
| BOT-024 | Skips None action | decide() returns None | execute_action() not called |
| BOT-025 | Saves periodic screenshots | tick % 10 == 0 | File saved |
| BOT-026 | Respects tick rate | tick_rate=0.5 | ~0.5s between iterations |

### 5.4 Error Handling Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-030 | KeyboardInterrupt stops | Ctrl+C | Loop exits cleanly |
| BOT-031 | Exception continues | parser throws | Loop continues |
| BOT-032 | Exception logged | Any exception | logger.error() called |

### 5.5 Stop Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-040 | Stop sets flag | `stop()` | _running=False |
| BOT-041 | Stop closes browser | `stop()` | browser.close() called |

### 5.6 Calibration Tests (Mocked)

| Test ID | Test Case | Input | Expected Output |
|---------|-----------|-------|-----------------|
| BOT-050 | Calibrate flow | `calibrate()` | All steps executed |
| BOT-051 | Finds game iframe | Calibration | iframe located |
| BOT-052 | Clicks play button | Calibration | Play button clicked |
| BOT-053 | Clicks start game | Calibration | Start button clicked |
| BOT-054 | Takes screenshots | Calibration | Multiple screenshots saved |

---

## 6. E2E Test Scenarios

### 6.1 Full Game Session Tests

| Test ID | Test Case | Prerequisites | Steps | Expected Outcome |
|---------|-----------|---------------|-------|------------------|
| E2E-001 | Bot launches game | Valid Reddit cookies | 1. Start bot<br>2. Verify login<br>3. Navigate to game<br>4. Detect game iframe | Game visible in browser |
| E2E-002 | Bot plays 5 waves | Game started | 1. Start game<br>2. Run for 5 waves<br>3. Track actions taken | Turrets placed, waves completed |
| E2E-003 | Bot handles pause | Mid-game | 1. Pause game externally<br>2. Bot detects pause<br>3. Bot resumes | Game continues |
| E2E-004 | Bot survives game over | Low health | 1. Let health drop to 0<br>2. Bot detects game over | Bot stops gracefully |
| E2E-005 | Bot handles disconnect | Mid-session | 1. Simulate network drop<br>2. Check recovery | Bot handles error |

### 6.2 Strategy Validation Tests

| Test ID | Test Case | Setup | Validation |
|---------|-----------|-------|------------|
| E2E-010 | Maze built correctly | New game | First 10 turrets form ring around core |
| E2E-011 | Phase transitions | Wave 30, 100 | Different turret types placed |
| E2E-012 | Speed management | Health > 80% | Game speed increases to 2x |
| E2E-013 | Upgrade selection | Multiple turrets | Correct priority order |

### 6.3 Visual Recognition Tests

| Test ID | Test Case | Input | Validation |
|---------|-----------|-------|------------|
| E2E-020 | Parse actual screenshot | Real game screenshot | All turrets identified |
| E2E-021 | Enemy detection | Screenshot with enemies | Enemies marked correctly |
| E2E-022 | Resource parsing | Various money amounts | Correct values extracted |
| E2E-023 | Wave number parsing | Various wave numbers | Correct values extracted |

### 6.4 Browser Automation Tests

| Test ID | Test Case | Action | Validation |
|---------|-----------|--------|------------|
| E2E-030 | Click grid cell | Place turret | Turret appears at position |
| E2E-031 | Turret selection | Click turret menu | Correct turret selected |
| E2E-032 | Upgrade turret | Click upgrade | Turret level increases |
| E2E-033 | Sell turret | Click sell | Turret removed, money gained |
| E2E-034 | Speed control | Set speed to 2x | Game runs faster |

### 6.5 Error Recovery Tests

| Test ID | Test Case | Fault Injected | Expected Recovery |
|---------|-----------|----------------|-------------------|
| E2E-040 | Invalid screenshot | Corrupted image bytes | Parser returns default state |
| E2E-041 | Browser crash | Kill browser process | Bot attempts restart |
| E2E-042 | Network timeout | Block Reddit domain | Wait and retry |
| E2E-043 | Stale element | Game reloads | Refind elements |

### 6.6 Performance Tests

| Test ID | Test Case | Metric | Target |
|---------|-----------|--------|--------|
| E2E-050 | Tick latency | Time per loop iteration | < 500ms |
| E2E-051 | Screenshot size | Memory per screenshot | < 5MB |
| E2E-052 | Parse time | GameState parsing | < 200ms |
| E2E-053 | Decision time | Strategy decision | < 50ms |
| E2E-054 | Long session stability | 1 hour runtime | No memory leak |

---

## 7. Test Data Requirements

### 7.1 Screenshot Fixtures

| Fixture Name | Description | Contents |
|--------------|-------------|----------|
| `empty_grid.png` | New game start | Empty grid, 100 health, wave 1 |
| `mid_game.png` | Wave 50 state | Multiple turrets, some enemies |
| `late_game.png` | Wave 150 state | Full maze, many enemies |
| `game_over.png` | Game over screen | 0 health, game over banner |
| `paused.png` | Paused game | Pause overlay visible |
| `menu.png` | Main menu | Start button visible |

### 7.2 Mock Objects

```python
# Mock GameState for strategy tests
def make_game_state(
    money=100,
    wave=1,
    health=100,
    is_paused=False,
    is_game_over=False,
    cells=None
) -> GameState:
    ...

# Mock BotAction for browser tests
def make_action(
    action_type: Action,
    x=None, y=None,
    turret_type=None,
    speed=None
) -> BotAction:
    ...
```

---

## 8. Test Execution

### 8.1 Run All Tests
```bash
cd /home/eyi/td
pytest src/turret_bot/tests/ -v --cov=src/turret_bot --cov-report=html
```

### 8.2 Run by Category
```bash
# Unit tests only
pytest src/turret_bot/tests/test_models.py src/turret_bot/tests/test_parser.py -v

# Integration tests
pytest src/turret_bot/tests/test_bot.py -v

# E2E tests (requires browser)
pytest src/turret_bot/tests/test_e2e.py -v --headed
```

### 8.3 Run Specific Tests
```bash
# By test ID pattern
pytest -k "STR-0" -v  # All strategy tests in 0xx range

# By marker
pytest -m "slow" -v  # Long-running tests
pytest -m "e2e" -v   # E2E tests only
```

---

## 9. Known Limitations

### 9.1 Parser Limitations (TODOs in code)
- OCR not implemented - money, wave, health, score always return defaults
- Grid detection hardcoded - may not match actual game layout
- Auto-calibration stub - requires manual calibration

### 9.2 Browser Limitations (TODOs in code)
- All action execution methods are stubs (`pass`)
- Grid-to-pixel coordinate mapping not implemented
- No retry logic for failed UI interactions

### 9.3 Test Limitations
- E2E tests require valid Reddit credentials
- Visual tests depend on game UI not changing
- Performance tests may vary by hardware

---

## 10. Test Priority Matrix

| Priority | Category | Test IDs | Rationale |
|----------|----------|----------|-----------|
| P0 - Critical | Models | MOD-001 to MOD-043 | Foundation for all other code |
| P0 - Critical | Strategy Core | STR-020 to STR-025 | Main decision logic |
| P1 - High | Parser Colors | PAR-010 to PAR-018 | Visual recognition |
| P1 - High | Strategy Maze | STR-030 to STR-034 | Early game behavior |
| P2 - Medium | Browser Mocked | BRW-010 to BRW-062 | Automation verification |
| P2 - Medium | Bot Integration | BOT-001 to BOT-054 | Component orchestration |
| P3 - Low | E2E Full | E2E-001 to E2E-054 | Real-world validation |

---

## Appendix A: Test File Structure

```
/home/eyi/td/src/turret_bot/tests/
├── __init__.py
├── conftest.py              # Shared fixtures
├── test_models.py           # MOD-xxx tests
├── test_parser.py           # PAR-xxx tests
├── test_strategy.py         # STR-xxx tests
├── test_browser.py          # BRW-xxx tests (mocked)
├── test_bot.py              # BOT-xxx tests (integration)
├── test_e2e.py              # E2E-xxx tests
├── fixtures/
│   ├── screenshots/
│   │   ├── empty_grid.png
│   │   ├── mid_game.png
│   │   └── ...
│   └── game_states.py       # Pre-built GameState objects
└── TEST_PLAN.md             # This document
```

---

## Appendix B: Coverage Targets

| Module | Line Coverage Target | Branch Coverage Target |
|--------|---------------------|----------------------|
| models.py | 100% | 100% |
| parser.py | 80% | 70% |
| strategy.py | 90% | 85% |
| browser.py | 70% | 60% |
| bot.py | 80% | 75% |
| **Overall** | **85%** | **75%** |
