"""Train and evaluate the four-class Safety v7 PPE model on CUDA."""

import argparse
import csv
import json
import math
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
DATA_YAML = PROJECT_DIR / "Dataset" / "data.yaml"
BASE_WEIGHTS = PROJECT_DIR / "models" / "yolov8s.pt"
RUNS_DIR = PROJECT_DIR / "runs" / "train"
CLASS_NAMES = ("Helmet", "NOHelmet", "NOVest", "Vest")
DISPLAY_NAMES = {
    "Helmet": "Helmet",
    "NOHelmet": "No helmet",
    "NOVest": "No vest",
    "Vest": "Vest",
}
LOSS_COLUMNS = {
    "Box regression": "box_loss",
    "Classification": "cls_loss",
    "Distribution focal": "dfl_loss",
}
METRIC_COLUMNS = {
    "Precision": "metrics/precision(B)",
    "Recall": "metrics/recall(B)",
    "mAP@0.50": "metrics/mAP50(B)",
    "mAP@0.50:0.95": "metrics/mAP50-95(B)",
}
COLORS = ("#27598C", "#B85D27", "#2F765A", "#78569B")


def positive_int(value):
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be at least 1")
    return parsed


def nonnegative_int(value):
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be at least 0")
    return parsed


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA_YAML, help="YOLO dataset data.yaml")
    parser.add_argument("--weights", default=str(BASE_WEIGHTS), help="initial YOLOv8s .pt checkpoint")
    parser.add_argument("--project", type=Path, default=RUNS_DIR, help="output directory")
    parser.add_argument("--name", default="yolov8s_safety_v7", help="run directory name")
    parser.add_argument("--epochs", type=positive_int, default=50)
    parser.add_argument("--imgsz", type=positive_int, default=640)
    parser.add_argument("--batch", type=positive_int, default=8)
    parser.add_argument("--workers", type=nonnegative_int, default=2)
    parser.add_argument("--device", type=nonnegative_int, default=0, help="zero-based CUDA GPU index")
    parser.add_argument("--seed", type=nonnegative_int, default=42)
    parser.add_argument("--amp", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    if args.name in ("", ".", "..") or "/" in args.name or "\\" in args.name:
        parser.error("--name must be a single directory name")
    return args


def read_dataset_config(source):
    import yaml

    source = source.expanduser().resolve(strict=True)
    with source.open(encoding="utf-8-sig") as handle:
        config = yaml.safe_load(handle)
    if not isinstance(config, dict):
        raise ValueError(f"Invalid dataset YAML: {source}")

    names = config.get("names")
    if isinstance(names, dict):
        names = [names.get(index, names.get(str(index))) for index in range(len(names))]
    if (
        not isinstance(names, list)
        or len(names) != len(CLASS_NAMES)
        or set(names) != set(CLASS_NAMES)
        or config.get("nc", len(names)) != len(CLASS_NAMES)
    ):
        raise ValueError(f"Dataset must declare exactly these four classes: {', '.join(CLASS_NAMES)}")

    dataset_root = (source.parent / str(config.get("path") or ".")).expanduser().resolve()
    config["path"] = str(dataset_root)
    for split in ("train", "val", "test"):
        declared = config.get(split)
        entries = declared if isinstance(declared, list) else [declared]
        if not entries or not all(isinstance(entry, str) and entry.strip() for entry in entries):
            raise ValueError(f"Dataset YAML must define a nonempty {split} split")

        resolved_entries = []
        for entry in entries:
            resolved = (dataset_root / Path(entry).expanduser()).resolve()
            # Roboflow exports commonly write ../train/images for folders beside data.yaml.
            if not resolved.exists() and entry.replace("\\", "/").startswith("../"):
                resolved = (dataset_root / entry[3:]).resolve()
            if not resolved.exists():
                raise FileNotFoundError(f"Missing {split} split: {resolved}")
            resolved_entries.append(str(resolved))
        config[split] = resolved_entries if isinstance(declared, list) else resolved_entries[0]

    config["names"] = names
    config["nc"] = len(names)
    return config


def reserve_run_directory(project, name):
    project = project.expanduser().resolve()
    project.mkdir(parents=True, exist_ok=True)
    suffix = 1
    while True:
        directory = project / (name if suffix == 1 else f"{name}{suffix}")
        try:
            directory.mkdir()
        except FileExistsError:
            suffix += 1
        else:
            return directory


def choose_weights(argument):
    candidate = Path(argument).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    if argument == str(BASE_WEIGHTS):
        return BASE_WEIGHTS.name
    if candidate.name == argument and candidate.suffix.lower() == ".pt":
        return argument
    raise FileNotFoundError(f"Initial weights not found: {candidate}")


def read_training_history(csv_path):
    with csv_path.open(encoding="utf-8-sig", newline="") as handle:
        return [
            {key.strip(): float(value) for key, value in row.items() if key and value and value.strip()}
            for row in csv.DictReader(handle)
        ]


def style_axis(axis):
    axis.grid(axis="y", color="#E0E5EB", linewidth=0.7)
    axis.set_axisbelow(True)
    axis.spines[["right", "top"]].set_visible(False)


def save_figure(figure, folder, name):
    for extension in ("png", "pdf"):
        figure.savefig(folder / f"{name}.{extension}", dpi=300, bbox_inches="tight", facecolor="white")


def plot_history(plt, history, folder):
    from matplotlib.ticker import MaxNLocator

    epochs = [int(row["epoch"]) for row in history]
    figure, axes = plt.subplots(1, len(LOSS_COLUMNS), figsize=(10, 3.2), layout="constrained")
    for axis, (label, suffix) in zip(axes, LOSS_COLUMNS.items()):
        for color, split in zip(COLORS, ("train", "val")):
            values = [row[f"{split}/{suffix}"] for row in history]
            axis.plot(epochs, values, color=color, marker="o", markersize=3,
                      linewidth=1.5, label={"train": "Training", "val": "Validation"}[split])
        axis.set(title=label, xlabel="Epoch", ylabel="Loss")
        axis.xaxis.set_major_locator(MaxNLocator(integer=True))
        style_axis(axis)
    axes[0].legend(frameon=False)
    save_figure(figure, folder, "train_validation_losses")
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(6.8, 4), layout="constrained")
    for color, (label, column) in zip(COLORS, METRIC_COLUMNS.items()):
        values = [row[column] for row in history]
        axis.plot(epochs, values, color=color, marker="o", markersize=3,
                  linewidth=1.5, label=label)
    axis.set(xlabel="Epoch", ylabel="Score", ylim=(0, 1.02))
    axis.xaxis.set_major_locator(MaxNLocator(integer=True))
    axis.legend(loc="best", frameon=False, ncol=2)
    style_axis(axis)
    save_figure(figure, folder, "validation_metrics")
    plt.close(figure)


