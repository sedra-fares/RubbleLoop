# Setup

Clone the shared repository and open it in your editor.

```sh
git clone https://github.com/sedra-fares/RubbleLoop.git
cd RubbleLoop
git remote -v
git status --short --branch
```

Use the [task workflow](../tasks/README.md) before editing. Python 3.12 is recommended. Check your interpreter with `python3.12 --version`.

DE-005 will validate the following setup from the repository root with Python 3.12 available on your path.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

Keep local environment values in `.env`. The `.env.example` template currently contains comments only. Component tasks will add configuration keys and document how their code loads them. Place datasets in the [local data directories](project_structure.md) after the separate data-copy review.
