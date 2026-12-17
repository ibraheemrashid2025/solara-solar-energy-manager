"""Build and verify the project ZIP from explicit project content only."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "Solara_Project.zip"
ROOT_FILES = ("README.md", "requirements.txt", "requirements-api.txt", "requirements-dev.txt", ".gitignore")
ALLOWED = {
    "data": {".csv", ".json"},
    "src": {".py"},
    "api": {".py"},
    "web": {".json", ".ts", ".tsx", ".css", ".md", ".example"},
    "models": {".npy", ".json"},
    "results": {".csv", ".json", ".png"},
    "dashboard": {".py"},
    "tests": {".py"},
    "docs": {".md", ".png", ".jpg", ".mp4"},
    "scripts": {".py", ".mjs"},
}
FORBIDDEN_PARTS = {".venv", ".git", ".pytest_cache", "__pycache__", "smoke", "node_modules", ".next", ".npm-cache"}
LOCAL_ONLY_FILES = {
    "docs/VIVA_GUIDE.md", "docs/DEMO_SCRIPT.md",
    "docs/SUBMISSION_CHECKLIST.md", "scripts/generate_pdfs.py",
}


def is_local_only(relative):
    return relative.as_posix() in LOCAL_ONLY_FILES or relative.parts[:2] == ("docs", "pdf")



def required_members():
    names = set(ROOT_FILES) | {
        "data/energy_data.csv", "data/split.json",
        "dashboard/app.py", "src/env.py", "src/qlearning.py",
        "api/main.py", "api/service.py", "web/package.json", "web/package-lock.json",
        "web/components/dashboard.tsx", "web/app/globals.css", "scripts/dev.mjs",
        "docs/NODE_DASHBOARD.md", "tests/test_api.py",
        "src/train.py", "src/evaluate.py", "src/experiment.py",
        "results/results.csv", "results/experiment_results.csv",
        "results/learning_curves.png", "results/experiment_plot.png",
        "docs/PROJECT_REPORT.md", "docs/ARCHITECTURE.md",
        "scripts/package_submission.py",
        "docs/assets/dashboard-overview.jpg", "docs/assets/system-workflow.png",
        "docs/assets/solara-demo.mp4",
    }
    for seed in (0, 1, 2):
        names.add(f"models/qtable_seed{seed}.npy")
        names.add(f"models/training_seed{seed}.json")
        names.add(f"results/train_history_seed{seed}.csv")
        for penalty in (100, 200):
            names.add(f"models/experiment/penalty_{penalty}/qtable_seed{seed}.npy")
    return names


def select_files():
    root_resolved = ROOT.resolve()
    selected = {ROOT / name for name in ROOT_FILES}
    for dirname, suffixes in ALLOWED.items():
        folder = ROOT / dirname
        if not folder.is_dir():
            raise FileNotFoundError(f"Required folder missing: {folder}")
        for path in folder.rglob("*"):
            if path.is_file() and path.suffix.lower() in suffixes:
                relative = path.relative_to(ROOT)
                if is_local_only(relative):
                    continue
                if (any(part in FORBIDDEN_PARTS or part.startswith(".pytest_tmp")
                        for part in relative.parts)):
                    continue
                if not path.resolve().is_relative_to(root_resolved):
                    raise ValueError(f"File escapes workspace: {path}")
                selected.add(path)
    members = {path.relative_to(ROOT).as_posix(): path for path in selected}
    missing = sorted(required_members() - members.keys())
    if missing:
        raise FileNotFoundError(f"Project files missing: {missing}")
    return dict(sorted(members.items()))


def main():
    members = select_files()
    with ZipFile(ARCHIVE, "w", compression=ZIP_DEFLATED, compresslevel=6) as zip_file:
        for name, path in members.items():
            # Fixed ZIP timestamps keep archives reproducible when source bytes do not change.
            item = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            item.compress_type = ZIP_DEFLATED
            item.external_attr = 0o644 << 16
            zip_file.writestr(item, path.read_bytes(), compress_type=ZIP_DEFLATED,
                              compresslevel=6)
    # One post-write verification checks membership, excluded paths and all CRCs.
    with ZipFile(ARCHIVE) as zip_file:
        actual = zip_file.namelist()
        if actual != list(members):
            raise ValueError("ZIP member list differs from the selected project files.")
        if any(part in FORBIDDEN_PARTS or part.startswith(".pytest_tmp")
               for name in actual for part in Path(name).parts):
            raise ValueError("ZIP contains an excluded directory.")
        if any(is_local_only(Path(name)) for name in actual):
            raise ValueError("ZIP contains local study material.")
        if zip_file.testzip() is not None:
            raise ValueError("ZIP CRC verification failed.")
    print(f"Verified {ARCHIVE.name}: {len(members)} files, {ARCHIVE.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
