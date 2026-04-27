# app.py — ORIGINAL BUGGY STARTER VERSION
#
# Matches the original Project 1 starter that the AI wrote and "ran away" from.
# Known bug: secret number is generated at module scope, so it re-rolls on
# every Streamlit rerun (every button click), making the game unwinnable.

import streamlit as st
import random

from logic_utils import check_guess, parse_guess, get_range_for_difficulty

st.set_page_config(page_title="🎮 Number Guessing Game", layout="centered")
st.title("🎮 Number Guessing Game")

difficulty = st.selectbox("Choose difficulty:", ["Easy", "Normal", "Hard"])
low, high = get_range_for_difficulty(difficulty)

# BUG: secret is generated on every script run — re-rolls on every button click.
# Should live in st.session_state so it persists across reruns.
secret = random.randint(low, high)

if "attempts" not in st.session_state:
    st.session_state.attempts = 0

st.write(f"Guess a number between **{low}** and **{high}**")

guess_input = st.text_input("Your guess:", key="guess_input")

if st.button("Submit Guess"):
    ok, guess_value, err = parse_guess(guess_input)
    if not ok:
        st.warning(err)
    else:
        st.session_state.attempts += 1
        result, message = check_guess(guess_value, secret)
        if result == "win":
            st.success(f"{message} You got it in {st.session_state.attempts} attempts!")
        else:
            st.info(message)

with st.expander("🔧 Developer Debug Info"):
    st.write(f"Secret Number: {secret}")
    st.write(f"Attempts: {st.session_state.attempts}")
