.PHONY: install build-db test lint check app

install:
	pip install -r requirements.txt

build-db:
	python -m src.build_db

test:
	pytest

lint:
	ruff check .

check: lint test

app:
	streamlit run app/streamlit_app.py
