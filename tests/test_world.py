import math
from pathlib import Path

import numpy as np
import pytest

from genesis import evolution as ev
from genesis.model import (
    ARMOR,
    ATTACK,
    BASE,
    BIAS,
    CALL,
    CD,
    EATEN,
    FED,
    FOV,
    GEN,
    HIDDEN,
    HP,
    HZ,
    ID,
    KIDS,
    KIND,
    M1,
    MAX_LINK,
    NE,
    NH,
    OUT,
    PARENT,
    PROG,
    RAD,
    RANGE,
    SA,
    SIG,
    THRUST,
    VMAX,
    A,
    Config,
    E,
    V,
    X,
)
from genesis.storage import Store, load, save, snapshot
from genesis.world import World


def arena(green=1, red=1, **kw):
    w = World(Config(green=green, red=red, backend="cpu", seed=60, **kw))
    w.s[: w.n, PROG] = 0
    w.s[: w.n, E] = 50
    w.s[: w.n, A] = 0
    return w


def test_new_empty():
    w = arena(1000, 100)
    assert w.n == 1100 and np.all(w.g[: w.n, NE] == 0)
    assert w.pops == [1000, 100]
    w.decide()
    assert (w.act[: w.n, BIAS] == 1).all()
    assert (w.act[: w.n, OUT:] == 0).all()


def test_local_vision_sign_range_and_occlusion():
    w = arena(2, 1)
    w.s[:3, :2] = [[170, 80], [130, 80], [70, 80]]
    w.g[2, FOV] = 0.0
    w.decide()
    expected = 1 - (60 - w.g[1, RAD]) / w.g[2, RANGE]
    assert np.allclose(w.act[2, :24], expected)
    w.b[1, KIND] = 1
    w.decide()
    assert np.allclose(w.act[2, :24], -expected)
    w.s[:2, X] = 305
    w.decide()
    assert np.all(w.act[2, :24] == 0)


def test_ray_box_tile_boundary():
    w = arena()
    w.s[:2, :2] = [[100, 81], [40, 78]]
    w.g[1, FOV] = 0.0
    w.decide()
    assert w.act[1, 0] > 0


def test_zero_energy_rest_recovers_but_consumer_starves():
    w = arena()
    w.s[:2, :2] = [[30, 30], [210, 210]]
    w.s[:2, E] = 0
    w.step()
    assert w.pops == [1, 0] and w.s[0, E] > 0
    assert w.s[0, V] == 0
    w.run(59)
    assert w.s[0, E] == pytest.approx(16.0, abs=0.001)
    assert w.rescues == 0


def test_contact_and_digestion_and_conservation():
    w = arena(2, 1)
    w.s[:3, :2] = [[100, 102], [103, 100], [100, 100]]
    w.step()
    assert w.pops == [0, 1] and w.kills == 2
    assert w.b[0, EATEN] == 2 and w.b[0, FED] == 1
    assert w.s[0, PROG] == 0.25
    assert 96 < w.s[0, E] < 98
    assert w.s[0, CD] > 0
    assert w.uid - w.deaths == w.n


def test_one_prey_not_eaten_twice():
    w = arena(1, 2)
    w.s[:3, :2] = 100
    w.step()
    assert w.kills == 1 and w.b[:2, EATEN].sum() == 1
    assert len(set(w.b[:2, ID])) == 2


def test_eco_attack_action_and_armor():
    w = arena(mode="eco")
    w.s[:2, :2] = 100
    ev.connect(w.g[1], BIAS, ATTACK, -1)
    w.step()
    assert w.kills == 0
    w.g[1, BASE + 2] = 2
    w.g[0, ARMOR] = 1.7
    w.run(4)
    assert w.kills == 0 and w.s[0, HP] < 0.5


def test_split_energy_ancestry_and_clone():
    w = arena(1, 0, mode="eco", mutation=0.0)
    w.s[0, E] = 78
    w.s[0, PROG] = 1.0
    w.split(0)
    assert w.n == 2 and w.s[0, E] == w.s[1, E] == 39
    assert w.b[1, GEN] == 1 and w.b[1, PARENT] == 1 and w.b[0, KIDS] == 1
    assert np.array_equal(w.g[0], w.g[1])
    w.g[1, VMAX] += 1
    assert w.g[0, VMAX] != w.g[1, VMAX]
    assert [r[0] for r in w.pedigree(2)] == [2, 1]


