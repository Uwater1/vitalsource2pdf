""" 
A small helper module providing safer webdriver creation, safe request JSON parsing,
and safe image saving utilities to be integrated into vitalsource2pdf.py.

This file is intended to be imported into vitalsource2pdf.py and used to replace
fragile blocks (webdriver creation using deprecated chrome_options, busy-wait JSON
parsing on network responses, and unguarded image saving). This PR adds these
helpers and a PATCH_DETAILS.md describing how to integrate them.
"""

import json
import time
import traceback
from typing import Optional, Any

def safe_get_request_json(request, timeout: int = 30) -> Optional[Any]:
    """Wait for request.response up to timeout seconds, then try to decode and parse JSON.
    Returns parsed JSON on success, None on failure.
    """
    wait = 0
    while not getattr(request, "response", None) and wait < timeout:
        time.sleep(1)
        wait += 1
    resp = getattr(request, "response", None)
    if not resp or not getattr(resp, "body", None):
        return None
    try:
        body_text = resp.body.decode("utf-8", errors="replace")
    except Exception:
        try:
            body_text = str(resp.body)
        except Exception:
            return None
    try:
        return json.loads(body_text)
    except json.JSONDecodeError:
        return None
    except Exception:
        return None

def create_chrome_driver(args, seleniumwire_options=None):
    """Create and return a selenium-wire Chrome webdriver safely.

    - uses options= (not deprecated chrome_options)
    - if disable web security is requested, requires explicit confirmation flag
    """
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    chrome_options = webdriver.ChromeOptions()
    if getattr(args, "disable_web_security", False):
        # Require an explicit confirmation flag so accidental use is less likely.
        if not getattr(args, "confirm_disable_web_security", False):
            raise RuntimeError(
                "Refusing to enable --disable-web-security without --confirm-disable-web-security. "
                "This option is dangerous and should only be used in a trusted environment."
            )
        chrome_options.add_argument("--disable-web-security")
        print("WARNING: DISABLED WEB SECURITY! Only use in trusted environments.")

    chrome_options.add_argument("--disable-http2")
    if getattr(args, "chrome_exe", None):
        chrome_options.binary_location = args.chrome_exe

    if seleniumwire_options is None:
        seleniumwire_options = {"disable_encoding": True}

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=chrome_options,
        seleniumwire_options=seleniumwire_options,
    )
    return driver

def save_image_safely(img, dl_file, bar=None, base_url=None) -> bool:
    """Save a PIL Image object to disk safely, converting mode as needed and
    closing the image. Returns True on success, False on failure. Optionally
    logs to a progress bar `bar` (object with .write()).
    """
    success = False
    try:
        if img is not None:
            try:
                if getattr(img, "mode", None) and img.mode not in ("RGB", "L"):
                    img = img.convert("RGB")
                img.save(dl_file, format="JPEG", subsampling=0, quality=100)
                success = True
            except Exception as e:
                if bar:
                    bar.write(f"Failed to save image for {base_url if base_url else '<unknown url>'}: {e}")
            finally:
                try:
                    if hasattr(img, "close"):
                        img.close()
                    del img
                except Exception:
                    pass
        else:
            if bar:
                bar.write("No image object to save.")
    except Exception as e:
        if bar:
            bar.write(f"Unexpected error while saving image: {e}")
    if not success and bar:
        bad = base_url if base_url else '<unknown url>'
        bar.write(f"Failed to download image: {bad}")
    return success

def normalized_page_list_from_dir(ebook_files):
    """Create a cleaned, normalized list of page identifiers extracted from ebook_files paths.
    Ensures consistent types (ints or strings), filters out unexpected items.
    Expects ebook_files to be a pathlib.Path directory iterator (same usage as original code).
    """
    items = []
    for x in ebook_files.iterdir():
        stem = str(x.stem)
        try:
            # try_convert_int is expected to exist in the main module; callers should import or
            # provide an equivalent. We will try to call it if available.
            try:
                val = globals().get('try_convert_int', None)
                if callable(val):
                    v = val(stem)
                else:
                    # fallback: numeric detection
                    v = int(stem) if stem.isdigit() else stem
            except Exception:
                v = int(stem) if stem.isdigit() else stem

            if isinstance(v, int):
                items.append(v)
            else:
                items.append(str(v))
        except Exception:
            # Skip problematic filenames but log a short message
            print(f"Skipping unexpected filename: {stem}")
            continue
    # The main module is expected to provide roman_sort_with_ints and move_romans_to_front.
    rs = globals().get('roman_sort_with_ints')
    mr = globals().get('move_romans_to_front')
    if callable(rs):
        items = rs(items)
    if callable(mr):
        items = mr(items)
    return items
