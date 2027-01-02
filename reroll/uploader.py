"""Posts a carousel through instagram.com in Chrome, using a dedicated browser profile."""

import os
import re
import subprocess
import sys
import time

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    InvalidSessionIdException,
    NoSuchWindowException,
    SessionNotCreatedException,
    StaleElementReferenceException,
    WebDriverException,
)
from selenium.webdriver.common.by import By

from reroll.activity import note
from reroll.media_types import MAX_BATCH_SIZE, UPLOAD_EXTENSIONS, extension

POSTED, FAILED, UNCONFIRMED = "posted", "failed", "unconfirmed"

INSTAGRAM_URL = "https://www.instagram.com/"
MAX_CAPTION_LENGTH = 2200

# Photo shapes, with the name each one has on Instagram's crop screen.
SHAPES = {"square": "1:1", "portrait": "4:5", "landscape": "16:9", "original": "Original"}

# Everything that depends on Instagram's page is here. Each entry lists the preferred
# XPath first; the others are only tried when it can't be found.
_DIALOG = "//div[@role='dialog']"
SELECTORS = {
    "create": [
        "//*[@aria-label='New post' or @aria-label='Create']",
        "//*[name()='svg' and @aria-label='Post'][not(ancestor::main or ancestor::article)]",  # Since late 2026.
        "//*[@aria-label='New Post' or @aria-label='Create new' or @aria-label='Create new post' or @aria-label='Create post']"
        " | //a[starts-with(@href, '/create/')]"
        " | //*[@role='link' or @role='button' or self::a or self::button][normalize-space()='Create']",
    ],
    "post_menu_item": ["//span[normalize-space()='Post']", "//span[contains(text(), 'Post')]"],
    "file_input": [f"{_DIALOG}//input[@type='file']", "//input[@type='file']"],
    "crop": [
        f"{_DIALOG}//*[@aria-label='Select crop' or @aria-label='Select Crop']",
        f"{_DIALOG}//*[contains(@aria-label, 'crop') or contains(@aria-label, 'Crop')]",
    ],
    "next": [
        f"{_DIALOG}//*[@role='button' or self::button][normalize-space()='Next']"
        f" | {_DIALOG}//div[normalize-space(text())='Next']",
        "//div[contains(text(), 'Next')]",
    ],
    "caption": [f"{_DIALOG}//*[@contenteditable='true']"],  # Its label changes, but it's the only text box.
    "share": [
        f"{_DIALOG}//*[@role='button' or self::button][normalize-space()='Share']"
        f" | {_DIALOG}//div[normalize-space(text())='Share']",
    ],
    "success": [
        "//*[contains(text(), 'has been shared')]",
        "//img[@alt='Animated checkmark']",
    ],
    "error": [
        f"{_DIALOG}//*[contains(text(), 'Something went wrong')]",
        f"{_DIALOG}//*[contains(text(), 'could not be shared') or contains(text(), \"couldn't be shared\")]",
    ],
    "notice": [f"{_DIALOG}//button[normalize-space()='OK']"],
}

_INSERT_TEXT = "arguments[0].focus(); document.execCommand('insertText', false, arguments[1]);"


class UploadError(Exception):
    """The upload stopped before anything was shared. The message is shown in the app."""


class Timeouts:
    login_notice = 8
    login = 300
    create = 8
    element = 20
    fallback = 3
    processing = 120
    sharing = 300


def check_upload(paths, caption):
    if not 1 <= len(paths) <= MAX_BATCH_SIZE:
        raise UploadError(f"Instagram accepts 1 to {MAX_BATCH_SIZE} files per post. This batch has {len(paths)}.")
    unsupported = [os.path.basename(path) for path in paths if extension(path) not in UPLOAD_EXTENSIONS]
    if unsupported:
        raise UploadError(f"Instagram can't accept this file type: {unsupported[0]}")
    if len(caption) > MAX_CAPTION_LENGTH:
        raise UploadError(f"The caption is too long. Instagram allows {MAX_CAPTION_LENGTH:,} characters.")


