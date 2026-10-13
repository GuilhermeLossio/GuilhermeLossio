const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
let revealObserver;
const observeReveal = (item, index = 0) => {
  if (!revealObserver || reducedMotion.matches) return;
  // Only enhance content below the viewport. The first screen is always readable.
  if (item.getBoundingClientRect().top < window.innerHeight) return;
  item.style.transitionDelay = `${Math.min(index * 50, 150)}ms`;
  item.classList.add("pending");
  revealObserver.observe(item);
};
if ("IntersectionObserver" in window && !reducedMotion.matches) {
  revealObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach(({ target, isIntersecting }) => {
        if (isIntersecting) {
          target.classList.remove("pending");
          revealObserver.unobserve(target);
        }
      });
    },
    { threshold: 0, rootMargin: "0px 0px 80px 0px" },
  );
  document.documentElement.classList.add("motion-ready");
  document.querySelectorAll(".reveal").forEach(observeReveal);
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches) {
      revealObserver.disconnect();
      document
        .querySelectorAll(".pending")
        .forEach((item) => item.classList.remove("pending"));
    }
  });
}

const navigation = document.querySelector(".nav");
const menuToggle = document.querySelector(".menu-toggle");
const mobileQuery = window.matchMedia("(max-width: 640px)");
const closeMenu = () => {
  navigation.classList.remove("menu-open");
  menuToggle.setAttribute("aria-expanded", "false");
};
menuToggle.hidden = false;
navigation.classList.add("nav-enhanced");
menuToggle.addEventListener("click", () => {
  const open = navigation.classList.toggle("menu-open");
  menuToggle.setAttribute("aria-expanded", String(open));
});
navigation.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && navigation.classList.contains("menu-open")) {
    closeMenu();
    menuToggle.focus();
  }
});
document
  .querySelectorAll(".nav-links a")
  .forEach((link) => link.addEventListener("click", closeMenu));
mobileQuery.addEventListener("change", closeMenu);

const tabButtons = [...document.querySelectorAll(".tab-btn")];
const tabPanels = [...document.querySelectorAll(".tab-panel")];
const setActiveTab = (tabName, focus = false) => {
  tabButtons.forEach((button) => {
    const active = button.dataset.tab === tabName;
    button.classList.toggle("active", active);
    button.setAttribute("aria-selected", String(active));
    button.tabIndex = active ? 0 : -1;
    if (active && focus) button.focus();
  });
  tabPanels.forEach((panel) => {
    const active = panel.id === `tab-${tabName}`;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
};
tabButtons.forEach((button, index) => {
  button.addEventListener("click", () => setActiveTab(button.dataset.tab));
  button.addEventListener("keydown", (event) => {
    let next;
    if (event.key === "ArrowRight") next = (index + 1) % tabButtons.length;
    if (event.key === "ArrowLeft")
      next = (index - 1 + tabButtons.length) % tabButtons.length;
    if (event.key === "Home") next = 0;
    if (event.key === "End") next = tabButtons.length - 1;
    if (next !== undefined) {
      event.preventDefault();
      setActiveTab(tabButtons[next].dataset.tab, true);
    }
  });
});
document.documentElement.classList.add("tabs-enhanced");
setActiveTab("featured");

// A project anchor must remain reachable even after switching to the FIAP tab.
const revealLinkedProject = () => {
  const target = document.getElementById(window.location.hash.slice(1));
  if (target?.closest("#tab-featured")) {
    setActiveTab("featured");
    target.classList.remove("pending");
    target.scrollIntoView();
  }
};
document.querySelectorAll("[data-featured-link]").forEach((link) => {
  link.addEventListener("click", () => setActiveTab("featured"));
});
window.addEventListener("hashchange", revealLinkedProject);
revealLinkedProject();

const credlyGrid = document.querySelector("[data-credly-badges]");
const credlyCount = document.querySelector("[data-credly-count]");

const escapeHtml = (value) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

const formatIssuedDate = (value) => {
  if (!value) return "Issued date available on Credly";

  const date = new Date(`${value}T00:00:00`);

  if (Number.isNaN(date.getTime())) {
    return `Issued ${value}`;
  }

  return `Issued ${date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  })}`;
};

const getIssuerName = (badge) =>
  badge?.issuer?.entities?.find((entity) => entity.primary)?.entity?.name ||
  badge?.issuer?.entities?.[0]?.entity?.name ||
  "Credly";

const renderCredlyBadge = (badge, index) => {
  const template = badge.badge_template || {};
  const verifyUrl = `https://www.credly.com/badges/${badge.id}`;
  const name = template.name || "Verified credential";
  const issuer = getIssuerName(badge);
  const imageUrl = badge.image_url || template.image_url || "";

  const card = document.createElement("article");
  card.className = "badge-card reveal";
  card.innerHTML = `
    <a
      class="badge-image-link"
      href="${escapeHtml(verifyUrl)}"
      target="_blank"
      rel="noreferrer"
      aria-label="Verify ${escapeHtml(name)} on Credly"
    >
      <img
        src="${escapeHtml(imageUrl)}"
        alt="${escapeHtml(name)} badge"
        loading="lazy"
        width="132"
        height="132"
      />
    </a>
    <div>
      <span class="tag">${escapeHtml(issuer)}</span>
      <h3>${escapeHtml(name)}</h3>
      <p>${escapeHtml(formatIssuedDate(badge.issued_at_date))}</p>
      <a
        class="text-link"
        href="${escapeHtml(verifyUrl)}"
        target="_blank"
        rel="noreferrer"
      >
        Verify credential
      </a>
    </div>
  `;

  observeReveal(card, index);
  return card;
};

const loadCredlyBadges = async () => {
  if (!credlyGrid) return;

  const endpoint = credlyGrid.dataset.credlyEndpoint;
  if (!endpoint) return;

  try {
    const response = await fetch(endpoint, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok)
      throw new Error(`Credly request failed: ${response.status}`);

    const payload = await response.json();
    const badges = Array.isArray(payload.data) ? payload.data : [];
    if (!badges.length) return;

    credlyGrid.replaceChildren(
      ...badges.map((badge, index) => renderCredlyBadge(badge, index)),
    );

    if (credlyCount) {
      credlyCount.textContent = String(
        payload.metadata?.total_count || badges.length,
      );
    }
  } catch (error) {
    credlyGrid.dataset.credlyFallback = "true";
  }
};

loadCredlyBadges();
