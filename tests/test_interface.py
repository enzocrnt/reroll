"""Uses the real interface in headless Chrome, with the online demo's sample photos."""

import functools
import http.server
import threading

import pytest
from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

from reroll import crop
from tools.build_site import build


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    folder = tmp_path_factory.mktemp("site") / "site"
    build(folder)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    http.server.ThreadingHTTPServer.request_queue_size = 100  # A page asks for many photos at once.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    driver = webdriver.Chrome(options=options)
    driver.address = f"http://127.0.0.1:{server.server_port}/demo/"
    yield driver
    driver.quit()
    server.shutdown()


class Page:
    def __init__(self, driver):
        self.driver = driver

    def all(self, css):
        return self.driver.find_elements(By.CSS_SELECTOR, css)

    def one(self, css):
        return self.driver.find_element(By.CSS_SELECTOR, css)

    def click(self, css):
        element = self.one(css)
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
        element.click()

    def wait(self, check):
        return WebDriverWait(self.driver, 15, 0.05, [StaleElementReferenceException]).until(lambda _: check())

    def settle(self):
        """Wait for new photos and for animations to finish, except ones that never end."""
        self.wait(lambda: self.driver.execute_script("""return !document.querySelector('#grid')?.inert
            && document.getAnimations().every(a => a.playState !== 'running' || a.effect.getComputedTiming().endTime === Infinity)"""))

    def go(self, name):
        self.click(f"[data-go={name}]")

    def names(self):
        return self.driver.execute_script("return [...document.querySelectorAll('.grid .tile:not(.ghost)')].map(tile => tile.title)")

    def previewed(self, where="create"):
        return self.driver.execute_script(
            f"return document.querySelector('#{where}Preview .slide:not([inert]) img')?.alt")

    def caption(self):
        """Read in one step, because opening the page replaces the box."""
        return self.driver.execute_script("return document.querySelector('#caption')?.value ?? ''")

    def reroll(self):
        before = self.names()
        self.click("#rerollButton")
        self.wait(lambda: self.names() != before)

    def choose(self, css, value):
        self.driver.execute_script(
            "const s = document.querySelector(arguments[0]); s.value = arguments[1]; s.dispatchEvent(new Event('change'))", css, value)

    def save(self):
        self.click("#saveButton")
        self.wait(self.one("#savedPopup").is_displayed)

    def queue_is_open(self):
        """The queue is drawn before it's shown, so a visible caption box is ready to use."""
        return self.driver.execute_script("return Boolean(document.querySelector('#caption')?.checkVisibility())")

    def month(self):
        self.click("#periods button:nth-child(3)")
        self.settle()
        self.wait(lambda: len(self.names()) == 20)


@pytest.fixture
def page(browser):
    browser.get(browser.address)
    browser.execute_script("sessionStorage.clear()")
    browser.get_log("browser")
    browser.refresh()
    page = Page(browser)
    page.wait(lambda: len(page.names()) == 20)
    yield page
    problems = [entry["message"] for entry in browser.get_log("browser") if entry["level"] == "SEVERE"]
    assert not problems, problems


def test_locking_keeps_a_photo_and_never_moves_the_preview(page):
    page.click(".grid li:nth-child(3) .tile")
    kept, shown = page.names()[2], page.previewed()
    assert shown == page.names()[0]
    for _ in range(3):
        page.reroll()
        assert page.names()[2] == kept
    assert page.one(".grid li:nth-child(3) .tile").get_attribute("aria-pressed") == "true"


def test_animations_leave_nothing_behind_and_can_be_turned_off(page):
    moving = "return document.querySelectorAll('.ghost, .leaving, .flying').length"
    page.click(".grid li:nth-child(2) .tile")
    locked = page.names()[1]
    for _ in range(3):  # Each reroll interrupts the last.
        page.click("#rerollButton")
    page.wait(lambda: page.driver.execute_script(moving) == 0)
    assert len(page.names()) == 20 and page.names()[1] == locked

    page.go("settings")
    page.click("[data-animations=off]")
    page.driver.refresh()
    page.wait(lambda: len(page.names()) == 20)
    page.driver.execute_script("""window.moved = 0;
        new MutationObserver(() => { moved += document.querySelectorAll('.ghost, .leaving, .flying').length; })
            .observe(document.body, { childList: true, subtree: true });""")
    page.reroll()
    page.save()
    assert page.driver.execute_script("return [moved, document.getAnimations().length]") == [0, 0]
    page.go("settings")
    assert page.one("[data-animations=off]").get_attribute("aria-pressed") == "true"


