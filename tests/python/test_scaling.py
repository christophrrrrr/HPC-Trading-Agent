import json

from hpcta.scaling import aggregate, check_hashes, load_runs, summarize


def _write(d, name, engine, threads, schedule, V, compute, h="abc"):
    m = dict(engine=engine, V=V, hostname="julia", results_hash=h,
             timings=dict(compute_s=compute, total_s=compute + 0.1, load_s=0.5),
             omp=dict(threads=threads, schedule=schedule, imbalance=1.1))
    (d / name).write_text(json.dumps(m))


def test_strong_scaling_speedup(tmp_path):
    for rep, t in enumerate([10.0, 11.0, 9.0], 1):
        _write(tmp_path, f"serial_rep{rep}.json", "serial", 1, "serial", 100, t)
        _write(tmp_path, f"p4_dynamic-1_rep{rep}.json", "omp", 4, "dynamic,1", 100, t / 2)
    configs = {(c.engine, c.threads): c for c in aggregate(load_runs(tmp_path))}
    par = configs[("omp", 4)]
    assert par.reps == 3 and par.compute_med == 5.0
    assert par.speedup == 2.0 and par.efficiency == 0.5
    assert summarize(tmp_path) == 0
    assert (tmp_path / "scaling.csv").exists()


def test_weak_scaling_efficiency(tmp_path):
    _write(tmp_path, "serial_rep1.json", "serial", 1, "serial", 10, 4.0)
    _write(tmp_path, "p8_dynamic-1_rep1.json", "omp", 8, "dynamic,1", 80, 5.0, h="other")
    c = [c for c in aggregate(load_runs(tmp_path)) if c.threads == 8][0]
    assert c.efficiency == 0.8 and c.speedup == 6.4
    assert check_hashes(load_runs(tmp_path)) == []  # different V may differ


def test_hash_mismatch_is_reported(tmp_path):
    _write(tmp_path, "serial_rep1.json", "serial", 1, "serial", 10, 4.0, h="a")
    _write(tmp_path, "p2_static_rep1.json", "omp", 2, "static,0", 10, 2.0, h="b")
    assert len(check_hashes(load_runs(tmp_path))) == 1
    assert summarize(tmp_path) == 1


def test_weak_point_beyond_grid_is_not_scored(tmp_path):
    _write(tmp_path, "serial_rep1.json", "serial", 1, "serial", 28, 4.0)
    _write(tmp_path, "p32_dynamic-1_rep1.json", "omp", 32, "dynamic,1", 896, 5.0, h="b")
    _write(tmp_path, "p64_dynamic-1_rep1.json", "omp", 64, "dynamic,1", 918, 3.0, h="c")
    cfg = {c.threads: c for c in aggregate(load_runs(tmp_path))}
    assert cfg[32].efficiency == 0.8
    assert cfg[64].efficiency != cfg[64].efficiency  # NaN
