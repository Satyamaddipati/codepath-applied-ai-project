# logic_utils.py — ORIGINAL BUGGY STARTER VERSION
#
# This file represents the buggy starter code from Project 1 BEFORE the
# manual fixes were applied. It is kept here so the Bug Hunter Agent has
# something meaningful to investigate during demos and evaluation runs.
#
# Known bugs (matching the ones Satya identified in reflection.md):
#   1. check_guess hints are reversed (guess > secret returns "Go HIGHER!")
#   2. get_range_for_difficulty has Normal and Hard ranges swapped
#   3. parse_guess crashes on non-numeric input instead of returning a flag


def get_range_for_difficulty(difficulty):
    """Returns (low, high) range for the given difficulty level."""
    if difficulty == "Easy":
        return 1, 10
    elif difficulty == "Normal":
        # BUG: Normal should be 1–50, not 1–100
        return 1, 100
    elif difficulty == "Hard":
        # BUG: Hard should be 1–100, not 1–50
        return 1, 50
    else:
        return 1, 50


def check_guess(guess, secret):
    """Compares the guess to the secret number."""
    if guess == secret:
        return "win", "🎉 You guessed it!"
    elif guess > secret:
        # BUG: guess is too high, so the hint should say LOWER, not HIGHER
        return "wrong", "📈 Go HIGHER!"
    else:
        # BUG: guess is too low, so the hint should say HIGHER, not LOWER
        return "wrong", "📉 Go LOWER!"


def parse_guess(guess_str):
    """Parses a string input into an integer guess."""
    # BUG: int() raises ValueError on non-numeric input — no try/except
    value = int(float(guess_str))
    return True, value, None