def test_undo_restores_photos_order_and_locks(page):
    page.click(".grid li:nth-child(2) .tile")
    before = page.names()
    page.reroll()
    page.click("#undoButton")
    assert page.names() == before
    assert page.one(".grid li:nth-child(2) .tile").get_attribute("aria-pressed") == "true"


def test_preview_follows_the_order(page):
    first, second = page.names()[:2]
    page.one(".grid li:nth-child(1) .tile").send_keys(Keys.ALT, Keys.ARROW_RIGHT)
    assert page.names()[:2] == [second, first]
    assert page.previewed() == first  # The same photo stays in view, now in second place.
    assert page.one("#createPreview .counter").text == "2/20"
    page.one("#createPreview .frame").send_keys(Keys.ARROW_LEFT)
    assert page.previewed() == second


def test_every_file_count(page):
    for count in (1, 7, 20):
        page.choose("#countSelect", str(count))
        page.wait(lambda: len(page.names()) == count)
        assert page.one("#saveButton").text == f"Save {count} to queue"


def test_options_change_nothing_until_confirmed(page):
    def periods():
        return [button.text for button in page.all("#periods button")]

    assert periods() == ["Day", "Range", "Month", "Year"]
    page.click("#optionsButton")
    page.click("#optionsForm [value=all]")
    page.click("#optionsCancel")
    assert periods() == ["Day", "Range", "Month", "Year"]
    page.click("#optionsButton")
    page.click("#optionsForm [value=all]")
    page.click("#optionsForm [value=year]")
    page.click("#optionsForm [name=preview]")
    page.click("#optionsForm [type=submit]")
    page.wait(lambda: periods() == ["Day", "Range", "Month", "All time"])
    assert not page.one("#createPreview").is_displayed()
    page.driver.refresh()
    page.wait(lambda: periods() == ["Day", "Range", "Month", "All time"])


def test_save_then_view_queue_and_write_a_caption(page):
    page.month()
    saved = page.names()
    page.save()
    assert page.one("#savedTitle").text == "20 files saved to your queue"
    page.click("#viewQueue")
    page.wait(page.queue_is_open)
    assert page.previewed("queue") == saved[0]
    box = page.one("#caption")
    box.send_keys("\nHello #dump")
    page.settle()
    assert page.one("#queuePreview .post-caption").text.endswith("Hello #dump")
    page.go("create")
    page.go("queue")
    page.wait(lambda: page.caption().endswith("Hello #dump"))


def test_typing_survives_a_slow_refresh(page):
    page.save()
    page.driver.execute_script("""
        const real = eel.get_batches;
        eel.get_batches = () => async () => { const r = await real()(); await new Promise(f => setTimeout(f, 700)); return r; };""")
    page.click("#viewQueue")
    page.wait(page.queue_is_open)
    box = page.one("#caption")
    box.send_keys(" typed early")
    page.driver.execute_async_script("setTimeout(arguments[0], 1500)")
    assert box.get_attribute("value").endswith(" typed early")
    page.go("create")
    page.go("queue")
    page.driver.execute_async_script("setTimeout(arguments[0], 1000)")
    assert page.caption().endswith(" typed early")


