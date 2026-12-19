from app.agent.tools import narrow_releases


def test_release_constraint():
    data = [
        dict(kind="github", title="core 1.3.30"),
        dict(kind="github", title="core 1.3.3"),
        dict(kind="github", title="sdk 0.4.15"),
    ]
    assert narrow_releases("请查 v1.3.3 版本", data) == [data[1]]
    assert narrow_releases("1.3.3 和 1.3.30 的区别", data) == data
    assert narrow_releases("近期动态", data) == data
    assert narrow_releases("v5.9.1", data) == data
