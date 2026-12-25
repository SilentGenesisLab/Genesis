import json
import struct

import numpy as np
import pytest
from starlette.testclient import TestClient

from genesis.model import Config
from genesis.server import build
from genesis.storage import load


@pytest.fixture
def api(tmp_path):
    with TestClient(
        build(home=tmp_path, cfg=Config(green=6, red=2, backend="cpu"), paused=True)
    ) as client:
        yield client


def request(client, cmd, **data):
    r = client.post("/api", json={"cmd": cmd, **data})
    assert r.status_code == 200, r.text
    return r.json()


def pull(socket, **kw):
    socket.send_json(kw)
    pkt = socket.receive_bytes()
    size = struct.unpack_from("<I", pkt)[0]
    assert not size % 4
    m = json.loads(pkt[4 : 4 + size])
    coords = np.frombuffer(pkt, offset=4 + size, dtype="<f4").reshape(-1, 12)
    assert len(coords) == sum(m["pop"])
    return m, coords


def test_stream_step_save_load(api):
    with api.websocket_connect("/ws") as sock:
        m, a = pull(sock, id=1)
        assert m["step"] == 0 and m["pause"]
        assert m["detail"]["uid"] == 1
        assert a[:, 11].view(np.uint32).tolist() == list(range(1, 9))
        request(api, "step")
        assert pull(sock)[0]["step"] == 1
        assert request(api, "save", slot="slot1")["tick"] == 1
        assert "slot1" in request(api, "slots")["slots"]
        request(api, "config", values={"metabolism": 2.2})
        request(api, "step")
        assert pull(sock)[0]["step"] == 2
        request(api, "load", slot="slot1")
        m2, _ = pull(sock)
        assert m2["step"] == 1 and m2["config"]["metabolism"] == 1
        request(api, "speed", value=5)
        assert pull(sock)[0]["rate"] == 5


def test_new_world_network_api(api):
    request(
        api,
        "new",
        config={"green": 20, "red": 8, "mode": "eco", "start": "random", "backend": "cpu"},
    )
    request(api, "pause", value=True)
    with api.websocket_connect("/ws") as sock:
        m, a = pull(sock)
        assert m["config"]["mode"] == "eco" and m["run"] == 2
        q = api.get("/api/genome/" + str(a[0, 11].view(np.uint32)))
        assert q.status_code == 200
        child = request(api, "import", individual=q.json())
        updated, _ = pull(sock, id=child["uid"])
        assert updated["detail"]["uid"] == child["uid"]
        assert updated["added"] == 1
        assert updated["interventions"][-1][1] == "import"
    assert "meanLinks" in api.get("/api/data.csv").text
    assert api.get("/api/genome/1000000").status_code == 404


def test_input_rejections(api):
    for data in [
        {"cmd": "speed", "value": -1},
        {"cmd": "new", "config": {"green": -1}},
        {"cmd": "save", "slot": "../x"},
        {"cmd": "import", "individual": {"schema": 1, "kind": 2, "dna": []}},
        {"cmd": "config", "values": {"mode": "xx"}},
        {"cmd": "pause", "value": "false"},
    ]:
        assert api.post("/api", json=data).status_code == 400
    assert (
        api.post(
            "/api", json={"cmd": "step"}, headers={"Origin": "http://unrelated.test"}
        ).status_code
        == 403
    )
    assert api.post("/api", content="{}").status_code == 403
    assert api.post("/api", json={"cmd": "step", "b": "0" * 70000}).status_code == 413
    assert api.get("/api/health").json()["tick"] == 0


def test_static_and_restore(api, tmp_path):
    assert (
        api.get("/app.js")
        .headers["content-type"]
        .startswith(("text/javascript", "application/javascript"))
    )
    assert "数字生命实验室" in api.get("/").text
    assert api.get("/reference/qwrp3lB-jkQ.mp4").status_code == 404
    request(api, "step")
    request(api, "save", slot="auto")
    assert load(tmp_path / "auto.npz").clock == 1
    assert api.get("/api/health").json()["app"] == "genesis"