def test_edit_a_queued_batch(page):
    def color(css):
        page.settle()
        return page.one(css).value_of_css_property("background-color")

    violet = color("#rerollButton")
    page.month()
    page.save()
    page.click("#viewQueue")
    page.wait(page.queue_is_open)
    page.one("#caption").send_keys(" mine")
    edit = "//section[@data-page='queue']//button[normalize-space()='Edit photos']"
    page.driver.find_element(By.XPATH, edit).click()
    page.wait(page.one("#editBanner").is_displayed)
    original = page.names()
    assert len(page.all(".grid .locked")) == 20
    assert page.one("#rerollButton").text == "Reroll" and color("#rerollButton") != violet
    assert page.one("#saveButton").text == "Save changes" and color("#saveButton") == violet

    # Cancel keeps the batch, after asking.
    page.one(".grid li:nth-child(1) .tile").send_keys(Keys.ALT, Keys.ARROW_RIGHT)
    page.click("#cancelEdit")
    page.wait(page.one("#confirmDialog").is_displayed)
    page.click("#confirmButton")
    page.wait(page.queue_is_open)
    assert page.previewed("queue") == original[0]

    page.driver.find_element(By.XPATH, edit).click()
    page.wait(page.one("#editBanner").is_displayed)
    assert page.names() == original
    page.click(".grid li:nth-child(1) .tile")
    page.reroll()
    changed = page.names()
    assert changed[0] != original[0] and changed[1:] == original[1:]
    page.click("#saveButton")
    page.wait(lambda: page.previewed("queue") == changed[0])
    assert page.caption().endswith(" mine")
    page.go("create")
    assert not page.one("#editBanner").is_displayed()
    assert color("#rerollButton") == violet


@pytest.mark.parametrize("width, height", [(1920, 1000), (2869, 1587), (3840, 2000)])
def test_large_windows_are_filled(page, width, height):
    size = {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False}
    page.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", size)
    try:
        page.month()
        for count in ("20", "19", "7", "1"):
            page.choose("#countSelect", count)
            page.wait(lambda: len(page.names()) == int(count))
            page.driver.execute_async_script("requestAnimationFrame(() => requestAnimationFrame(arguments[0]))")
            deck, off_center, top, last, footer, wrong, scrolls = page.driver.execute_script("""
                const box = css => document.querySelector(css).getBoundingClientRect();
                const middle = css => (box(css).top + box(css).bottom) / 2;
                const tiles = [...document.querySelectorAll('.grid li')];
                const root = document.documentElement;
                const uneven = tiles.filter(li => {
                    const { width, height } = li.getBoundingClientRect();
                    return Math.abs(width - box('.grid li').width) > 1 || Math.max(width / height, height / width) > 1.31;
                });
                return [box('#createLayout').bottom, Math.abs((box('#createPreview .post-header').top + box('#createPreview .shapes').bottom) / 2 - middle('.deck')),
                    Math.min(...tiles.map(li => li.getBoundingClientRect().top)) - box('.grid').top,
                    Math.max(...tiles.map(li => li.getBoundingClientRect().bottom)), box('#gridFooter').top, uneven.length,
                    root.scrollHeight > innerHeight + 1 || root.scrollWidth > innerWidth];""")
            assert height - 40 < deck <= height and off_center < 2 and not wrong
            assert top > -1 and last <= footer and not scrolls
        page.choose("#countSelect", "20")
        page.wait(lambda: len(page.names()) == 20)
        page.click("#createPreview .arrow.forward")
        assert page.driver.execute_script("return document.querySelector('#createPreview .frame').scrollLeft") == 0
    finally:
        page.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


