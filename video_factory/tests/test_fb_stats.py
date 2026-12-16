from app.pipeline import facebook


def test_stats_reel_views_and_no_removed_metric(monkeypatch):
    asked = []

    def call(method, path, params, token):
        asked.append((path, params))
        if path == "77":
            return {"views": 11, "id": "77"}
        if path.endswith("/video_insights"):
            assert "unique" not in params["metric"]          # removed in Graph v25: it fails the whole call
            return {"data": []}                               # a Reel: insights come back empty
        return {"summary": {"total_count": 2}}
    monkeypatch.setattr(facebook, "_need", lambda cid: {"token": "t"})
    monkeypatch.setattr(facebook, "call", call)
    assert facebook.stats(1, "77") == {"views": 11, "likes": 2, "comments": 2}