def upload_carousel(
    paths,
    caption,
    profile_dir,
    on_progress=lambda message: None,
    on_submit=lambda: None,
    shape=None,
    url=INSTAGRAM_URL,
    headless=False,
    timeouts=Timeouts,
):
    """Post `paths` in order. Returns (status, message).

    FAILED means nothing was shared, so trying again is safe. UNCONFIRMED means Share was
    clicked but Instagram never confirmed it, so the user should check before trying again.
    `shape` is one of SHAPES, or None to keep the shape Instagram suggests.
    """
    submitted = False
    driver = None
    step = "Starting"
    started = [("Starting", time.monotonic())]

    def progress(message):
        nonlocal step
        step = message
        started.append((message, time.monotonic()))
        on_progress(message)

    try:
        check_upload(paths, caption)
        progress("Opening Chrome")
        driver = _open_chrome(profile_dir, headless)
        page = _Page(driver, timeouts)

        progress("Opening Instagram")
        driver.get(url)
        create = page.wait_for_login(progress)
        if create is None:
            create = page.wait_for_create(progress)

        progress(f"Adding {len(paths)} file(s)")
        if create != "form":
            opens_form = create.get_attribute("aria-label") == "Post"
            page.click(create)
            page.open_post_form(menu_after=5 if opens_form else 0)
        page.find("file_input", visible=False).send_keys("\n".join(os.path.abspath(path) for path in paths))

        progress("Preparing the post")
        if shape:
            page.choose_shape(SHAPES[shape])
        caption_box = page.advance_to_caption()

        if caption:
            progress("Writing the caption")
            page.write_caption(caption_box, caption)

        share = page.find("share")
        progress("Sharing")
        on_submit()
        submitted = True
        page.click(share)
        return page.wait_for_result()
    except UploadError as error:
        return FAILED, str(error)
    except Exception as error:  # Selenium raises many types; what matters is whether Share was clicked.
        reason = (getattr(error, "msg", None) or str(error)).strip().splitlines()[:1]
        note(f"[Upload] Stopped at “{step}”. {type(error).__name__}: {''.join(reason)}")
        if submitted:
            return UNCONFIRMED, _CHECK_INSTAGRAM
        if isinstance(error, (NoSuchWindowException, InvalidSessionIdException)):
            return FAILED, f"The Chrome window closed at “{step}”, so nothing was shared. Keep it open until Reroll says it's done."
        return FAILED, "Chrome closed or stopped responding before the post was shared."
    finally:
        ends = [moment for _, moment in started[1:]] + [time.monotonic()]
        steps = [f"{name} {end - start:.0f}s" for (name, start), end in zip(started, ends)][1:]
        if driver:
            note(f"[Upload] Time taken: {', '.join(steps)}")
            try:
                driver.quit()
            except Exception:
                pass


_CHECK_INSTAGRAM = "Instagram didn't confirm the post. Check your profile before trying again."


def _open_chrome(profile_dir, headless):
    os.makedirs(profile_dir, exist_ok=True)
    options = webdriver.ChromeOptions()
    options.add_argument(f"--user-data-dir={os.path.abspath(profile_dir)}")
    options.add_argument("--profile-directory=AutomationProfile")
    options.add_argument("--lang=en-US")  # The selectors rely on English labels.
    options.add_argument("--disable-notifications")
    options.add_argument("--window-size=1280,900" if headless else "--start-maximized")
    if headless:
        options.add_argument("--headless=new")
    try:
        # Without this, a black console window opens when Reroll is started from its icon.
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        # Selenium sends usage statistics to its makers unless told not to.
        os.environ.setdefault("SE_AVOID_STATS", "true")
        service = webdriver.ChromeService(popen_kw={"creation_flags": flags})
        return webdriver.Chrome(options=options, service=service)
    except SessionNotCreatedException as error:
        note(f"[Upload] {(error.msg or '').splitlines()[:1]}")
        raise UploadError(
            "Chrome couldn't start. Close any Chrome window left open by an earlier upload, then try again."
        ) from error
    except WebDriverException as error:
        note(f"[Upload] {(error.msg or '').splitlines()[:1]}")
        raise UploadError("Chrome couldn't start. Check that Google Chrome is installed and up to date.") from error