def test_crop_and_rotate(page):
    def drag(start, end):
        ActionChains(page.driver, duration=60).move_to_element_with_offset(stage, *start).click_and_hold().move_to_element_with_offset(
            stage, *end).release().perform()

    def turned():
        return page.driver.execute_script("return document.querySelector('#adjustPhoto img')?.style.transform || ''")

    def degrees():
        return float(page.one("#adjustDegrees").get_attribute("value"))

    page.save()
    page.click("#viewQueue")
    page.wait(page.queue_is_open)
    page.click("[data-crop]")
    page.wait(turned)
    stage = page.one("#adjustStage")
    box = page.one("#adjustFrame").rect
    assert not page.one("#adjustReset").is_enabled()

    # Typing an exact angle, and dragging outside the frame, both rotate.
    # Select with a script, because the select-all shortcut is different on a Mac.
    page.driver.execute_script("const d = document.querySelector('#adjustDegrees'); d.focus(); d.select()")
    page.one("#adjustDegrees").send_keys("12")
    assert turned() == "rotate(12deg)"
    side = round(box["width"] / 2 + 60)
    drag((side, 0), (side, 40))
    assert degrees() > 14
    page.one("#adjustAngle").send_keys(Keys.SHIFT + Keys.ARROW_LEFT)

    # Dragging inside moves the photo, once there's room to.
    page.driver.execute_script("const z = document.querySelector('#adjustZoom'); z.value = 1.3; z.dispatchEvent(new Event('input'))")
    before, angle = page.one("#adjustPhoto img").get_attribute("style"), degrees()
    drag((0, 0), (-40, 0))
    assert page.one("#adjustPhoto img").get_attribute("style") != before and degrees() == angle

    page.click("#adjustRight")
    page.click("#adjustForward")
    page.wait(lambda: turned() == "rotate(0deg)")
    page.click("#adjustBack")
    page.wait(lambda: turned() == f"rotate({90 + angle:g}deg)")
    page.click("#adjustDone")
    preview = "return document.querySelector('#queuePreview .slide:not([inert]) img').style.transform"
    page.wait(lambda: page.driver.execute_script(preview) == f"rotate({90 + angle:g}deg)")
    assert len(page.all(".batch .cropped")) == 1

    page.click("#queuePreview .arrow.adjust")
    page.wait(turned)
    page.click("#adjustReset")
    page.one("#adjustStage").send_keys(Keys.ESCAPE)
    page.wait(lambda: page.driver.execute_script(preview) == "")


def test_preview_and_post_are_cropped_the_same_way(page):
    cases = [(size, ratio, turn, angle, zoom, x, y)
             for size in ([800, 600], [600, 900]) for ratio in (0.8, 1, 16 / 9) for turn in (0, 90, 180, 270)
             for angle, zoom, x, y in ((0, 1, 0.5, 0.5), (12, 1.5, 0.1, 0.9), (-45, 2, 0.7, 0.3))]
    shown = page.driver.execute_async_script("""
        const [cases, done] = arguments;
        import('./crop.js').then(({ fit }) => done(cases.map(([size, ratio, turn, angle, zoom, x, y]) => {
            const f = fit(size, ratio, { turn, angle, zoom, x, y });
            return [f.across, f.down, f.x, f.y];
        })))""", cases)
    for (size, ratio, turn, angle, zoom, x, y), (across, down, left, top) in zip(cases, shown):
        turn_point = {0: lambda x, y: (x, y), 90: lambda x, y: (1 - y, x), 180: lambda x, y: (1 - x, 1 - y), 270: lambda x, y: (y, 1 - x)}[turn]
        width, height = size if turn % 180 == 0 else size[::-1]
        made = crop.frame(width, height, ratio, angle, zoom, *turn_point(x, y))
        left, top = turn_point(left, top)
        assert made == pytest.approx((across, down, left * width, top * height))


def test_username_replaces_the_placeholder(page):
    names = "return [...document.querySelectorAll('#createPreview b')].map(b => b.textContent.trim())"
    assert page.driver.execute_script(names) == ["your_account", "your_account"]
    page.go("settings")
    page.one("#usernameInput").send_keys("@my name_1")
    assert page.one("#usernameInput").get_attribute("value") == "myname_1"
    page.wait(lambda: "myname_1" in page.driver.execute_script("return sessionStorage.getItem('reroll-demo') || ''"))
    page.driver.refresh()
    page.wait(lambda: page.driver.execute_script(names) == ["myname_1", "myname_1"])


def test_calendar_marks_days_that_were_posted(page):
    page.save()
    page.go("calendar")
    page.wait(lambda: page.all("#calendarMonth .day.selected"))
    assert not page.all(".posted-mark")
    page.driver.execute_async_script("""
        const done = arguments[0];
        eel.get_batches()().then(r => eel.mark_posted(r.data[0].key)()).then(done)""")
    page.go("create")
    page.go("calendar")
    page.wait(lambda: [mark.text for mark in page.all(".posted-mark")] == ["Posted"])


