"""The Facebook login asks for ads permissions only on a channel that boosts: a Meta app made for the Page use case has
none, and asking for them fails the whole login ("Invalid Scopes")."""
import os
import tempfile

os.environ["VF_DATA_DIR"] = tempfile.mkdtemp(prefix="vf_fbscopes_")

from app import db  # noqa: E402
from app.pipeline import facebook  # noqa: E402


def test_ads_scopes_only_when_boosting():
    db.init()
    plain = db.save_channel(None, "Page only", {"fb_ad_account": "", "fb_boost": "off"})
    boost = db.save_channel(None, "Boosts", {"fb_ad_account": "act_123", "fb_boost": "auto"})
    assert facebook.scopes_for(plain) == facebook.PAGE_SCOPES
    assert set(facebook.ADS_SCOPES) <= set(facebook.scopes_for(boost))
    assert "pages_manage_posts" in facebook.scopes_for(plain)


if __name__ == "__main__":
    test_ads_scopes_only_when_boosting()
    print("PASS test_ads_scopes_only_when_boosting")
