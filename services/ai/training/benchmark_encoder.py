"""Measure one encoder backend per process on the local interface samples."""

import argparse
import hashlib
import json
import math
import os
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from threading import Event, Thread

ROOT = Path(__file__).resolve().parents[1]


def memory_snapshot(process):
    info = process.memory_info()
    return {
        "rss_bytes": info.rss,
        "peak_working_set_bytes": getattr(info, "peak_wset", None),
        "torch_imported": sys.modules.get("torch") is not None,
        "onnxruntime_imported": sys.modules.get("onnxruntime") is not None,
    }


def summarize(rows):
    if not rows:
        raise ValueError("At least one measured call is required")
    latencies = sorted(row["ms"] for row in rows)
    successful = sum(row["error"] is None for row in rows)
    total_ms = sum(latencies)
    return {
        "calls": len(rows),
        "errors": len(rows) - successful,
        "p50_ms": statistics.median(latencies),
        "p95_ms": latencies[math.ceil(0.95 * len(rows)) - 1],
        "successful_sentences_per_second": (
            successful * 1000 / total_ms if total_ms else 0.0
        ),
    }


def load_runner(backend, config):
    if backend == "pytorch":
        import torch

        torch.set_num_threads(1)
        torch.set_num_interop_threads(1)
        from app.ml.encoder import _get_model, encode

        _get_model()
        return encode

    import onnxruntime as ort
    from transformers import AutoTokenizer

    from training.compare_encoder_samples import encode_onnx

    folder = ROOT / "artifacts/releases/encoders" / config["revision"] / "onnx"
    tokenizer = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    session = ort.InferenceSession(
        str(folder / "onnx/model.onnx"),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    return lambda texts: encode_onnx(
        texts, tokenizer, session, config["max_sequence_length"]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("pytorch", "onnx"), required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
    if not args.run_id or any(char not in allowed for char in args.run_id):
        parser.error(
            "run-id must contain only ASCII letters, digits, hyphens or underscores"
        )

    # Set these before importing NumPy, Transformers or either inference engine.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[name] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

    import psutil

    config_bytes = (ROOT / "app/ml/encoder-config.json").read_bytes()
    sample_bytes = (ROOT / "data/encoder_samples.json").read_bytes()
    config = json.loads(config_bytes)
    source = json.loads(sample_bytes)
    samples = source["samples"]
    destination = ROOT / "artifacts/benchmarks/encoder"
    report_path = destination / f"{args.backend}-{args.run_id}.json"
    if report_path.exists():
        parser.error(f"Report exists. Use a new run-id: {report_path.name}")

    process = psutil.Process()
    memory_stages = {"before_initialization": memory_snapshot(process)}
    peak_bytes = [0]
    stopped = Event()

    def sample_memory():
        info = process.memory_info()
        peak_bytes[0] = max(peak_bytes[0], info.rss, getattr(info, "peak_wset", 0))

    def watch_memory():
        sample_memory()
        while not stopped.wait(0.01):
            sample_memory()

    watcher = Thread(target=watch_memory, daemon=True)
    watcher.start()
    try:
        print(
            f"Initializing {args.backend} on CPU with one inference thread...",
            flush=True,
        )
        started = time.perf_counter()
        run = load_runner(args.backend, config)
        initialization_ms = (time.perf_counter() - started) * 1000
        memory_stages["after_initialization"] = memory_snapshot(process)

        import numpy as np

        def measured_call(sample):
            error = None
            started = time.perf_counter()
            try:
                vectors = run([sample["text"]])
                if vectors.shape != (1, 384) or vectors.dtype != np.float32:
                    raise ValueError("Unexpected vector shape or dtype")
                if not np.isfinite(vectors).all() or not np.allclose(
                    np.linalg.norm(vectors, axis=1), 1, atol=1e-4, rtol=0
                ):
                    raise ValueError("Invalid embedding")
            except (ArithmeticError, OSError, RuntimeError, ValueError) as exc:
                error = type(exc).__name__
            elapsed_ms = (time.perf_counter() - started) * 1000
            return {"sample_id": sample["id"], "ms": elapsed_ms, "error": error}

        first = measured_call(samples[0])
        memory_stages["after_first_call"] = memory_snapshot(process)
        if first["error"]:
            raise RuntimeError(f"First inference failed: {first['error']}")
        for index in range(20):
            result = measured_call(samples[index % len(samples)])
            if result["error"]:
                raise RuntimeError(f"Warmup failed: {result['error']}")
        memory_stages["after_warmup"] = memory_snapshot(process)

        print("Warmup complete. Measuring 200 single-sentence calls...", flush=True)
        cpu_before = process.cpu_times()
        started = time.perf_counter()
        rows = [measured_call(samples[index % len(samples)]) for index in range(200)]
        measured_wall_seconds = time.perf_counter() - started
        cpu_after = process.cpu_times()
        cpu_seconds = (
            cpu_after.user + cpu_after.system - cpu_before.user - cpu_before.system
        )
        memory_stages["after_measurement"] = memory_snapshot(process)
    finally:
        stopped.set()
        watcher.join()
        sample_memory()

    summary = summarize(rows)
    report = {
        "benchmark_format_version": 2,
        "scope": (
            "single_sentence_encoder_windows_preliminary"
            if sys.platform == "win32"
            else "single_sentence_encoder"
        ),
        "created_at": datetime.now(UTC).isoformat(),
        "backend": args.backend,
        "run_id": args.run_id,
        "encoder_config": config,
        "config_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "samples_sha256": hashlib.sha256(sample_bytes).hexdigest(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": psutil.cpu_count(),
        "machine_ram_bytes": psutil.virtual_memory().total,
        "inference_threads": 1,
        "packages": {
            name: version(name)
            for name in (
                "torch",
                "onnxruntime",
                "sentence-transformers",
                "transformers",
                "numpy",
            )
        },
        "initialization_including_imports_ms": initialization_ms,
        "first_call_ms": first["ms"],
        "warmup_calls": 20,
        "batch_size": 1,
        "cpu_seconds_during_measurement": cpu_seconds,
        "measured_wall_seconds": measured_wall_seconds,
        "peak_process_ram_bytes": peak_bytes[0],
        "memory_stages": memory_stages,
        "memory_method": (
            "windows_peak_working_set"
            if sys.platform == "win32"
            else "rss_sampled_10ms"
        ),
        "summary": summary,
        "calls": rows,
    }
    destination.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(f"Backend: {args.backend}")
    print(f"p50: {summary['p50_ms']:.3f} ms; p95: {summary['p95_ms']:.3f} ms")
    print(f"Peak process RAM: {peak_bytes[0] / 1024**2:.1f} MiB")
    for stage, snapshot in memory_stages.items():
        print(f"RAM {stage}: {snapshot['rss_bytes'] / 1024**2:.1f} MiB")
    imported = memory_stages["after_initialization"]
    print(
        f"Imported engines: torch={imported['torch_imported']}, "
        f"onnxruntime={imported['onnxruntime_imported']}"
    )
    print(f"Errors: {summary['errors']}/{summary['calls']}")
    print(f"Report saved to: {report_path}")
    if summary["errors"]:
        raise SystemExit("Inference errors occurred. Inspect the report.")


if __name__ == "__main__":
    main()
