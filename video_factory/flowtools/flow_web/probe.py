"""Read-only look at a Flow page: every visible control (tag | aria-label | text | position). Never clicks Generate."""
import json, sys
from playwright.sync_api import sync_playwright
import browser as B

DUMP = r"""() => [...document.querySelectorAll('button,[role=button],[contenteditable=true],textarea,input,[role=tab],[role=menuitem],[role=option],a,[role=combobox],[role=switch],[role=slider]')]
  .filter(e => { const b = e.getBoundingClientRect(); return b.width > 0 && b.height > 0; })
  .map(e => [e.tagName, e.getAttribute('role') || '', e.getAttribute('aria-label') || '', (e.innerText || e.value || e.placeholder || '').trim().replace(/\s+/g, ' ').slice(0, 50),
             Math.round(e.getBoundingClientRect().x), Math.round(e.getBoundingClientRect().y)].join(' | '))"""

def main(url=None, shot="probe.png"):
    with sync_playwright() as p:
        br, ctx, page = B.connect(p)
        page = ctx.pages[0]
        if url:
            page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(8000)
        print(page.url)
        print("\n".join(page.evaluate(DUMP)))
        page.screenshot(path=shot)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