def test_calendar_and_large_view(page):
    page.go("calendar")
    page.wait(lambda: len(page.all("#daySamples .tile")) == 9)
    page.wait(lambda: len(page.all("#calendarMonth .day img")) == len(page.all("#calendarMonth .has-files")))
    page.click("#wholeMonth")
    page.wait(lambda: page.one("#periodLabel").text == "July 2024")
    page.settle()
    ActionChains(page.driver).move_to_element(page.one(".grid li:nth-child(4)")).perform()
    page.click(".grid li:nth-child(4) .enlarge-tile")
    page.settle()
    assert page.one("#viewerName").text == f"4 of {len(page.names())} · {page.names()[3]}"
    page.one("#viewer").send_keys(Keys.ARROW_RIGHT)
    assert page.one("#viewerName").text.startswith("5 of")
    assert not page.all(".grid .locked")


LOW_CONTRAST = """
        const parse = value => value.match(/[\\d.]+/g).map(Number);
        const light = ([r, g, b]) => [r, g, b].map(v => v / 255).map(v => v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
            .reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
        const found = [];
        for (const node of document.querySelectorAll('body *')) {
            if (![...node.childNodes].some(c => c.nodeType === 3 && c.textContent.trim()) || !node.checkVisibility()) continue;
            if (node.closest('.frame, .tile, :disabled, option, #toast')) continue;
            let back = node, color = [0, 0, 0, 0];
            while (back && (color = parse(getComputedStyle(back).backgroundColor)).length === 4 && color[3] < 1) back = back.parentElement;
            const [a, b] = [light(parse(getComputedStyle(node).color)), light(color)].sort((x, y) => y - x);
            const ratio = (a + .05) / (b + .05);
            if (ratio < 4.5) found.push([node.textContent.trim().slice(0, 40), ratio.toFixed(2)]);
        }
        return found;"""


def test_text_is_readable_in_both_themes(page):
    page.save()
    for theme in ("dark", "light"):
        page.go("settings")
        page.click(f"[data-theme-choice={theme}]")
        for name in ("settings", "create", "queue", "posted", "calendar"):
            page.go(name)
            page.wait(page.one(f"[data-page={name}]").is_displayed)
            page.settle()
            assert page.driver.execute_script(LOW_CONTRAST) == [], (theme, name)


@pytest.mark.parametrize("name", ["", "privacy.html", "terms.html"])
@pytest.mark.parametrize("width", [320, 1440])
def test_website_is_readable_and_fits(page, name, width):
    size = {"width": width, "height": 800, "deviceScaleFactor": 1, "mobile": False}
    page.driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", size)
    try:
        page.driver.get(page.driver.address.replace("demo/", name))
        page.settle()
        assert page.driver.execute_script(LOW_CONTRAST) == []
        assert page.driver.execute_script("return document.documentElement.scrollWidth <= innerWidth")
        page.one("body").send_keys(Keys.TAB)
        assert page.driver.switch_to.active_element.text == "Skip to content"
        page.driver.switch_to.active_element.send_keys(Keys.ENTER)
        assert page.driver.switch_to.active_element.get_attribute("id") == "main"
    finally:
        page.driver.execute_cdp_cmd("Emulation.clearDeviceMetricsOverride", {})


def test_website_keeps_locked_photos_and_shows_the_picks(page):
    page.driver.get(page.driver.address.replace("demo/", ""))
    cards = "return [...document.querySelectorAll('.card')].map(c => [c.classList.contains('locked'), c.querySelector('img').getAttribute('src')])"
    before = page.driver.execute_script(cards)
    assert sum(locked for locked, _ in before) == 3
    page.driver.execute_script("document.querySelector('#reroll').click()")
    page.wait(lambda: all(old[0] or old != new for old, new in zip(before, page.driver.execute_script(cards))))
    after = page.driver.execute_script(cards)
    assert all(old == new for old, new in zip(before, after) if old[0])
    assert len({source for _, source in after}) == 10
    preview = page.driver.execute_script("return [...document.querySelectorAll('#track img')].map(i => i.getAttribute('src'))")
    assert preview == [source for _, source in after]
    page.driver.execute_script("document.querySelector('.card').click()")
    assert page.one("#kept").text == "2 locked, 8 to reroll."