def plot_test_ap(plt, class_metrics, folder):
    rows = [row for row in class_metrics if row["Class"] in DISPLAY_NAMES]
    if not rows:
        return
    figure, axis = plt.subplots(figsize=(7.2, 4), layout="constrained")
    positions = list(range(len(rows)))
    for shift, color, key, label in (
        (-0.18, COLORS[0], "mAP50", "AP@0.50"),
        (0.18, COLORS[1], "mAP50-95", "AP@0.50:0.95"),
    ):
        bars = axis.bar([position + shift for position in positions], [row[key] for row in rows],
                        width=0.34, color=color, label=label)
        axis.bar_label(bars, fmt="%.2f", padding=3, fontsize=8)
    axis.set_xticks(positions, [DISPLAY_NAMES[row["Class"]] for row in rows])
    axis.set(ylabel="Average precision", ylim=(0, 1.12))
    axis.legend(loc="upper right", frameon=False)
    style_axis(axis)
    save_figure(figure, folder, "test_class_ap")
    plt.close(figure)


def plot_confusion_matrix(plt, confusion_matrix, folder):
    import numpy as np

    matrix = np.asarray(confusion_matrix.matrix)
    totals = matrix.sum(axis=0, keepdims=True)
    normalized = np.divide(matrix, totals, out=np.zeros_like(matrix, dtype=float), where=totals > 0)
    labels = [DISPLAY_NAMES[name] for name in confusion_matrix.names.values()] + ["Background"]
    figure, axis = plt.subplots(figsize=(6.5, 5.3), layout="constrained")
    image = axis.imshow(normalized, cmap="Blues", vmin=0, vmax=1)
    for (row, column), value in np.ndenumerate(normalized):
        axis.text(column, row, f"{value:.2f}", ha="center", va="center",
                  color="white" if value >= 0.55 else "#142638", fontsize=9)
    axis.set_xticks(range(len(labels)), labels, rotation=35, ha="right")
    axis.set_yticks(range(len(labels)), labels)
    axis.set(xlabel="Actual class", ylabel="Predicted class")
    figure.colorbar(image, ax=axis, label="Fraction within actual class")
    save_figure(figure, folder, "test_confusion_matrix_normalized")
    plt.close(figure)


