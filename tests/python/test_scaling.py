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


def _write_mpi(d, name, R, T, sweep, cscv, nodes=1, tcp=True):
    env = {"OMPI_MCA_btl_tcp_if_include": "10.205.20.0/24"} if tcp else {}
    m = dict(engine="mpi", V=10, results_hash="h", env=env, timings=dict(compute_s=sweep, cscv_s=cscv),
             omp=dict(threads=T), cscv=dict(batch=64, pbo=0.25),
             mpi=dict(ranks=R, nodes=nodes, dist="dynamic", rank_imbalance=1.0,
                      per_rank=[dict(cscv_comm_s=0.1)] * R))
    (d / name).write_text(json.dumps(m))


def test_mpi_summary(tmp_path):
    from hpcta.scaling import aggregate_mpi, load_mpi_runs

    _write_mpi(tmp_path, "r1t1_rep1.json", 1, 1, 100.0, 20.0)
    _write_mpi(tmp_path, "r2t2_rep1.json", 2, 2, 25.0, 5.0)
    _write_mpi(tmp_path, "r2t2u_rep1.json", 2, 2, 50.0, 10.0, tcp=False)
    cfgs = {(c.key[0], c.key[1], c.key[5]): c for c in aggregate_mpi(load_mpi_runs(tmp_path))}
    assert cfgs[(2, 2, "tcp20")].sweep_speedup == 4.0 and cfgs[(2, 2, "tcp20")].cscv_speedup == 4.0
    assert cfgs[(2, 2, "ucx")].sweep_speedup == 2.0
    assert summarize(tmp_path) == 0