def test_direct_node_and_dag_growth():
    w = arena()
    g = w.g[0]
    assert ev.connect(g, BIAS, THRUST, 2)
    assert not ev.connect(g, BIAS, THRUST, 1)
    assert ev.grow(g, w.rng)
    ev.validate_genome(g, 0)
    w.decide()
    assert w.act[0, THRUST] == pytest.approx(math.tanh(2 * math.tanh(1)), rel=1.0e-6)
    assert w.act[1, THRUST] == 0
    for _ in range(500):
        w.tb.mutate(g, 0, True, 4.0)
        ev.validate_genome(g, 0)
    assert 0 < g[NH] <= HIDDEN and g[NE] <= MAX_LINK


def test_eco_signals_memory_and_disabled_channels():
    w = arena(2, 0, mode="eco")
    w.s[:2, :2] = [[100, 100], [120, 100]]
    ev.connect(w.g[0], BIAS, CALL, 0.8)
    ev.connect(w.g[1], SIG, THRUST, 2.0)
    w.decide()
    assert w.act[1, SIG] == 0
    w.decide()
    assert w.act[1, SIG] > 0 and w.s[1, M1] > 0
    w.configure({"signals": False})
    w.decide()
    assert w.act[1, SIG] == 0 and w.s[0, SA] == 0


def test_no_mutation_means_no_new_edges():
    w = arena(6, 0, mutation=0.0)
    w.run(1400)
    assert w.births > 0 and np.all(w.g[: w.n, NE] == 0)


def test_rescue_visible_and_only_opt_in():
    w = arena(rescue=True)
    w.s[:2, :2] = [[50, 50], [250, 250]]
    w.s[1, E] = 0.0
    w.run(HZ)
    assert w.pops[1] > 0 and w.rescues == 1
    assert "rescue" in [e[1] for e in w.events]
    assert w.uid == 2 + w.births + w.added


def test_body_indices_and_edges_reject_corrupt_import():
    w = arena()
    g = w.export(1)["dna"]
    for k, v in [(NE, 97), (BASE, float("nan")), (FOV, 17), (RAD, -1)]:
        bad = g.copy()
        bad[k] = v
        with pytest.raises(ValueError):
            w.introduce(0, bad)
    bad = g.copy()
    bad[NE] = 1
    bad[BASE : BASE + 3] = [150, 500, 1]
    with pytest.raises(ValueError):
        w.introduce(0, bad)
    with pytest.raises(ValueError):
        w.configure({"seed": 5})
    with pytest.raises(ValueError):
        w.configure({"mutation": float("nan")})
    with pytest.raises(ValueError):
        Config(green=120000)
    assert w.n == 2


@pytest.mark.parametrize("mode", ("classic", "eco"))
def test_reproducibility_and_checkpoint(mode, tmp_path):
    cfg = Config(green=95, red=15, backend="cpu", mode=mode, start="random")
    w = World(cfg).run(863)
    p = tmp_path / "world.npz"
    save(p, snapshot(w))
    resumed = load(p)
    w.run(397)
    resumed.run(397)
    again = World(cfg).run(1260)
    for second in (resumed, again):
        for key in ("s", "b", "g", "act"):
            assert np.array_equal(getattr(second, key)[: second.n], getattr(w, key)[: w.n])
        assert second.rng.bit_generator.state == w.rng.bit_generator.state
        assert list(second.history) == list(w.history)
        assert len(np.unique(second.b[: second.n, ID])) == second.n
        assert w.uid - w.deaths == w.n
    store = Store(tmp_path)
    with pytest.raises(ValueError):
        store.path("../invalid")
    store.begin(w)
    store.append(w.history)
    assert len(store.csv().decode("utf-8-sig").splitlines()) == len(w.history) + 1
    store.close()


def test_bank_and_showcase():
    for mode in ("classic", "eco"):
        w = World(Config(green=96, red=11, start="adapted", mode=mode))
        assert w.g[: w.n, NE].min() > 0
    w = load(Path(__file__).resolve().parents[1] / "genesis/colony.npz", backend="cpu")
    assert w.maxgen >= 20 and w.clock == 480 * HZ
    assert all(w.pops) and w.rescues == 0


def test_dense_broad_phase_overflow_is_lossless():
    w = arena(16, 1)
    w.s[:17, :2] = 100
    w.many = True
    w.step()
    assert w.kills == 16 and w.pops == [0, 1]


def test_no_creatures_is_valid_after_extinction():
    w = arena(0, 1)
    w.s[0, E] = 0
    w.run(HZ + 1)
    assert w.n == 0 and w.history[-1][1:3] == [0, 0]
    assert not w.inspect(1)


