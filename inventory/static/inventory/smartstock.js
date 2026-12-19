/* SmartStock UI layer. Presentation only: no data, routes or business logic.
   Loaded (blocking, tiny) in <head> so window.SS exists before page chart scripts run. */
(function () {
  "use strict";

  /* Shared palette + Chart.js theme -------------------------------------- */
  var SS = (window.SS = {
    blue: "#2742d8",
    deep: "#1530b0",
    periwinkle: "#8fa3ff",
    lavender: "#b9b6ff",
    sky: "#00a6e8",
    ice: "#cfdcff",
    midnight: "#0a1740",
    grey: "#9aa6cf",
    palette: ["#2742d8", "#8fa3ff", "#00a6e8", "#b9b6ff", "#0a1740", "#cfdcff"],
    /* Call once after Chart.js has loaded. */
    theme: function (Chart) {
      if (!Chart) return;
      var d = Chart.defaults;
      d.font.family = '"Plus Jakarta Sans","Segoe UI",system-ui,sans-serif';
      d.color = "#4d5a8a";
      d.borderColor = "rgba(39,66,216,.10)";
      d.maintainAspectRatio = true;
      d.elements.bar.borderRadius = 8;
      d.elements.bar.borderSkipped = false;
      d.elements.line.cubicInterpolationMode = "monotone"; // smooth, but never overshoots the real values
      d.elements.line.borderWidth = 3;
      d.elements.point.radius = 2;
      d.elements.point.hoverRadius = 6;
      d.elements.arc.borderWidth = 2;
      d.elements.arc.borderColor = "rgba(255,255,255,.9)";
      d.plugins.legend.labels.usePointStyle = true;
      d.plugins.legend.labels.boxWidth = 8;
      d.plugins.tooltip.backgroundColor = "rgba(10,23,64,.92)";
      d.plugins.tooltip.cornerRadius = 12;
      d.plugins.tooltip.padding = 10;
      d.plugins.tooltip.titleFont = { weight: "700" };
      var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
      d.animation = reduce
        ? false
        : {
            duration: 1100,
            easing: "easeOutQuart",
            onComplete: function (ctx) {
              var card = ctx.chart && ctx.chart.canvas && ctx.chart.canvas.closest(".card");
              if (card) card.classList.add("chart-ready");
            },
          };
      if (reduce) {
        // no animation callback runs, so clear the skeleton right away
        setTimeout(clearSkeletons, 50);
      }
    },
  });

  function clearSkeletons() {
    document.querySelectorAll(".card:has(> canvas)").forEach(function (c) { c.classList.add("chart-ready"); });
  }

  /* DOM behaviour -------------------------------------------------------- */
  document.addEventListener("DOMContentLoaded", function () {
    var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
    var root = document.documentElement;

    /* Scroll reveal with stagger. Content is visible by default if this fails
       (CSS failsafe animation) and always visible under reduced motion. */
    var SEL = "main .card, main .table-responsive, main .list-group, main .tile, main .filter, main > form, main > h1, main > .d-flex:first-child";
    var targets = Array.prototype.filter.call(document.querySelectorAll(SEL), function (el) {
      return !el.parentElement.closest(SEL); // only the outermost block of a nested group
    });
    if (!reduce && "IntersectionObserver" in window) {
      var seen = new Map();
      targets.forEach(function (el) {
        var group = el.closest(".row") || el.parentElement, i = (seen.get(group) || 0);
        seen.set(group, i + 1);
        el.style.setProperty("--d", Math.min(i * 70, 420) + "ms");
        el.classList.add("reveal");
      });
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (!e.isIntersecting) return;
          var el = e.target;
          io.unobserve(el);
          el.classList.add("in");
          // hand control back to normal hover transitions once revealed
          setTimeout(function () {
            el.classList.remove("reveal", "in");
            el.style.removeProperty("--d");
          }, 1000 + (parseInt(el.style.getPropertyValue("--d")) || 0));
        });
      }, { threshold: 0.08, rootMargin: "0px 0px -6% 0px" });
      targets.forEach(function (el) { io.observe(el); });
    }

    /* Scroll progress bar + back-to-top (one rAF-throttled listener) */
    var bar = document.querySelector(".ss-progress");
    var top = document.querySelector(".ss-top");
    var ticking = false;
    function onScroll() {
      ticking = false;
      var max = root.scrollHeight - innerHeight;
      var p = max > 0 ? Math.min(scrollY / max, 1) : 0;
      if (bar && !bar.classList.contains("loading")) bar.style.setProperty("--p", p.toFixed(4));
      if (top) top.classList.toggle("show", scrollY > 600);
    }
    addEventListener("scroll", function () {
      if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
    }, { passive: true });
    onScroll();
    if (top) top.addEventListener("click", function () { scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" }); });

    /* Navigation progress: shown while the next page loads. Skips downloads,
       new-tab links, in-page anchors and cancelled confirm() dialogs. */
    var stop;
    function busy() {
      if (!bar) return;
      bar.classList.add("loading");
      clearTimeout(stop);
      stop = setTimeout(idle, 6000); // safety net, e.g. file downloads never unload the page
    }
    function idle() { if (bar) { bar.classList.remove("loading"); onScroll(); } }
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a[href]");
      if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
      var url = a.href;
      if (a.target === "_blank" || a.hasAttribute("download") || a.getAttribute("href").charAt(0) === "#") return;
      if (a.origin !== location.origin || /\.pdf($|\?)|\/pdf\/|[?&]export=/.test(url)) return;
      busy();
    });
    document.addEventListener("submit", function (e) {
      if (e.defaultPrevented) return;
      var f = e.target;
      if (f.target === "_blank" || /[?&]export=/.test(f.getAttribute("action") || "")) return;
      busy();
    });
    addEventListener("pageshow", idle);

    /* Safety net: never leave a chart skeleton up if Chart.js is unavailable */
    setTimeout(clearSkeletons, 5000);
  });
})();