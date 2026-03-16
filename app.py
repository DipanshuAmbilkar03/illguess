from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
from typing import Any

import pandas as pd
from flask import Flask, jsonify, render_template, request, session


app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "illguess-dev-secret-key")

BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "akinator_idk.csv"
FEEDBACK_PATH = BASE_DIR / "missed_characters.csv"


def _load_dataset(path: Path) -> pd.DataFrame:
	if not path.exists():
		raise FileNotFoundError(f"Dataset not found: {path}")

	df = pd.read_csv(path)
	required = {"name", "profession"}
	missing = required - set(df.columns)
	if missing:
		missing_list = ", ".join(sorted(missing))
		raise ValueError(f"Dataset missing required columns: {missing_list}")

	feature_columns = [c for c in df.columns if c not in {"name", "profession"}]
	for col in feature_columns:
		df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int).clip(0, 1)

	df["name"] = df["name"].astype(str)
	df["profession"] = df["profession"].astype(str)
	return df


DATASET_DF = _load_dataset(DATASET_PATH)
FEATURE_COLUMNS = [c for c in DATASET_DF.columns if c not in {"name", "profession"}]


def _question_text(column: str) -> str:
	text = column.replace("_", " ").strip()
	if text.startswith("is "):
		return f"Is your character {text[3:]}?"
	if text.startswith("born "):
		return f"Was your character {text}?"
	if text.startswith("plays "):
		return f"Does your character {text}?"
	if text.startswith("won "):
		return f"Has your character {text}?"
	return f"Is it true that your character is related to: {text}?"


def _new_state() -> dict[str, Any]:
	return {
		"asked_columns": [],
		"answers": {},
		"current_question": None,
		"question_count": 0,
		"finished": False,
	}


def _current_remaining_df(state: dict[str, Any]) -> pd.DataFrame:
	remaining_df = DATASET_DF
	for col, answer in state.get("answers", {}).items():
		if answer == "yes":
			remaining_df = remaining_df[remaining_df[col] == 1]
		elif answer == "no":
			remaining_df = remaining_df[remaining_df[col] == 0]
	return remaining_df


def _select_next_question(state: dict[str, Any]) -> str | None:
	remaining_df = _current_remaining_df(state)
	asked = set(state["asked_columns"])

	best_col = None
	best_score = -1
	for col in FEATURE_COLUMNS:
		if col in asked:
			continue

		values = remaining_df[col]
		zeros = int((values == 0).sum())
		ones = int((values == 1).sum())
		if zeros == 0 or ones == 0:
			continue

		score = min(zeros, ones)
		if score > best_score:
			best_score = score
			best_col = col

	return best_col


def _estimate_confidence(state: dict[str, Any]) -> float:
	remaining_count = len(_current_remaining_df(state))
	if remaining_count <= 0:
		return 0.0
	if remaining_count == 1:
		return 1.0
	return round(1.0 / remaining_count, 2)


def _guess_payload(state: dict[str, Any]) -> dict[str, Any]:
	remaining_df = _current_remaining_df(state)

	if remaining_df.empty:
		return {
			"type": "guess",
			"guess_name": "Unknown",
			"guess_profession": "Unknown",
			"confidence": 0.0,
			"remaining_count": 0,
			"message": "I could not find an exact match. I will make my best guess next time with more data.",
			"final": True,
		}

	guess_row = remaining_df.iloc[0]
	return {
		"type": "guess",
		"guess_name": str(guess_row["name"]),
		"guess_profession": str(guess_row["profession"]),
		"confidence": _estimate_confidence(state),
		"remaining_count": int(len(remaining_df)),
		"message": f"I guess your character is: {guess_row['name']}",
		"final": True,
	}


def _build_question_response(state: dict[str, Any], question_column: str) -> dict[str, Any]:
	remaining_count = len(_current_remaining_df(state))
	return {
		"type": "question",
		"question_key": question_column,
		"question": _question_text(question_column),
		"progress": {
			"current": state["question_count"] + 1,
			"total": len(FEATURE_COLUMNS),
		},
		"remaining_count": remaining_count,
	}


def _next_step(state: dict[str, Any]) -> dict[str, Any]:
	remaining_count = len(_current_remaining_df(state))
	if remaining_count <= 1:
		state["finished"] = True
		return _guess_payload(state)

	next_question = _select_next_question(state)
	if next_question is None:
		state["finished"] = True
		return _guess_payload(state)

	if remaining_count <= 2 and state["question_count"] >= 3:
		state["finished"] = True
		return _guess_payload(state)

	state["current_question"] = next_question
	return _build_question_response(state, next_question)


@app.route("/")
def index() -> str:
	return render_template("index.html")


@app.post("/api/start")
def api_start() -> Any:
	state = _new_state()
	session["game_state"] = state
	session.modified = True
	return jsonify(_next_step(state))


@app.post("/api/answer")
def api_answer() -> Any:
	state = session.get("game_state")
	if not state:
		return jsonify({"error": "No active game found. Start a new game."}), 400

	if state["finished"]:
		return jsonify(_guess_payload(state))

	payload = request.get_json(silent=True) or {}
	answer = str(payload.get("answer", "")).strip().lower()
	if answer not in {"yes", "no", "dont_know"}:
		return jsonify({"error": "Answer must be one of: yes, no, dont_know."}), 400

	current_question = state.get("current_question")
	if not current_question:
		return jsonify({"error": "No current question available."}), 400

	state["answers"][current_question] = answer
	state["asked_columns"].append(current_question)
	state["question_count"] += 1

	state["current_question"] = None
	session["game_state"] = state
	session.modified = True
	return jsonify(_next_step(state))


def _append_feedback_row(safe_name: str, timestamp: str) -> bool:
	feedback_paths = [
		FEEDBACK_PATH,
		Path(tempfile.gettempdir()) / "missed_characters.csv",
	]

	for path in feedback_paths:
		try:
			if not path.exists():
				path.write_text("timestamp,character_name\n", encoding="utf-8")
			with path.open("a", encoding="utf-8") as file:
				file.write(f"{timestamp},{safe_name}\n")
			return True
		except OSError:
			continue

	return False


@app.post("/api/guess-feedback")
def api_guess_feedback() -> Any:
	payload = request.get_json(silent=True) or {}
	correct = bool(payload.get("correct"))

	if correct:
		return jsonify({"status": "ok", "message": "Great! I guessed it right."})

	actual_name = str(payload.get("actual_name", "")).strip()
	if not actual_name:
		return jsonify({"error": "Please provide the actual character name."}), 400

	timestamp = datetime.now(timezone.utc).isoformat()
	safe_name = actual_name.replace("\n", " ").replace("\r", " ").replace(",", " ")
	if not _append_feedback_row(safe_name, timestamp):
		return jsonify({"error": "Could not save feedback in this environment."}), 500

	return jsonify({"status": "ok", "message": "Thanks! I saved that for future dataset updates."})


if __name__ == "__main__":
	app.run(debug=True)
