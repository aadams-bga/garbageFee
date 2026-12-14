**Use this as the embed code**
Change the slug part of the src URL.

```html
<iframe
  id="refuseServiceMapPinOnly"
  src="https://aadams-bga.github.io/garbageFee/refuseServiceMapPinOnly/"
  height="900"
  loading="lazy"
  scrolling="no"
  frameborder="0"
  style="display:block;width:100%;border:0;overflow:hidden"
></iframe>
```

**Put this somewhere on the page** (it resizes the iframes to fit their content)

```html
<script>
(function () {
  function frames() { return document.getElementsByTagName("iframe"); }
  function ask() {
    var f = frames();
    for (var i = 0; i < f.length; i++) {
      try { f[i].contentWindow.postMessage({ type: "iap-graphic-request" }, "*"); } catch (e) {}
      if (!f[i].iapHooked) { f[i].iapHooked = true; f[i].addEventListener("load", ask); }
    }
  }
  window.addEventListener("message", function (e) {
    if (!e.data || e.data.type !== "iap-graphic-height") return;
    var f = frames();
    for (var i = 0; i < f.length; i++) {
      if (f[i].contentWindow === e.source || (e.data.id && f[i].id === e.data.id)) {
        f[i].style.height = e.data.height + "px";
        f[i].setAttribute("height", e.data.height);
      }
    }
  });
  ask();
  window.addEventListener("load", ask);
  setTimeout(ask, 500);
  setTimeout(ask, 2000);
  setTimeout(ask, 5000);
})();
</script>
```

**Graphics**

- [Map](https://aadams-bga.github.io/garbageFee/refuseServiceMapPinOnly/)
- [Value bands](https://aadams-bga.github.io/garbageFee/valueBandsPinOnly/)
- [Peer cities](https://aadams-bga.github.io/garbageFee/peerCityComparison/)
