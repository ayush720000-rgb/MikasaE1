"""Formatting that users see: panel guide, /games paging, guest game cards, /ask text cleanup."""

import asyncio
import unittest
from unittest import mock

from tests import support

support.install()

from bot.mikasa_parts import boot_config  # noqa: E402
from bot.mikasa_parts import couple_search_moderation as csm  # noqa: E402
from bot.mikasa_parts import panel_core  # noqa: E402
from bot.mikasa_parts.games_menu_hush import games_menu  # noqa: E402


class PanelGuideTests(unittest.TestCase):
    def test_every_broadcast_command_is_in_its_own_blockquote(self):
        page = panel_core._panel_guide_page(0)
        self.assertIn("<blockquote>✧ <code>/allcast", page)
        self.assertIn("<blockquote>✧ <code>/sendmode</code>", page)
        self.assertIn("<blockquote>✧ <code>[6262292106908278372]</code>", page)
        self.assertEqual(page.count("<blockquote>"), page.count("</blockquote>"))

    def test_broadcast_guide_is_short(self):
        page = panel_core._panel_guide_page(0)
        self.assertLessEqual(page.count("<blockquote>"), 11)

    def test_owner_page_lists_each_command_in_a_blockquote(self):
        page = panel_core._panel_guide_page(1)
        self.assertIn("<blockquote>✧ <code>/panel</code>", page)
        self.assertEqual(page.count("<blockquote>"), page.count("</blockquote>"))

    def test_guide_has_two_tabs_broadcasts_and_owner(self):
        self.assertEqual([title for _, title in panel_core._GUIDE_TITLES], ["Broadcasts", "Owner"])


class GamesPagingTests(unittest.TestCase):
    def test_page_shows_two_rows_of_two_games(self):
        self.assertEqual(games_menu.GAMES_ROW_SIZE, 2)
        self.assertEqual(games_menu.GAMES_PER_PAGE, 4)
        page = games_menu._games_buttons_html(0, None)
        self.assertEqual(page.count('data="game_guide:'), 4)
        self.assertEqual(page.count("<tg-button-row>"), 3)  # two game rows and one NEXT row

    def test_next_page_is_offered_from_the_first_page(self):
        self.assertIn('data="gpage:1:0"', games_menu._games_buttons_html(0, None))


class GuestCardTests(unittest.TestCase):
    def test_game_card_is_one_blockquote_with_a_coloured_button(self):
        sent = []

        async def fake_api(method, payload):
            sent.append(payload)
            return {}

        with mock.patch.object(boot_config, "_telegram_api", fake_api):
            asyncio.run(csm._send_guest_game_card("q", "chess"))
        content = sent[0]["result"]["input_message_content"]
        self.assertEqual(content["parse_mode"], "HTML")
        self.assertEqual(content["message_text"].count("<blockquote>"), 1)
        self.assertIn("♟ ᴍɪᴋᴀꜱᴀ ᴄʜᴇꜱꜱ", content["message_text"])
        self.assertEqual(sent[0]["result"]["reply_markup"]["inline_keyboard"][0][0]["style"], "primary")


class AnswerCleanupTests(unittest.TestCase):
    def test_markdown_headings_and_bullets_are_cleaned(self):
        out = csm._clean_ai_text("### Proof\n* first step\n* second step")
        self.assertIn("**Proof**", out)
        self.assertIn("┊ first step", out)
        self.assertNotIn("###", out)

    def test_inline_run_on_bullets_are_split(self):
        out = csm._clean_ai_text("Given: * PQRS is a parallelogram. * PR is a diagonal.")
        self.assertIn("\n┊ PR is a diagonal.", out)

    def test_plain_latex_loses_dollar_signs_but_amounts_stay(self):
        self.assertEqual(csm._latex_to_unicode("$PQRS$ costs $5 and $10"), "PQRS costs $5 and $10")

    def test_rich_blocks_gives_each_line_its_own_blockquote(self):
        out = csm._rich_blocks("line one\nline two\n\n<table><tr><td>a</td></tr></table>")
        self.assertEqual(out.count("<blockquote>"), 3)
        self.assertIn("<blockquote><table><tr><td>a</td></tr></table></blockquote>", out)


class VisualTopicTests(unittest.TestCase):
    def test_visual_questions_give_the_topic(self):
        self.assertEqual(csm._visual_topic("show me a pangolin"), "pangolin")
        self.assertEqual(csm._visual_topic("what does a pangolin look like?"), "pangolin")

    def test_plural_image_requests_give_the_topic(self):
        self.assertEqual(csm._visual_topic("Can you send some images of taj mahal"), "taj mahal")

    def test_plain_questions_send_no_image(self):
        self.assertIsNone(csm._visual_topic("what is 2 plus 2"))
        self.assertIsNone(csm._visual_topic("prove the areas are equal"))


class SearchMemoryAndImageTests(unittest.TestCase):
    def test_follow_up_thread_keeps_the_last_five_exchanges(self):
        key = (-1001, 42)
        history = []
        for i in range(7):
            csm._remember_search(-1001, 42, f"q{i}", f"a{i}", history=history)
            history = csm._search_replies[key]
        self.assertEqual([q for q, _ in history], ["q2", "q3", "q4", "q5", "q6"])

    def test_transparent_png_becomes_a_white_background_jpeg(self):
        import inspect
        import io
        from PIL import Image

        if not inspect.isfunction(Image.open):
            self.skipTest("Pillow is stubbed in the test environment")
        png = io.BytesIO()
        Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(png, "PNG")
        out = Image.open(io.BytesIO(csm._to_jpeg_bytes(png.getvalue())))
        self.assertEqual(out.format, "JPEG")
        self.assertEqual(out.getpixel((0, 0)), (255, 255, 255))


class RefusalStripTests(unittest.TestCase):
    def test_claims_about_not_sending_images_are_removed(self):
        text = "I cannot generate, create, or send image files directly. I am a text-based assistant.\n• Description: Naruto is a ninja."
        out = csm._strip_refusals(text)
        self.assertNotIn("cannot", out)
        self.assertNotIn("text-based", out)
        self.assertIn("• Description: Naruto is a ninja.", out)


if __name__ == "__main__":
    unittest.main()
