import csv
import os
from pathlib import Path

import emoji
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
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
        meanings = content[0]["meanings"]

        definitions = []

        for meaning in meanings:
            part_of_speech = meaning.get("partOfSpeech", "Other")

            for item in meaning.get("definitions", []):
                definition = item.get("definition")

                if definition:
                    definitions.append({
                        "part_of_speech": part_of_speech,
                        "definition": definition,
                    })

        if not definitions:
            raise HTTPException(404, "No definitions found.")

        return definitions

    except (IndexError, KeyError, TypeError):
        raise HTTPException(404, "Could not find definitions in the response.")


def get_emoji(word):
    alias = f":{word.replace(' ', '')}:"
    result = emoji.emojize(alias, language="alias")
    return "" if result == alias else result


def read_rows():
    if not os.path.exists(CSV_FILE):
        return []
    with open(CSV_FILE, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@app.get("/api/words")
def list_words():
    return read_rows()


@app.post("/api/words", status_code=201)
def add_word(body: WordIn):
    word = body.word.strip().lower()
    if not word:
        raise HTTPException(400, "Type a word or phrase.")
    row = {
        "word": word,
        "definition": get_definition(get_api_response(word)),
        "emoticon": get_emoji(word),
    }
    is_new = not os.path.exists(CSV_FILE) or os.path.getsize(CSV_FILE) == 0
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)
    return row


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
