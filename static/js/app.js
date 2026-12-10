document.addEventListener("DOMContentLoaded", () => {
  // 1. Toast helper
  const toastEl = document.getElementById("afwToast");
  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastEl._timer);
    toastEl._timer = setTimeout(() => toastEl.classList.remove("show"), 2800);
  }

  // 2. Hero Banner Automatic + Manual + Touch Swipe Carousel
  const heroTrack = document.getElementById("heroTrack");
  const heroDots = Array.from(document.querySelectorAll(".hero-dot"));
  const heroPrev = document.getElementById("heroPrev");
  const heroNext = document.getElementById("heroNext");

  if (heroTrack && heroTrack.children.length > 0) {
    let idx = 0;
    const total = heroTrack.children.length;
    const goTo = (n) => {
      idx = (n + total) % total;
      heroTrack.style.transform = `translateX(-${idx * 100}%)`;
      heroDots.forEach((d, i) => d.classList.toggle("active", i === idx));
    };

    let autoTimer = setInterval(() => goTo(idx + 1), 4800);
    const resetTimer = () => {
      clearInterval(autoTimer);
      autoTimer = setInterval(() => goTo(idx + 1), 4800);
    };

    if (heroPrev) heroPrev.addEventListener("click", () => { goTo(idx - 1); resetTimer(); });
    if (heroNext) heroNext.addEventListener("click", () => { goTo(idx + 1); resetTimer(); });
    heroDots.forEach((dot, i) => dot.addEventListener("click", () => { goTo(i); resetTimer(); }));

    let startX = 0;
    heroTrack.addEventListener("touchstart", (e) => { startX = e.touches[0].clientX; }, { passive: true });
    heroTrack.addEventListener("touchend", (e) => {
      const diff = startX - e.changedTouches[0].clientX;
      if (Math.abs(diff) > 45) {
        goTo(diff > 0 ? idx + 1 : idx - 1);
        resetTimer();
      }
    });
  }

  // 3. Independent Product Carousels
  document.querySelectorAll("[data-carousel-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-carousel-btn");
      const dir = Number(btn.getAttribute("data-dir") || 1);
      const track = document.getElementById(targetId);
      if (track) {
        track.scrollBy({ left: dir * 520, behavior: "smooth" });
      }
    });
  });

  // 4. AJAX Add-to-Cart with animation
  const cartBadge = document.getElementById("headerCartCount");
  document.querySelectorAll(".js-ajax-cart").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = form.querySelector("button[type='submit']");
      const originalText = btn ? btn.textContent : "";
      if (btn) {
        btn.disabled = true;
        btn.textContent = "Adding...";
      }
      try {
        const res = await fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        const data = await res.json();
        if (data.ok) {
          if (cartBadge) {
            cartBadge.textContent = data.cart_count;
            cartBadge.classList.remove("pulse");
            void cartBadge.offsetWidth;
            cartBadge.classList.add("pulse");
          }
          showToast(data.message || "Added to shopping bag");
        }
      } catch (err) {
        form.submit();
      } finally {
        if (btn) {
          btn.disabled = false;
          btn.textContent = originalText;
        }
      }
    });
  });

  // 5. AJAX Wishlist Toggle
  const wishBadge = document.getElementById("headerWishCount");
  document.querySelectorAll(".js-wish-form").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const res = await fetch(form.action, {
          method: "POST",
          body: new FormData(form),
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        if (res.redirected) {
          window.location.href = res.url;
          return;
        }
        const data = await res.json();
        if (data.ok) {
          const btn = form.querySelector(".wish-btn");
          if (btn) {
            btn.classList.toggle("active", data.added);
            btn.textContent = data.added ? "♥" : "♡";
          }
          if (wishBadge) wishBadge.textContent = data.wishlist_count;
          showToast(data.added ? "Saved to your wishlist" : "Removed from wishlist");
        }
      } catch (err) {
        form.submit();
      }
    });
  });

  // 6. Live Search Suggestions
  const searchInput = document.getElementById("navSearchInput");
  const searchDrop = document.getElementById("navSearchDropdown");
  if (searchInput && searchDrop) {
    let debounce;
    searchInput.addEventListener("input", () => {
      clearTimeout(debounce);
      const q = searchInput.value.trim();
      if (q.length < 2) {
        searchDrop.classList.remove("open");
        searchDrop.innerHTML = "";
        return;
      }
      debounce = setTimeout(async () => {
        try {
          const res = await fetch(`/search/suggestions/?q=${encodeURIComponent(q)}`);
          const data = await res.json();
          if (!data.results || data.results.length === 0) {
            searchDrop.classList.remove("open");
            return;
          }
          searchDrop.innerHTML = data.results
            .map(
              (item) =>
                `<a class="search-item" href="${item.url}">
                  <span><strong>${item.name}</strong> <small style="color:#6d5960">(${item.category})</small></span>
                  <span style="color:#6b0f2b;font-weight:700">₹${item.price_inr}</span>
                </a>`
            )
            .join("");
          searchDrop.classList.add("open");
        } catch (err) {
          searchDrop.classList.remove("open");
        }
      }, 220);
    });
    document.addEventListener("click", (e) => {
      if (!searchDrop.contains(e.target) && e.target !== searchInput) {
        searchDrop.classList.remove("open");
      }
    });
  }

  // 7. Sign-In Modal
  const signInModal = document.getElementById("signInModal");
  document.querySelectorAll("[data-open-signin]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (signInModal) signInModal.classList.add("open");
    });
  });
  document.querySelectorAll("[data-close-signin]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (signInModal) signInModal.classList.remove("open");
    });
  });
  if (signInModal) {
    signInModal.addEventListener("click", (e) => {
      if (e.target === signInModal) signInModal.classList.remove("open");
    });
  }

  // 8. Mobile Drawer
  const drawer = document.getElementById("mobileDrawer");
  const openDrawerBtn = document.getElementById("openMobileMenu");
  const closeDrawerBtn = document.getElementById("closeMobileMenu");
  if (openDrawerBtn && drawer) openDrawerBtn.addEventListener("click", () => drawer.classList.add("open"));
  if (closeDrawerBtn && drawer) closeDrawerBtn.addEventListener("click", () => drawer.classList.remove("open"));
  if (drawer) {
    drawer.addEventListener("click", (e) => {
      if (e.target === drawer) drawer.classList.remove("open");
    });
  }

  // 9. Fade-In Scroll Observer
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const obs = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
            obs.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08 }
    );
    reveals.forEach((el) => obs.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("visible"));
  }
});
