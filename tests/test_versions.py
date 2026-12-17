import json

from wowbot.ingest import areas, client_items, client_world
from wowbot.ingest.versions import Digest


def test_digest_ignores_fetch_order_and_follows_content():
    first, second = Digest(), Digest()
    first.add("Faction enUS", "ID\n1\n")
    first.add("Map enUS", "ID\n2\n")
    second.add("Map enUS", "ID\n2\n")
    second.add("Faction enUS", "ID\n1\n")
    assert first.version == second.version and first.version.startswith("sha256:")
    changed = Digest()
    changed.add("Faction enUS", "ID\n1\n")
    changed.add("Map enUS", "ID\n3\n")
    assert changed.version != first.version
    assert set(json.loads(json.dumps(first.detail()))["files"]) == {"Faction enUS", "Map enUS"}


def test_client_downloads_land_in_the_digest(monkeypatch):
    monkeypatch.setattr(client_world, "download", lambda table, locale: f"ID,Name_lang\n1,{table}-{locale}\n")
    digest = Digest()
    assert client_world.fetch("Map", "deDE", digest) == [{"ID": "1", "Name_lang": "Map-deDE"}]
    monkeypatch.setattr(client_items, "_download", lambda locale: f"csv-{locale}")
    assert client_items._fetch("enUS", digest) == "csv-enUS"
    monkeypatch.setattr(areas, "_download", lambda locale, branch: f"csv-{locale}-{branch}")
    assert areas._fetch("deDE", "wow_classic", digest) == "csv-deDE-wow_classic"
    assert set(digest.files) == {"Map deDE", "ItemSparse enUS", "AreaTable deDE wow_classic"}
