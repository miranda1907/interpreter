
import csv
import json
import os
from pathlib import Path

import emoji
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
STATIC_DIR = BASE / "static"
CSV_FILE = BASE / "dictionary.csv"

FIELDS = ["word", "definition", "emoticon"]

app = FastAPI()


class WordIn(BaseModel):
    word: str


def get_api_response(word):
    try:
        response = requests.get(
            f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}",
            timeout=10
        )
        response.raise_for_status()

    except requests.HTTPError as exc:
        print(
            f"Dictionary API error: "
            f"{response.status_code} - {response.text[:1500]}"
        )

        if response.status_code == 404:
            raise HTTPException(
                404, f"No definition found for '{word}'."
            ) from exc

        raise HTTPException(
            502, "Dictionary service returned an error."
        ) from exc

    except requests.RequestException as exc:
        print(f"Dictionary connection error: {exc}")
        raise HTTPException(
            502, "Dictionary service is unreachable."
        ) from exc

    return response.json()


def get_definition(content):
    try:
        definitions = []

        for entry in content:
            for meaning in entry.get("meanings", []):
                part_of_speech = meaning.get(
                    "partOfSpeech", "Other"
                )

                for item in meaning.get("definitions", []):
                    definition = item.get("definition")

                    if definition:
                        definitions.append({
                            "part_of_speech": part_of_speech,
                            "definition": definition,
                        })

        if not definitions:
            raise HTTPException(
                404, "No definitions found."
            )

        return definitions

    except (IndexError, KeyError, TypeError):
        raise HTTPException(
            404, "Could not find definitions in the response."
        )


def get_emoji(word):
    alias = f":{word.replace(' ', '')}:"
    result = emoji.emojize(alias, language="alias")

    return "" if result == alias else result


def read_rows():
    if not CSV_FILE.exists():
        return []

    with open(
        CSV_FILE,
        newline="",
        encoding="utf-8"
    ) as f:
        rows = list(csv.DictReader(f))

    for row in rows:
        try:
            row["definition"] = json.loads(row["definition"])
        except (json.JSONDecodeError, TypeError):
            # Supports older CSV entries containing plain text.
            row["definition"] = [{
                "part_of_speech": "Other",
                "definition": row["definition"],
            }]

    return rows


@app.get("/api/words")
def list_words():
    return read_rows()


@app.post("/api/words", status_code=201)
def add_word(body: WordIn):
    word = body.word.strip().lower()

    if not word:
        raise HTTPException(
            400, "Type a word or phrase."
        )

    definitions = get_definition(
        get_api_response(word)
    )

    row = {
        "word": word,
        "definition": json.dumps(
            definitions,
            ensure_ascii=False
        ),
        "emoticon": get_emoji(word),
    }

    is_new = (
        not CSV_FILE.exists()
        or CSV_FILE.stat().st_size == 0
    )

    with open(
        CSV_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=FIELDS
        )

        if is_new:
            writer.writeheader()

        writer.writerow(row)

    # Return parsed definitions to the frontend.
    return {
        "word": word,
        "definition": definitions,
        "emoticon": row["emoticon"],
    }


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static"
)