def test_batch_mutation_matches_parent_loop():
    cfg = Config(green=200, red=100, mode="eco", start="random", backend="cpu")
    w, fast = World(cfg), World(cfg)
    pool = np.arange(0, w.n, 2, dtype=np.int32)
    for i in pool:
        w.split(i)
    fast.split_batch(pool)
    np.testing.assert_allclose(w.g, fast.g, rtol=1.0e-6, atol=2.0e-6)
    np.testing.assert_allclose(w.s, fast.s, rtol=1.0e-6, atol=0.0003)
    assert np.array_equal(w.b, fast.b)
    assert np.array_equal(w.family, fast.family)
    assert w.pops == fast.pops and w.divisions == fast.divisions
    assert w.rng.bit_generator.state == fast.rng.bit_generator.state


def test_batch_capacity_and_replacement():
    w = World(Config(green=6010, red=100, start="adapted", backend="cpu", seed=314))
    w.s[: w.n, PROG] = 1.0
    w.run(12)
    assert w.uid - w.deaths == w.n == sum(w.pops)
    assert all(q <= limit for q, limit in zip(w.pops, w.limits))
    assert w.births > 500
    for q in range(0, w.n, 773):
        ev.validate_genome(w.g[q], int(w.b[q, KIND]))


def test_counterfactual_fixture():
    w = load(Path(__file__).resolve().parents[1] / "genesis/crisis.npz", backend="cpu")
    assert w.clock == 750 * 60 and w.cfg.seed == 10
    assert not w.cfg.rescue and w.rescues == 0
    assert w.pops == [953, 416]


def test_separate_cap_and_feeding():
    for bad in (4, -1, True, 9.5, 90000):
        with pytest.raises(ValueError):
            Config(green=5, red=1, cap_green=bad)
    w = World(Config(green=5, red=1, cap_green=6, cap_red=1, backend="cpu", feeding=0.6))
    w.split(0)
    w.split(1)
    w.split(5)
    assert w.pops == [6, 1] and w.limits == (6, 1)
    # One hunter contacts one producer while the others are kept at a distance.
    w.s[:7, :2] = np.array(
        [[30, 30], [140, 140], [160, 160], [180, 180], [200, 200], [31, 30], [220, 220]]
    )
    w.step()
    i = w.index(6)
    assert w.kills == 1 and w.s[i, PROG] == pytest.approx(0.9, abs=1e-5)


def test_small_capped_rescue():
    w = World(Config(green=1, red=1, cap_red=1, rescue=True, backend="cpu"))
    w.s[1, E] = 0
    w.run(HZ)
    assert w.pops[1] == 1 and w.rescues == 1


def test_offline_screening_matches_full():
    from tools.fit_video import ScreeningWorld

    cfg = Config(
        seed=13, green=250, red=17, start="adapted", cap_green=750, cap_red=150, backend="cpu"
    )
    w = World(cfg)
    quick = ScreeningWorld(cfg)
    for _ in range(6):
        w.run(60)
        quick.run(60)
        assert list(w.history) == list(quick.history)
        assert np.array_equal(w.b[: w.n], quick.b[: quick.n])
        assert np.array_equal(w.g[: w.n], quick.g[: quick.n])
        assert np.array_equal(w.act[: w.n, 24:], quick.act[: quick.n, 24:])


def test_corrupt_archive_blocks_bad_native_indices(tmp_path):
    from genesis.model import BASE, NE, NH

    w = World(Config(green=6, red=1, backend="cpu", start="random"))
    path = tmp_path / "bad.npz"
    for at, value in [(NH, 17), (NE, 3.5), (BASE, 100), (BASE + 1, 0), (1, 0.0)]:
        data = snapshot(w)
        data["g"][0, at] = value
        save(path, data)
        with pytest.raises(ValueError):
            load(path)
    data = snapshot(w)
    data["b"][1, 0] = data["b"][0, 0]
    save(path, data)
    with pytest.raises(ValueError):
        load(path)


def test_film_preset_starts_empty():
    from genesis.presets import video_config

    cfg = video_config()
    w = World(cfg)
    assert w.pops == [250, 17] and w.history[0][13] == 0
    assert cfg.backend == "auto" and not cfg.rescue
    assert w.limits[0] == 750 and 145 <= w.limits[1] <= 170
    assert video_config(seed=0).seed == 0


@pytest.mark.parametrize(("sender", "active"), [("green", 0), ("red", 1)])
def test_selective_signalling(sender, active):
    w = arena(1, 1, mode="eco")
    w.s[:2, :2] = [[100, 100], [140, 100]]
    for i in (0, 1):
        ev.connect(w.g[i], BIAS, CALL, 0.75)
    w.configure({"sender": sender})
    w.decide()
    w.decide()
    assert w.s[active, SA] > 0 and w.s[1 - active, SA] == 0
    assert w.act[active, SIG] == 0 and w.act[1 - active, SIG] > 0
    w.configure({"signals": False})
    assert np.all(w.s[:2, SA : SA + 3] == 0)
    with pytest.raises(ValueError):
        w.configure({"sender": "invalid"})
