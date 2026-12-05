"""Take page snapshots with headless Chrome. Selenium is imported lazily: the rest of
appflake works without it."""
import time

SNAPSHOT_JS = """
const INTERACTIVE = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=row],[role=checkbox],[role=radio],[role=switch],[role=treeitem],[onclick],[tabindex]';
const ATTRS = ['name','data-testid','data-test','data-qa','data-cy','aria-label'];
function path(el) {
  const parts = [];
  while (el && el.nodeType === 1 && el !== document.documentElement) {
    let i = 1, s = el;
    while ((s = s.previousElementSibling)) if (s.tagName === el.tagName) i++;
    parts.unshift(el.tagName.toLowerCase() + '[' + i + ']');
    el = el.parentElement;
  }
  return '/' + parts.join('/');
}
const out = [];
for (const el of document.body.querySelectorAll('*')) {
  if (['SCRIPT','STYLE','NOSCRIPT'].includes(el.tagName)) continue;
  const interactive = el.matches(INTERACTIVE);
  if (!el.id && !interactive) continue;
  const attrs = {};
  for (const a of ATTRS) { const v = el.getAttribute(a); if (v) attrs[a] = v; }
  out.push({tag: el.tagName.toLowerCase(), path: path(el), id: el.id || '', attrs: attrs,
            text: (el.innerText || el.value || '').trim().slice(0, 60), interactive: interactive});
  if (out.length >= 5000) break;
}
return out;
"""


def make_driver():
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
    except ImportError as exc:
        raise SystemExit("Selenium is required for this command: pip install selenium") from exc
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1400,900")
    opts.page_load_strategy = "eager"
    driver = webdriver.Chrome(options=opts)
    driver.set_page_load_timeout(60)
    return driver


def take_snapshots(url, n=10, settle=1.0, ready_js=None, ready_timeout=20, driver=None):
    """Load url n times and snapshot the page each time. ready_js is an optional JavaScript
    snippet ("return <condition>") that must be truthy before the snapshot is taken, for
    apps that render after load (for example a framework's own 'idle' check)."""
    own = driver is None
    driver = driver or make_driver()
    snapshots = []
    try:
        for _ in range(n):
            driver.get(url)
            if ready_js:
                deadline = time.time() + ready_timeout
                while time.time() < deadline and not driver.execute_script(ready_js):
                    time.sleep(0.25)
            time.sleep(settle)
            snapshots.append(driver.execute_script(SNAPSHOT_JS))
    finally:
        if own:
            driver.quit()
    return snapshots