class _Page:
    def __init__(self, driver, timeouts):
        self.driver = driver
        self.timeouts = timeouts

    def look_for(self, name, visible=True, fallbacks=False):
        """Return the element if it's on the page right now, else None."""
        for xpath in SELECTORS[name] if fallbacks else SELECTORS[name][:1]:
            for element in self.driver.find_elements(By.XPATH, xpath):
                try:
                    if not visible or (element.is_displayed() and element.is_enabled()):
                        return element
                except StaleElementReferenceException:
                    continue
        return None

    def find(self, name, visible=True):
        element = _poll(lambda: self.look_for(name, visible), self.timeouts.element) or _poll(
            lambda: self.look_for(name, visible, fallbacks=True), self.timeouts.fallback
        )
        if element is None:
            label = name.replace("_", " ")
            raise UploadError(f"Couldn't find Instagram's “{label}” control. Its page may have changed.")
        return element

    def click(self, element):
        try:
            element.click()
        except ElementClickInterceptedException:
            self.driver.execute_script("arguments[0].click();", element)

    def wait_for_login(self, on_progress):
        """Return the Create button, or None when logged in but the button isn't there yet."""
        create = _poll(lambda: self.look_for("create", fallbacks=True), self.timeouts.login_notice)
        if create or self._logged_in():
            return create
        on_progress("Log in to Instagram in the Chrome window")
        found = _poll(self._look_for_login_in_any_tab, self.timeouts.login)
        if found is None:
            raise UploadError("Instagram wasn't logged in within 5 minutes. Try again when you're ready.")
        return None if found == "logged in" else found

    def wait_for_create(self, on_progress):
        """Return the Create button, or "form" once the user has opened the post form themselves."""

        def create_or_form():
            if self.look_for("file_input", visible=False):
                return "form"
            return self.look_for("create", fallbacks=True)

        found = _poll(create_or_form, self.timeouts.create)
        if found is None:
            note(f"[Upload] Couldn't find Create. Icons on the page: {', '.join(self._icon_names()) or 'none'}")
            on_progress("In the Chrome window, click Create, then Post. Reroll does the rest")
            found = _poll(create_or_form, self.timeouts.login)
        if found is None:
            raise UploadError("Couldn't find Instagram's Create button, so nothing was shared. Its page may have changed.")
        return found

    def _logged_in(self):
        return self.driver.get_cookie("sessionid") is not None

    def _icon_names(self):
        """Names of the page's icons, such as Home and Search. They never include people's names."""
        return self.driver.execute_script(
            "return [...new Set([...document.querySelectorAll('svg[aria-label]')].map(icon => icon.getAttribute('aria-label')))].slice(0, 40)"
        )

    def _look_for_login_in_any_tab(self):
        """Logging in can close the first tab and continue in another one."""
        try:
            return self.look_for("create", fallbacks=True) or ("logged in" if self._logged_in() else None)
        except NoSuchWindowException:
            tabs = self.driver.window_handles
            if not tabs:
                raise
            self.driver.switch_to.window(tabs[-1])
            return None

    def open_post_form(self, menu_after=0):
        """Some accounts get a menu after Create, and others go straight to the form.

        `menu_after` is how long to wait for the form first, for when Create itself is named "Post".
        """
        start = time.monotonic()

        def next_control():
            if self.look_for("file_input", visible=False):
                return "form"
            return self.look_for("post_menu_item") if time.monotonic() - start >= menu_after else None

        found = _poll(next_control, self.timeouts.element)
        if found is None:
            found = self.find("post_menu_item")
        if found != "form":
            self.click(found)

    def choose_shape(self, label):
        """Pick the photo shape on the crop screen. It applies to every file in the post."""
        start = time.monotonic()

        def crop_control():
            notice = self.look_for("notice")  # Shown over the crop screen when there's a video.
            if notice:
                self.click(notice)
                return None
            if self.look_for("error", fallbacks=True):
                raise UploadError("Instagram couldn't open one of these files.")
            return self.look_for("crop", fallbacks=time.monotonic() - start > self.timeouts.element)

        control = _poll(crop_control, self.timeouts.processing)
        if control:
            self.click(control)
            option = _poll(lambda: self._shape_option(label), self.timeouts.element)
            if option:
                self.click(option)
                return
        raise UploadError("Couldn't set the photo shape on Instagram, so nothing was shared. Its page may have changed.")

    def _shape_option(self, label):
        for element in self.driver.find_elements(By.XPATH, f"{_DIALOG}//*[normalize-space(text())='{label}']"):
            if element.is_displayed():
                return element
        return None

    def advance_to_caption(self):
        """Click Next through the crop and edit screens until the caption box appears."""
        deadline = time.monotonic() + self.timeouts.processing
        fallback_from = time.monotonic() + self.timeouts.element
        while time.monotonic() < deadline:
            caption = self.look_for("caption")
            if caption:
                return caption
            if self.look_for("error", fallbacks=True):
                raise UploadError("Instagram couldn't open one of these files.")
            use_fallbacks = time.monotonic() > fallback_from
            button = self.look_for("notice") or self.look_for("next", fallbacks=use_fallbacks)
            if button:
                try:
                    self.click(button)
                except StaleElementReferenceException:
                    continue
                _poll(lambda: self.look_for("caption"), 2)
            else:
                time.sleep(0.3)
        return self.find("caption")

    def write_caption(self, box, caption):
        self.click(box)
        # ChromeDriver can't type emoji, so insert the text the way a paste would.
        self.driver.execute_script(_INSERT_TEXT, box, caption)
        if not _poll(lambda: _letters(box.text) == _letters(caption), 5):
            raise UploadError("The caption wasn't entered correctly, so nothing was shared.")

    def wait_for_result(self):
        def result():
            if self.look_for("success", fallbacks=True) or "/p/" in self.driver.current_url:
                return POSTED, "Posted to Instagram."
            if self.look_for("error", fallbacks=True):
                return FAILED, "Instagram reported an error and didn't share the post."
            return None

        return _poll(result, self.timeouts.sharing) or (UNCONFIRMED, _CHECK_INSTAGRAM)


def _letters(text):
    """Compare only letters and numbers: Instagram may change spacing and draws emoji as images."""
    return re.sub(r"[\W_]+", "", text)


def _poll(check, timeout, interval=0.25):
    deadline = time.monotonic() + timeout
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            return None
        time.sleep(interval)