def write_paper_figures(run_dir, class_metrics, confusion_matrix):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    folder = run_dir / "paper_figures"
    folder.mkdir()
    history = read_training_history(run_dir / "results.csv")
    if not history:
        raise RuntimeError("No training epochs found in results.csv")
    plot_history(plt, history, folder)
    plot_test_ap(plt, class_metrics, folder)
    plot_confusion_matrix(plt, confusion_matrix, folder)


def write_test_metrics(metrics, run_dir, checkpoint, device_name):
    class_metrics = []
    for row in metrics.summary(decimals=6):
        class_metrics.append({
            key: int(value) if key in ("Images", "Instances") else value
            for key, value in row.items()
        })
    speed_ms = {stage: float(value) for stage, value in metrics.speed.items()}
    inference_ms = speed_ms.get("inference", 0)
    results = {
        "split": "test",
        "checkpoint": str(checkpoint.relative_to(run_dir)),
        "test_artifacts": str(Path(metrics.save_dir).relative_to(run_dir)),
        "device": device_name,
        "overall": {key: float(value) for key, value in metrics.results_dict.items()},
        "per_class": class_metrics,
        "speed_ms_per_image": speed_ms,
        "inference_only_fps": 1000 / inference_ms if inference_ms > 0 and math.isfinite(inference_ms) else None,
    }
    (run_dir / "test_metrics.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return class_metrics


def main():
    args = parse_args()
    import torch
    import yaml
    from ultralytics import YOLO

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable. Install a CUDA-enabled PyTorch build and check the GPU driver.")
    if args.device >= torch.cuda.device_count():
        raise ValueError(f"CUDA GPU {args.device} is unavailable; found {torch.cuda.device_count()} device(s)")
    device_name = torch.cuda.get_device_name(args.device)
    print(f"GPU {args.device}: {device_name} | PyTorch {torch.__version__} | CUDA {torch.version.cuda}", flush=True)

    dataset = read_dataset_config(args.data)
    weights = choose_weights(args.weights)
    run_dir = reserve_run_directory(args.project, args.name)
    run_yaml = run_dir / "dataset.yaml"
    run_yaml.write_text(yaml.safe_dump(dataset, sort_keys=False, allow_unicode=True), encoding="utf-8")
    common = {
        "data": str(run_yaml),
        "imgsz": args.imgsz,
        "batch": args.batch,
        "workers": args.workers,
        "device": args.device,
        "plots": True,
    }
    model = YOLO(weights)
    model.train(
        **common,
        epochs=args.epochs,
        project=str(run_dir.parent),
        name=run_dir.name,
        exist_ok=True,
        amp=args.amp,
        patience=0,
        close_mosaic=10 if args.epochs > 10 else 0,
        seed=args.seed,
    )

    checkpoint = run_dir / "weights" / "best.pt"
    if not checkpoint.is_file():
        raise FileNotFoundError(f"Training did not produce a best checkpoint: {checkpoint}")
    metrics = YOLO(str(checkpoint)).val(
        split="test", project=str(run_dir), name="test", exist_ok=True, **common
    )
    class_metrics = write_test_metrics(metrics, run_dir, checkpoint, device_name)
    write_paper_figures(run_dir, class_metrics, metrics.confusion_matrix)
    print(f"Training and test evaluation complete: {run_dir}", flush=True)


if __name__ == "__main__":
    main()