def test_demo_only_stores_choices_for_this_tab(page):
    stored = "return [Object.keys(sessionStorage), Object.keys(localStorage), document.cookie]"
    page.driver.execute_script("localStorage.setItem('reroll-demo', '{}')")  # Left by an older version.
    page.driver.refresh()
    page.wait(lambda: len(page.names()) == 20)
    assert page.driver.execute_script(stored) == [[], [], ""]
    page.go("settings")
    page.click("[data-theme-choice=light]")
    page.wait(lambda: page.driver.execute_script(stored) == [["reroll-demo"], [], ""])


def test_photos_can_be_moved_without_dragging(page):
    first, second, third = page.names()[:3]
    ActionChains(page.driver).move_to_element(page.one(".grid li:nth-child(1)")).perform()
    page.click(".grid li:nth-child(1) .enlarge-tile")
    assert not page.one("#viewerEarlier").is_enabled()
    page.click("#viewerLater")
    page.click("#viewerLater")
    assert page.one("#viewerName").text.startswith("3 of") and first in page.one("#viewerName").text
    page.click("#viewerEarlier")
    page.click("#viewerClose")
    assert page.names()[:3] == [second, first, third]


def test_periods(page):
    result = page.driver.execute_async_script("""
        const done = arguments[arguments.length - 1];
        import('./periods.js').then(p => {
            const calendar = Object.fromEntries(['2023-02-28', '2023-12-30', '2023-12-31', '2024-01-01', '2024-02-29', '2024-03-05', '2025-02-28'].map(d => [d, 1]));
            const c = (kind, ...days) => p.caption({ kind, days }, calendar);
            done({
                captions: [c('day', '2026-11-13'), c('month', '2026-11-01'), c('year', '2026-01-01'), c('all'), c('anniversary', '2026-12-26'),
                    c('range', '2026-11-13', '2026-11-15'), c('range', '2026-11-28', '2026-12-02'), c('range', '2025-12-30', '2026-01-02'),
                    c('days', '2026-11-13', '2026-11-15', '2026-12-20'), c('days', '2026-11-14', '2026-11-13'), c('days', '2025-12-31', '2026-02-01')],
                leap: p.daysIn({ kind: 'range', days: ['2024-02-28', '2024-03-05'] }, calendar),
                past: p.daysIn({ kind: 'anniversary', days: ['2025-02-28'] }, calendar),
                year: p.step({ kind: 'year', days: ['2023-01-01'] }, 1, calendar).days,
                month: p.step({ kind: 'month', days: ['2024-01-01'] }, -1, calendar).days,
                range: p.step({ kind: 'range', days: ['2023-12-30', '2023-12-31'] }, 1, calendar).days,
                far: p.step({ kind: 'range', days: ['2024-01-01', '2024-01-02'] }, 1, calendar).days,
                back: p.step({ kind: 'range', days: ['2024-03-05', '2024-03-07'] }, -1, calendar).days,
                end: p.step({ kind: 'day', days: ['2025-02-28'] }, 1, calendar),
            });
        });""")
    assert result["captions"] == [
        "Nov. 13, 2026", "November 2026", "2026", "2023–2025", "On this day, Dec. 26",
        "Nov. 13–15, 2026", "Nov. 28 – Dec. 2, 2026", "Dec. 30, 2025 – Jan. 2, 2026",
        "Nov. 13, 15 and Dec. 20, 2026", "Nov. 13–14, 2026", "Dec. 31, 2025 · Feb. 1, 2026",
    ]
    assert result["leap"] == ["2024-02-29", "2024-03-05"]
    assert result["past"] == ["2023-02-28"]
    assert result["year"] == ["2024-01-01"] and result["month"] == ["2023-12-01"]
    assert result["range"] == ["2024-01-01", "2024-01-02"]
    assert result["far"] == ["2024-02-28", "2024-02-29"]
    assert result["back"][0] <= "2024-02-29" <= result["back"][1]
    assert result["end"] is None
