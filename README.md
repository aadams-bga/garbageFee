**Use this as the embed code**
Change the id and the slug part of the src URL.

```html
<iframe
  id="refuseServiceMap"
  src="https://aadams-bga.github.io/garbageFee/refuseServiceMap/"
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
  function ask() {
    var frames = document.getElementsByTagName("iframe");
    for (var i = 0; i < frames.length; i++) {
      try { frames[i].contentWindow.postMessage({ type: "iap-graphic-request" }, "*"); } catch (e) {}
    }
  }
  window.addEventListener("message", function (e) {
    if (!e.data || e.data.type !== "iap-graphic-height") return;
    var frame = document.getElementById(e.data.id);
    if (frame) frame.style.height = e.data.height + "px";
  });
  ask();
  window.addEventListener("load", ask);
  setTimeout(ask, 500);
  setTimeout(ask, 2000);
})();
</script>
```

**Graphics**

- [Map](https://aadams-bga.github.io/garbageFee/refuseServiceMap/)
- [Value bands](https://aadams-bga.github.io/garbageFee/valueBands/)
- [Peer cities](https://aadams-bga.github.io/garbageFee/peerCityComparison/)

**Comparison versions (PIN match only, not for publication)**

- [Map, PIN match only](https://aadams-bga.github.io/garbageFee/refuseServiceMapPinOnly/)
- [Value bands, PIN match only](https://aadams-bga.github.io/garbageFee/valueBandsPinOnly/)