def test_pause_delta_and_edit_without_tick(api, tmp_path):
    with api.websocket_connect("/ws") as sock:
        m, _ = pull(sock)
        sock.send_json({"same": m["token"]})
        assert sock.receive_bytes() == b""
        request(api, "save", slot="auto")
        # Edits still matter when the physics clock is paused.
        request(api, "config", values={"feeding": 1.4})
        new, _ = pull(sock, same=m["token"])
        assert m["step"] == new["step"] and new["token"] != m["token"]
        assert api.app.state.engine.last_save_tick == -1
        assert new["config"]["feeding"] == 1.4
        request(api, "elite", kind=0)
        assert pull(sock, same=new["token"])[0]["pop"] == [7, 2]
        request(api, "speed", value=15)
        assert pull(sock)[0]["rate"] == 15


def test_same_tick_changes_survive_shutdown(tmp_path):
    with TestClient(
        build(home=tmp_path, cfg=Config(green=3, red=1, backend="cpu"), paused=True)
    ) as client:
        request(client, "save", slot="auto")
        request(client, "config", values={"metabolism": 1.4})
        request(client, "elite", kind=1)
    w = load(tmp_path / "auto.npz")
    assert w.cfg.metabolism == 1.4 and w.pops == [3, 2] and w.clock == 0


def test_websocket_bad_message_does_not_kill_engine(api):
    with api.websocket_connect("/ws") as sock:
        sock.send_json({"id": []})
        assert sock.receive()["type"] == "websocket.close"
    assert api.get("/api/health").status_code == 200


def test_corrupt_autosave_fallback(tmp_path):
    (tmp_path / "auto.npz").write_bytes(b"unreadable")
    with (
        TestClient(build(home=tmp_path, paused=True, restore=True, override="cpu")) as client,
        client.websocket_connect("/ws") as sock,
    ):
        msg, _ = pull(sock)
        assert msg["warn"] and msg["step"] == 480 * 60


def test_teaching_isolated_from_active_world(api):
    engine = api.app.state.engine
    old = engine.world
    rng = old.rng.bit_generator.state
    assert "原理演示" in api.get("/lessons.html").text
    for level, times in enumerate([6, 3, 2]):
        replied = api.get("/api/lesson/digestion?level=" + str(level))
        assert replied.status_code == 200
        frames = replied.json()["frames"]
        assert len(frames) == 106 and frames[-1]["kills"] == 6 and frames[-1]["fed"] == times
    assert api.get("/api/lesson/vision?level=3").status_code == 400
    assert api.get("/api/lesson/bad").status_code == 400
    assert engine.world is old and old.clock == 0 and old.rng.bit_generator.state == rng


def test_replay_media_limited_to_local_allowlist(api):
    exposed = api.get("/api/clips").json()
    assert set(exposed) <= {"trace", "outcome", "cycles", "reference"}
    assert api.get("/api/clips/auto").status_code == 404
    assert (
        api.get("/api/clips/reference", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    )
    for key in exposed:
        reply = api.get("/api/clips/" + key, headers={"Range": "bytes=0-63"})
        assert reply.status_code == 206
        assert reply.headers["content-type"] == "video/mp4"
        assert len(reply.content) == 64 and reply.content[4:8] == b"ftyp"


def test_populations_current_run_only(api):
    url = "/api/populations"
    assert api.get(url, headers={"Origin": "http://unrelated.test"}).status_code == 403
    start = api.get(url)
    assert start.headers["cache-control"] == "no-store"
    assert start.json() == {"run": 1, "rows": [[0, 6, 2]]}
    for _ in range(60):
        request(api, "step")
    data = api.get(url).json()
    assert len(data["rows"]) == 2 and data["rows"][1][0] == 60
    assert api.get("/api/health").json()["tick"] == 60
    request(api, "new", config={"green": 7, "red": 1, "backend": "cpu"})
    request(api, "pause", value=True)
    assert api.get(url).json() == {"run": 2, "rows": [[0, 7, 1]]}


def test_populations_retains_early_rows(tmp_path):
    from genesis.storage import Store
    from genesis.world import World

    db = Store(tmp_path)
    try:
        db.begin(World(Config(green=10, red=3, backend="cpu")))
        db.append([[sec * 60, 6, 4, 123] for sec in range(1, 1801)])
        data = db.populations(900 * 60)
        assert len(data) == 901
        assert data[0] == [0, 10, 3] and data[-1] == [54000, 6, 4]
    finally:
        db.close()
