import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from api.services import instagram, pinterest


class FakeResponse:
    def __init__(self, text, url, status_code=200):
        self.text = text
        self.url = url
        self.status_code = status_code


class FakeSession:
    def __init__(self, page_html, result_html):
        self.headers = {}
        self.page_html = page_html
        self.result_html = result_html
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append(("get", url, kwargs))
        if len(self.calls) == 1:
            return FakeResponse(self.page_html, "https://pindown.io/en1" if "pindown" in url else "https://indown.io/fr4")
        return FakeResponse(self.result_html, url)

    def post(self, url, **kwargs):
        self.calls.append(("post", url, kwargs))
        return FakeResponse(self.result_html, url)


class PublicDownloaderFormTests(unittest.TestCase):
    def test_pindown_form_submission_extracts_public_mp4(self):
        html = """
        <form action="https://pindown.io/en1" method="post">
          <input type="hidden" name="lang" value="en">
          <input type="text" name="url" placeholder="Paste video URL Pinterest">
          <button type="submit" name="submit" value="Download">Download</button>
        </form>
        """
        media = 'https://v1.pinimg.com/videos/mc/720p/example.mp4'
        session = FakeSession(html, media)
        with patch.object(pinterest._requests, "Session", return_value=session):
            links = pinterest._try_pindown("https://www.pinterest.com/pin/123456/")
        self.assertEqual(links[0]["url"], media)
        self.assertEqual(session.calls[0][0], "get")
        self.assertEqual(session.calls[1][0], "post")
        submitted = session.calls[1][2]["data"]
        self.assertEqual(submitted["url"], "https://www.pinterest.com/pin/123456/")
        self.assertEqual(submitted["lang"], "en")
        self.assertEqual(submitted["submit"], "Download")

    def test_indown_form_submission_extracts_public_mp4(self):
        html = """
        <form action="https://indown.io/process" method="post">
          <input type="hidden" name="lang" value="fr">
          <input type="url" name="link" placeholder="Paste valid link here">
          <button type="submit" name="action" value="search">SEARCH</button>
        </form>
        """
        media = 'https://scontent.cdninstagram.com/v/example.mp4'
        session = FakeSession(html, media)
        with patch.object(instagram._requests, "Session", return_value=session):
            links = instagram._try_indown("https://www.instagram.com/reel/ABC123/")
        self.assertEqual(links[0]["url"], media)
        self.assertEqual(session.calls[1][0], "post")
        submitted = session.calls[1][2]["data"]
        self.assertEqual(submitted["link"], "https://www.instagram.com/reel/ABC123/")
        self.assertEqual(submitted["lang"], "fr")
        self.assertEqual(submitted["action"], "search")

    def test_pindown_rejects_external_form_action(self):
        html = """
        <form action="https://example.invalid/collect" method="post">
          <input name="url" placeholder="Pinterest URL">
        </form>
        """
        session = FakeSession(html, "")
        with patch.object(pinterest._requests, "Session", return_value=session):
            links = pinterest._try_pindown("https://www.pinterest.com/pin/123456/")
        self.assertEqual(links, [])
        self.assertEqual(len(session.calls), 1)

    def test_indown_rejects_external_form_action(self):
        html = """
        <form action="https://example.invalid/collect" method="post">
          <input name="url" placeholder="Instagram URL">
        </form>
        """
        session = FakeSession(html, "")
        with patch.object(instagram._requests, "Session", return_value=session):
            links = instagram._try_indown("https://www.instagram.com/reel/ABC123/")
        self.assertEqual(links, [])
        self.assertEqual(len(session.calls), 1)


    def test_parth_dl_prefers_audio_bearing_instagram_cdn_format(self):
        class FakeDownloader:
            def __init__(self, **kwargs):
                pass

            def get_info(self, url):
                return {
                    "title": "Test Reel",
                    "thumbnail": "https://scontent.cdninstagram.com/thumb.jpg",
                    "entries": [{
                        "kind": "video",
                        "formats": [
                            {
                                "url": "https://scontent.cdninstagram.com/video-no-audio.mp4",
                                "width": 1080,
                                "height": 1920,
                                "has_audio": False,
                            },
                            {
                                "url": "https://scontent.cdninstagram.com/video-with-audio.mp4?token=a&sig=b",
                                "width": 720,
                                "height": 1280,
                                "has_audio": True,
                            },
                        ],
                    }],
                }

        fake_module = SimpleNamespace(InstagramDownloader=FakeDownloader)
        with patch.dict(sys.modules, {"parth_dl": fake_module}):
            links, title, thumbnail = instagram._try_parth_dl(
                "https://www.instagram.com/reel/ABC123/"
            )

        self.assertEqual(title, "Test Reel")
        self.assertEqual(thumbnail, "https://scontent.cdninstagram.com/thumb.jpg")
        self.assertEqual(len(links), 1)
        self.assertIn("token=a&sig=b", links[0]["url"])
        self.assertEqual(links[0]["quality"], "1280p")

    def test_parth_dl_rejects_non_instagram_cdn_and_video_without_audio(self):
        class FakeDownloader:
            def __init__(self, **kwargs):
                pass

            def get_info(self, url):
                return {
                    "entries": [{
                        "kind": "video",
                        "formats": [{
                            "url": "https://example.invalid/video.mp4",
                            "width": 720,
                            "height": 1280,
                            "has_audio": True,
                        }],
                    }],
                }

        fake_module = SimpleNamespace(InstagramDownloader=FakeDownloader)
        with patch.dict(sys.modules, {"parth_dl": fake_module}):
            links, title, thumbnail = instagram._try_parth_dl(
                "https://www.instagram.com/reel/ABC123/"
            )

        self.assertEqual(links, [])
        self.assertEqual(title, "")
        self.assertEqual(thumbnail, "")



if __name__ == "__main__":
    unittest.main()
