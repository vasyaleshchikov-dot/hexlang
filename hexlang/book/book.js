// Книга Узоров — немного поведения: оглавление, спойлеры, копирование узоров.

(function () {
  "use strict";

  const body = document.body;
  const STORE = "hexlang-book-spoilers";

  // --- спойлер -----------------------------------------------
  const revealButton = document.getElementById("reveal-spoilers");

  function setSpoilers(on, save) {
    body.classList.toggle("spoilers-on", on);
    if (revealButton) {
      revealButton.setAttribute("aria-pressed", String(on));
      revealButton.textContent = on ? "Скрыть спойлеры" : "Показать спойлеры";
    }
    if (save) {
      try {
        localStorage.setItem(STORE, on ? "1" : "0");
      } catch (err) {
        /* приватный режим — живём без памяти */
      }
    }
  }

  let saved = null;
  try {
    saved = localStorage.getItem(STORE);
  } catch (err) {
    saved = null;
  }
  // На file:// Chromium может не сохранять localStorage между перезагрузками,
  // поэтому память о спойлерах — приятный бонус, а не гарантия.
  setSpoilers(saved === "1", false);

  if (revealButton) {
    revealButton.addEventListener("click", function () {
      setSpoilers(!body.classList.contains("spoilers-on"), true);
    });
  }

  document.querySelectorAll(".spoiler-body").forEach(function (node) {
    node.addEventListener("click", function () {
      node.closest(".spoiler").classList.add("revealed");
    });
  });

  // --- мобильное оглавление ------------------------------------------
  const navToggle = document.querySelector(".nav-toggle");
  if (navToggle) {
    navToggle.addEventListener("click", function () {
      const open = body.classList.toggle("nav-open");
      navToggle.setAttribute("aria-expanded", String(open));
    });
    document.querySelectorAll(".toc a").forEach(function (link) {
      link.addEventListener("click", function () {
        body.classList.remove("nav-open");
        navToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  // --- фильтр оглавления ---------------------------------------------
  const search = document.getElementById("toc-filter");
  if (search) {
    search.addEventListener("input", function () {
      const needle = search.value.trim().toLowerCase();
      let visible = 0;
      document.querySelectorAll(".toc > ol > li").forEach(function (group) {
        let hits = 0;
        const groupLink = group.querySelector(":scope > a");
        const groupText = groupLink ? groupLink.textContent.toLowerCase() : "";
        group.querySelectorAll("ol a").forEach(function (link) {
          const match = !needle || link.textContent.toLowerCase().includes(needle);
          link.parentElement.classList.toggle("hidden", !match);
          if (match) hits += 1;
        });
        const show = !needle || hits > 0 || groupText.includes(needle);
        group.classList.toggle("hidden", !show);
        if (show) visible += 1;
      });
      const empty = document.querySelector(".toc .empty");
      if (empty) empty.style.display = visible ? "none" : "block";
    });
  }

  // --- подсветка текущей записи ---------------------------------------
  const links = new Map();
  document.querySelectorAll(".toc a[href^='#']").forEach(function (link) {
    links.set(link.getAttribute("href").slice(1), link);
  });

  if ("IntersectionObserver" in window && links.size) {
    const observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          document.querySelectorAll(".toc a.active").forEach(function (old) {
            old.classList.remove("active");
          });
          const link = links.get(entry.target.id);
          if (link) link.classList.add("active");
        });
      },
      { rootMargin: "-15% 0px -70% 0px", threshold: 0 }
    );
    document.querySelectorAll("article.entry, section.chapter").forEach(function (node) {
      observer.observe(node);
    });
  }

  // --- копирование узора по клику -------------------------------------
  function fallbackCopy(text, node) {
    // file:// не даёт Clipboard API — копируем через скрытую textarea.
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (err) {
      ok = false;
    }
    document.body.removeChild(area);
    if (ok) {
      flash(node);
    } else {
      // последний шанс: выделить текст, чтобы можно было нажать Ctrl+C
      const range = document.createRange();
      range.selectNodeContents(node);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
  }

  const LABELS = new WeakMap();

  function flash(node) {
    if (!LABELS.has(node)) LABELS.set(node, node.textContent);
    node.textContent = "скопировано";
    setTimeout(function () {
      node.textContent = LABELS.get(node);
    }, 900);
  }

  function copy(text, node) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(
        function () {
          flash(node);
        },
        function () {
          fallbackCopy(text, node);
        }
      );
      return;
    }
    fallbackCopy(text, node);
  }

  document.querySelectorAll("[data-copy]").forEach(function (node) {
    node.addEventListener("click", function () {
      copy(node.getAttribute("data-copy"), node);
    });
  });

  // --- якоря: не прокручивать страницу при загрузке --------------------
  if (location.hash) {
    const target = document.getElementById(location.hash.slice(1));
    if (target) target.scrollIntoView();
  }
})();
