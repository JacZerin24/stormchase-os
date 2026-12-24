"""Local Chromium QA on real generated archive; no production or external network."""
from pathlib import Path
import json
import time
from playwright.sync_api import sync_playwright, expect
ROOT=Path("web/public/forecast-player/data")
catalog=json.loads((ROOT/"catalog.json").read_text())
output=Path("player-browser-artifacts");output.mkdir(exist_ok=True)
url="http://127.0.0.1:4173/forecast-player/"
with sync_playwright() as p:
    browser=p.chromium.launch()
    page=browser.new_page(viewport={"width":1440,"height":960})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(url)
    expect(page.locator("#model")).to_be_enabled(timeout=30000)
    # Every real ready frame displays a verified image; explicitly missing
    # frames must never display the previous frame.
    checked=0
    for s in catalog["series"]:
        page.locator("#model").select_option(s["model"])
        page.locator("#product").select_option(s["product"])
        for f in s["frames"]:
            lead=f"F{f['lead']:03d}"
            page.get_by_role("button",name=lead+(" available" if f["status"]=="ready" else " unavailable"),exact=True).click()
            expect(page.locator("#lead")).to_contain_text(lead)
            if f["status"]=="ready":
                expect(page.locator("#map")).to_be_visible(timeout=30000)
                assert page.locator("#map").evaluate("(e)=>e.naturalWidth")>0
                checked+=1
            else:
                expect(page.locator("#map")).to_be_hidden()
                expect(page.locator("#notice")).to_contain_text("Unavailable")
    playable=next(s for s in catalog["series"] if all(f["status"]=="ready" for f in s["frames"]))
    page.locator("#model").select_option(playable["model"])
    page.locator("#product").select_option(playable["product"])
    page.locator("#first").click();expect(page.locator("#map")).to_be_visible()
    page.locator("#speed").select_option("450")
    page.locator("#play").click()
    expect(page.locator("#lead")).to_contain_text("F004",timeout=15000)
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Play")
    page.locator("#loop").uncheck();page.locator("#first").click();expect(page.locator("#map")).to_be_visible()
    page.locator("#play").click()
    expect(page.locator("#play")).to_have_text("Play",timeout=15000)
    expect(page.locator("#lead")).to_contain_text("F005")
    page.locator("#prev").click();expect(page.locator("#map")).to_be_visible()
    page.screenshot(path=str(output/"desktop.png"),full_page=True)
    # Inject a missing frame in the *catalog only*, never fabricate weather.
    modified=json.loads(json.dumps(catalog))
    s=next(x for x in modified["series"] if x["model"]==playable["model"] and x["product"]==playable["product"])
    s["frames"][1]={"lead":4,"validAt":s["frames"][1]["validAt"],"status":"unavailable","error":"synthetic missing-frame test"}
    page.route("**/data/catalog.json",lambda route:route.fulfill(json=modified))
    page.reload();expect(page.locator("#model")).to_be_enabled()
    page.locator("#model").select_option(playable["model"])
    page.locator("#product").select_option(playable["product"])
    page.get_by_role("button",name="F004 unavailable",exact=True).click()
    expect(page.locator("#notice")).to_contain_text("synthetic missing-frame test")
    expect(page.locator("#map")).to_be_hidden()
    page.unroute("**/data/catalog.json")
    mobile=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
    mobile.goto(url);expect(mobile.locator("#model")).to_be_enabled(timeout=30000)
    mobile.locator("#model").select_option("REFS")
    mobile.locator("#product").select_option("uh75")
    mobile.locator("#first").click()
    f=next(s for s in catalog["series"] if s["model"]=="REFS" and s["product"]=="uh75")["frames"][0]
    if f["status"]=="ready":expect(mobile.locator("#map")).to_be_visible(timeout=30000)
    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
    mobile.screenshot(path=str(output/"mobile.png"),full_page=True)
    assert not errors, errors
    browser.close()
print(json.dumps({"readyFramesBrowserChecked":checked,"playback":"passed","missingFrame":"passed","mobileLayout":"passed"},indent=2))
